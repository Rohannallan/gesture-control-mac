"""The HUD's 3D views: shapes, perspective and light, drawn into one panel's picture.

Everything drawn stands on a measurement: the face model's 478 points, the pose model's 3D
skeleton and silhouette, the hand model's 3D points, and the person's measured body profile.
What one camera cannot measure (how deep the body's surface is, how thick a limb or finger is,
a standing pose) is estimated here, and every panel says "depth estimated".

Coordinates are metres or pixels as each view gives them, turned so that x points to the right
of the mirrored picture, y down, and z away from the camera.
"""

import cv2
import numpy as np

_LIGHT = np.array((-0.45, -0.65, -0.6)) / np.linalg.norm((-0.45, -0.65, -0.6))  # from above left, in front
_SHIFT = 4  # sub-pixel bits for filled shapes, so slow turns do not step


class View:
    """How a panel sees its scene: turned about the vertical, seen a little from above, in perspective."""

    def __init__(self, size, turn, centre, scale, *, distance, tilt=np.radians(14), across=0.5, down=0.5):
        self.width, self.height = size
        self.turn, self.tilt = turn, tilt
        self.centre = np.asarray(centre, float)
        self.scale, self.distance = scale, distance
        self.across, self.down = across, down

    def place(self, points):
        """(pixels n×2, depth n, size factor n, camera-space points n×3) of 3D points."""
        p = np.asarray(points, float).reshape(-1, 3) - self.centre
        c, s = np.cos(self.turn), np.sin(self.turn)
        x, z = p[:, 0] * c + p[:, 2] * s, p[:, 2] * c - p[:, 0] * s
        ct, st = np.cos(self.tilt), np.sin(self.tilt)
        y, z = p[:, 1] * ct - z * st, z * ct + p[:, 1] * st
        k = self.distance / np.maximum(self.distance + z, self.distance * 0.2)
        pixels = np.stack((self.width * self.across + x * self.scale * k, self.height * self.down + y * self.scale * k), 1)
        return pixels, z, k, np.stack((x, y, z), 1)


def mirror_sign(image_a, image_b, world_a, world_b):
    """+1 when the model's 3D x runs the same way as the mirrored picture's x, -1 when it runs the other way."""
    return -1.0 if (image_a[0] - image_b[0]) * (world_a[0] - world_b[0]) < 0 else 1.0


# --- shapes ------------------------------------------------------------------------------
def tube(a, b, radius, sides=8):
    """The side of a cylinder from a to b: (vertices, triangles)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    axis = b - a
    length = np.linalg.norm(axis)
    if length < 1e-9:
        return np.zeros((0, 3)), np.zeros((0, 3), int)
    axis /= length
    other = np.array((1.0, 0.0, 0.0)) if abs(axis[0]) < 0.9 else np.array((0.0, 1.0, 0.0))
    u = np.cross(axis, other)
    u /= np.linalg.norm(u)
    v = np.cross(axis, u)
    angles = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    ring = radius * (np.outer(np.cos(angles), u) + np.outer(np.sin(angles), v))
    vertices = np.concatenate((a + ring, b + ring))
    i = np.arange(sides)
    j = (i + 1) % sides
    triangles = np.concatenate((np.stack((i, j, i + sides), 1), np.stack((j, j + sides, i + sides), 1)))
    return vertices, triangles


def ellipsoid(centre, radii, rows=8, columns=14):
    """(vertices, triangles) of an ellipsoid."""
    up = np.linspace(-np.pi / 2, np.pi / 2, rows + 1)
    around = np.linspace(0, 2 * np.pi, columns, endpoint=False)
    lat, lon = np.meshgrid(up, around, indexing="ij")
    unit = np.stack((np.cos(lat) * np.cos(lon), np.sin(lat), np.cos(lat) * np.sin(lon)), -1).reshape(-1, 3)
    vertices = np.asarray(centre, float) + unit * np.asarray(radii, float)
    triangles = []
    for r in range(rows):
        for c in range(columns):
            a, b = r * columns + c, r * columns + (c + 1) % columns
            triangles += [(a, b, a + columns), (b, b + columns, a + columns)]
    return vertices, np.array(triangles)


def loft(rings, columns=16):
    """A closed body through horizontal elliptical rings (height, width, depth), top to bottom."""
    around = np.linspace(0, 2 * np.pi, columns, endpoint=False)
    vertices = [(w / 2 * np.cos(a), y, d / 2 * np.sin(a)) for y, w, d in rings for a in around]
    triangles = []
    for r in range(len(rings) - 1):
        for c in range(columns):
            a, b = r * columns + c, r * columns + (c + 1) % columns
            triangles += [(a, b, a + columns), (b, b + columns, a + columns)]
    for r, (y, _, _) in ((0, rings[0]), (len(rings) - 1, rings[-1])):  # the ends, closed with a fan
        middle = len(vertices)
        vertices.append((0.0, y, 0.0))
        triangles += [(middle, r * columns + c, r * columns + (c + 1) % columns) for c in range(columns)]
    return np.array(vertices, float), np.array(triangles)


def merge(*shapes):
    vertices, triangles, offset = [], [], 0
    for v, t in shapes:
        vertices.append(v)
        triangles.append(np.asarray(t, int).reshape(-1, 3) + offset)
        offset += len(v)
    return np.concatenate(vertices) if vertices else np.zeros((0, 3)), \
        np.concatenate(triangles) if triangles else np.zeros((0, 3), int)


# --- drawing -----------------------------------------------------------------------------
def shade(panel, view, vertices, triangles, colour, *, ambient=0.22, fog=0.45):
    """Filled, lit triangles, farthest first. Both faces are lit, so a mesh's winding does not matter."""
    triangles = np.asarray(triangles, int)
    if not len(triangles):
        return
    pixels, depth, _, cam = view.place(vertices)
    corners = cam[triangles]
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)
    level = ambient + (1 - ambient) * np.abs(normals @ _LIGHT)
    middle = depth[triangles].mean(axis=1)
    near, far = middle.min(), middle.max()
    level *= 1 - fog * (middle - near) / max(far - near, 1e-9)
    colours = np.outer(level, colour)
    points = np.round(pixels[triangles] * (1 << _SHIFT)).astype(np.int32)
    for i in np.argsort(-middle):
        cv2.fillConvexPoly(panel, points[i], colours[i].tolist(), cv2.LINE_AA, _SHIFT)


def balls(panel, view, centres, radius, colour):
    """Spheres, drawn as lit discs, farthest first."""
    if not len(centres):
        return
    pixels, depth, k, _ = view.place(centres)
    near, far = depth.min(), depth.max()
    for i in np.argsort(-depth):
        r = max(radius * view.scale * k[i], 1.5)
        fade = 1 - 0.45 * (depth[i] - near) / max(far - near, 1e-9)
        x, y = pixels[i]
        _disc(panel, (x, y), r, np.multiply(colour, 0.45 * fade))
        _disc(panel, (x - 0.25 * r, y - 0.3 * r), 0.62 * r, np.multiply(colour, 0.85 * fade))
        _disc(panel, (x - 0.35 * r, y - 0.4 * r), 0.22 * r, np.minimum(np.multiply(colour, 1.5 * fade) + 40, 255))


def _disc(panel, centre, radius, colour):
    scale = 1 << _SHIFT
    cv2.circle(panel, (round(centre[0] * scale), round(centre[1] * scale)), round(radius * scale),
               np.asarray(colour, float).tolist(), -1, cv2.LINE_AA, _SHIFT)


def points(panel, view, cloud, colour):
    """A point cloud: near points large and bright, far points small and dim."""
    if not len(cloud):
        return
    pixels, depth, _, _ = view.place(cloud)
    near, far = np.percentile(depth, (2, 98))
    closeness = 1 - np.clip((depth - near) / max(far - near, 1e-9), 0, 1)
    xs, ys = np.round(pixels).astype(int).T
    h, w = panel.shape[:2]
    keep = (xs >= 1) & (ys >= 1) & (xs < w - 2) & (ys < h - 2)
    order = np.argsort(-depth[keep])
    xs, ys, closeness = xs[keep][order], ys[keep][order], closeness[keep][order]
    tint = np.outer(0.3 + 0.7 * closeness, colour).astype(np.uint8)
    panel[ys, xs] = tint
    big = closeness > 0.8
    for dx, dy in ((1, 0), (0, 1), (1, 1)):
        panel[ys[big] + dy, xs[big] + dx] = tint[big]


def floor(panel, view, height, half, step, colour):
    """A grid on the plane y = height, fading with distance."""
    ticks = np.arange(-half, half + step / 2, step)
    lines = [((t, height, -half), (t, height, half)) for t in ticks] + \
            [((-half, height, t), (half, height, t)) for t in ticks]
    pixels, depth, _, _ = view.place(np.array(lines).reshape(-1, 3))
    near, far = depth.min(), depth.max()
    for i in range(0, len(pixels), 2):
        fade = 1 - 0.7 * ((depth[i] + depth[i + 1]) / 2 - near) / max(far - near, 1e-9)
        a, b = np.round(pixels[i:i + 2] * (1 << _SHIFT)).astype(int)
        cv2.line(panel, tuple(a), tuple(b), np.multiply(colour, fade).tolist(), 1, cv2.LINE_AA, _SHIFT)


def shadow(panel, view, shape, height, darkness=0.55):
    """The shape's shadow straight down on the plane y = height."""
    flat = np.asarray(shape, float).reshape(-1, 3).copy()
    if len(flat) < 3:
        return
    flat[:, 1] = height
    pixels, _, _, _ = view.place(flat)
    hull = cv2.convexHull(np.round(pixels).astype(np.int32))
    dark = panel.copy()
    cv2.fillConvexPoly(dark, hull, (0, 0, 0), cv2.LINE_AA)
    dark = cv2.GaussianBlur(dark, (0, 0), 4)
    cv2.addWeighted(panel, 1 - darkness, dark, darkness, 0, dst=panel)


# --- the body from one camera ------------------------------------------------------------
_BONES = (("left_shoulder", "right_shoulder"), ("left_hip", "right_hip"), ("left_shoulder", "left_hip"),
          ("right_shoulder", "right_hip"), ("left_shoulder", "left_elbow"), ("left_elbow", "left_wrist"),
          ("right_shoulder", "right_elbow"), ("right_elbow", "right_wrist"), ("left_hip", "left_knee"),
          ("left_knee", "left_ankle"), ("right_hip", "right_knee"), ("right_knee", "right_ankle"),
          ("neck", "nose"), ("neck", "pelvis"))


def skeleton(flat, solid):
    """The pose model's sure 3D joints turned to the mirrored picture, with a neck and a pelvis, and its bones.

    `flat` is {joint: (x, y)} in fractions of the picture and `solid` {joint: (x, y, z)} in metres,
    for the joints the model was sure of. None without both shoulders in both.
    """
    ends = ("left_shoulder", "right_shoulder")
    if any(name not in flat or name not in solid for name in ends):
        return None
    world = {name: np.array(point, float) for name, point in solid.items()}
    sign = mirror_sign(flat[ends[0]], flat[ends[1]], world[ends[0]], world[ends[1]])
    for point in world.values():
        point[0] *= sign
    world["neck"] = (world[ends[0]] + world[ends[1]]) / 2
    if "left_hip" in world and "right_hip" in world:
        world["pelvis"] = (world["left_hip"] + world["right_hip"]) / 2
    return world, [(a, b) for a, b in _BONES if a in world and b in world]


def body_cloud(outline, flat, world, bones, size, count=3000):
    """The silhouette as 3D points on the skeleton (see skeleton()), or None.

    Each point of the silhouette is put on its nearest bone as the picture shows them: the bone
    gives its depth, and its distance from the bone, read as the edge of a rounded body, lifts it
    toward the camera. The rounding is an estimate: one camera sees no surface depth.
    """
    if not outline or not bones:
        return None
    w, h = size
    image = {name: np.array((x * w, y * h)) for name, (x, y) in flat.items()}
    image["neck"] = (image["left_shoulder"] + image["right_shoulder"]) / 2
    if "left_hip" in image and "right_hip" in image:
        image["pelvis"] = (image["left_hip"] + image["right_hip"]) / 2
    bones = [(a, b) for a, b in bones if a in image and b in image]
    pixels = np.linalg.norm(image["left_shoulder"] - image["right_shoulder"])
    if pixels < 4 or not bones:
        return None
    metres_per_pixel = np.linalg.norm(world["left_shoulder"][:2] - world["right_shoulder"][:2]) / pixels
    edge_points = np.array([(x * w, y * h) for x, y in outline], np.float32)
    spacing = max(3, int(np.sqrt(abs(cv2.contourArea(edge_points)) / count)))  # about `count` points, near or far
    mask = np.zeros((h // spacing, w // spacing), np.uint8)
    cv2.fillPoly(mask, [np.array([(x * w / spacing, y * h / spacing) for x, y in outline], np.int32)], 255)
    ys, xs = np.nonzero(mask)
    if not len(xs):
        return None
    p = np.stack((xs, ys), 1) * spacing + spacing / 2
    a = np.array([image[x] for x, _ in bones])
    ab = np.array([image[y] for _, y in bones]) - a
    t = np.clip(((p[:, None] - a) * ab).sum(-1) / np.maximum((ab * ab).sum(-1), 1e-9), 0, 1)
    nearest = a + t[..., None] * ab
    gap = np.linalg.norm(p[:, None] - nearest, axis=-1)
    bone = gap.argmin(axis=1)
    rows = np.arange(len(p))
    t, gap, nearest = t[rows, bone], gap[rows, bone], nearest[rows, bone]
    start = np.array([world[x] for x, _ in bones])[bone]
    end = np.array([world[y] for _, y in bones])[bone]
    base = start + t[:, None] * (end - start)
    offset = (p - nearest) * metres_per_pixel
    reach = np.array([np.percentile(gap[bone == i], 90) if (bone == i).any() else 1.0 for i in range(len(bones))])
    edge = np.clip(gap / np.maximum(reach[bone], 1e-9), 0, 1)
    lift = np.sqrt(1 - edge ** 2) * reach[bone] * metres_per_pixel * 0.7
    return np.stack((base[:, 0] + offset[:, 0], base[:, 1] + offset[:, 1], base[:, 2] - lift), 1)
