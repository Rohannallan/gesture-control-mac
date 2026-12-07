"""Who is speaking, by voice (owner, 7 December 2026: face, body and now voice).

Local only, like the face. A voiceprint is 256 numbers from WeSpeaker's ResNet34-LM model
(trained on VoxCeleb2, CC BY 4.0, https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM),
computed from one sentence Ruby already heard. No audio is kept. Voiceprints live in the macOS
login Keychain, only for people who asked Ruby to learn their voice, and are deleted when they ask.

Each sentence is checked on Ruby's hearing thread, beside Whisper, so it adds no wait. A check
says named, unknown or uncertain, with its score; it is never a guess. Like the face, it says who
is speaking. It is not a password: on its own it unlocks nothing.

The features are Kaldi's 80 log-mel filterbanks (25 ms frames every 10 ms, Hamming window), with
the mean over the sentence taken away, as WeSpeaker computes them. They are written here in
numpy, so no audio package is needed; tests/test_voice_id.py checks them against Kaldi's numbers.
"""

import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from gesture_control.config import (
    VOICE_ENROL_MIN_S, VOICE_ENROL_SENTENCES, VOICE_ENROL_TIMEOUT_S, VOICE_LOOKS, VOICE_MATCH_COSINE, VOICE_MIN_S, VOICE_UNKNOWN_COSINE,
)
from gesture_control.face_id import KeychainFaces, best_match

MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / "voice_wespeaker_resnet34_lm.onnx"
KEYCHAIN_SERVICE = "GestureLayer Voices"
RATE = 16000
WIDTH = 256

_FRAME = 400  # 25 ms
_SHIFT = 160  # 10 ms
_FFT = 512
_MELS = 80
_PREEMPHASIS = 0.97
_LOW_HZ = 20.0


@dataclass(frozen=True)
class VoiceCheck:
    """One sentence's speaker, as far as Ruby can tell.

    state: named (an enrolled voice, at or above VOICE_MATCH_COSINE), unknown (below
    VOICE_UNKNOWN_COSINE for everyone enrolled), uncertain (between the two, or a sentence
    shorter than VOICE_MIN_S). score: cosine similarity to the closest enrolled voiceprint.
    """

    state: str
    name: str | None = None
    score: float | None = None
    seconds: float = 0.0

    def words(self):
        """For the controller state Ruby's model reads."""
        if self.state == "named":
            return f"{self.name}, by voice"
        if self.state == "unknown":
            return "a voice Ruby does not know"
        return "not sure who is speaking"

    def line(self):
        """For her Terminal."""
        score = "" if self.score is None else f" {self.score:.2f}"
        return f"Voice: {self.name or self.state}{score} ({self.seconds:.1f} s)"


def fbank(pcm):
    """Kaldi log-mel filterbanks of 16 kHz int16 audio, mean-normalised: (frames, 80) float32."""
    wave = np.asarray(pcm, dtype=np.float64)  # int16 scale, as WeSpeaker reads a wav
    if len(wave) < _FRAME:
        return np.zeros((0, _MELS), np.float32)
    count = 1 + (len(wave) - _FRAME) // _SHIFT
    index = np.arange(_FRAME)[None, :] + _SHIFT * np.arange(count)[:, None]
    frames = wave[index]
    frames = frames - frames.mean(axis=1, keepdims=True)
    frames[:, 1:] -= _PREEMPHASIS * frames[:, :-1].copy()
    frames[:, 0] -= _PREEMPHASIS * frames[:, 0]
    frames *= _hamming()
    power = np.abs(np.fft.rfft(frames, n=_FFT)) ** 2
    energies = power[:, :_FFT // 2] @ _mel_banks().T
    feats = np.log(np.maximum(energies, np.finfo(np.float32).eps))
    return (feats - feats.mean(axis=0, keepdims=True)).astype(np.float32)


def _hamming():
    n = np.arange(_FRAME)
    return 0.54 - 0.46 * np.cos(2 * np.pi * n / (_FRAME - 1))


def _mel(hz):
    return 1127.0 * np.log(1.0 + hz / 700.0)


def _mel_banks():
    """Kaldi's triangular mel filters over the first 256 FFT bins (the Nyquist bin is left out)."""
    low, high = _mel(_LOW_HZ), _mel(RATE / 2)
    delta = (high - low) / (_MELS + 1)
    bins = _mel(np.arange(_FFT // 2) * RATE / _FFT)
    banks = np.zeros((_MELS, _FFT // 2))
    for band in range(_MELS):
        left, centre, right = low + band * delta, low + (band + 1) * delta, low + (band + 2) * delta
        rising = (bins > left) & (bins <= centre)
        falling = (bins > centre) & (bins < right)
        banks[band, rising] = (bins[rising] - left) / (centre - left)
        banks[band, falling] = (right - bins[falling]) / (right - centre)
    return banks


class Voiceprints:
    """The speaker model, loaded once when Ruby starts listening. `read` is thread-safe."""

    def __init__(self, path=MODEL_PATH):
        import onnxruntime  # in .venv already, for the wake word

        self._session = onnxruntime.InferenceSession(str(path), providers=["CPUExecutionProvider"])
        self._input = self._session.get_inputs()[0].name
        self._lock = threading.Lock()

    def read(self, pcm):
        """(voiceprint of unit length, seconds of audio), or (None, seconds) for too little audio."""
        samples = np.frombuffer(pcm, np.int16) if isinstance(pcm, (bytes, bytearray)) else np.asarray(pcm)
        seconds = len(samples) / RATE
        feats = fbank(samples)
        if len(feats) < 50:  # half a second of frames
            return None, seconds
        with self._lock:
            embedding = self._session.run(None, {self._input: feats[None]})[0][0]
        return embedding / np.linalg.norm(embedding), seconds


def check(voiceprint, seconds, enrolled):
    """Who spoke, from one sentence's voiceprint and the enrolled {name: voiceprints}."""
    if voiceprint is None or seconds < VOICE_MIN_S:
        return VoiceCheck("uncertain", seconds=seconds)
    name, score = best_match(voiceprint, enrolled)
    if score is None:
        return VoiceCheck("uncertain", seconds=seconds)
    if score >= VOICE_MATCH_COSINE:
        return VoiceCheck("named", name, score, seconds)
    if score < VOICE_UNKNOWN_COSINE:
        return VoiceCheck("unknown", None, score, seconds)
    return VoiceCheck("uncertain", None, score, seconds)


class VoiceEnrolment:
    """The sentences of one "learn my voice": each long enough is kept, up to VOICE_ENROL_SENTENCES."""

    def __init__(self, name, started):
        self.name = name
        self.until = started + VOICE_ENROL_TIMEOUT_S
        self.prints = []

    def add(self, voiceprint, seconds):
        """True once enough sentences were heard."""
        if voiceprint is not None and seconds >= VOICE_ENROL_MIN_S:
            self.prints.append(voiceprint)
        return len(self.prints) >= VOICE_ENROL_SENTENCES


def keychain_voices():
    """Voiceprints in the login Keychain, kept the way faceprints are: one item per "learn my voice"."""
    return KeychainFaces(KEYCHAIN_SERVICE, width=WIDTH, looks=VOICE_LOOKS)
