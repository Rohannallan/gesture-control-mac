"""The workshop's picture: the model as a hologram, drawn on the graphics card.

Display only. It has an OpenGL context of its own, used on the thread that made it, and hands
back a BGR picture. World: x right, y up, z towards the viewer, in cm.
"""

import cv2
import moderngl
import numpy as np

from gesture_control.config import WORKSHOP_EYE_CM
from gesture_control.solids import feature_edges
from gesture_control.viewpoint import STRAIGHT

_FOV = np.radians(34)
_BACK = (14, 9, 6)  # BGR behind everything
_ROOM = (0.35, 0.6, 0.9)
_DEEP = 60.0  # cm behind the glass to the back of the room
_WHOLE = (0.0, 0.0, 0.0, 1.0)  # no cut
_EMPTY = (1.0, 0.7, 0.28)  # RGB of a part's empty place

_VERTEX = """
#version 330
uniform mat4 model;
uniform mat4 projection;
uniform vec3 eye;
in vec3 position;
out vec3 at;
void main() {
    at = (model * vec4(position, 1.0)).xyz - eye;
    gl_Position = projection * vec4(at, 1.0);
}
"""
_SURFACE = """
#version 330
uniform vec3 colour;
uniform float alpha;
uniform float lit;
uniform vec4 cut;  // a direction, and how far along it from the eye is cut away
in vec3 at;
out vec4 result;
void main() {
    if (dot(cut.xyz, at) > cut.w) discard;
    if (cut.w < 0.0 && !gl_FrontFacing) {  // the inside of a surface, seen through the cut: it is solid there
        float hatch = step(mod(gl_FragCoord.x + gl_FragCoord.y, 14.0), 2.0);
        result = vec4(colour * (0.42 + 0.35 * lit + 0.25 * hatch), 1.0) * alpha;
        return;
    }
    vec3 n = normalize(cross(dFdx(at), dFdy(at)));
    float facing = abs(dot(n, normalize(at)));
    float light = 0.10 + 0.42 * abs(dot(n, normalize(vec3(0.3, 0.8, 0.5))));
    float rim = pow(1.0 - facing, 2.5);
    result = vec4(colour * (light + 0.9 * rim) * (1.0 + 0.35 * lit), 1.0) * alpha;
}
"""
_LINE = """
#version 330
uniform vec3 colour;
uniform float alpha;
uniform vec4 cut;
in vec3 at;
out vec4 result;
void main() {
    if (dot(cut.xyz, at) > cut.w) discard;
    result = vec4(colour, 1.0) * alpha;
}
"""


def _room(wide, high):
    """The lines of a room behind the window: they show its depth as the head moves."""
    lines, steps = [], np.linspace(-1, 1, 7)
    for z in np.linspace(0, -_DEEP, 6)[1:]:
        corners = [(-wide, -high, z), (wide, -high, z), (wide, high, z), (-wide, high, z)]
        for a, b in zip(corners, corners[1:] + corners[:1]):
            lines += [a, b]
    for share in steps:
        for side in (-1, 1):
            lines += [(share * wide, side * high, 0), (share * wide, side * high, -_DEEP)]
            lines += [(side * wide, share * high, 0), (side * wide, share * high, -_DEEP)]
        lines += [(share * wide, -high, -_DEEP), (share * wide, high, -_DEEP)]
        lines += [(-wide, share * high, -_DEEP), (wide, share * high, -_DEEP)]
    return np.array(lines)


class WorkshopView:
    """Raises Exception from moderngl when there is no graphics card to draw on."""

    def __init__(self, size, parts):
        self.size = w, h = size
        self._ctx = ctx = moderngl.create_standalone_context()
        self._surface = ctx.program(vertex_shader=_VERTEX, fragment_shader=_SURFACE)
        self._line = ctx.program(vertex_shader=_VERTEX, fragment_shader=_LINE)
        self._target = ctx.framebuffer(ctx.renderbuffer(size, samples=4), ctx.depth_renderbuffer(size, samples=4))
        self._flat = ctx.framebuffer(ctx.renderbuffer(size))
        up = WORKSHOP_EYE_CM * np.tan(_FOV / 2)  # what the screen shows of the scene at its own depth, half of it
        self._window = up * w / h, up
        room = ctx.buffer(_room(*self._window).astype("f4").tobytes())
        self._room = ctx.vertex_array(self._line, [(room, "3f", "position")])
        self.parts, self._parts = (), []
        self.load(parts)

    def load(self, parts):
        """Another model's parts, in place of those it had."""
        ctx = self._ctx
        for _, *drawn in self._parts:
            for array in drawn:
                array.release()
        self.parts, self._parts, self._points = parts, [], {}
        for part in parts:
            points = self._points[part.name] = ctx.buffer(part.vertices.astype("f4").tobytes())
            faces = ctx.buffer(part.triangles.astype("i4").tobytes())
            edges = ctx.buffer(feature_edges(part.vertices, part.triangles).astype("i4").tobytes())
            self._parts.append((part, ctx.vertex_array(self._surface, [(points, "3f", "position")], index_buffer=faces),
                                ctx.vertex_array(self._line, [(points, "3f", "position")], index_buffer=edges)))

    def reshape(self, name, vertices):
        """Moves the points of a part that is loaded; there are as many as before."""
        self._points[name].write(vertices.astype("f4").tobytes())

    def draw(self, placed, lit, outlined=(), eye=STRAIGHT, clear=None, cut=None, whole=()):
        """The parts in `placed`, {name: 4x4}, as a BGR picture. `lit`: {name: 0 to 1}, brighter while held.
        `outlined`: {name: 4x4}, places to put parts in, drawn in outline. `eye`: where it is seen from. The
        screen is a window at z = 0. `clear`: the one part to show clearly, the others faint, or None. `cut`: (a
        direction, how far), what is further along it is cut away, but for the parts `whole`; shells are solid then."""
        ctx = self._ctx
        self._target.use()
        self._target.clear(*(c / 255 for c in _BACK[::-1]), 1.0, depth=1.0)
        for program in (self._surface, self._line):
            program["projection"].write(self._through(eye).T.astype("f4").tobytes())
            program["eye"].value = tuple(float(v) for v in eye)
            program["cut"].value = _WHOLE
        away = _WHOLE if cut is None else (*map(float, cut[0]), float(cut[1] - cut[0] @ eye))
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.blend_func = moderngl.ONE, moderngl.ONE
        self._target.depth_mask = False
        ctx.enable(moderngl.BLEND)
        self._line["model"].write(np.eye(4, dtype="f4").tobytes())
        self._line["colour"].value, self._line["alpha"].value = _ROOM, 0.10
        self._room.render(moderngl.LINES)
        for shells in (False, True):
            # The solid parts first, hiding what is behind them; then the shells, as light over them.
            self._target.depth_mask = not shells
            for part, surface, lines in self._parts:
                faint = clear is not None and part.name != clear
                if (part.shell and cut is None or faint) != shells or part.name not in placed:
                    continue
                glow = lit.get(part.name, 0.0)
                for program in (self._surface, self._line):
                    program["model"].write(placed[part.name].T.astype("f4").tobytes())
                    program["cut"].value = _WHOLE if part.name in whole else away
                self._surface["lit"].value = glow
                (ctx.enable if shells else ctx.disable)(moderngl.BLEND)
                self._surface["colour"].value = part.colour
                self._surface["alpha"].value = 0.03 if faint else 0.16 if shells else 1.0
                ctx.polygon_offset = (1.0, 1.0)
                surface.render(moderngl.TRIANGLES)
                ctx.polygon_offset = (0.0, 0.0)
                ctx.enable(moderngl.BLEND)
                self._line["colour"].value = tuple(0.5 + 0.5 * c for c in part.colour)
                self._line["alpha"].value = 0.05 if faint else (0.30 if shells else 0.34) * (1 + 1.5 * glow)
                lines.render(moderngl.LINES)
        self._line["cut"].value = _WHOLE
        self._line["colour"].value, self._line["alpha"].value = _EMPTY, 0.6 if len(outlined) == 1 else 0.3
        for part, _, lines in self._parts:
            if part.name in outlined:
                self._line["model"].write(outlined[part.name].T.astype("f4").tobytes())
                lines.render(moderngl.LINES)
        self._target.depth_mask = True
        ctx.copy_framebuffer(self._flat, self._target)
        w, h = self.size
        picture = np.frombuffer(self._flat.read(components=3), np.uint8).reshape(h, w, 3)[::-1, :, ::-1]
        small = cv2.GaussianBlur(cv2.resize(picture, (w // 4, h // 4), interpolation=cv2.INTER_AREA), (0, 0), 5)
        return cv2.addWeighted(picture, 1.0, cv2.resize(small, (w, h)), 0.55, 0)

    def _through(self, eye):
        """The projection of what is behind the window for an eye that need not be in front of its middle."""
        near, far, (x, y, z), (wide, high) = 2.0, 260.0, eye, self._window
        return np.array(((z / wide, 0, -x / wide, 0), (0, z / high, -y / high, 0),
                         (0, 0, (far + near) / (near - far), 2 * far * near / (near - far)), (0, 0, -1, 0)))

    def place(self, point, eye=STRAIGHT):
        """Where a point in the world falls in the picture, (x, y, pixels per cm there), or None behind the viewer."""
        away = eye[2] - point[2]
        if away < 2.0:
            return None
        w, h = self.size
        on_glass = eye[:2] + (np.asarray(point[:2]) - eye[:2]) * eye[2] / away
        cm = h / 2 / self._window[1]
        return w / 2 + on_glass[0] * cm, h / 2 - on_glass[1] * cm, cm * eye[2] / away

    def close(self):
        self._ctx.release()
