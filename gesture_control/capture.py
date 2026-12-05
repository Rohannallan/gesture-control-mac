"""Camera capture: a camera chosen by name, through macOS's AVFoundation, and always the newest frame.

AVFoundation is macOS's own camera framework. GestureLayer reads it directly (through PyObjC)
rather than through OpenCV, because OpenCV can only number cameras, and its numbers change
when a camera is plugged in. A camera that is not connected is reported, never replaced by
another one.
"""

import threading
import time

import AVFoundation as AV
import CoreMedia as CM
import dispatch
import numpy as np
import objc
import Quartz

import cv2

from gesture_control.config import CAMERA_FIRST_FRAME_S, CAMERA_POLL_S, CAMERAS, DEFAULT_CAMERA

_AUTHORIZED, _NOT_DETERMINED = AV.AVAuthorizationStatusAuthorized, AV.AVAuthorizationStatusNotDetermined
PERMISSION_HINT = ("Grant Camera permission to your terminal app\n"
                   "in System Settings > Privacy & Security > Camera, then retry.")


def light(frame):
    """(brightness, contrast) of a BGR frame, 0 to 1, from every 8th pixel each way: 0.09 ms."""
    grey = cv2.cvtColor(frame[::8, ::8], cv2.COLOR_BGR2GRAY)
    mean, deviation = cv2.meanStdDev(grey)
    return round(float(mean[0][0]) / 255, 4), round(float(deviation[0][0]) / 255, 4)


class CameraUnavailable(RuntimeError):
    """The camera could not be opened: not connected, no permission, or no such size and rate."""


def connected():
    """The cameras macOS offers now: the Mac's own first, then any USB camera, as AVCaptureDevices."""
    session = AV.AVCaptureDeviceDiscoverySession.discoverySessionWithDeviceTypes_mediaType_position_(
        [AV.AVCaptureDeviceTypeBuiltInWideAngleCamera, AV.AVCaptureDeviceTypeExternal],
        AV.AVMediaTypeVideo, AV.AVCaptureDevicePositionUnspecified)
    return sorted(session.devices(), key=lambda device: device.deviceType() != AV.AVCaptureDeviceTypeBuiltInWideAngleCamera)


def find(choice, devices):
    """The device among `devices` that CAMERAS[choice] means, or None."""
    match = CAMERAS[choice][0]
    for device in devices:
        if match is None and device.deviceType() == AV.AVCaptureDeviceTypeBuiltInWideAngleCamera:
            return device
        if match is not None and device.localizedName().casefold().startswith(match.casefold()):
            return device
    return None


def which(devices):
    """{choice: macOS name} for the known cameras among `devices`."""
    return {choice: device.localizedName() for choice in CAMERAS if (device := find(choice, devices)) is not None}


def present():
    """The known cameras connected now, by choice: {"mac", "kreo"}."""
    return set(which(connected()))


def mode(device, width, height, fps):
    """(format, frame duration) giving exactly width x height at fps, or None."""
    for candidate in device.formats():
        size = CM.CMVideoFormatDescriptionGetDimensions(candidate.formatDescription())
        if (size.width, size.height) != (width, height):
            continue
        for rate in candidate.videoSupportedFrameRateRanges():
            if rate.minFrameRate() - 0.5 <= fps <= rate.maxFrameRate() + 0.5:
                fixed = rate.maxFrameRate() - rate.minFrameRate() < 0.5
                return candidate, rate.minFrameDuration() if fixed else CM.CMTimeMake(1, fps)
    return None


def _permitted():
    """True when this app may use cameras. Asks macOS the first time."""
    status = AV.AVCaptureDevice.authorizationStatusForMediaType_(AV.AVMediaTypeVideo)
    if status == _NOT_DETERMINED:
        answered, granted = threading.Event(), []
        AV.AVCaptureDevice.requestAccessForMediaType_completionHandler_(
            AV.AVMediaTypeVideo, lambda ok: (granted.append(ok), answered.set()))
        answered.wait(60.0)
        return bool(granted and granted[0])
    return status == _AUTHORIZED


class _Frames(AV.NSObject):
    """AVFoundation's frame delegate. It hands each frame, as a BGR array, to its Camera."""

    def initWithCamera_(self, camera):
        self = objc.super(_Frames, self).init()
        if self is not None:
            self.camera = camera
        return self

    def captureOutput_didOutputSampleBuffer_fromConnection_(self, output, sample, connection):
        pixels = CM.CMSampleBufferGetImageBuffer(sample)
        Quartz.CVPixelBufferLockBaseAddress(pixels, Quartz.kCVPixelBufferLock_ReadOnly)
        try:
            height, width = Quartz.CVPixelBufferGetHeight(pixels), Quartz.CVPixelBufferGetWidth(pixels)
            row = Quartz.CVPixelBufferGetBytesPerRow(pixels)
            data = np.frombuffer(Quartz.CVPixelBufferGetBaseAddress(pixels).as_buffer(row * height), np.uint8)
            frame = data.reshape(height, row)[:, :width * 4].reshape(height, width, 4)[:, :, :3].copy()
        finally:
            Quartz.CVPixelBufferUnlockBaseAddress(pixels, Quartz.kCVPixelBufferLock_ReadOnly)
        self.camera._arrived(frame)


class Camera:
    """One open camera. `read` waits for the next frame; `release` closes it."""

    def __init__(self, choice, device, width, height, fps):
        chosen = mode(device, width, height, fps)
        if chosen is None:
            raise CameraUnavailable(f"{device.localizedName()} cannot give {width}x{height} at {fps} frames a second.")
        self.choice, self.name, self.fps = choice, device.localizedName(), fps
        self._condition = threading.Condition()
        self._frame, self._count, self._taken = None, 0, 0
        camera_input, error = AV.AVCaptureDeviceInput.deviceInputWithDevice_error_(device, None)
        if camera_input is None:
            raise CameraUnavailable(f"Could not open {self.name}: {error.localizedDescription() if error else 'refused'}. "
                                    + PERMISSION_HINT)
        self._output = AV.AVCaptureVideoDataOutput.alloc().init()
        self._output.setVideoSettings_({Quartz.kCVPixelBufferPixelFormatTypeKey: Quartz.kCVPixelFormatType_32BGRA})
        self._output.setAlwaysDiscardsLateVideoFrames_(True)  # newest frame wins, never a backlog
        self._delegate = _Frames.alloc().initWithCamera_(self)
        self._output.setSampleBufferDelegate_queue_(self._delegate,
                                                    dispatch.dispatch_queue_create(b"gesturelayer.camera", None))
        self._session = AV.AVCaptureSession.alloc().init()
        self._session.beginConfiguration()
        self._session.addInput_(camera_input)
        self._session.addOutput_(self._output)
        self._session.commitConfiguration()
        locked, error = device.lockForConfiguration_(None)
        if not locked:
            raise CameraUnavailable(f"{self.name} is in use elsewhere and cannot be set to {width}x{height}.")
        try:
            device.setActiveFormat_(chosen[0])
            device.setActiveVideoMinFrameDuration_(chosen[1])
            device.setActiveVideoMaxFrameDuration_(chosen[1])
            self._session.startRunning()  # inside the lock, so the session keeps the chosen rate
        finally:
            device.unlockForConfiguration()
        with self._condition:
            arrived = self._condition.wait_for(lambda: self._count > 0, CAMERA_FIRST_FRAME_S)
        if not arrived:
            self.release()
            raise CameraUnavailable(f"{self.name} opened but sent no picture for {CAMERA_FIRST_FRAME_S:.0f} s.")

    def _arrived(self, frame):
        with self._condition:
            self._frame = frame
            self._count += 1
            self._condition.notify_all()

    def read(self, timeout=1.0):
        """(True, the newest frame not yet read), or (False, None) after `timeout` seconds without one."""
        with self._condition:
            if not self._condition.wait_for(lambda: self._count != self._taken, timeout):
                return False, None
            self._taken = self._count
            return True, self._frame

    def release(self):
        self._output.setSampleBufferDelegate_queue_(None, None)
        self._session.stopRunning()


def open_camera(choice=DEFAULT_CAMERA, size=None):
    """Open CAMERAS[choice] at its size and rate, or at `size` (width, height, fps): the watching
    camera's. Raises CameraUnavailable, naming the cameras there are."""
    _, spoken, mode_wanted = CAMERAS[choice]
    width, height, fps = size or mode_wanted
    if not _permitted():
        raise CameraUnavailable("GestureLayer may not use the camera. " + PERMISSION_HINT)
    devices = connected()
    device = find(choice, devices)
    if device is None:
        there = ", ".join(device.localizedName() for device in devices) or "none"
        raise CameraUnavailable(f"{spoken[0].upper()}{spoken[1:]} is not connected. Cameras now: {there}.")
    return Camera(choice, device, width, height, fps)


class CameraWatch:
    """Notices the known cameras being plugged in or unplugged, asking macOS every CAMERA_POLL_S."""

    def __init__(self):
        self._lock = threading.Lock()
        self.present = present()
        self._pending = []
        self.running = True
        threading.Thread(target=self._loop, name="camera-watch", daemon=True).start()

    def _loop(self):
        while self.running:
            time.sleep(CAMERA_POLL_S)
            self.poll()

    def poll(self):
        """Ask macOS now. What changed waits in `changes`."""
        now = present()
        with self._lock:
            self._pending += [(choice, True) for choice in sorted(now - self.present)]
            self._pending += [(choice, False) for choice in sorted(self.present - now)]
            self.present = now

    def changes(self):
        """[(choice, plugged in)] since the last call."""
        with self._lock:
            changes, self._pending = self._pending, []
            return changes


def describe(cap):
    """(name, nominal frames per second) of an opened camera, for the record."""
    return f"camera:{cap.name}", cap.fps


class LatestFrame:
    """Background reader that keeps only the newest camera frame.

    Frames the processing loop is too slow for are overwritten, never queued, so the
    cursor always reflects the most recent image.
    """

    def __init__(self, cap):
        self.cap = cap
        self.cond = threading.Condition()
        self.frame, self.stamp, self.seq = None, 0.0, 0
        self.running = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self.running:
            ok, frame = self.cap.read()
            if not ok:
                time.sleep(0.005)
                continue
            with self.cond:
                self.frame, self.stamp = frame, time.perf_counter()
                self.seq += 1
                self.cond.notify()

    def next(self, last_seq, timeout=1.0):
        """Block until a frame newer than last_seq exists."""
        with self.cond:
            if not self.cond.wait_for(lambda: self.seq != last_seq, timeout):
                return None, 0.0, last_seq
            return self.frame, self.stamp, self.seq
