"""Multi-camera isolation, alignment, recorded time and evidence history."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from medical_layer import config
from medical_layer.dataset.site import CameraMap, SiteHistory
from medical_layer.dataset.site_replay import load_times, replay, schedule


class CameraMaps(unittest.TestCase):
    def setUp(self):
        self.im = np.random.default_rng(51).integers(30, 210, (180, 320, 3), dtype=np.uint8)
        self.a = CameraMap("one")
        self.b = CameraMap("two")
        self.step = 50_000_000
        for n in range(config.MATCH_FRAMES+1):
            for cam in (self.a, self.b):
                cam.update(n*self.step, self.im)
        self.t = (config.MATCH_FRAMES+1)*self.step

    def test_independent_gap_and_recovery(self):
        self.assertEqual(self.a.update(self.t, None)["state"], "unavailable")
        self.assertEqual(self.b.update(self.t, self.im)["state"], "observing")
        result = self.a.update(self.t+self.step, self.im)
        self.assertEqual((result["reason"], result["epoch"]), ("reconnect", 2))
        self.assertIsNone(result["tiles"])
        for i in range(1, config.MATCH_FRAMES+1):
            result = self.a.update(self.t+self.step*(1+i), self.im)
        self.assertEqual(result["state"], "observing")
        self.assertEqual(self.b.epoch, 1)

    def test_unsignalled_timeout_and_late_frames(self):
        t = self.t+config.MAX_GAP_US*1000
        self.assertEqual(self.a.update(t,self.im)["reason"], "reconnect")
        with self.assertRaises(ValueError):
            self.a.update(self.t,self.im)
        self.assertEqual(self.a.last,t)

    def test_camera_translation_excludes_new_border(self):
        row = self.a.update(self.t,np.roll(self.im,2,axis=1))
        self.assertEqual(row["state"],"aligned")
        self.assertTrue(row["tiles"]["uncovered"])
        self.assertTrue(set(row["tiles"]["uncovered"]) <= set(row["tiles"]["recheck"]))
        self.assertLess(row["metrics"]["after"], row["metrics"]["before"])

    def test_large_shift_does_not_redirect_other_camera(self):
        row = self.a.update(self.t,np.roll(self.im,12,axis=1))
        self.assertEqual(row["reason"],"new_view")
        self.assertIsNone(row["tiles"])
        self.assertEqual(self.b.update(self.t,self.im)["tiles"]["recheck"], [])

    def test_local_change_and_brightness(self):
        candidate = self.im + 12
        candidate[33:56,42:74] = 0
        self.assertEqual(self.a.update(self.t,candidate)["tiles"]["recheck"], [9])
        self.assertEqual(self.b.update(self.t,self.im+36)["reason"],"exposure")

    def test_same_luminance_different_colour_needs_review(self):
        gray = self.im.copy()
        gray[30:60,40:80] = 76
        probe = CameraMap("test")
        for n in range(config.MATCH_FRAMES+1):
            probe.update(n*self.step,gray)
        gray[30:60,40:80] = [0,0,254]
        changed = probe.update(self.t,gray)
        self.assertEqual(changed["tiles"]["recheck"],[9])

    def test_flat_frame_cannot_validate_alignment(self):
        flat = np.zeros_like(self.im)
        cam = CameraMap("flat")
        cam.update(0,flat)
        self.assertEqual(cam.update(self.step,flat)["reason"], "unreliable_alignment")

    def test_stationary_support_requires_image_evidence(self):
        with patch("medical_layer.dataset.site.cv2.phaseCorrelate", return_value=((9.,1.),0.05)):
            recovered = self.a.update(self.t,self.im)
            self.assertGreaterEqual(recovered["metrics"]["anchors"], config.ANCHOR_COUNT)
            self.assertEqual(recovered["state"],"observing")
            self.assertIsNone(self.b.update(self.t,np.roll(self.im,9,axis=1))["tiles"])

    def test_resolution_and_expiry(self):
        self.assertEqual(self.a.update(self.t,self.im[::2])["reason"],"resolution")
        for t in range(self.t,config.MAX_REFERENCE_US*1000+1,self.step):
            last=self.b.update(t,self.im)
        self.assertEqual(last["reason"],"reference_expired")


class Timeline(unittest.TestCase):
    def test_no_future_evidence_or_mutation(self):
        rows = [dict(camera="A",time_ns=2,tick_ns=5,state="checking",tiles=[1]),
                dict(camera="A",time_ns=7,tick_ns=10,state="observing",tiles=[2])]
        h = SiteHistory({"A":rows,"B":[]})
        rows[0]["tiles"][0]=88
        self.assertEqual(h.snapshot(4)["cameras"]["A"]["reason"],"no_sample")
        first=h.snapshot(8)
        self.assertEqual(first["cameras"]["A"]["tiles"],[1])
        self.assertEqual(first["cameras"]["B"]["reason"],"no_sample")
        first["cameras"]["A"]["tiles"].clear()
        self.assertEqual(h.snapshot(8)["cameras"]["A"]["tiles"],[1])
        self.assertEqual(h.snapshot(10)["cameras"]["A"]["tiles"],[2])
        expired=h.snapshot(8+config.MAX_GAP_US*1000)["cameras"]["A"]
        self.assertEqual(expired["reason"],"stale")
        self.assertNotIn("tiles",expired)

    def test_wrong_camera_or_bad_times(self):
        for rows in ([dict(camera="B",time_ns=1)], [dict(camera="A",time_ns=3,tick_ns=2)],
                     [dict(camera="A",time_ns=i) for i in (1,1)]):
            with self.assertRaises(ValueError):
                SiteHistory({"A":rows})

    def test_latest_available_and_no_repeated_frames(self):
        samples=list(schedule([0,1,9,11,35],0,100_000_000,40))
        self.assertEqual(samples,[(0,0),(2,10),(3,20),(4,40)])
        self.assertEqual(list(schedule([1,2,3],0,100_000_000,9)),[])

    def test_timing_log_invalid_cases(self):
        with TemporaryDirectory() as d:
            p=Path(d)
            camera={"frames":2,"frame_times":"clock"}
            for pairs in ([(0,4)],[(0,1),(2,3)],[(0,3),(1,3)]):
                (p/"clock").write_text("".join(json.dumps(dict(frame=i,timestamp_ns=t))+"\n" for i,t in pairs))
                with self.assertRaises(ValueError):
                    load_times(p,camera)

    def test_bad_stream_does_not_cancel_sibling(self):
        with TemporaryDirectory() as d:
            p=Path(d)
            manifest=dict(cameras=[dict(label="good",frames=1,frame_times="clock"),
                                   dict(label="bad",frames=1,frame_times="missing")])
            (p/"manifest.json").write_text(json.dumps(manifest))
            (p/"clock").write_text(json.dumps(dict(frame=0,timestamp_ns=10)))
            with patch("medical_layer.dataset.site_replay.replay_camera",
                       return_value=[dict(camera="good",time_ns=0,state="observing")]):
                report=replay(p)
            self.assertIn("bad",report["errors"])
            self.assertEqual(report["final"]["cameras"]["good"]["state"],"observing")
