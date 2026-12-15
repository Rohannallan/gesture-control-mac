"""The workshop's picture: the model as a hologram, drawn on the graphics card.

Display only. It has an OpenGL context of its own, used on the thread that made it, and hands
back a BGR picture. World: x right, y up, z towards the viewer, in cm.
"""

import cv2
import moderngl
import numpy as np

from gesture_control.config import WORKSHOP_EYE_CM
from gesture_control.engine_model import feature_edges

_FOV = np.radians(34)
_BACK = (14, 9, 6)  # BGR behind everything

_VERTEX = """
#version 330
uniform mat4 model;
uniform mat4 projection;
uniform float eye;
in vec3 position;
out vec3 at;
void main() {
    at = (model * vec4(position, 1.0)).xyz - vec3(0.0, 0.0, eye);
    gl_Position = projection * vec4(at, 1.0);
}
"""
_SURFACE = """
#version 330
uniform vec3 colour;
uniform float alpha;
uniform float lit;
in vec3 at;
out vec4 result;
void main() {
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
in vec3 at;
out vec4 result;
void main() { result = vec4(colour, 1.0) * alpha; }
"""


class WorkshopView:
    """Raises Exception from moderngl when there is no graphics card to draw on."""

    def __init__(self, size, parts):
        self.size = w, h = size
        self._ctx = ctx = moderngl.create_standalone_context()
        self._surface = ctx.program(vertex_shader=_VERTEX, fragment_shader=_SURFACE)
        self._line = ctx.program(vertex_shader=_VERTEX, fragment_shader=_LINE)
        self._target = ctx.framebuffer(ctx.renderbuffer(size, samples=4), ctx.depth_renderbuffer(size, samples=4))
        self._flat = ctx.framebuffer(ctx.renderbuffer(size))
        near, far, f = 2.0, 260.0, 1 / np.tan(_FOV / 2)
        self._projection = np.array(((f * h / w, 0, 0, 0), (0, f, 0, 0),
                                     (0, 0, (far + near) / (near - far), 2 * far * near / (near - far)), (0, 0, -1, 0)))
        for program in (self._surface, self._line):
            program["projection"].write(self._projection.T.astype("f4").tobytes())
            program["eye"].value = WORKSHOP_EYE_CM
        # How far the model reaches from its middle each way, in cm.
        self.reach = np.abs(np.vstack([part.vertices for part in parts])).max(axis=0)
        self._parts = []
        for part in parts:
            points = ctx.buffer(part.vertices.astype("f4").tobytes())
            faces = ctx.buffer(part.triangles.astype("i4").tobytes())
            edges = ctx.buffer(feature_edges(part.vertices, part.triangles).astype("i4").tobytes())
            self._parts.append((part, ctx.vertex_array(self._surface, [(points, "3f", "position")], index_buffer=faces),
                                ctx.vertex_array(self._line, [(points, "3f", "position")], index_buffer=edges)))

    def draw(self, model, lit=0.0):
        """The model placed by the 4x4 `model`, as a BGR picture. `lit`: 0 to 1, brighter while held."""
        ctx = self._ctx
        self._target.use()
        self._target.clear(*(c / 255 for c in _BACK[::-1]), 1.0, depth=1.0)
        for program in (self._surface, self._line):
            program["model"].write(np.asarray(model).T.astype("f4").tobytes())
        self._surface["lit"].value = lit
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.blend_func = moderngl.ONE, moderngl.ONE
        for shells in (False, True):
            # The solid parts first, hiding what is behind them; then the shells, as light over them.
            self._target.depth_mask = not shells
            for part, surface, lines in self._parts:
                if part.shell != shells:
                    continue
                (ctx.enable if shells else ctx.disable)(moderngl.BLEND)
                self._surface["colour"].value = part.colour
                self._surface["alpha"].value = 0.16 if shells else 1.0
                ctx.polygon_offset = (1.0, 1.0)
                surface.render(moderngl.TRIANGLES)
                ctx.polygon_offset = (0.0, 0.0)
                ctx.enable(moderngl.BLEND)
                self._line["colour"].value = tuple(0.5 + 0.5 * c for c in part.colour)
                self._line["alpha"].value = (0.30 if shells else 0.34) * (1 + 0.5 * lit)
                lines.render(moderngl.LINES)
        self._target.depth_mask = True
        ctx.copy_framebuffer(self._flat, self._target)
        w, h = self.size
        picture = np.frombuffer(self._flat.read(components=3), np.uint8).reshape(h, w, 3)[::-1, :, ::-1]
        small = cv2.GaussianBlur(cv2.resize(picture, (w // 4, h // 4), interpolation=cv2.INTER_AREA), (0, 0), 5)
        return cv2.addWeighted(picture, 1.0, cv2.resize(small, (w, h)), 0.55, 0)

    def place(self, point):
        """Where a point in the world falls in the picture, (x, y, pixels per cm there), or None behind the viewer."""
        x, y, z = point[0], point[1], point[2] - WORKSHOP_EYE_CM
        if z > -2.0:
            return None
        w, h = self.size
        scale = h / 2 / np.tan(_FOV / 2) / -z
        return w / 2 + x * scale, h / 2 - y * scale, scale

    def close(self):
        self._ctx.release()
