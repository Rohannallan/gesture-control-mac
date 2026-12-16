"""Shows how far away a hand is, layer by layer: what each camera works out alone, and the two made into one.

    .venv/bin/python -m gesture_control.depth_view            (q quits)

Above, each camera's picture, every point coloured by its distance from the screen: red near, blue far. Below,
the same hands from above and from the side: blue is the Mac's layer, orange the Kreo's, white both together, with
each fingertip's 95% region. Nothing is kept and nothing is moved. The Kreo must have been set up in the workshop.
"""

import cv2
import numpy as np

from gesture_control.capture import CameraUnavailable
from gesture_control.config import KREO_FOCAL, KREO_LEAD_S, MAC_FOCAL
from gesture_control.depth import layer, together
from gesture_control.hand_rig import Rig
from gesture_control.lens import FOCALS, load as load_lenses
from gesture_control.workshop import HandCamera

WINDOW = "Depth"
BONES = [(0 if point % 4 == 1 else point - 1, point) for point in range(1, 21)] + [(5, 9), (9, 13), (13, 17)]
TIPS = (4, 8, 12, 16, 20)
_NEAR, _FAR = 25.0, 75.0  # cm from the screen, the ends of the colours and of the plans
_MAC, _KREO, _BOTH, _DIM, _BACK = (255, 170, 60), (60, 150, 255), (245, 245, 245), (110, 100, 95), (14, 9, 6)
_PANEL = 640, 440


def read(mac, kreo, rig):
    """[(the Mac's layer, the Kreo's or None, both together, the Mac's hand, the Kreo's)] of one moment, a hand
    in both pictures being the one that each calls left or right."""
    found = []
    for hand in mac[1]:
        one = layer(hand, *mac[2:], MAC_FOCAL, "mac")
        if one is None:
            continue
        same = [] if kreo is None or rig is None else [other for other in kreo[1]
                                                       if other.handedness_label == hand.handedness_label]
        other = layer(same[0], *kreo[2:], KREO_FOCAL, "kreo", rig.turn, rig.shift) if len(same) == 1 else None
        layers = [one] if other is None else [one, other]
        found.append((one, other, together(layers), hand, same[0] if other is not None else None))
    return found


def _heat(z):
    share = np.clip((_FAR - z) / (_FAR - _NEAR), 0, 1)
    return tuple(int(c) for c in cv2.applyColorMap(np.uint8([[share * 255]]), cv2.COLORMAP_TURBO)[0, 0])


def _words(picture, text, at, colour=_BOTH, size=0.5):
    cv2.putText(picture, text, at, cv2.FONT_HERSHEY_SIMPLEX, size, colour, 1, cv2.LINE_AA)


def _seen(picture, name, hands):
    """A camera's picture, dimmed, with each (hand, its 3D points) over it, coloured by distance."""
    view = (cv2.resize(picture, (_PANEL[0], 480)) * 0.35).astype(np.uint8)
    for hand, points in hands:
        at = [(round(p.x * _PANEL[0]), round(p.y * 480)) for p in hand.image_landmarks]
        for a, b in BONES:
            cv2.line(view, at[a], at[b], _heat((points[a, 2] + points[b, 2]) / 2), 4, cv2.LINE_AA)
        for i in range(21):
            cv2.circle(view, at[i], 6, _heat(points[i, 2]), -1, cv2.LINE_AA)
    _words(view, name, (14, 28), size=0.8)
    return view


def _plan(found, axis, title):
    """The hands from above (axis 0) or from the side (axis 1): the screen at the left, distance to the right."""
    view = np.full((_PANEL[1], _PANEL[0], 3), _BACK, np.uint8)
    scale = _PANEL[0] / (_FAR - _NEAR + 15)

    def at(point):
        return round((point[2] - _NEAR + 5) * scale), round(_PANEL[1] / 2 + point[axis] * scale)

    for z in range(int(_NEAR), int(_FAR) + 1, 10):
        x = at((0, 0, z))[0]
        cv2.line(view, (x, 40), (x, _PANEL[1] - 24), (45, 36, 30), 1)
        _words(view, f"{z} cm", (x - 16, _PANEL[1] - 8), _DIM, 0.4)
    for mac, kreo, both, *_ in found:
        for points, colour, thick in ((mac.points, _MAC, 1), (None if kreo is None else kreo.points, _KREO, 1),
                                      (both.points, _BOTH, 2)):
            if points is not None:
                for a, b in BONES:
                    cv2.line(view, at(points[a]), at(points[b]), colour, thick, cv2.LINE_AA)
        for tip in TIPS:
            keep = [3 * tip + 2, 3 * tip + axis]
            size, way = np.linalg.eigh(both.covariance[np.ix_(keep, keep)])
            reach = tuple(int(v) for v in np.sqrt(np.maximum(size[::-1], 0) * 5.99) * scale)  # 95%, two ways
            cv2.ellipse(view, at(both.points[tip]), reach, float(np.degrees(np.arctan2(way[1, 1], way[0, 1]))), 0, 360,
                        _DIM, 1, cv2.LINE_AA)
    _words(view, title, (14, 24), size=0.6)
    return view


def draw(found, pictures):
    """The whole picture, from `read` and {"mac": picture, "kreo": picture or None}."""
    blank = np.zeros((480, _PANEL[0], 3), np.uint8)
    above = np.hstack((
        _seen(pictures["mac"], "Mac", [(hand, mac.points) for mac, _, _, hand, _ in found]),
        blank if pictures["kreo"] is None else
        _seen(pictures["kreo"], "Kreo", [(hand, kreo.points) for _, kreo, _, _, hand in found if kreo is not None])))
    below = np.hstack((_plan(found, 0, "From above"), _plan(found, 1, "From the side")))
    foot = np.full((34 + 30 * max(len(found), 1), 2 * _PANEL[0], 3), _BACK, np.uint8)
    _words(foot, "Distance from the screen to the middle of the hand, and to the index fingertip", (14, 20), _DIM)
    for i, (mac, kreo, both, hand, _) in enumerate(found):
        y, x = 48 + 30 * i, 14
        parts = [(f"{hand.handedness_label}", _BOTH), (f"Mac alone {mac.points[:, 2].mean():.1f} cm", _MAC),
                 ("Kreo does not see it" if kreo is None else f"Kreo alone {kreo.points[:, 2].mean():.1f}", _KREO),
                 (f"together {both.points[:, 2].mean():.1f}", _BOTH),
                 (f"index tip {both.points[8, 2]:.1f}, error {both.error(8) * 10:.0f} mm", _BOTH)]
        if both.disagree is not None:
            parts.append((f"disagreement {both.disagree:.1f} (1 is expected)", _DIM))
        for text, colour in parts:
            _words(foot, text, (x, y), colour, 0.55)
            x += 26 + cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)[0][0]
    return np.vstack((above, below, foot))


def main():
    rig, lenses, cameras = Rig.load(), load_lenses(), {}
    if rig is None:
        print("The Kreo has not been set up: run the workshop once. Showing the Mac's layer alone.", flush=True)
    try:
        for name in ("mac", "kreo"):
            try:
                cameras[name] = HandCamera(name)
            except CameraUnavailable as error:
                print(error, flush=True)
        if "mac" not in cameras:
            raise SystemExit("The Mac's camera is needed.")
        last = None
        while cv2.waitKey(1) & 0xFF not in (ord("q"), 27):
            for camera in cameras.values():
                if camera.error is not None:
                    raise RuntimeError(f"The hand model stopped: {camera.error}")
            mac = cameras["mac"].newest()
            if mac is None or mac[0] == last:
                continue
            last = mac[0]
            kreo = cameras["kreo"].near(last - KREO_LEAD_S) if "kreo" in cameras else None
            if lenses is not None:
                mac = lenses["mac"].straight(mac, FOCALS["mac"])
                kreo = kreo and lenses["kreo"].straight(kreo, FOCALS["kreo"])
            pictures = {name: cameras[name].picture if name in cameras else None for name in ("mac", "kreo")}
            cv2.imshow(WINDOW, draw(read(mac, kreo, rig), pictures))
    finally:
        for camera in cameras.values():
            camera.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
