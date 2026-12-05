"""The HUD's layers: their names, the presets, which are showing, and the words that switch them.

Kept apart from hud.py so Ruby can read layer requests without loading OpenCV. A layer
changes only what the preview draws, never what the pipeline does, so a request is carried
out at once, with no "Do you want me to ...?" (owner, 5 December 2026).

A request travels as a short argument: "show:face", "hide:hands", "preset:minimal",
"show:all" or "hide:all".
"""

import threading

LAYERS = ("hands", "face", "profile", "body", "network", "telemetry", "chrome", "surveillance", "particles", "ascii",
          "skeleton3d", "face3d", "hands3d", "mannequin", "depth3d")
PRESETS = (
    ("standard", frozenset({"hands", "face", "profile"})),
    ("minimal", frozenset({"hands"})),
    ("demo", frozenset({"hands", "face", "profile", "body", "network", "chrome"})),
    ("scan", frozenset({"face", "profile", "body", "telemetry", "chrome", "surveillance"})),
    ("hologram", frozenset({"particles", "hands", "network", "chrome"})),
    ("model", frozenset({"hands", "face", "depth3d", "face3d", "hands3d", "mannequin", "chrome"})),
    ("clear", frozenset()),
)
# Layers drawn from the pose model. While one shows, the body is tracked in gesture control too.
BODY_LAYERS = frozenset({"body", "particles", "ascii", "skeleton3d", "depth3d"})  # the scan: the pose's outline

# What he may call each layer. Names are matched whole, after "the", "my" and "me" are dropped.
NAMES = {
    "hands": ("hands", "hand", "hand mesh", "hand tracking", "hand wireframe", "hand layer"),
    "face": ("face", "face mesh", "face points", "face dots", "face tracking", "face layer"),
    "profile": ("profile", "profile card", "name card", "id card", "names", "identification", "profile layer"),
    "body": ("body", "skeleton", "body skeleton", "exoskeleton", "body tracking", "pose", "body layer"),
    "network": ("network", "network lines", "connections", "links", "nodes", "network layer"),
    "telemetry": ("telemetry", "numbers", "stats", "statistics", "readings", "metrics", "telemetry layer"),
    "chrome": ("chrome", "grid", "rulers", "gauges", "hud frame", "chrome layer"),
    "surveillance": ("surveillance", "surveillance look", "grain", "camera grain", "cctv", "cctv look",
                     "night vision", "surveillance layer"),
    "particles": ("particles", "particle", "particle body", "data body", "dots", "particle layer"),
    "ascii": ("ascii", "ascii art", "ascii body", "text body", "characters", "letters", "ascii layer"),
    # Whisper writes "3D" as "3d" or "three d".
    "skeleton3d": tuple(f"{prefix}{word}" for prefix in ("3d ", "three d ") for word in ("skeleton", "body", "view",
                                                                                         "model"))
    + ("skeleton in 3d", "body in 3d", "skeleton in three d", "body in three d", "3d", "three d"),
    "face3d": ("3d face", "three d face", "face in 3d", "face in three d"),
    "hands3d": ("3d hands", "three d hands", "hands in 3d", "hands in three d", "3d hand", "three d hand"),
    "depth3d": ("3d scan", "three d scan", "3d you", "three d you", "depth", "depth scan", "3d version",
                "three d version"),
    "mannequin": ("mannequin", "body shape", "3d shape", "three d shape", "my shape", "measured body"),
}
_SHOW = ("show", "display", "turn on", "enable", "bring up", "put up", "switch on")
_HIDE = ("hide", "turn off", "disable", "remove", "take off", "take down", "switch off", "get rid of")
_PRESET_WORDS = ("view", "mode", "preset", "layout", "display")
_ALL = ("everything", "all layers", "all the layers", "all")
_CLEAR = ("clear the screen", "clean screen", "clean the screen", "clear screen")
_FILLER = {"the", "my", "me", "a", "your"}


def layer_request(phrase):
    """The layer request in a spoken phrase, as an argument, or None when it is not one."""
    words = " ".join(word for word in phrase.split() if word not in _FILLER)
    if words in _CLEAR:
        return "hide:all"
    for verbs, action in ((_SHOW, "show"), (_HIDE, "hide")):
        for verb in verbs:
            if words.startswith(verb + " "):
                target = _target(words[len(verb) + 1:])
                if target is not None:
                    return f"{action}:{target}"
    for suffix, action in ((" on", "show"), (" off", "hide")):
        if words.endswith(suffix):
            target = _target(words[:-len(suffix)])
            if target is not None and target != "all":
                return f"{action}:{target}"
    preset = words.removeprefix("switch to ").removeprefix("go to ").removeprefix("go ")
    for name, _ in PRESETS:
        if preset == name or any(preset == f"{name} {word}" for word in _PRESET_WORDS):
            return f"preset:{name}"
    for word in _PRESET_WORDS:  # "surveillance mode": a layer named as a view shows it
        target = _target(preset.removesuffix(f" {word}")) if preset.endswith(f" {word}") else None
        if target is not None and target != "all":
            return f"show:{target}"
    return None


def _target(words):
    if words in _ALL:
        return "all"
    for name, spoken in NAMES.items():
        if words in spoken:
            return name
    return None


def model_labels():
    """The labels Ruby's conversation model may choose to change the display."""
    return (*(f"{verb}_{name.upper()}" for verb in ("SHOW", "HIDE") for name in (*LAYERS, "all")),
            *(f"PRESET_{name.upper()}" for name, _ in PRESETS))


def label_request(label):
    """A model label as a request argument, or None when the label is not about the display."""
    verb, _, target = label.partition("_")
    if verb not in ("SHOW", "HIDE", "PRESET") or label not in model_labels():
        return None
    return f"{verb.lower()}:{target.lower()}"


_TITLES = {"skeleton3d": "3D skeleton", "face3d": "3D face", "hands3d": "3D hands", "depth3d": "3D scan"}


def title(name):
    """A layer's name as said and shown."""
    return _TITLES.get(name, name)


def describe(argument):
    """What a request does, in a few words, for Ruby to say after it is done."""
    action, _, target = argument.partition(":")
    if action == "preset":
        return "Nothing extra on screen, sir." if target == "clear" else f"{target.capitalize()} view, sir."
    if target == "all":
        return "Everything is on screen, sir." if action == "show" else "Nothing extra on screen, sir."
    words = title(target)
    return f"{words[0].upper()}{words[1:]} {'on' if action == 'show' else 'off'}, sir."


class Layers:
    """Which layers are showing. Keys switch them on the preview thread; Ruby, from the processing thread."""

    def __init__(self, on=PRESETS[0][1]):
        self._lock = threading.Lock()
        self._on = set(on)
        self._preset = 0

    def shown(self):
        with self._lock:
            return frozenset(self._on)

    def toggle(self, name):
        with self._lock:
            self._on ^= {name}
            return name in self._on

    def preset(self, name):
        with self._lock:
            self._preset = next(i for i, (preset, _) in enumerate(PRESETS) if preset == name)
            self._on = set(PRESETS[self._preset][1])

    def cycle(self):
        """Move to the next preset; returns its name."""
        with self._lock:
            self._preset = (self._preset + 1) % len(PRESETS)
            name, on = PRESETS[self._preset]
            self._on = set(on)
            return name

    def apply(self, argument):
        """Carry out a request (see the module notes). False when it changed nothing."""
        action, _, target = argument.partition(":")
        with self._lock:
            before = set(self._on)
            if action == "preset":
                self._preset = next(i for i, (preset, _) in enumerate(PRESETS) if preset == target)
                self._on = set(PRESETS[self._preset][1])
            elif target == "all":
                self._on = set(LAYERS) if action == "show" else set()
            elif action == "show":
                self._on.add(target)
            else:
                self._on.discard(target)
            return self._on != before

    @property
    def preset_name(self):
        with self._lock:
            name, on = PRESETS[self._preset]
            return name if self._on == on else "custom"
