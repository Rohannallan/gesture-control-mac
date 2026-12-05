"""The HUD's 3D views drawn on the graphics card: glowing wireframes over a faint surface.

An offscreen OpenGL context renders a panel's scene to a picture, which the HUD lays over its
panel. Display only: nothing here reads the camera or reaches the cursor. The context is made
the first time a 3D view is drawn, on the thread that draws the preview, and used only there.

A scene is a list of meshes: (vertices n x 3, edges m x 2, triangles k x 3, colour, brightness,
shade), `shade` being each vertex's own brightness (n) or None for all alike. Edges and triangles
are kept on the card by identity, so a mesh's should be arrays that live as long as it is drawn.
Coordinates are the HUD's: x right, y down, z away from the camera.
"""

from functools import cache

import cv2
import moderngl
import numpy as np

_VERTEX = """
#version 330
uniform mat4 view;
uniform mat4 projection;
in vec3 position;
in float shade;
out float depth;
out float lit;
void main() {
    vec4 seen = view * vec4(position, 1.0);
    depth = -seen.z;
    lit = shade;
    gl_Position = projection * seen;
}
"""
_FRAGMENT = """
#version 330
uniform vec3 colour;
uniform float brightness;
uniform vec2 near_far;
in float depth;
in float lit;
out vec4 result;
void main() {
    float fade = 1.0 - 0.75 * clamp((depth - near_far.x) / max(near_far.y - near_far.x, 1e-6), 0.0, 1.0);
    result = vec4(colour * brightness * lit * fade, 1.0);
}
"""
_FOV = np.radians(28)
_SUPERSAMPLE = 2  # drawn at twice the size and shrunk: thin, smooth lines


class Unavailable(Exception):
    """No OpenGL context could be made: the 3D views say so instead of drawing."""


@cache
def _made():
    """(the one Renderer, None), or (None, why there is none): tried once, as making a context is slow."""
    try:
        return Renderer(), None
    except Unavailable as error:
        return None, error


def renderer():
    """The one Renderer, or Unavailable."""
    made, error = _made()
    if made is None:
        raise error
    return made


class Renderer:
    def __init__(self):
        try:
            self._ctx = moderngl.create_standalone_context()
        except Exception as error:  # glcontext raises plain Exceptions when there is no GPU or display
            raise Unavailable(str(error)) from error
        self._program = self._ctx.program(vertex_shader=_VERTEX, fragment_shader=_FRAGMENT)
        self._targets = {}
        self._meshes = {}  # (id of edges, id of triangles, vertex count) -> buffers and arrays on the card
        self._last = None  # (view, projection, size) of the last picture, for place()

    def draw(self, size, meshes, turn, tilt=np.radians(12), glow=0.9, focus=None):
        """The meshes seen from the front, turned by `turn` about the vertical, as a BGR picture of `size`.

        The view is fitted to `focus`, points that should stay in sight (all the meshes' when None):
        a figure framed by its own steady parts does not drift as its arms move.
        """
        w, h = size
        target = self._target(w * _SUPERSAMPLE, h * _SUPERSAMPLE)
        target.use()
        target.clear(0.0, 0.0, 0.0, 1.0, depth=1.0)
        points = np.concatenate([mesh[0] for mesh in meshes]) if focus is None else np.asarray(focus, float)
        centre = (points.min(axis=0) + points.max(axis=0)) / 2
        offset = points - centre
        around = max(np.hypot(offset[:, 0], offset[:, 2]).max(), 1e-6)  # its reach as it turns
        tall = max(np.abs(offset[:, 1]).max(), 1e-6)
        radius = max(np.linalg.norm(np.concatenate([mesh[0] for mesh in meshes]) - centre, axis=1).max(), 1e-6)
        aspect = w / h
        across = 2 * np.arctan(np.tan(_FOV / 2) * aspect)
        distance = max(tall / np.tan(_FOV / 2), around / np.tan(across / 2)) * 1.08 + around
        view = _view(centre, turn, tilt, distance)
        projection = _perspective(_FOV, aspect, distance - radius * 1.2, distance + radius * 1.2)
        self._last = (view, projection, size)
        self._program["view"].write(view.T.astype("f4").tobytes())
        self._program["projection"].write(projection.T.astype("f4").tobytes())
        self._program["near_far"].value = (distance - radius, distance + radius)
        ctx = self._ctx
        for vertices, edges, triangles, colour, brightness, shade in meshes:
            lines, surface = self._upload(vertices, edges, triangles, shade)
            self._program["colour"].value = tuple(c / 255 for c in colour[::-1])  # BGR in, RGB on the card
            if surface is not None:  # the surface: faint, and hiding the far side's lines
                ctx.enable(moderngl.DEPTH_TEST)
                ctx.disable(moderngl.BLEND)
                ctx.polygon_offset = (1.0, 1.0)
                self._program["brightness"].value = 0.06 * brightness
                surface.render(moderngl.TRIANGLES)
            ctx.polygon_offset = (0.0, 0.0)
            ctx.enable(moderngl.DEPTH_TEST | moderngl.BLEND)
            ctx.blend_func = moderngl.ONE, moderngl.ONE  # lines add up: dense and grazing parts glow
            self._program["brightness"].value = 0.42 * brightness
            lines.render(moderngl.LINES)
        picture = np.frombuffer(target.read(components=3), np.uint8).reshape(h * _SUPERSAMPLE, w * _SUPERSAMPLE, 3)
        picture = cv2.resize(picture[::-1, :, ::-1], (w, h), interpolation=cv2.INTER_AREA)
        if glow:
            picture = cv2.addWeighted(picture, 1.0, cv2.GaussianBlur(picture, (0, 0), 5), glow, 0)
        return picture

    def place(self, points):
        """Where 3D points fall in the last picture drawn, in its pixels."""
        view, projection, (w, h) = self._last
        p = np.concatenate((np.asarray(points, float), np.ones((len(points), 1))), axis=1)
        clip = p @ (projection @ view).T
        ndc = clip[:, :2] / clip[:, 3:4]
        return np.stack(((ndc[:, 0] + 1) / 2 * w, (1 - ndc[:, 1]) / 2 * h), 1)

    def _upload(self, vertices, edges, triangles, shade):
        """(lines, surface or None) to render: the edges and triangles stay on the card, the vertices are rewritten."""
        key = (id(edges), id(triangles), len(vertices))
        if key not in self._meshes:
            if len(self._meshes) > 32:  # meshes no longer drawn
                self._release()
            positions = self._ctx.buffer(reserve=len(vertices) * 12)
            shades = self._ctx.buffer(reserve=len(vertices) * 4)
            layout = [(positions, "3f", "position"), (shades, "1f", "shade")]
            sides = self._ctx.buffer(np.asarray(edges, "i4").tobytes())
            faces = self._ctx.buffer(np.asarray(triangles, "i4").tobytes()) if len(triangles) else None
            lines = self._ctx.vertex_array(self._program, layout, index_buffer=sides)
            surface = self._ctx.vertex_array(self._program, layout, index_buffer=faces) if faces else None
            # The arrays are kept too: while they live, their ids cannot be another mesh's.
            self._meshes[key] = (lines, surface, positions, shades, sides, faces, edges, triangles)
        lines, surface, positions, shades = self._meshes[key][:4]
        positions.write(np.asarray(vertices, "f4").tobytes())
        shades.write((np.ones(len(vertices)) if shade is None else np.asarray(shade)).astype("f4").tobytes())
        return lines, surface

    def _release(self):
        for held in self._meshes.values():
            for thing in held[:6]:
                if thing is not None:
                    thing.release()
        self._meshes.clear()

    def _target(self, w, h):
        if (w, h) not in self._targets:
            self._targets[(w, h)] = self._ctx.framebuffer(self._ctx.renderbuffer((w, h)),
                                                          self._ctx.depth_renderbuffer((w, h)))
        return self._targets[(w, h)]


def _view(centre, turn, tilt, distance):
    """World (y down, z away) to camera (OpenGL: y up, looking down -z), turned about the scene's centre."""
    flip = np.diag((1.0, -1.0, -1.0, 1.0))
    c, s = np.cos(turn), np.sin(turn)
    spin = np.array(((c, 0, s, 0), (0, 1, 0, 0), (-s, 0, c, 0), (0, 0, 0, 1)))
    ct, st = np.cos(tilt), np.sin(tilt)
    lean = np.array(((1, 0, 0, 0), (0, ct, -st, 0), (0, st, ct, 0), (0, 0, 0, 1)))
    move = np.eye(4)
    move[:3, 3] = -centre
    back = np.eye(4)
    back[2, 3] = -distance
    return back @ flip @ lean @ spin @ move


def _perspective(fov, aspect, near, far):
    near = max(near, 1e-4)
    f = 1 / np.tan(fov / 2)
    return np.array(((f / aspect, 0, 0, 0), (0, f, 0, 0),
                     (0, 0, (far + near) / (near - far), 2 * far * near / (near - far)), (0, 0, -1, 0)))
