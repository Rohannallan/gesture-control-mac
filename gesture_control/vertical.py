"""The three verticals Ruby can run.

Control is today's gesture session. Medical is the lab: the camera stays on and the
cursor stays still. Combined runs both, with gestures in front and the medical path beside them.
"""

from dataclasses import dataclass
from enum import Enum


class Vertical(Enum):
    CONTROL = "control"
    MEDICAL = "medical"
    COMBINED = "combined"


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
