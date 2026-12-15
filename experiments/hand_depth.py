"""Can the Kreo measure how far a hand is from the screen better than the Mac's camera alone?

    .venv/bin/python experiments/hand_depth.py side
    .venv/bin/python experiments/hand_depth.py side --report     (score a saved take again)

Close GestureLayer first. Put tape marks on the desk 30, 36, 42, 48 and 55 cm from the screen,
in line with the Mac's camera, and again 12 cm to the left and right of each. The word after the
command names where the Kreo stands, so places can be compared. A window shows both pictures;
press space when your hand shows in both, then follow the voice. It takes about four minutes.

Three ways to find the distance are calibrated on the same holds and scored on distances none of
them was given:

- size:  the Mac's camera alone, from how large the palm looks.
- model: the Mac's camera alone, from the hand model's own 3D hand against its picture, which
         allows for a tilted hand.
- pair:  both cameras, from where each sees the palm (two_view).

Only hand points are saved, in recordings/hand_depth/. No picture is, and nothing here moves the
cursor. The true distances are only as good as a hand held over a tape mark: expect 1 to 2 cm.
"""

import argparse
import json
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gesture_control.capture import CameraUnavailable, LatestFrame, open_camera  # noqa: E402
from gesture_control.config import CAMERAS  # noqa: E402
from gesture_control.perception import HAND_CONNECTIONS, HandLandmarker  # noqa: E402

TAKES = ROOT / "recordings" / "hand_depth"
MODEL = ROOT / "models" / "hand_landmarker.task"
PALM = (0, 5, 9, 13, 17)  # the wrist and the four knuckles: they barely move when fingers do
READY_S, HOLD_S, MOVE_S = 5.0, 3.0, 12.0
PAIR_GAP_S = 0.1  # the Kreo's palm is read between two of its frames no further apart than this
SIDES = {"left": -12, "middle": 0, "right": 12}
CALIBRATE_CM, CHECK_CM = (30, 42, 55), (36, 48)
METHODS = ("size", "model", "pair")


def steps():
    """[(name, what to say, seconds, true distance in cm or None)] in order."""
    plan = [(f"{part} {cm} {side}", f"{cm} centimetres, {side}. Hold still.", HOLD_S, cm)
            for part, distances in (("calibrate", CALIBRATE_CM), ("check", CHECK_CM))
            for cm in distances for side in SIDES]
    return plan + [
        ("slide", "42 centimetres. Move your hand left, right, up and down. Keep the distance.", MOVE_S, 42),
        ("tilt", "42 centimetres, middle. Tilt and turn your hand. Keep it in place.", MOVE_S, 42),
        ("push", "Push towards the screen and pull back, again and again.", MOVE_S, None),
        ("apart", "Both hands up, apart.", MOVE_S, None),
        ("crossed", "Cross your hands, one in front of the other, and keep moving them slowly.", MOVE_S, None),
    ]


# --- Reading a take -----------------------------------------------------------------------


def points(hand, width, height):
    """The palm's points about the middle of the picture, in picture heights."""
    image = np.array(hand["image"])[list(PALM), :2]
    return (image - 0.5) * (width / height, 1.0)


def sample(hand, width, height):
    """(across, up-down, size, model scale) of one hand in one picture."""
    palm = points(hand, width, height)
    centre = palm.mean(axis=0)
    spread = palm - centre
    solid = np.array(hand["world"])[list(PALM), :2]
    solid = solid - solid.mean(axis=0)
    # How many picture heights a metre covers here, by least squares over the palm.
    scale = float((spread * solid).sum() / max((solid ** 2).sum(), 1e-9))
    return centre[0], centre[1], float(np.sqrt((spread ** 2).sum())), scale


def track(take, camera, step):
    """[(time, across, up-down, size, scale)] of the raised hand in the frames of `step`: the higher
    one, as the other hand, lowered, often stays in the bottom of the picture (first take)."""
    width, height = take["cameras"][camera]["size"]
    return np.array([(row["t"], *min((sample(hand, width, height) for hand in row["hands"]), key=lambda s: s[1]))
                     for row in take["frames"]
                     if row["camera"] == camera and row["step"] == step and row["hands"]])


def paired(take, step):
    """Rows of (time, mac across, mac size, mac scale, kreo across) at the Mac's frames. The Kreo's
    value is read between its frames on either side; it is nan where those are missing."""
    mac, kreo = track(take, "mac", step), track(take, "kreo", step)
    if not len(mac):
        return np.empty((0, 5))
    across = np.full(len(mac), np.nan)
    if len(kreo) > 1:
        after = np.searchsorted(kreo[:, 0], mac[:, 0])
        inside = (after > 0) & (after < len(kreo))
        close = inside.copy()
        close[inside] = kreo[after[inside], 0] - kreo[after[inside] - 1, 0] <= PAIR_GAP_S
        across[close] = np.interp(mac[close, 0], kreo[:, 0], kreo[:, 1])
    return np.column_stack((mac[:, 0], mac[:, 1], mac[:, 3], mac[:, 4], across))


# --- The three methods ----------------------------------------------------------------------


def two_view(p, mac_across, kreo_across):
    """Distance from the Mac's camera to where its line of sight meets the Kreo's.

    Seen from above, the Mac's camera puts the hand at (mac_across * z, z) and the Kreo at
    kreo_across = (p0 x + p1 z + p2) / (p3 x + p4 z + 1). Solved for z.
    """
    return (p[2] - kreo_across) / (kreo_across * (p[3] * mac_across + p[4]) - p[0] * mac_across - p[1])


def calibrate(holds):
    """{method: function of paired rows giving cm}, from [(paired rows, true cm)]. "pair" is absent
    when the Kreo saw the hand in too few of the holds."""
    middles = [(np.nanmedian(rows[:, 1:4], axis=0), cm) for rows, cm in holds if len(rows)]
    if len(middles) < 4:
        raise SystemExit("The Mac's camera saw the hand in too few calibration holds. Run the take again.")
    found = {}
    for method, column in (("size", 1), ("model", 2)):
        inverse = np.array([1 / middle[column] for middle, _ in middles])
        truth = np.array([cm for _, cm in middles], float)
        slope, offset = np.linalg.lstsq(np.column_stack((inverse, np.ones_like(inverse))), truth, rcond=None)[0]
        found[method] = lambda rows, c=column + 1, a=slope, b=offset: a / rows[:, c] + b
    seen = [(np.median(rows[~np.isnan(rows[:, 4])], axis=0), cm) for rows, cm in holds
            if (~np.isnan(rows[:, 4])).sum() >= 5]
    if len(seen) >= 6:
        u = np.array([row[1] for row, _ in seen])
        k = np.array([row[4] for row, _ in seen])
        z = np.array([cm for _, cm in seen], float)
        # The same relation written out is linear in p: a start, which is then fitted in cm.
        start = np.linalg.lstsq(np.column_stack((u * z, z, np.ones_like(z), -k * u * z, -k * z)), k, rcond=None)[0]
        p = least_squares(lambda q: np.nan_to_num(two_view(q, u, k) - z, nan=1e3, posinf=1e3, neginf=-1e3),
                          start, x_scale=np.maximum(np.abs(start), 1e-4), loss="soft_l1").x
        found["pair"] = lambda rows: two_view(p, rows[:, 1], rows[:, 4])
    return found


def score(take):
    """The report's numbers: {(method, step): (middle cm, 5th to 95th percentile span, share of frames)}."""
    plan = {name: cm for name, _, _, cm in steps()}
    holds = [(paired(take, name), cm) for name, cm in plan.items() if name.startswith("calibrate")]
    methods = calibrate(holds)
    found = {}
    for name, cm in plan.items():
        if cm is None or name.startswith("calibrate"):
            continue
        rows = paired(take, name)
        frames = sum(row["camera"] == "mac" and row["step"] == name for row in take["frames"])
        for method, distance in methods.items():
            values = distance(rows)
            values = values[np.isfinite(values)]
            if len(values) >= 5:
                low, middle, high = np.percentile(values, (5, 50, 95))
                found[method, name] = float(middle), float(high - low), len(values) / max(frames, 1)
    return found


def report(take):
    found = score(take)
    plan = steps()
    checks = [(name, cm) for name, _, _, cm in plan if name.startswith("check")]
    lines = [f"# Hand depth: the Kreo at \"{take['place']}\"", "",
             "Distances in cm from the screen, at places the calibration did not include.", "",
             "| hold | " + " | ".join(METHODS) + " |", "|---|" + "---|" * len(METHODS)]
    for name, cm in checks:
        cells = [f"{found[m, name][0]:.1f}" if (m, name) in found else "not seen" for m in METHODS]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    lines += ["", "| | " + " | ".join(METHODS) + " |", "|---|" + "---|" * len(METHODS)]

    def line(title, value):
        lines.append(f"| {title} | " + " | ".join(value(m) for m in METHODS) + " |")

    def over_checks(method, pick):
        values = [pick(found[method, name], cm) for name, cm in checks if (method, name) in found]
        return (values and f"{statistics.mean(values):.1f} ({len(values)} of {len(checks)} holds)") or "not seen"

    line("average error", lambda m: over_checks(m, lambda f, cm: abs(f[0] - cm)))
    line("wobble while still", lambda m: over_checks(m, lambda f, cm: f[1]))
    for name, title in (("slide", "false change while sliding"), ("tilt", "false change while tilting")):
        line(title, lambda m, n=name: f"{found[m, n][1]:.1f}" if (m, n) in found else "not seen")
    lines += ["", "Share of each camera's frames with the hands in view, and frames read a second:", "",
              "| | mac | kreo |", "|---|---|---|"]
    for title, names, wanted in (("one hand, holds", [n for n, *_ in plan if n.startswith(("cal", "che"))], 1),
                                 ("tilting", ["tilt"], 1), ("push and pull", ["push"], 1),
                                 ("two hands apart", ["apart"], 2), ("two hands crossed", ["crossed"], 2)):
        shares = []
        for camera in ("mac", "kreo"):
            rows = [r for r in take["frames"] if r["camera"] == camera and r["step"] in names]
            seconds = sum(s for n, _, s, _ in plan if n in names)
            seen = sum(len(r["hands"]) >= wanted for r in rows) / len(rows) if rows else 0
            shares.append(f"{seen:.0%} at {len(rows) / seconds:.0f}")
        lines.append(f"| {title} | " + " | ".join(shares) + " |")
    return "\n".join(lines) + "\n"


# --- Recording a take -------------------------------------------------------------------------


class Reader:
    """One camera with a hand model of its own, on its own thread. Rows go to `rows` while `step` is set."""

    def __init__(self, choice, rows):
        self.choice, self.rows, self.step = choice, rows, None
        self.error = self.newest = None
        self.cap = open_camera(choice)
        self._frames, self._hands = LatestFrame(self.cap), HandLandmarker(MODEL)
        self._running = True
        self._thread = threading.Thread(target=self._loop, name=f"depth-{choice}", daemon=True)
        self._thread.start()

    def _loop(self):
        seq = 0
        while self._running:
            frame, stamp, seq = self._frames.next(seq, 0.5)
            if frame is None:
                continue
            frame = cv2.flip(frame, 1)  # mirrored, as the hand model is always given it
            try:
                hands = self._hands.detect(frame, stamp)
            except Exception as error:  # shown by the window loop, which ends the take
                self.error = error
                return
            step = self.step
            if step is not None and stamp >= step[1]:
                self.rows.append({"camera": self.choice, "step": step[0], "t": stamp, "hands": [
                    {"label": h.handedness_label, "image": [(p.x, p.y, p.z) for p in h.image_landmarks],
                     "world": [(p.x, p.y, p.z) for p in h.world_landmarks]} for h in hands]})
            self.newest = frame, hands

    def close(self):
        self._running = self._frames.running = False
        self._thread.join(2.0)
        self.cap.release()
        self._hands.close()


def show(readers, text, recording):
    """Draw both pictures with their hands and the words; return the key pressed, or -1."""
    panels = []
    for reader in readers:
        if reader.error is not None:
            raise RuntimeError(f"{reader.choice}: {reader.error}")
        panel, hands = np.zeros((480, 640, 3), np.uint8), ()
        if reader.newest is not None:
            frame, hands = reader.newest
            panel = frame.copy()
        for hand in hands:
            at = [(int(p.x * 640), int(p.y * 480)) for p in hand.image_landmarks]
            for a, b in HAND_CONNECTIONS:
                cv2.line(panel, at[a], at[b], (235, 235, 235), 1, cv2.LINE_AA)
        cv2.putText(panel, f"{reader.choice}: {len(hands)} hand(s)", (12, 466), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                    (235, 235, 235), 1, cv2.LINE_AA)
        panels.append(panel)
    words = np.zeros((60, 1280, 3), np.uint8)
    cv2.putText(words, text, (12, 38), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                (120, 220, 120) if recording else (235, 235, 235), 1, cv2.LINE_AA)
    cv2.imshow("Hand depth", np.vstack((words, np.hstack(panels))))
    return cv2.waitKey(30) & 0xFF


def record(place):
    """Run the steps and return the take, or None when he stopped it."""
    rows, readers = [], []
    try:
        for choice in ("mac", "kreo"):
            readers.append(Reader(choice, rows))
        while (key := show(readers, "Show one hand to both cameras. Space to start, q to quit.", False)) != 32:
            if key == ord("q"):
                return None
        for number, (name, words, seconds, _) in enumerate(steps(), 1):
            subprocess.Popen(["say", words])
            start = time.perf_counter() + READY_S
            while (now := time.perf_counter()) < start + seconds:
                recording = now >= start
                for reader in readers:
                    reader.step = (name, start) if recording else None
                left = start + seconds - now if recording else start - now
                text = f"{number}/{len(steps())}  {words}  {'RECORDING' if recording else 'get ready'} {left:.0f}"
                if show(readers, text, recording) == ord("q"):
                    return None
            for reader in readers:
                reader.step = None
        subprocess.Popen(["say", "Done."])
    finally:
        for reader in readers:
            reader.close()
        cv2.destroyAllWindows()
    return {"place": place, "frames": sorted(rows, key=lambda row: row["t"]),
            "cameras": {choice: {"size": CAMERAS[choice][2][:2]} for choice in ("mac", "kreo")}}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("place", help="where the Kreo stands, as one word: side, diagonal, above")
    parser.add_argument("--report", action="store_true", help="score the saved take without the cameras")
    args = parser.parse_args()
    if not args.place.replace("-", "").replace("_", "").isalnum():
        parser.error("name the place with letters, digits, - or _")
    path = TAKES / f"{args.place}.json"
    if not args.report:
        if path.exists():
            parser.error(f"{path} exists. Use another name, such as {args.place}-2.")
        try:
            take = record(args.place)
        except CameraUnavailable as error:
            raise SystemExit(str(error))
        if take is None:
            print("Stopped. Nothing was saved.")
            return
        TAKES.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(take), encoding="utf-8")
    elif not path.exists():
        parser.error(f"no take at {path}")
    text = report(json.loads(path.read_text(encoding="utf-8")))
    path.with_suffix(".md").write_text(text, encoding="utf-8")
    print(text + f"\nSaved {path.with_suffix('.md')}")


if __name__ == "__main__":
    main()
