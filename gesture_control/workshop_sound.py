"""What the workshop sounds like: a part taken, a part going home, one that is stuck, a build done, and the engine.

Every sound is worked out here; there are no files. The engine is heard firing as its crank goes round. It is kept
quiet and low, so that Ruby's hearing does not take it for speech. Without a loudspeaker all goes on in silence.
"""

import threading

import numpy as np

from gesture_control.config import SOUND_BUZZER, SOUND_ENGINE, SOUND_LEVEL

RATE = 24000
_BUZZ = 2300  # Hz, as a small buzzer
_FIRING_DEG = 180  # a four-cylinder four-stroke engine fires every half turn


def _ring(notes, seconds, knock=0.0):
    """Struck metal: (pitch, how loud, how fast it dies away) for each note, and some noise at the start."""
    t = np.arange(int(RATE * seconds)) / RATE
    wave = sum(loud * np.sin(2 * np.pi * pitch * t) * np.exp(-dies * t) for pitch, loud, dies in notes)
    noise = np.random.default_rng(1).normal(size=len(t)) * np.exp(-260 * t) * knock
    return ((wave + noise) * np.minimum(1.0, t * 800)).astype(np.float32)


_STEP = int(0.06 * RATE)
_HOME = _ring([(1850, 0.5, 60), (3120, 0.3, 80)], 0.2, 0.5)
SOUNDS = {
    "taken": _ring([(1250, 0.3, 130), (2100, 0.15, 150)], 0.07, 0.4),
    "home": np.concatenate([0.5 * _HOME[:_STEP], _HOME]),  # it slides, and seats
    "burnt": _ring([(1500, 0.25, 110), (2600, 0.2, 140)], 0.09, 1.0),
    "stuck": _ring([(900, 0.4, 110), (1330, 0.25, 130)], 0.08, 0.5),
    "done": np.concatenate([_ring([(pitch, 0.4, 7), (2 * pitch, 0.12, 10)], 0.16) for pitch in (523, 659, 784)]
                           + [_ring([(1047, 0.5, 4), (2093, 0.12, 7)], 0.9)]),
}
_THUMP = _ring([(80, 0.6, 40), (900, 0.12, 120)], 0.12, 0.4)  # a small loudspeaker has no 80 Hz


class Mixer:
    """Adds up what is to be heard, a block at a time. `speed`: degrees of crank a second."""

    def __init__(self):
        self.on, self.speed, self.buzzing = True, 0.0, False
        self._lock, self._playing, self._crank, self._beep = threading.Lock(), [], 0.0, 0

    def play(self, name):
        with self._lock:
            self._playing.append([SOUNDS[name] * SOUND_LEVEL, 0])

    def block(self, frames):
        with self._lock:
            turned = abs(self.speed) * frames / RATE
            if turned and self.on:
                fires = np.arange(np.floor(self._crank / _FIRING_DEG) + 1,
                                  np.floor((self._crank + turned) / _FIRING_DEG) + 1) * _FIRING_DEG
                for at in fires:
                    self._playing.append([_THUMP * SOUND_ENGINE, -int((at - self._crank) / turned * frames)])
            self._crank = (self._crank + turned) % 720
            out, going = np.zeros(frames, np.float32), []
            for sound in self._playing:
                wave, at = sound  # below 0: so many samples until it begins
                into = max(-at, 0)
                piece = wave[max(at, 0):max(at + frames, 0)][:frames - into]
                out[into:into + len(piece)] += piece
                sound[1] = at + frames
                if sound[1] < len(wave):
                    going.append(sound)
            self._playing = going
            if self.buzzing:
                at = np.arange(self._beep, self._beep + frames) % RATE
                out += (SOUND_BUZZER * np.sign(np.sin(2 * np.pi * _BUZZ * at / RATE))).astype(np.float32)
                self._beep = (self._beep + frames) % RATE
        return np.tanh(out) if self.on else np.zeros(frames, np.float32)


class Sounds:
    """Notices what happened on the bench since the last picture, and lets it be heard."""

    def __init__(self, mixer):
        self.mixer = mixer
        self._shop, self._held, self._out, self._stuck, self._building = None, set(), set(), None, False
        self._gone = set()  # what has burnt out on the electronics bench

    def step(self, bench):
        shop = bench.workshop
        held, out, stuck = set(shop.held_parts()), shop.out(), shop.stuck
        building = bench.build is not None
        if shop is self._shop and building == self._building:
            if held - self._held:
                self.mixer.play("taken")
            if getattr(shop, "gone", {}).keys() - self._gone:
                self.mixer.play("burnt")
            if self._out - out:
                self.mixer.play("home")
            if stuck is not None and stuck != self._stuck:
                self.mixer.play("stuck")
        elif shop is self._shop and self._building and not out:  # the last part went in
            self.mixer.play("done")
        self._shop, self._held, self._out, self._stuck, self._building = shop, held, out, stuck, building
        self._gone = set(getattr(shop, "gone", ()))
        self.mixer.on = bench.sound
        self.mixer.buzzing = getattr(shop, "buzzing", False)
        self.mixer.speed = shop.speed if bench.name == "engine" else 0.0


def open_stream(mixer):
    """A running output stream for it, or None when there is no loudspeaker."""
    import sounddevice

    def fill(out, frames, _time, _status):
        out[:, 0] = mixer.block(frames)

    try:
        stream = sounddevice.OutputStream(samplerate=RATE, channels=1, dtype="float32", callback=fill)
        stream.start()
    except sounddevice.PortAudioError as error:
        print(f"The workshop is silent: {error}", flush=True)
        return None
    return stream
