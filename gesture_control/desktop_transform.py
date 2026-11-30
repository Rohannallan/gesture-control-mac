"""Select the foreground app's V3 gesture output and keep it fixed during the gesture."""

import objc
from AppKit import NSWorkspace

from gesture_control.dual_pinch import ClipTransform
from gesture_control.edits import EDITS_BUNDLE_ID
from gesture_control.output import TrackpadOutput


class DesktopTransforms:
    def __init__(self, edits):
        self._edits = edits
        self._trackpad = TrackpadOutput()
        self._active = None

    def target(self):
        with objc.autorelease_pool():
            app = NSWorkspace.sharedWorkspace().frontmostApplication()
            if app is None:
                return None
            pid, bundle = app.processIdentifier(), app.bundleIdentifier()
        if bundle == EDITS_BUNDLE_ID:
            token = self._edits.token
            return (pid, token) if token is not None else None
        return (pid, None)

    def ready(self, target):
        return target is not None and (self._active is None or self._active == target)

    def send(self, command, target=None):
        if command.phase == "begin":
            self._active = target
        if self._active is None:
            return
        pid, edits_token = self._active
        if command.phase == "end" and target != self._active:
            command = ClipTransform("cancel")
        if edits_token is None:
            self._trackpad.send(command, pid)
        else:
            self._edits.send(command, edits_token)
        if command.phase in ("end", "cancel"):
            self._active = None
