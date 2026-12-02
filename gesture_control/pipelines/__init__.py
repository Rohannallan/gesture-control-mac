"""Wake while Ruby's Terminal is closed.

Commands are recognized by Vosk inside the Terminal. `pump` remains so older
call sites do nothing: wake does not need a Cocoa run loop.
"""

from gesture_control.hearing import Hearing


def pump(seconds=0.05):
    del seconds


def current():
    return Hearing()


def describe():
    return (
        "Commands use the local Vosk model.\n"
        "Wake, while her Terminal is closed: openWakeWord.\n"
        "A known sentence runs. Anything else goes to the dialogue model."
    )
