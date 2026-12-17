"""The workshop's picture: the model in plain daylight, drawn on the graphics card.

Display only. It has an OpenGL context of its own, used on the thread that made it, and hands
back a BGR picture. World: x right, y up, z towards the viewer, in cm. Everything is drawn; there
is no picture of a room behind it.
"""

import moderngl
import numpy as np

from gesture_control.solids import Corners, feature_edges
from gesture_control.viewpoint import HALF_UP, STRAIGHT

_WHOLE = (0.0, 0.0, 0.0, 1.0)  # no cut
_EMPTY = (1.0, 0.6, 0.2)  # RGB of a part's empty place
_LAMP = np.array((-0.35, 0.80, 0.50)) / np.linalg.norm((-0.35, 0.80, 0.50))  # where the light over the bench is
_SHADE, _REACH = 1536, 36.0  # the shadow map's size, and how many cm from the middle it covers
_LAMPS = 3  # things on the bench that can light what is round them

_VERTEX = """
#version 330
uniform mat4 model;
uniform mat4 projection;
uniform mat4 shade;
uniform vec3 eye;
in vec3 position;
in vec3 normal;
in vec4 tint;
out vec4 tinted;
out vec3 at;
out vec3 up;
out vec3 from_lamp;
out vec3 local;
flat out float front;
void main() {
    local = position;
    tinted = tint;
    front = step(0.9, normal.z);
    vec4 world = model * vec4(position, 1.0);
    at = world.xyz - eye;
    up = mat3(model) * normal;
    from_lamp = (shade * world).xyz * 0.5 + 0.5;
    gl_Position = projection * vec4(at, 1.0);
}
"""
_SURFACE = """
#version 330
uniform vec3 colour;
uniform float alpha;
uniform float lit;
uniform float metal_;
uniform bool glass;
uniform vec4 cut;  // a direction, and how far along it from the eye is cut away
uniform vec3 eye;
uniform vec3 lamp;
uniform vec3 lamps_at[3];
uniform vec3 lamps_colour[3];
uniform bool shaded;
uniform sampler2DShadow shadows;
uniform bool printed;
uniform bool many;  // each point has a colour and a metal of its own
uniform sampler2D print_;
uniform vec4 spread;  // the corner of what is printed, and one over its size
in vec3 local;
in vec4 tinted;
flat in float front;
in vec3 at;
in vec3 up;
in vec3 from_lamp;
out vec4 result;

vec3 room(vec3 way) {  // what a shiny surface shows: a pale ceiling, and a window on the side of the light
    return mix(vec3(0.07), vec3(0.42), smoothstep(-0.3, 0.9, way.y))
        + vec3(0.75) * smoothstep(0.80, 0.97, dot(way, lamp));
}
void main() {
    if (dot(cut.xyz, at) > cut.w) discard;
    vec3 base = pow(many ? tinted.rgb : colour, vec3(2.2));
    float metal = many ? tinted.a : metal_;
    if (printed && front > 0.5) base = pow(texture(print_, (local.xy - spread.xy) * spread.zw).rgb, vec3(2.2));
    if (cut.w < 0.0 && !gl_FrontFacing) {  // the inside of a surface, seen through the cut: it is solid there
        float hatch = step(mod(gl_FragCoord.x + gl_FragCoord.y, 14.0), 2.0);
        result = vec4(colour * (0.42 + 0.35 * lit + 0.25 * hatch), 1.0) * alpha;
        return;
    }
    vec3 to_eye = normalize(-at), n = normalize(up);
    if (dot(n, to_eye) < 0.0) n = -n;
    float facing = max(dot(n, to_eye), 0.0), rim = pow(1.0 - facing, 3.0);
    vec3 shine = mix(vec3(0.04), base, metal);
    shine += (1.0 - shine) * rim * 0.6;
    if (glass) {
        float spark = pow(max(dot(n, normalize(lamp + to_eye)), 0.0), 90.0);
        vec3 light = colour * (0.45 + 0.35 * max(dot(n, lamp), 0.0) + 0.5 * lit)
            + room(reflect(-to_eye, n)) * (0.12 + rim);
        float thick = min(alpha * (1.0 + 1.5 * rim), 1.0);
        result = vec4(light * thick + vec3(spark), thick);
        return;
    }
    float open = 1.0;
    if (shaded && all(lessThan(abs(from_lamp.xy - 0.5), vec2(0.49)))) {
        open = 0.0;
        float slant = clamp(dot(n, lamp), 0.2, 1.0);  // the more it slants, the further off its own shadow is kept
        float off = 0.0010 + 0.0018 * sqrt(1.0 - slant * slant) / slant;
        for (int i = -2; i <= 2; i++) for (int j = -2; j <= 2; j++)
            open += texture(shadows, from_lamp + vec3(vec2(i, j) * 0.0016, -off)) / 25.0;
    }
    vec3 half_way = normalize(lamp + to_eye);
    float tight = mix(38.0, 70.0, metal);
    vec3 light = base * (1.0 - 0.75 * metal) * (vec3(1.08, 1.04, 0.98) * max(dot(n, lamp), 0.0) * open
        + vec3(0.34, 0.36, 0.39) * (0.75 + 0.25 * n.y) * (0.75 + 0.25 * open));
    light += shine * (room(reflect(-to_eye, n)) * mix(0.5, 1.0, open)
        + vec3(1.0) * pow(max(dot(n, half_way), 0.0), tight) * open);
    for (int i = 0; i < 3; i++) {
        vec3 to = lamps_at[i] - eye - at;
        float far = length(to);
        to /= max(far, 1e-3);
        float near = 1.0 / (1.0 + far * far / 14.0);
        light += lamps_colour[i] * near * (base * 2.2 * (0.25 + 0.75 * max(dot(n, to), 0.0))
            + shine * 1.5 * pow(max(dot(n, normalize(to + to_eye)), 0.0), 30.0));
    }
    light += (base + 0.04) * lit * 0.45;
    result = vec4(pow(1.0 - exp(-light), vec3(1.0 / 2.2)), 1.0) * alpha;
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
_FLAT = """
#version 330
uniform mat4 model;
uniform mat4 shade;
in vec3 position;
void main() { gl_Position = shade * model * vec4(position, 1.0); }
"""
_NOTHING = "#version 330\nvoid main() {}"
_WALL = """
#version 330
in vec2 corner;
out float high;
void main() {
    high = corner.y * 0.5 + 0.5;
    gl_Position = vec4(corner, 0.0, 1.0);
}
"""
_BEHIND = """
#version 330
in float high;
out vec4 result;
void main() { result = vec4(mix(vec3(0.20, 0.205, 0.21), vec3(0.34, 0.345, 0.35), high), 1.0); }
"""


class WorkshopView:
    """Raises Exception from moderngl when there is no graphics card to draw on."""

    def __init__(self, size, parts):
        self.size = w, h = size
        self._ctx = ctx = moderngl.create_standalone_context()
        self._surface = ctx.program(vertex_shader=_VERTEX, fragment_shader=_SURFACE)
        self._line = ctx.program(vertex_shader=_VERTEX, fragment_shader=_LINE)
        self._shade = ctx.program(vertex_shader=_FLAT, fragment_shader=_NOTHING)
        self._room = ctx.program(vertex_shader=_WALL, fragment_shader=_BEHIND)
        self._target = ctx.framebuffer(ctx.renderbuffer(size, samples=4), ctx.depth_renderbuffer(size, samples=4))
        self._flat = ctx.framebuffer(ctx.renderbuffer(size))
        self._shadows = ctx.depth_texture((_SHADE, _SHADE))
        self._shadows.compare_func = "<="
        self._shadows.repeat_x = self._shadows.repeat_y = False
        self._surface["print_"].value = 1
        self._blank = ctx.texture((1, 1), 3, bytes(3))  # for the parts with nothing printed on them
        self._dark = ctx.framebuffer(depth_attachment=self._shadows)
        self._window = HALF_UP * w / h, HALF_UP  # what the screen shows of the scene at its own depth, half of it
        corners = ctx.buffer(np.array((-1, -1, 1, -1, -1, 1, 1, 1), "f4").tobytes())
        self._wall = ctx.vertex_array(self._room, [(corners, "2f", "corner")])
        side = np.cross((0.0, 0.0, 1.0), _LAMP)
        side /= np.linalg.norm(side)
        shade = np.eye(4)
        shade[:3, :3] = np.array((side, np.cross(_LAMP, side), -_LAMP)) / np.array(((_REACH,), (_REACH,), (60.0,)))
        self._surface["shade"].write(shade.T.astype("f4").tobytes())
        self._shade["shade"].write(shade.T.astype("f4").tobytes())
        self._surface["lamp"].value = tuple(_LAMP)
        self.parts, self._parts = (), []
        self.load(parts)

    def load(self, parts):
        """What there is to draw, in place of what it had. Parts that it has already are not made again."""
        had = {id(part): (part, *drawn) for part, *drawn in self._parts}
        self.parts, self._parts = parts, [had.pop(id(part), None) or self._made(part) for part in parts]
        self._points = {part.name: points for part, *_, points in self._parts}
        for _, *drawn, (_, *buffers) in had.values():
            for made in (*drawn, *buffers):
                if made is not None:
                    made.release()

    def _made(self, part):
        ctx = self._ctx
        corners = Corners(part.vertices, part.triangles)
        skin, points = ctx.buffer(corners.at(part.vertices)), ctx.buffer(part.vertices.astype("f4").tobytes())
        edges = ctx.buffer(feature_edges(part.vertices, part.triangles).astype("i4").tobytes())
        surface, tints = [(skin, "3f 3f", "position", "normal")], None
        if part.tints is not None:
            tints = ctx.buffer(part.tints[part.triangles].astype("f4").tobytes())
            surface.append((tints, "4f", "tint"))
        return (part, ctx.vertex_array(self._surface, surface),
                ctx.vertex_array(self._line, [(points, "3f", "position")], index_buffer=edges),
                ctx.vertex_array(self._shade, [(skin, "3f 12x", "position")]),
                self._print(part), (corners, skin, points, edges, tints))

    def _print(self, part):
        """What is printed on a part, for the graphics card, or None."""
        if part.printed is None:
            return None
        rows = np.ascontiguousarray(part.printed[::-1])  # the first row is the lowest there
        made = self._ctx.texture(rows.shape[1::-1], 3, rows.tobytes(), alignment=1)
        made.build_mipmaps()
        made.anisotropy = 8.0
        made.repeat_x = made.repeat_y = False
        return made

    def reshape(self, name, vertices):
        """Moves the points of a part that is loaded; there are as many as before."""
        corners, skin, points, *_ = self._points[name]
        skin.write(corners.at(vertices))
        points.write(vertices.astype("f4").tobytes())

    def draw(self, placed, lit, outlined=(), eye=STRAIGHT, clear=None, cut=None, whole=(), lamps=(), colours=()):
        """The parts in `placed`, {name: 4x4}, as a BGR picture. `lit`: {name: 0 to 1}, brighter while held.
        `outlined`: {name: 4x4}, places to put parts in, drawn in outline. `eye`: where it is seen from. The
        screen is a window at z = 0. `clear`: the one part to show clearly, the others faint, or None. `cut`: (a
        direction, how far), what is further along it is cut away, but for the parts `whole`; shells are solid then.
        `lamps`: (where, RGB) of what shines on the bench, three at most.
        `colours`: {name: RGB} of parts that are not their own colour now."""
        ctx = self._ctx
        matrices = {name: at.T.astype("f4").tobytes() for name, at in placed.items()}
        if cut is None:
            self._cast(matrices, clear)
        self._target.use()
        self._target.clear(0.0, 0.0, 0.0, 1.0, depth=1.0)
        through = self._through(eye).T.astype("f4").tobytes()
        for program in (self._surface, self._line):
            program["projection"].write(through)
            program["eye"].value = tuple(float(v) for v in eye)
        shining = [*lamps, *(((0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),) * _LAMPS][:_LAMPS]
        self._surface["lamps_at"].value = [tuple(map(float, at)) for at, _ in shining]
        self._surface["lamps_colour"].value = [tuple(map(float, colour)) for _, colour in shining]
        self._line["cut"].value = self._surface["cut"].value = _WHOLE
        ctx.disable(moderngl.DEPTH_TEST | moderngl.BLEND)
        self._wall.render(moderngl.TRIANGLE_STRIP)
        self._shadows.use(0)
        self._blank.use(1)
        self._surface["shaded"].value = cut is None
        away = _WHOLE if cut is None else (*map(float, cut[0]), float(cut[1] - cut[0] @ eye))
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.blend_func = moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA
        for shells in (False, True):
            # The solid parts first, hiding what is behind them; then the shells, like tinted glass.
            self._target.depth_mask = not shells
            for part, surface, lines, _, print_, _ in self._parts:
                faint = clear is not None and part.name != clear
                if (part.shell and cut is None or faint) != shells or part.name not in placed:
                    continue
                glow = lit.get(part.name, 0.0)
                for program in (self._surface, self._line):
                    program["model"].write(matrices[part.name])
                    program["cut"].value = _WHOLE if part.name in whole else away
                self._surface["lit"].value = glow
                self._surface["metal_"].value = part.metal
                self._surface["many"].value = part.tints is not None and part.name not in colours
                self._surface["glass"].value = shells
                self._surface["printed"].value = print_ is not None
                if print_ is not None:
                    print_.use(1)
                    low, high = part.vertices[:, :2].min(0), part.vertices[:, :2].max(0)
                    self._surface["spread"].value = (*map(float, low), *map(float, 1 / (high - low)))
                (ctx.enable if shells else ctx.disable)(moderngl.BLEND)
                colour = colours[part.name] if part.name in colours else part.colour
                self._surface["colour"].value = colour
                self._surface["alpha"].value = 0.06 if faint else 0.35 if shells else 1.0
                ctx.polygon_offset = (1.0, 1.0)
                surface.render(moderngl.TRIANGLES)
                ctx.polygon_offset = (0.0, 0.0)
                if not (shells or glow or cut is not None):
                    continue
                ctx.enable(moderngl.BLEND)
                self._line["colour"].value = tuple(0.5 + 0.5 * c for c in colour)
                self._line["alpha"].value = 0.04 if faint else (0.16 if shells else 0.07) * (1 + 3 * min(glow, 1.0))
                lines.render(moderngl.LINES)
        self._line["cut"].value = _WHOLE
        self._line["colour"].value, self._line["alpha"].value = _EMPTY, 0.6 if len(outlined) == 1 else 0.3
        for part, _, lines, *_ in self._parts:
            if part.name in outlined:
                self._line["model"].write(outlined[part.name].T.astype("f4").tobytes())
                lines.render(moderngl.LINES)
        self._target.depth_mask = True
        ctx.copy_framebuffer(self._flat, self._target)
        w, h = self.size
        picture = np.frombuffer(self._flat.read(components=3), np.uint8).reshape(h, w, 3)
        return np.ascontiguousarray(picture[::-1, :, ::-1])

    def _cast(self, matrices, clear):
        """The shadows, as the lamp over the bench sees what is solid."""
        self._dark.use()
        self._dark.clear(depth=1.0)
        self._ctx.enable(moderngl.DEPTH_TEST)
        for part, _, _, dark, *_ in self._parts:
            if part.name in matrices and not part.shell and clear in (None, part.name):
                self._shade["model"].write(matrices[part.name])
                dark.render(moderngl.TRIANGLES)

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
