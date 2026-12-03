"""Wake while Ruby's Terminal is closed. Commands are recognized by Vosk inside the Terminal."""

from gesture_control.hearing import Hearing


def current():
    return Hearing()


def describe():
    return (
        "Commands use the local Vosk model.\n"
        "Wake, while her Terminal is closed: openWakeWord.\n"
        "A known sentence runs. Anything else goes to the dialogue model."
    )
