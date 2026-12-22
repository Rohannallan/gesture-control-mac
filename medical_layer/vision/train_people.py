"""Train the people network and record everything needed to repeat the run."""

import argparse
import json
import subprocess
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import cv2
import torch

from ..dataset.labels import digest
from . import coco_people
from .compose import load_cutouts
from .losses import total
from .person_net import INPUT_MULTIPLE, PersonNet


def code_hash():
    folder = Path(__file__).parent
    return sha256(b"".join(p.read_bytes() for p in sorted(folder.glob("*.py")))).hexdigest()


def git_head():
    """None on a rented machine, which gets the code without its history. The code hash still names it."""
    found = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True)
    return found.stdout.strip() if found.returncode == 0 else None


def default_device():
    return "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"


def one_thread(_):
    """Each worker is one core. Left alone, OpenCV starts a thread per core of the host in every worker."""
    cv2.setNumThreads(1)


def save(state, path):
    """Whole or not at all, so a machine that stops while saving leaves the previous pass usable."""
    part = path.with_suffix(".part")
    torch.save(state, part)
    part.replace(path)


def train(records, places, cutouts, out, *, side, epochs, batch, rate, seed, turn, composed, workers, device, half=False):
    torch.manual_seed(seed)
    net = PersonNet().to(device)
    data = coco_people.People(records, side, seed, turn, places, cutouts, composed)
    steps = len(data) // batch
    optimizer = torch.optim.AdamW(net.parameters(), lr=rate, weight_decay=0.05)
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimizer, rate, total_steps=epochs * steps, pct_start=0.1)
    log, before = [], 0.0
    if (out / "state.pt").exists():
        state = torch.load(out / "state.pt", map_location=device, weights_only=True)
        net.load_state_dict(state["net"])
        optimizer.load_state_dict(state["optimizer"])
        schedule.load_state_dict(state["schedule"])
        log = state["log"]
        before = log[-1]["elapsed_s"]
    started = perf_counter()
    for epoch in range(len(log), epochs):
        data.epoch = epoch  # workers start afresh each epoch, so they see it
        loader = torch.utils.data.DataLoader(data, batch, shuffle=True, drop_last=True, num_workers=workers,
                                             worker_init_fn=one_thread,
                                             generator=torch.Generator().manual_seed(seed * 10_000 + epoch))
        sums = dict(centre=0.0, box=0.0, mask=0.0)
        for images, wanted in loader:
            wanted = {k: v.to(device) for k, v in wanted.items()}
            with torch.autocast(torch.device(device).type, dtype=torch.bfloat16, enabled=half):
                outputs = net(images.to(device))
            loss, parts = total([o.float() for o in outputs], wanted)
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 10.0)
            optimizer.step()
            schedule.step()
            for k, v in parts.items():
                sums[k] = sums[k] + v.detach()
        row = dict(epoch=epoch + 1, elapsed_s=round(before + perf_counter() - started, 1),
                   **{k: round(float(v) / steps, 4) for k, v in sums.items()})
        if not all(torch.isfinite(torch.tensor(v)) for v in row.values()):
            raise RuntimeError(f"training diverged: {row}")
        log.append(row)
        save(net.state_dict(), out / "people.pt")
        save(dict(net=net.state_dict(), optimizer=optimizer.state_dict(), schedule=schedule.state_dict(), log=log),
             out / "state.pt")
        print(json.dumps(row), flush=True)
    return net, log


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("coco", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--side", type=int, default=320)
    parser.add_argument("--epochs", type=int, required=True)
    parser.add_argument("--batch", type=int, default=32)
    parser.add_argument("--rate", type=float, default=2e-3)
    parser.add_argument("--seed", type=int, default=18)
    parser.add_argument("--turn", type=float, default=0.3, help="chance of a full-circle rotation")
    parser.add_argument("--cutouts", type=Path, help="rendered people, for composed views")
    parser.add_argument("--composed", type=float, default=0.0, help="chance that a view is an empty place, most with rendered people")
    parser.add_argument("--limit", type=int, help="use only the first pictures, for a quick check")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--device", default=default_device())
    parser.add_argument("--half", action="store_true", help="16-bit arithmetic inside the network, for speed; the loss stays 32-bit")
    parser.add_argument("--resume", action="store_true", help="carry on from the last finished pass in out")
    args = parser.parse_args()
    if args.side % INPUT_MULTIPLE:
        parser.error(f"--side must be a multiple of {INPUT_MULTIPLE}")
    records = coco_people.load(args.coco, "train", coco_people.CLEARED_LICENCES)
    places = coco_people.empty_places(records)
    records = [r for r in records if r["people"]][:args.limit]
    cutouts = load_cutouts(args.cutouts) if args.cutouts else []
    args.out.mkdir(parents=True, exist_ok=args.resume)
    settings = {k: v for k, v in vars(args).items() if k not in ("coco", "out", "cutouts", "resume")}
    run = dict(format="people-training-01", settings=settings, pictures=len(records),
               people=sum(len(r["people"]) for r in records), data_sha256=digest([r["id"] for r in records]),
               places=len(places) if args.composed else 0, places_sha256=digest([r["id"] for r in places]), cutouts=len(cutouts),
               cutouts_sha256=digest([{k: v for k, v in c.items() if k != "file"} for c in cutouts]), licences=sorted(coco_people.CLEARED_LICENCES), code_sha256=code_hash(), torch=torch.__version__,
               git_head=git_head(),
               parameters=sum(p.numel() for p in PersonNet().parameters()))
    header = args.out / "started.json"
    if header.exists() and json.loads(header.read_text()) != run:
        parser.error("these settings, data or code are not the ones this run started with")
    header.write_text(json.dumps(run, indent=2))
    print(json.dumps(run), flush=True)
    _, run["log"] = train(records, places, cutouts, args.out, **{k: v for k, v in settings.items() if k != "limit"})
    run["weights_sha256"] = sha256((args.out / "people.pt").read_bytes()).hexdigest()
    (args.out / "run.json").write_text(json.dumps(run, indent=2))


if __name__ == "__main__":
    main()
