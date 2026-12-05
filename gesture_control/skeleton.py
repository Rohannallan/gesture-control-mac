"""The lab exoskeleton: name the points already tracked, and say when the picture is a poor fit.

The lab and the medical layer draw it and speak it. Combined mode draws it and names each
region once, without framing advice, so it does not talk over his work. Control does neither.
Distances are fractions of the camera frame, not centimetres.
"""

import cv2
import numpy as np

from gesture_control.config import SURE_VISIBILITY

from gesture_control.perception import (
    CHIN, FACE_LEFT, FACE_OUTLINES, FACE_RIGHT, FOREHEAD, HAND_CONNECTIONS, NOSE, POSE_CONNECTIONS, WRIST,
)

# Apparent hand size is wrist-to-middle-knuckle, divided by the frame height.
HAND_FAR = 0.12  # below this the hand is small in the picture
HAND_NEAR = 0.45  # above this the hand fills the picture
SIDE_MARGIN = 0.18  # a point this close to either edge is off to the side
# Apparent head distance is frame heights per face. Larger means farther away.
HEAD_FAR = 8.0
HEAD_NEAR = 1.8
HOLD_S = 0.4
GAP_S = 2.5

_TIPS = ((4, "thumb"), (8, "index"), (12, "middle"), (16, "ring"), (20, "little"))
_KNUCKLES = (5, 9, 13, 17)
_BONE = (80, 220, 255)
_WRIST = (0, 140, 255)
_KNUCKLE = (0, 220, 255)
_TIP = (255, 255, 255)
_FACE = (255, 200, 0)
_BODY = (80, 180, 255)
_FACE_NAMES = ((NOSE, "nose"), (FOREHEAD, "brow"), (CHIN, "chin"), (FACE_LEFT, "side"), (FACE_RIGHT, "side"))

# The detailed view (medical B4). A body point is drawn by how sure the model is it saw it
# (SURE_VISIBILITY); a point below POSE_MIN_VISIBILITY was not seen and is not drawn.
_SURE = (90, 220, 120)
_UNSURE = (0, 200, 255)
_HAND = (255, 170, 60)
_OUTLINE = (200, 200, 200)
_OTHER_HAND = (60, 60, 255)
_ANGLES = (("left_elbow", "left_elbow_deg"), ("right_elbow", "right_elbow_deg"),
           ("left_knee", "left_knee_deg"), ("right_knee", "right_knee_deg"))


class LabNarration:
    """One spoken line at a time: fix the picture first, then name each region once."""

    def __init__(self):
        self.latest = None
        self._said = set()
        self._hold = {}
        self._framing = None
        self._framing_since = None
        self._framing_said = set()  # framing advice already given since the picture was last fine
        self._next = None

    def update(self, now, hands, derived, *, head_enabled, advise=True):
        """The next sentence, or None. `now` is seconds on the session clock.

        Without `advise` the picture is not corrected; regions are still named once each.
        """
        hands = _real_hands(hands, derived)
        advice = (_framing(hands, derived, head_enabled=head_enabled, head_waiting="hand" in self._said)
                  if advise else None)
        # Each piece of advice is said once until the picture is fine again: repeating it every few
        # seconds while a face stays hidden is nagging (owner, 5 December 2026).
        if advice is not None:
            if advice != self._framing:
                self._framing, self._framing_since = advice, now
            elif advice not in self._framing_said and _held(now, self._framing_since) and self._due(now):
                self._framing_said.add(advice)
                return self._speak(advice, now)
            return None
        self._framing = self._framing_since = None
        self._framing_said.clear()
        for key, sentence in _tour(hands, derived, head_enabled=head_enabled):
            if key in self._said:
                continue
            started = self._hold.setdefault(key, now)
            if _held(now, started) and self._due(now):
                self._said.add(key)
                self._hold.pop(key, None)
                return self._speak(sentence, now)
            return None
        return None

    @property
    def watching(self):
        """True after a hand has been named, which is when a pose may open the assist scene."""
        return "hand" in self._said

    def _due(self, now):
        return self._next is None or now >= self._next

    def _speak(self, sentence, now):
        self.latest = sentence
        self._next = now + GAP_S
        return sentence


def _held(now, started):
    """True once a condition has lasted HOLD_S. A tiny margin keeps binary time from missing it."""
    return now - started >= HOLD_S - 1e-6


# A reported hand this unsure, or sitting on the face, is the hand model guessing.
HAND_SURE = 0.6
FACE_MARGIN = 0.12


def _real_hands(hands, derived):
    """Hands worth naming. A detection on the face is left out."""
    head = getattr(derived, "head", None)
    kept = []
    for hand in hands:
        confidence = getattr(hand, "handedness_confidence", None)
        if confidence is not None and confidence < HAND_SURE:
            continue
        if _on_the_face(hand, head):
            continue
        kept.append(hand)
    return kept


def _on_the_face(hand, head):
    if head is None or getattr(head, "center_x", None) is None or getattr(head, "center_y", None) is None:
        return False
    if not getattr(hand, "image_landmarks", None):
        return False
    wrist = hand.image_landmarks[0]
    return abs(wrist.x - head.center_x) <= FACE_MARGIN and wrist.y <= head.center_y + FACE_MARGIN


def _scales(hands, derived):
    by_id = {hand.track_id: hand.hand_scale for hand in derived.hands if hand.hand_scale is not None}
    return [by_id[hand.track_id] for hand in hands if hand.track_id in by_id]


def _framing(hands, derived, *, head_enabled, head_waiting):
    body = getattr(derived, "body", None)
    seen_body = body is not None and body.shoulders_visible  # a face hidden in the arms is still in view
    if not hands and (derived.head is None or not head_enabled) and not seen_body:
        return "Step into view of the camera."
    scales = _scales(hands, derived)
    if scales and max(scales) < HAND_FAR:
        return "Move closer. Your hand is small in the picture."
    if scales and min(scales) > HAND_NEAR:
        return "Move back a little. Your hand fills the picture."
    if hands:
        center = sum(hand.image_landmarks[WRIST].x for hand in hands) / len(hands)
        if center < SIDE_MARGIN or center > 1.0 - SIDE_MARGIN:
            return "Shift toward the middle of the picture."
    head = derived.head if head_enabled else None
    if head is not None and head.relative_distance is not None:
        if head.relative_distance > HEAD_FAR:
            return "Move closer. Your head is small in the picture."
        if head.relative_distance < HEAD_NEAR:
            return "Move back a little. Your head fills the picture."
        if head.center_x is not None and (head.center_x < SIDE_MARGIN or head.center_x > 1.0 - SIDE_MARGIN):
            return "Shift so your head is nearer the middle."
    if head_enabled and head_waiting and head is None:
        return "Face the camera. I can't see your head."
    return None


def _tour(hands, derived, *, head_enabled):
    if hands:
        yield "hand", "I can see your hand. Wrist, knuckles and fingertips are marked."
    if len(hands) >= 2:
        yield "both", "Both hands are in view."
    if head_enabled and derived.head is not None:
        yield "head", "I can see your head. Nose, chin and the sides of the face are marked."
    body = getattr(derived, "body", None)
    if body is not None and body.shoulders_visible:
        yield "shoulders", "I can see your shoulders and elbows."
    if body is not None and body.hips_visible:
        yield "hips", "I can see your hips."
    if body is not None and body.knees_visible:
        yield "knees", "I can see your knees."


def draw_exoskeleton(frame, hands, head, body=None, derived=None, posture=None, *, detailed=False):
    """Draw named joints over a camera frame. `head` and `body` are observations, or None.

    `detailed` (the x key) draws the body's outline, the whole body coloured by how sure each point is, the face's
    outlines (eyes, brows, lips, irises), joint angles and the head's height, and whose each hand is; `derived` is the
    frame's DerivedSignalFrame, for those measurements; `posture` the named posture, or None.
    """
    if detailed:
        _draw_detailed(frame, hands, head, body, derived)
        if posture is not None:
            cv2.putText(frame, f"Posture: {posture}", (14, frame.shape[0] - 70), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                        _SURE, 1)
        return
    height, width = frame.shape[:2]

    def place(point):
        return int(point.x * width), int(point.y * height)

    for hand in hands:
        points = hand.image_landmarks
        if len(points) < 21:
            continue
        placed = [place(point) for point in points]
        who = hand.handedness_label or ""
        for start, end in HAND_CONNECTIONS:
            cv2.line(frame, placed[start], placed[end], _BONE, 2)
        cv2.circle(frame, placed[WRIST], 7, _WRIST, 2)
        _label(frame, placed[WRIST], f"{who} wrist".strip(), _WRIST, below=True)
        for index in _KNUCKLES:
            cv2.circle(frame, placed[index], 4, _KNUCKLE, -1)
        for index, name in _TIPS:
            cv2.circle(frame, placed[index], 4, _TIP, -1)
            _label(frame, placed[index], name, _TIP, below=False)
    if head is not None and head.valid and head.face_landmarks and len(head.face_landmarks) > FACE_RIGHT:
        face = [place(point) for point in head.face_landmarks]
        cv2.line(frame, face[FOREHEAD], face[CHIN], _FACE, 1)
        cv2.line(frame, face[FACE_LEFT], face[FACE_RIGHT], _FACE, 1)
        for index, name in _FACE_NAMES:
            cv2.circle(frame, face[index], 3, _FACE, -1)
            _label(frame, face[index], name, _FACE, below=index == CHIN)
    if body is not None and body.valid:
        placed = {joint.name: place(joint.landmark) for joint in body.joints if joint.landmark is not None}
        for start, end in POSE_CONNECTIONS:
            if start in placed and end in placed:
                cv2.line(frame, placed[start], placed[end], _BODY, 2)
        for name, point in placed.items():
            cv2.circle(frame, point, 4, _BODY, -1)
            if name.endswith("shoulder") or name.endswith("hip"):
                _label(frame, point, name.replace("_", " "), _BODY, below=name.endswith("hip"))


def _draw_detailed(frame, hands, head, body, derived):
    height, width = frame.shape[:2]

    def place(point):
        return int(point.x * width), int(point.y * height)

    measured = getattr(derived, "body", None)
    sides = {hand.track_id: hand.body_side for hand in getattr(derived, "hands", ())}
    if head is not None and head.valid and head.face_mesh:
        mesh = [place(point) for point in head.face_mesh]
        for start, end in FACE_OUTLINES:
            cv2.line(frame, mesh[start], mesh[end], _FACE, 1)
    elif head is not None and head.valid and head.face_landmarks and len(head.face_landmarks) > FACE_RIGHT:
        face = [place(point) for point in head.face_landmarks]  # a recording from before the outlines
        cv2.line(frame, face[FOREHEAD], face[CHIN], _FACE, 1)
        cv2.line(frame, face[FACE_LEFT], face[FACE_RIGHT], _FACE, 1)
        for index, _ in _FACE_NAMES:
            cv2.circle(frame, face[index], 3, _FACE, -1)
    if body is not None and body.valid and body.outline:
        edge = np.array([(int(x * width), int(y * height)) for x, y in body.outline], np.int32)
        cv2.polylines(frame, [edge], True, _OUTLINE, 1)
    if body is not None and body.valid:
        seen = {joint.name: joint.landmark for joint in body.joints if joint.landmark is not None}
        sure = {name: (point.visibility or 0.0) >= SURE_VISIBILITY for name, point in seen.items()}
        for start, end in POSE_CONNECTIONS:
            if start in seen and end in seen:
                color = _SURE if sure[start] and sure[end] else _UNSURE
                cv2.line(frame, place(seen[start]), place(seen[end]), color, 2)
        for name, point in seen.items():
            cv2.circle(frame, place(point), 4, _SURE if sure[name] else _UNSURE, -1)
        for joint, field in _ANGLES:
            value = getattr(measured, field, None)
            if joint in seen and value is not None:
                _label(frame, place(seen[joint]), f"{value:.0f} deg", _SURE if sure[joint] else _UNSURE, below=True)
        rise = getattr(measured, "head_rise_widths", None)
        if rise is not None and "left_shoulder" in seen and "right_shoulder" in seen:
            neck = place(seen["left_shoulder"]), place(seen["right_shoulder"])
            middle = ((neck[0][0] + neck[1][0]) // 2, (neck[0][1] + neck[1][1]) // 2)
            _label(frame, middle, f"head {rise:.2f}", _SURE, below=False)
    for hand in hands:
        points = hand.image_landmarks
        if len(points) < 21:
            continue
        side = sides.get(hand.track_id)
        color = _OTHER_HAND if side == "other" else _HAND
        placed = [place(point) for point in points]
        for start, end in HAND_CONNECTIONS:
            cv2.line(frame, placed[start], placed[end], color, 2)
        for point in placed:
            cv2.circle(frame, point, 2, _TIP, -1)
        owner = {"left": "left hand", "right": "right hand", "other": "not this body's hand"}.get(side, "hand")
        _label(frame, placed[WRIST], owner, color, below=True)
    _legend(frame)


def _legend(frame):
    """What the colours mean, bottom left."""
    height = frame.shape[0]
    for row, (text, color) in enumerate((("sure", _SURE), ("unsure", _UNSURE), ("not seen: not drawn", (200, 200, 200)))):
        y = height - 12 - 16 * (2 - row)
        cv2.circle(frame, (14, y - 4), 5, color, -1)
        cv2.putText(frame, text, (26, y), cv2.FONT_HERSHEY_SIMPLEX, 0.42, color, 1)


def _label(frame, point, text, color, *, below):
    x, y = point
    y = y + 14 if below else y - 8
    cv2.putText(frame, text, (x + 6, max(12, y)), cv2.FONT_HERSHEY_SIMPLEX, 0.38, color, 1)
