"""A detailed look (owner, 6 December 2026): one close-up of a hand, faces blurred, named by OpenAI.

Only when he asks what he is holding and it is not one of his taught things (things.py), and only
after Ruby has said she is sending a close-up ("Let me take a detailed look. I'm sending a
close-up of your hand to OpenAI"). The picture is the hand's close-up at most VISION_PX a side,
blurred beyond recognition wherever the face detector finds a face in it and wherever the face
model last saw the face through that camera (a face turned down and cut off at the edge was missed
by the detector alone, 6 December 2026), sent once, at low detail,
with `store: false`; OpenAI does not train on API data. If faces cannot be looked for (no face
model), nothing is sent. The answer is what the model said it sees, never a measurement, and no
rule acts on it. Without a connection Ruby says she could not look.
"""

import threading

import cv2

from gesture_control.openai_ruby import name_held_thing

BLUR_GROW = 1.4  # each face's box is grown by this before blurring, to cover hair and chin
FACE_SCORE = 0.3  # the face detector's level here: lower than for recognition, as missing a face is worse


def face_in_close_up(points, box, side):
    """(x, y, w, h) in close-up pixels of the face model's points, or None when none fall in it.

    `points`: the face's (x, y) as fractions of the camera picture; `box`: the close-up's
    (left, top, right, bottom) in the same fractions; `side`: the close-up's size in pixels."""
    if not points:
        return None
    xs = [(x - box[0]) / (box[2] - box[0]) * side for x, _ in points]
    ys = [(y - box[1]) / (box[3] - box[1]) * side for _, y in points]
    if max(xs) < 0 or min(xs) > side or max(ys) < 0 or min(ys) > side:
        return None
    return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)


def blur_faces(picture, detector_path, known=()):
    """The picture with every face found, and every `known` face (x, y, w, h), blurred; None when
    faces cannot be looked for."""
    if detector_path is None or not detector_path.exists():
        return None
    height, width = picture.shape[:2]
    detector = cv2.FaceDetectorYN.create(str(detector_path), "", (width, height), FACE_SCORE)
    _, faces = detector.detect(picture)
    hidden = picture.copy()
    for face in [*(faces if faces is not None else ()), *known]:
        x, y, w, h = face[:4]
        cx, cy, side_w, side_h = x + w / 2, y + h / 2, w * BLUR_GROW, h * BLUR_GROW
        left, top = int(max(cx - side_w / 2, 0)), int(max(cy - side_h / 2, 0))
        right, bottom = int(min(cx + side_w / 2, width)), int(min(cy + side_h / 2, height))
        if right > left and bottom > top:  # 6x6 blocks, then softened: nothing of the face is left to read
            coarse = cv2.resize(hidden[top:bottom, left:right], (6, 6), interpolation=cv2.INTER_AREA)
            hidden[top:bottom, left:right] = cv2.GaussianBlur(
                cv2.resize(coarse, (right - left, bottom - top), interpolation=cv2.INTER_NEAREST), (0, 0), 9)
    return hidden


class DetailedLook:
    """One look on its own thread. `answer` is None until done; then the words, or "" when it failed."""

    def __init__(self, picture, detector_path, key, opener=None, known=()):
        self.answer = None
        self.sent = False
        self._thread = threading.Thread(target=self._run, args=(picture, detector_path, key, opener, known),
                                        name="detailed-look", daemon=True)
        self._thread.start()

    def _run(self, picture, detector_path, key, opener, known):
        hidden = blur_faces(picture, detector_path, known)
        if hidden is None or not key:
            self.answer = ""
            return
        ok, jpeg = cv2.imencode(".jpg", hidden, [cv2.IMWRITE_JPEG_QUALITY, 85])
        self.sent = ok
        found = name_held_thing(jpeg.tobytes(), key, **({"opener": opener} if opener else {})) if ok else None
        self.answer = found or ""
