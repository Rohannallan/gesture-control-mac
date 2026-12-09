"""P1: people found per model on a dataset take, against a count by eye every 2 s.

    bench-env/bin/python experiments/take_people_count.py datasets/2026-12-09-living-down-01 OUT_DIR

The two-step models (a person finder, then each body) run on the CPU: the finder fails on CoreML.
Frames where a model finds more people than the count are saved to OUT_DIR, to check by eye.
Results: docs/experiments/2026-12-09-perception-bench.md.
"""
import cv2, sys, time
from rtmlib import Body
d = sys.argv[1]
truth={"mac":[1,1,1,1,1,1,1,1,1,0,0,0,0,0,0,1,2,1,2,2,3,3,3,3,3,3,3,3,3,3,2,2,2],
       "kreo":[0,0,1,1,1,1,1,1,1,1,0,0,0,1,1,2,1,2,3,3,2,2,2,2,3,3,3,3,3,2,2,3,2]}
for name, mode in (("topdown-s", "lightweight"), ("topdown-m", "balanced")):
    body = Body(mode=mode, backend="onnxruntime", device="cpu")
    allf = allt = 0
    for cam, fps in (("mac", 30), ("kreo", 60)):
        c = cv2.VideoCapture(f"{d}/{cam}.mp4"); counts = []; det = pose = 0; extras = []
        for i, sec in enumerate(range(0, 66, 2)):
            c.set(cv2.CAP_PROP_POS_FRAMES, sec * fps); ok, f = c.read()
            t = time.perf_counter(); boxes = body.det_model(f); t2 = time.perf_counter()
            k, s = body.pose_model(f, bboxes=boxes); t3 = time.perf_counter()
            det += t2 - t; pose += t3 - t2
            n = int(sum((row > 0.3).sum() >= 5 for row in s)); counts.append(n)
            if n > truth[cam][i]:
                extras.append(sec)
                if name == "topdown-m":
                    for b in boxes: cv2.rectangle(f, tuple(map(int, b[:2])), tuple(map(int, b[2:4])), (0, 0, 255), 4)
                    cv2.imwrite(f"{sys.argv[2]}/extra_{cam}_{sec}.jpg", cv2.resize(f, (640, 360)))
        T = truth[cam]; found = sum(min(a, b) for a, b in zip(counts, T)); allf += found; allt += sum(T)
        print(f"{name} {cam}: found {found}/{sum(T)} ({found/sum(T):.0%}) extra at {extras}  find {det/33*1000:.0f} ms + body {pose/33*1000:.0f} ms", flush=True)
    print(f"{name} total {allf}/{allt} ({allf/allt:.0%})", flush=True)
