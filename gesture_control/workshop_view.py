"""The workshop's picture: the model in a lab at night, drawn on the graphics card.

Display only. It has an OpenGL context of its own, used on the thread that made it, and hands
back a BGR picture. World: x right, y up, z towards the viewer, in cm. The room is one picture
(looks/lab.jpg) behind everything; all that is in front of it is drawn.
"""

from pathlib import Path

import cv2
import moderngl
import numpy as np

from gesture_control.config import WORKSHOP_EYE_CM
from gesture_control.solids import Corners, feature_edges
from gesture_control.viewpoint import HALF_UP, STRAIGHT

_LAB = Path(__file__).parent / "looks" / "lab.jpg"
_DEEP = 60.0  # cm behind the glass to the back of the room
_OVER = 1.14  # the room is this much larger than the screen shows, for when the head moves
_WHOLE = (0.0, 0.0, 0.0, 1.0)  # no cut
_EMPTY = (1.0, 0.7, 0.28)  # RGB of a part's empty place
_LAMP = np.array((-0.35, 0.80, 0.50)) / np.linalg.norm((-0.35, 0.80, 0.50))  # where the light over the bench is
_SHADE, _REACH = 1536, 34.0  # the shadow map's size, and how many cm from the middle it covers
_LAMPS = 3  # things on the bench that can light what is round them
_BONES = ((0, 1, 1.25), (1, 2, 1.15), (2, 3, 0.95), (3, 4, 0.80), (0, 5, 1.35), (5, 6, 0.80), (6, 7, 0.70),
          (7, 8, 0.62), (0, 9, 1.35), (9, 10, 0.82), (10, 11, 0.72), (11, 12, 0.64), (0, 13, 1.30), (13, 14, 0.78),
          (14, 15, 0.68), (15, 16, 0.60), (0, 17, 1.25), (17, 18, 0.70), (18, 19, 0.60), (19, 20, 0.54),
          (5, 9, 1.05), (9, 13, 1.05), (13, 17, 1.0))  # from, to, and how thick in cm of a real hand

_VERTEX = """
#version 330
uniform mat4 model;
uniform mat4 projection;
uniform mat4 shade;
uniform vec3 eye;
in vec3 position;
in vec3 normal;
out vec3 at;
out vec3 up;
out vec3 from_lamp;
void main() {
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
uniform float metal;
uniform bool glass;
uniform vec4 cut;  // a direction, and how far along it from the eye is cut away
uniform vec3 eye;
uniform vec3 lamp;
uniform vec3 lamps_at[3];
uniform vec3 lamps_colour[3];
uniform bool shaded;
uniform sampler2DShadow shadows;
in vec3 at;
in vec3 up;
in vec3 from_lamp;
out vec4 result;

vec3 room(vec3 way) {  // what of the room a shiny surface shows
    vec3 seen = mix(vec3(0.010, 0.014, 0.022), vec3(0.05, 0.075, 0.11), smoothstep(-0.4, 0.9, way.y));
    seen += vec3(0.20, 0.23, 0.28) * smoothstep(0.72, 0.95, dot(way, lamp));
    seen += vec3(0.10, 0.22, 0.36) * smoothstep(0.35, 0.95, -way.x) * smoothstep(-0.5, 0.2, way.y);
    seen += vec3(0.42, 0.22, 0.08) * smoothstep(0.80, 0.98, dot(way, normalize(vec3(0.9, 0.25, 0.25))));
    return seen;
}
void main() {
    if (dot(cut.xyz, at) > cut.w) discard;
    vec3 base = pow(colour, vec3(2.2));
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
        vec3 half_way = normalize(lamp + to_eye);
        float spark = pow(max(dot(n, half_way), 0.0), 90.0);
        vec3 light = colour * (0.35 + 2.0 * rim) * (1.0 + 0.35 * lit) + colour * lit * lit * 0.55 + vec3(2.2) * spark;
        result = vec4(light, 1.0) * alpha;
        return;
    }
    float open = 1.0;
    if (shaded) {
        open = 0.0;
        for (int i = -1; i <= 1; i++) for (int j = -1; j <= 1; j++)
            open += texture(shadows, from_lamp + vec3(vec2(i, j) * 0.0011, -0.0022)) / 9.0;
    }
    vec3 half_way = normalize(lamp + to_eye);
    float tight = mix(38.0, 70.0, metal);
    vec3 light = base * (1.0 - 0.75 * metal) * (vec3(0.80, 0.86, 0.95) * max(dot(n, lamp), 0.0) * open
        + vec3(0.09, 0.13, 0.19) + vec3(0.06, 0.13, 0.20) * max(-n.x, 0.0) + vec3(0.22, 0.11, 0.04) * max(n.x, 0.0));
    light += shine * (room(reflect(-to_eye, n)) * 1.5 * mix(0.45, 1.0, open)
        + vec3(1.0, 1.02, 1.06) * pow(max(dot(n, half_way), 0.0), tight) * 1.1 * open);
    for (int i = 0; i < 3; i++) {
        vec3 to = lamps_at[i] - eye - at;
        float far = length(to);
        to /= max(far, 1e-3);
        float near = 1.0 / (1.0 + far * far / 14.0);
        light += lamps_colour[i] * near * (base * 2.2 * (0.25 + 0.75 * max(dot(n, to), 0.0))
            + shine * 1.5 * pow(max(dot(n, normalize(to + to_eye)), 0.0), 30.0));
    }
    light += base * lit * (0.12 + 0.22 * lit) + vec3(0.10, 0.28, 0.42) * min(lit, 1.0) * (0.10 + rim);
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
uniform mat4 projection;
uniform vec3 eye;
uniform vec3 size;  // half its width, half its height, and how far behind the glass
in vec2 corner;
out vec2 on;
out vec2 at;
void main() {
    on = corner * vec2(0.5, -0.5) + 0.5;
    at = corner * size.xy;
    gl_Position = projection * vec4(vec3(at, -size.z) - eye, 1.0);
}
"""
_ROOM = """
#version 330
uniform sampler2D lab;
uniform float bright;
uniform vec3 lamps_at[3];
uniform vec3 lamps_colour[3];
in vec2 on;
in vec2 at;
out vec4 result;
void main() {
    vec3 seen = texture(lab, on).rgb, glow = vec3(0.0);
    float bench = smoothstep(0.66, 0.70, on.y);
    for (int i = 0; i < 3; i++) {  // a light on the bench is seen in its polish, and a little on all the room
        vec2 off = at - lamps_at[i].xy * 1.6;
        glow += lamps_colour[i] * (0.05 * exp(-dot(off, off) / 900.0)
            + bench * 0.10 * exp(-off.x * off.x / 60.0) * exp(-(on.y - 0.68) * 5.0));
    }
    result = vec4(seen * bright + glow, 1.0);
}
"""
_SQUARE = """
#version 330
in vec2 corner;
out vec2 on;
uniform vec4 part;  // left, low, right, high, from -1 to 1
void main() {
    on = mix(part.xy, part.zw, corner * 0.5 + 0.5);
    gl_Position = vec4(on, 0.0, 1.0);
}
"""
_HAND = """
#version 330
uniform vec3 eye;
uniform vec2 window;  // half its width and height, in cm
uniform vec4 from[24];  // a bone's end, and how thick it is there
uniform vec4 to[24];
uniform float soft;  // over how far one bone runs into the next
uniform vec2 far;  // how far from the eye the hand begins and ends
uniform vec3 colour;
uniform float alpha;
uniform vec3 tips;  // between thumb and finger
uniform float pinched;
in vec2 on;
out vec4 result;

float off(vec3 p) {
    float all = 1e3;
    for (int i = 0; i < 24; i++) {
        vec3 along = to[i].xyz - from[i].xyz, away = p - from[i].xyz;
        float share = clamp(dot(away, along) / max(dot(along, along), 1e-5), 0.0, 1.0);
        float one = length(away - along * share) - mix(from[i].w, to[i].w, share);
        float mixed = max(soft - abs(all - one), 0.0) / soft;
        all = min(all, one) - mixed * mixed * soft * 0.25;
    }
    return all;
}
void main() {
    vec3 way = normalize(vec3(on * window, 0.0) - eye);
    float gone = far.x, nearest = 1e3;
    bool hit = false;
    for (int i = 0; i < 40 && gone < far.y; i++) {
        float d = off(eye + way * gone);
        nearest = min(nearest, d);
        if (d < 0.02) { hit = true; break; }
        gone += max(d * 0.9, 0.02);
    }
    vec3 p = eye + way * gone;
    float fade = smoothstep(-1.0, 4.0, length(from[23].xyz - to[23].xyz) - length(p - from[23].xyz) * step(0.0,
        dot(p - from[23].xyz, to[23].xyz - from[23].xyz)));
    float warm = pinched * exp(-dot(p - tips, p - tips) / 1.6);
    vec3 tint = mix(colour, vec3(1.0, 0.62, 0.22), clamp(warm, 0.0, 1.0));
    if (!hit) {
        float halo = exp(-max(nearest, 0.0) * 5.0) * 0.22 * alpha * fade;
        result = vec4(tint * halo, 0.0);
        return;
    }
    vec2 e = vec2(0.03, 0.0);
    vec3 n = normalize(vec3(off(p + e.xyy) - off(p - e.xyy), off(p + e.yxy) - off(p - e.yxy),
                            off(p + e.yyx) - off(p - e.yyx)));
    float facing = max(dot(n, -way), 0.0), rim = pow(1.0 - facing, 2.2);
    float sheen = pow(max(dot(reflect(way, n), normalize(vec3(-0.35, 0.8, 0.5))), 0.0), 24.0);
    float strong = alpha * fade;
    result = vec4((tint * (0.20 + 1.15 * rim) + vec3(0.55, 0.75, 0.9) * sheen * 0.35 + tint * warm * 0.5) * strong,
                  (0.34 + 0.30 * rim) * strong);
}
"""


class WorkshopView:
    """Raises Exception from moderngl when there is no graphics card to draw on."""

    def __init__(self, size, parts):
        self.size = w, h = size
        self._ctx = ctx = moderngl.create_standalone_context()
        self._surface = ctx.program(vertex_shader=_VERTEX, fragment_shader=_SURFACE)
        self._line = ctx.program(vertex_shader=_VERTEX, fragment_shader=_LINE)
        self._shade = ctx.program(vertex_shader=_FLAT, fragment_shader=_NOTHING)
        self._room = ctx.program(vertex_shader=_WALL, fragment_shader=_ROOM)
        self._hand = ctx.program(vertex_shader=_SQUARE, fragment_shader=_HAND)
        self._target = ctx.framebuffer(ctx.renderbuffer(size, samples=4), ctx.depth_renderbuffer(size, samples=4))
        self._flat = ctx.framebuffer(ctx.renderbuffer(size))
        self._shadows = ctx.depth_texture((_SHADE, _SHADE))
        self._shadows.compare_func = "<="
        self._dark = ctx.framebuffer(depth_attachment=self._shadows)
        self._window = HALF_UP * w / h, HALF_UP  # what the screen shows of the scene at its own depth, half of it
        corners = ctx.buffer(np.array((-1, -1, 1, -1, -1, 1, 1, 1), "f4").tobytes())
        self._wall = ctx.vertex_array(self._room, [(corners, "2f", "corner")])
        self._square = ctx.vertex_array(self._hand, [(corners, "2f", "corner")])
        lab = cv2.cvtColor(cv2.imread(str(_LAB)), cv2.COLOR_BGR2RGB)
        self._lab = ctx.texture(lab.shape[1::-1], 3, lab.tobytes())
        self._lab.build_mipmaps()
        back = (WORKSHOP_EYE_CM + _DEEP) / WORKSHOP_EYE_CM * _OVER
        share = max(self._window[0] / (lab.shape[1] / lab.shape[0]), self._window[1]) * back
        self._room["size"].value = share * lab.shape[1] / lab.shape[0], share, _DEEP
        self._hand["window"].value = self._window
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
        """Another model's parts, in place of those it had."""
        ctx = self._ctx
        for _, *drawn in self._parts:
            for array in drawn:
                array.release()
        self.parts, self._parts, self._points = parts, [], {}
        for part in parts:
            corners = Corners(part.vertices, part.triangles)
            skin, points = ctx.buffer(corners.at(part.vertices)), ctx.buffer(part.vertices.astype("f4").tobytes())
            self._points[part.name] = corners, skin, points
            edges = ctx.buffer(feature_edges(part.vertices, part.triangles).astype("i4").tobytes())
            self._parts.append((part, ctx.vertex_array(self._surface, [(skin, "3f 3f", "position", "normal")]),
                                ctx.vertex_array(self._line, [(points, "3f", "position")], index_buffer=edges),
                                ctx.vertex_array(self._shade, [(skin, "3f 12x", "position")])))

    def reshape(self, name, vertices):
        """Moves the points of a part that is loaded; there are as many as before."""
        corners, skin, points = self._points[name]
        skin.write(corners.at(vertices))
        points.write(vertices.astype("f4").tobytes())

    def draw(self, placed, lit, outlined=(), eye=STRAIGHT, clear=None, cut=None, whole=(), lamps=(), hands=(),
             bright=1.0, colours=()):
        """The parts in `placed`, {name: 4x4}, as a BGR picture. `lit`: {name: 0 to 1}, brighter while held.
        `outlined`: {name: 4x4}, places to put parts in, drawn in outline. `eye`: where it is seen from. The
        screen is a window at z = 0. `clear`: the one part to show clearly, the others faint, or None. `cut`: (a
        direction, how far), what is further along it is cut away, but for the parts `whole`; shells are solid then.
        `lamps`: (where, RGB) of what shines on the bench, three at most. `hands`: (its 21 points, whether it is
        pinched, how clearly it shows) of each hand. `bright`: how light the room is.
        `colours`: {name: RGB} of parts that are not their own colour now."""
        ctx = self._ctx
        matrices = {name: at.T.astype("f4").tobytes() for name, at in placed.items()}
        if cut is None:
            self._cast(matrices, clear)
        self._target.use()
        self._target.clear(0.0, 0.0, 0.0, 1.0, depth=1.0)
        through = self._through(eye).T.astype("f4").tobytes()
        for program in (self._surface, self._line, self._room):
            program["projection"].write(through)
            program["eye"].value = tuple(float(v) for v in eye)
        shining = [*lamps, *(((0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),) * _LAMPS][:_LAMPS]
        for program in (self._surface, self._room):
            program["lamps_at"].value = [tuple(map(float, at)) for at, _ in shining]
            program["lamps_colour"].value = [tuple(map(float, colour)) for _, colour in shining]
        self._line["cut"].value = self._surface["cut"].value = _WHOLE
        ctx.disable(moderngl.DEPTH_TEST | moderngl.BLEND)
        self._room["bright"].value = bright
        self._lab.use(0)
        self._wall.render(moderngl.TRIANGLE_STRIP)
        self._shadows.use(0)
        self._surface["shaded"].value = cut is None
        away = _WHOLE if cut is None else (*map(float, cut[0]), float(cut[1] - cut[0] @ eye))
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.blend_func = moderngl.ONE, moderngl.ONE
        for shells in (False, True):
            # The solid parts first, hiding what is behind them; then the shells, as light over them.
            self._target.depth_mask = not shells
            for part, surface, lines, _ in self._parts:
                faint = clear is not None and part.name != clear
                if (part.shell and cut is None or faint) != shells or part.name not in placed:
                    continue
                glow = lit.get(part.name, 0.0)
                for program in (self._surface, self._line):
                    program["model"].write(matrices[part.name])
                    program["cut"].value = _WHOLE if part.name in whole else away
                self._surface["lit"].value = glow
                self._surface["metal"].value = part.metal
                self._surface["glass"].value = shells
                (ctx.enable if shells else ctx.disable)(moderngl.BLEND)
                colour = colours[part.name] if part.name in colours else part.colour
                self._surface["colour"].value = colour
                self._surface["alpha"].value = 0.03 if faint else 0.16 if shells else 1.0
                ctx.polygon_offset = (1.0, 1.0)
                surface.render(moderngl.TRIANGLES)
                ctx.polygon_offset = (0.0, 0.0)
                ctx.enable(moderngl.BLEND)
                self._line["colour"].value = tuple(0.5 + 0.5 * c for c in colour)
                self._line["alpha"].value = 0.04 if faint else (0.16 if shells else 0.07) * (1 + 3 * min(glow, 1.0))
                lines.render(moderngl.LINES)
        self._line["cut"].value = _WHOLE
        self._line["colour"].value, self._line["alpha"].value = _EMPTY, 0.6 if len(outlined) == 1 else 0.3
        for part, _, lines, _ in self._parts:
            if part.name in outlined:
                self._line["model"].write(outlined[part.name].T.astype("f4").tobytes())
                lines.render(moderngl.LINES)
        ctx.disable(moderngl.DEPTH_TEST)
        ctx.blend_func = moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA
        for points, pinched, clearly in hands:
            self._light_hand(np.asarray(points, float), pinched, clearly, eye)
        self._target.depth_mask = True
        ctx.copy_framebuffer(self._flat, self._target)
        w, h = self.size
        picture = np.frombuffer(self._flat.read(components=3), np.uint8).reshape(h, w, 3)[::-1, :, ::-1]
        small = cv2.subtract(cv2.resize(picture, (w // 4, h // 4), interpolation=cv2.INTER_AREA), (120, 120, 120, 0))
        small = cv2.convertScaleAbs(cv2.GaussianBlur(small, (0, 0), 6), alpha=0.6)
        return cv2.add(picture, cv2.resize(small, (w, h)))

    def _cast(self, matrices, clear):
        """The shadows, as the lamp over the bench sees what is solid."""
        self._dark.use()
        self._dark.clear(depth=1.0)
        self._ctx.enable(moderngl.DEPTH_TEST)
        for part, *_, dark in self._parts:
            if part.name in matrices and not part.shell and clear in (None, part.name):
                self._shade["model"].write(matrices[part.name])
                dark.render(moderngl.TRIANGLES)

    def _light_hand(self, points, pinched, clearly, eye):
        """A hand made of light, from its 21 points in the scene."""
        size = np.linalg.norm(points[9] - points[0]) / 9.0  # against a real hand's palm
        arm = points[0] - points[9]
        arm = points[0] + arm / max(np.linalg.norm(arm), 1e-6) * 9.0 * size
        ends = [(*points[a], thick * size, *points[b], thick * size * 0.94) for a, b, thick in _BONES]
        ends.append((*points[0], 1.5 * size, *arm, 1.9 * size))
        ends = np.array(ends)
        away = np.linalg.norm(np.vstack((points, arm)) - eye, axis=1)
        seen = [self.place(point, eye) for point in (*points, arm)]
        if None in seen:
            return
        w, h = self.size
        seen, margin = np.array(seen), 3.2 * size
        low, high = seen[:, :2] - margin * seen[:, 2:], seen[:, :2] + margin * seen[:, 2:]
        left, top = np.clip(low.min(0) / (w, h), 0, 1) * 2 - 1
        right, down = np.clip(high.max(0) / (w, h), 0, 1) * 2 - 1
        if left >= right or top >= down:
            return
        hand = self._hand
        hand["part"].value = left, -down, right, -top
        hand["eye"].value = tuple(map(float, eye))
        hand["from"].write(ends[:, :4].astype("f4").tobytes())
        hand["to"].write(ends[:, 4:].astype("f4").tobytes())
        hand["soft"].value = 1.1 * size
        hand["far"].value = away.min() - 3 * size, away.max() + 3 * size
        hand["colour"].value, hand["alpha"].value = (0.24, 0.56, 0.92), clearly
        hand["tips"].value, hand["pinched"].value = tuple((points[4] + points[8]) / 2), float(pinched)
        self._square.render(moderngl.TRIANGLE_STRIP)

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
