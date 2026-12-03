"""Wake while Ruby's Terminal is closed. Whisper hears inside the Terminal."""

from gesture_control.hearing import Hearing


def current():
    return Hearing()


def describe():
    return (
        "Commands: Whisper large-v3-turbo behind Silero VAD.\n"
        "Wake, while her Terminal is closed: openWakeWord, checked by Whisper.\n"
        "A known sentence runs. Anything else goes to the dialogue model."
    )
