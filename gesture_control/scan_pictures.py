"""The body scan's chosen pictures, kept on the Mac only until the scan is done (docs/identity/SCAN_SOP.md,
§8; owner, 8 December 2026: "we only need the frames until the body scan is done and the 3d model in
medical layer is updated").

While a scan runs it keeps the picture each size settled on, one per size and pass, in one folder:
for the per-size checks and for testing tools that need pictures. They are never sent anywhere and
never written into the recording or the Family note. The folder is deleted when the scan is saved
(its sizes in the profile, which the measured figure is drawn from), discarded or stopped; one left
by a scan that crashed is deleted at the next start.

Writing a picture is off the camera loop: the loop hands it over and goes on.
"""

import shutil
import threading
from datetime import datetime
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parent.parent / "recordings" / "scan-pictures"


def clear(root=ROOT):
    """Delete every scan's pictures: left by a scan that ended without its clean-up."""
    shutil.rmtree(root, ignore_errors=True)


class ScanPictures:
    """One scan's folder of pictures."""

    def __init__(self, root=ROOT):
        self.folder = Path(root) / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        self._lock = threading.Lock()
        self._gone = False

    def keep(self, name, frame):
        """Write `frame` as `name`.jpg, off the camera loop. Nothing once the folder is deleted."""
        picture = frame.copy()

        def write():
            with self._lock:
                if self._gone:
                    return
                self.folder.mkdir(parents=True, exist_ok=True)
                cv2.imwrite(str(self.folder / f"{name.replace(' ', '-')}.jpg"), picture)

        threading.Thread(target=write, name="scan-picture", daemon=True).start()

    def kept(self):
        """The pictures written so far."""
        with self._lock:
            return sorted(self.folder.glob("*.jpg")) if self.folder.exists() else []

    def delete(self):
        """Delete the folder; later pictures are not written."""
        with self._lock:
            self._gone = True
            shutil.rmtree(self.folder, ignore_errors=True)
