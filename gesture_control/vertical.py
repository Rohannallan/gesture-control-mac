"""The five verticals Ruby can run.

Control is today's gesture session. Medical is the production medical layer: the camera stays on
and the cursor stays still. Combined runs both, with gestures in front and the medical layer
beside them. Lab is the medical sandbox: the same medical engine, with alerts that never leave
the Mac, and the cursor still. Workshop is the 3D workshop (workshop.py), a program of its own in
which the hands hold a model, not the cursor.
"""

from dataclasses import dataclass
from enum import Enum


class Vertical(Enum):
    CONTROL = "control"
    MEDICAL = "medical"
    COMBINED = "combined"
    LAB = "lab"
    WORKSHOP = "workshop"


# The verticals that keep the cursor still.
CURSOR_STILL = frozenset({Vertical.MEDICAL, Vertical.LAB})
# The verticals that run the medical engine.
WATCHING = frozenset({Vertical.MEDICAL, Vertical.COMBINED, Vertical.LAB})


@dataclass(frozen=True)
class SessionLaunch:
    """What Ruby asked to open, before the camera starts."""

    vertical: Vertical
    two_hand: bool


def parse_vertical(name):
    try:
        return Vertical(name)
    except ValueError:
        raise ValueError(f"unknown vertical {name!r}") from None
