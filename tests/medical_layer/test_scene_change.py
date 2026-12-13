"""Offline checks of change, recovery, isolation and reference expiration."""

import unittest
import numpy as np

from medical_layer import config
from medical_layer.dataset.scene_change import RegionWatch, candidate_map


class Changes(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(42)
        self.image = rng.integers(30, 210, (180, 320, 3), dtype=np.uint8)
        self.regions = {"a": [12, 10, 32, 30], "b": [120, 50, 140, 70]}
        self.watch = RegionWatch("north", "initial", 0, self.image, self.regions)
        self.mask = np.ones(self.image.shape[:2],np.uint8)

    def step(self, i, im):
        return self.watch.update("north", "initial", i*33333, im)

    def test_change_stays_unavailable_until_consecutive_matches(self):
        changed = self.image.copy()
        changed[10:30, 12:32] = 0
        old = self.step(1, changed)
        self.assertEqual(old["regions"]["a"]["state"], "recheck")
        self.assertEqual(old["regions"]["b"]["state"], "matches")
        self.assertEqual(self.step(2, self.image)["regions"]["a"]["state"], "settling")
        for i in range(3, 13):
            self.assertEqual(self.step(i, changed)["regions"]["a"]["state"], "recheck")
        for i in range(1,config.MATCH_FRAMES+1):
            self.assertEqual(self.step(12+i, self.image)["regions"]["a"]["state"],
                             "matches" if i == config.MATCH_FRAMES else "settling")
        self.assertEqual(old["regions"]["a"]["state"], "recheck")

    def test_local_and_global_brightness(self):
        bright = self.image + 25
        self.assertEqual(self.step(1,bright)["regions"]["a"]["state"],"matches")
        bright[10:30,12:32] -= 50
        self.assertEqual(self.step(2,bright)["regions"]["a"]["state"],"recheck")
        self.assertEqual(self.step(3,self.image+40)["invalid"],"exposure")

    def test_global_change_latches_until_new_review(self):
        shifted = np.roll(self.image,12,axis=1)
        self.assertIsNotNone(self.step(1,shifted)["invalid"])
        self.assertEqual(self.step(2,self.image)["regions"]["a"]["state"],"unavailable")
        self.assertFalse(candidate_map(self.watch,self.mask,2).any())
        fresh = RegionWatch("north","new",70000,shifted,self.regions)
        self.assertIsNone(fresh.update("north","new",80000,shifted)["invalid"])

    def test_reference_and_live_people_excluded_from_candidate_map(self):
        self.mask[15,15] = 3
        people = np.zeros_like(self.mask,bool)
        people[16,16] = True
        out = candidate_map(self.watch,self.mask,3,people=people)
        self.assertEqual(out[15,15],0)
        self.assertEqual(out[16,16],0)
        self.assertEqual(out[12,12],1)
        self.assertEqual(out[0,0],0)
        self.assertEqual(self.mask[15,15],3)

    def test_overlap_veto(self):
        # The small box changes completely, with no solid 5 x 5 core in the outer box.
        self.regions["a"]=[14,14,18,18]
        self.regions["big"]=[0,0,110,110]
        self.watch=RegionWatch("north","initial",0,self.image,self.regions)
        changed=self.image.copy()
        changed[14:18,14:18]=0
        self.assertEqual(self.step(1,changed)["regions"]["big"]["state"],"matches")
        result=candidate_map(self.watch,self.mask,2)
        self.assertTrue(result[4,4])
        self.assertFalse(result[15,15])

    def test_older_frame_or_wrong_camera_rejected(self):
        self.step(3,self.image)
        for camera,stamp in (("north",1),("other",123456),("north",99999)):
            with self.assertRaises(ValueError):
                self.watch.update(camera,"initial",stamp,self.image)
        self.assertIsNone(self.step(4,self.image)["invalid"])

    def test_disconnect_gap_view_and_size_reset(self):
        for view,im,t,reason in (("initial",None,2,"feed_gap"),
                                 ("initial",self.image,config.MAX_GAP_US+1,"feed_gap"),
                                 ("moved",self.image,2,"different_view"),
                                 ("initial",self.image[:-1],2,"resolution")):
            watch=RegionWatch("north","initial",0,self.image,self.regions)
            self.assertEqual(watch.update("north",view,t,im)["invalid"],reason)

    def test_quiet_scene_expires_on_recorded_time(self):
        for us in range(config.MAX_GAP_US,config.MAX_REFERENCE_US,config.MAX_GAP_US):
            self.assertIsNone(self.watch.update("north","initial",us,self.image)["invalid"])
        self.assertEqual(self.watch.update("north","initial",config.MAX_REFERENCE_US,self.image)["invalid"],
                         "reference_expired")

    def test_invalid_inputs(self):
        for bad in ([-1,0,1,1],[2,0,1,5],[0,0,321,1],[0,0,1.5,1]):
            with self.assertRaises(ValueError):
                RegionWatch("north","initial",0,self.image,{"test":bad})
        with self.assertRaises(ValueError):
            self.step(1,self.image.astype(float))
        with self.assertRaises(ValueError):
            candidate_map(self.watch, self.mask, 2, people=self.mask)

    def test_small_coherent_change_and_isolated_noise(self):
        self.watch = RegionWatch("north", "initial", 0, self.image, {"wide":[0,0,150,150]})
        changed = self.image.copy()
        changed[32:46,25:31] = (0,0,240)
        local = self.step(1,changed)["regions"]["wide"]
        self.assertLess(local["changed"],config.REGION_CHANGED)
        self.assertTrue(local["concentrated"])
        self.assertEqual(local["state"],"recheck")
        self.watch = RegionWatch("north", "initial", 0, self.image, {"wide":[0,0,150,150]})
        noisy = self.image.copy()
        noisy[10:130:12,10:130:12] = 0
        self.assertEqual(self.step(1,noisy)["regions"]["wide"]["state"],"matches")
