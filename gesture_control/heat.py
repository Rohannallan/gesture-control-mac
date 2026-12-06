"""How warm and busy the Mac is, in Ruby's words (owner, 6 December 2026: "check the heating
status on my Mac because I am using both cameras... can Ruby answer these questions for me?").

Read on the Mac, never sent anywhere: macOS's own heat level (the thermal state apps are told to
slow down by: nominal, fair, serious, critical), how much of the processor GestureLayer and the
Mac as a whole use, and whether it is on power. The MacBook Air has no fan: at "serious" macOS
slows the processor, and the cursor would be the first thing to feel it.
"""

import os
import re
import subprocess

LEVELS = ("nominal", "fair", "serious", "critical")
_SAID = {
    "nominal": "Your Mac is cool",
    "fair": "Your Mac is warm but fine",
    "serious": "Your Mac is hot, and macOS is slowing it down to cool it",
    "critical": "Your Mac is very hot, and macOS is slowing it down hard",
}


def thermal():
    """macOS's heat level, one of LEVELS, or None when it cannot be read."""
    try:
        from Foundation import NSProcessInfo
    except ImportError:
        return None
    state = NSProcessInfo.processInfo().thermalState()
    return LEVELS[state] if 0 <= state < len(LEVELS) else None


def gesture_cores(table=None):
    """Processor cores GestureLayer's camera process uses now (100% of one core is 1.0), or None
    when it is not running. `table`: `ps -Ao pcpu,command` output, read when not given."""
    if table is None:
        try:
            table = subprocess.run(["ps", "-Ao", "pcpu,command"], capture_output=True, text=True, timeout=3).stdout
        except (OSError, subprocess.TimeoutExpired):
            return None
    used = [float(line.split(None, 1)[0]) for line in table.splitlines()[1:]
            if re.search(r"-m gesture_control(?:\s|$)", line)]
    return round(sum(used) / 100, 1) if used else None


def power(text=None):
    """(plugged in, battery percent or None, charging), or None. `text`: `pmset -g batt` output."""
    if text is None:
        try:
            text = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=3).stdout
        except (OSError, subprocess.TimeoutExpired):
            return None
    if "Power" not in text:
        return None
    percent = re.search(r"(\d+)%", text)
    return ("AC Power" in text, int(percent[1]) if percent else None,
            "; charging" in text or "charged" in text)


def words(level, cores, plugged, cameras=None, total_cores=None):
    """Ruby's answer. `cameras`: the controller's camera facts (who has gesture control, which watches)."""
    total_cores = total_cores or os.cpu_count()
    if level is None:
        parts = ["I can't read your Mac's heat level right now."]
    else:
        parts = [f"{_SAID[level]}: macOS rates it {level}, {LEVELS.index(level) + 1} of 4."]
    if cores is not None:
        both = cameras is not None and cameras.get("watching")
        parts.append(f"GestureLayer is using about {cores:g} of {total_cores} cores"
                     + (", with both cameras on." if both else "."))
    if plugged is not None:
        on_power, percent, charging = plugged
        battery = f" at {percent}%" if percent is not None else ""
        parts.append(("It's plugged in" + (" and charging" if charging else "") if on_power
                      else "It's on battery") + battery + ".")
    if level in ("serious", "critical"):
        parts.append("The cursor may feel slower. Using one camera would cool it down"
                     + (", and the Mac's camera for gesture control runs at 30 frames instead of 60."
                        if cameras is not None and cameras.get("gesture_control") == "kreo" else "."))
    return " ".join(parts)


def report(cameras=None):
    """Read everything now and say it."""
    return words(thermal(), gesture_cores(), power(), cameras)
