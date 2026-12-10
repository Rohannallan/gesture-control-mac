"""Trains YOLOX-m to find people in crowds and on the floor, on this Mac's GPU (P7b step 3).

    .venv-train/bin/python -I experiments/finder_train/train.py --epochs 12
    python train.py --device cuda --batch 16 --workers 24 --data /root/finder --runs /root/runs   (a rented GPU)

Starts from YOLOX-m trained on COCO (models/train/yolox_m.pth; Apache-2.0); its 80-class output is
replaced by one class, person. Data: datasets/train/finder (prepare.py). Input 608x1088, the crowd
camera's size (PEOPLE_CROWD_SIZE). YOLOX's own training loop assumes NVIDIA GPUs, so this is a short
loop of its parts on MPS: mosaic and mixup for all but the last two passes, then plain pictures with the
L1 box loss, as YOLOX does; its warm cosine learning rate; an exponential moving average of the
weights, which is what is saved. On CUDA it trains in half precision (autocast and a gradient scaler),
as YOLOX does on NVIDIA cards. A checkpoint after every pass in models/train/runs/NAME/, with the
losses in log.jsonl, so a pass can be exported and checked (export.py) while training goes on.
"""

import argparse
import json
import sys
import time
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "models" / "train" / "YOLOX"))

from yolox.exp.yolox_base import Exp as BaseExp  # noqa: E402
from yolox.utils import ModelEMA, load_ckpt  # noqa: E402

DATA = ROOT / "datasets" / "train" / "finder"
RUNS = ROOT / "models" / "train" / "runs"


class Exp(BaseExp):
    def __init__(self, epochs, data=DATA, workers=6):
        super().__init__()
        self.depth, self.width = 0.67, 0.75  # YOLOX-m
        self.num_classes = 1
        self.input_size = self.test_size = (608, 1088)
        self.data_dir, self.train_ann, self.val_ann = str(data), "train.json", "val.json"
        self.max_epoch, self.no_aug_epochs, self.warmup_epochs = epochs, 2, 1
        self.basic_lr_per_img = 0.001 / 64.0  # ByteTrack's rate for fine-tuning on people
        self.data_num_workers = workers
        self.mosaic_scale, self.mixup_scale = (0.5, 1.5), (0.5, 1.5)
        self.exp_name = "people"

    def get_dataset(self, cache=False, cache_type="ram"):
        from yolox.data import COCODataset, TrainTransform

        return COCODataset(data_dir=self.data_dir, json_file=self.train_ann, name="images", img_size=self.input_size,
                           preproc=TrainTransform(max_labels=200, flip_prob=self.flip_prob, hsv_prob=self.hsv_prob))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--batch", type=int, default=4)
    parser.add_argument("--name", default="people-m")
    parser.add_argument("--limit", type=int, help="steps a pass (a quick trial)")
    parser.add_argument("--device", default="mps")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--runs", type=Path, default=RUNS)
    parser.add_argument("--start", type=Path, default=ROOT / "models" / "train" / "yolox_m.pth")
    args = parser.parse_args(argv)
    device = torch.device(args.device)
    half = args.device == "cuda"
    exp = Exp(args.epochs, args.data, args.workers)
    model = exp.get_model()
    start = torch.load(args.start, map_location="cpu", weights_only=False)["model"]
    model = load_ckpt(model, start)  # a layer whose shape differs (COCO's 80 classes) is left new
    model.to(device).train()
    loader = exp.get_data_loader(args.batch, is_distributed=False)
    steps = args.limit or len(loader)
    optimizer = exp.get_optimizer(args.batch)
    schedule = exp.get_lr_scheduler(exp.basic_lr_per_img * args.batch, steps)
    ema = ModelEMA(model, 0.9998)
    scaler = torch.amp.GradScaler("cuda", enabled=half)
    folder = args.runs / args.name
    folder.mkdir(parents=True, exist_ok=True)
    log = (folder / "log.jsonl").open("a")
    step = 0
    for epoch in range(args.epochs):
        if epoch == args.epochs - exp.no_aug_epochs:
            loader.close_mosaic()
            model.head.use_l1 = True
        batches = iter(loader)
        started = time.monotonic()
        for index in range(steps):
            pictures, targets, _, _ = next(batches)
            pictures, targets = pictures.to(device).float(), targets.to(device).float()
            targets.requires_grad = False
            with torch.autocast("cuda", enabled=half):
                losses = model(pictures, targets)
            optimizer.zero_grad()
            scaler.scale(losses["total_loss"]).backward()
            scaler.step(optimizer)
            scaler.update()
            ema.update(model)
            step += 1
            for group in optimizer.param_groups:
                group["lr"] = schedule.update_lr(step)
            if index % 50 == 0:
                row = {"epoch": epoch + 1, "step": index, "of": steps, "lr": optimizer.param_groups[0]["lr"],
                       "s_a_step": round((time.monotonic() - started) / (index + 1), 2),
                       **{k: round(float(v), 4) for k, v in losses.items() if torch.is_tensor(v)}}
                log.write(json.dumps(row) + "\n")
                log.flush()
                print(row, flush=True)
        torch.save({"model": ema.ema.state_dict(), "epoch": epoch + 1}, folder / f"epoch{epoch + 1:02d}.pth")
        print(f"pass {epoch + 1} saved, {(time.monotonic() - started) / 3600:.2f} h", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
