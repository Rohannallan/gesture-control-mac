"""The per-frame path from hand landmarks to input commands.

Live control and replay both run frames through this one class, so a recording is
judged by exactly the code that drives the real cursor.
"""

from gesture_control.gestures import GestureRecognizer
from gesture_control.interaction import InteractionController
from gesture_control.tracking import PointerTracker


class Pipeline:
    def __init__(self, display):
        self.recognizer = GestureRecognizer()
        self.pointer = PointerTracker()
        self.controller = InteractionController(display)

    def step(self, hand, width, height, now):
        """Advance one frame. `hand` is a HandFrame, or None when no hand was found.

        Returns (facts, commands).
        """
        held = self.controller.dragging  # a drag gets tolerance for blur; a click does not
        if hand is None:
            facts = self.recognizer.hand_lost(now, held)
            commands = self.controller.hand_lost(facts)
            if not (facts.scrolling or facts.pinched):  # otherwise a brief dropout mid-scroll or mid-drag
                self.pointer.reset()
            return facts, commands
        facts = self.recognizer.update(hand.image, width, height, now, held)
        pos = self.pointer.update(hand.image, facts.fingertip_steers, now)
        commands, restart_smoothing = self.controller.update(facts, pos, now)
        if restart_smoothing:
            self.pointer.restart_smoothing()
        return facts, commands

    def toggle(self, name):
        """Flip "control", "clicking" or "drag". Returns the commands that makes necessary."""
        return getattr(self.controller, f"toggle_{name}")()

    def shutdown(self):
        return self.controller.shutdown()
