"""A disappearance needs positive labels on both sides and throughout the gap."""

import unittest

from medical_layer.dataset.occlusion import check_hidden, mark_returns, summarize


def frame(index, track=None, *, visible=False, clip="street", camera="a", hidden=False):
    return dict(index=index, pts=index*10, time_base="1/100", clip=clip, camera=camera,
                people=[dict(person="p", track=track)] if visible or track is not None else [],
                hidden=["p"] if hidden else [])


class ReturnChecks(unittest.TestCase):
    def test_kept_changed_and_missing_are_separate(self):
        for tag, result in (("a", "retained"), ("b", "changed"), (None, "missing")):
            rows = [frame(1,"a"), frame(2,hidden=True), frame(3,hidden=True), frame(4,tag,visible=True)]
            rows[-1]["pts"] = 49
            mark_returns(rows)
            event, = rows[-1]["returns"]
            self.assertEqual((event["hidden_frames"],event["outcome"]), (2,result))
            self.assertAlmostEqual(event["hidden_seconds"], .29)
            self.assertEqual(summarize(rows)["retention"], int(result=="retained"))

    def test_no_baseline_and_no_reappearance(self):
        rows = [frame(1,visible=True), frame(2,hidden=True), frame(3,"t"), frame(4,hidden=True)]
        mark_returns(rows)
        self.assertEqual(summarize(rows)["no_prior_id"],1)
        self.assertIsNone(summarize(rows)["retention"])

    def test_exit_sampling_gap_camera_or_shot_change_cannot_bridge(self):
        for end in (frame(5,"a"), frame(4,"a",clip="park"), frame(4,"a",camera="b")):
            rows = [frame(2,"a"),frame(3,hidden=True),end]
            mark_returns(rows)
            self.assertEqual(summarize(rows)["total"],0)
        for middle in (frame(3), frame(3, visible=True)):
            rows = [frame(1,"a"),frame(2,hidden=True),middle,frame(4,"a")]
            mark_returns(rows)
            self.assertEqual(rows[-1]["returns"],[])

    def test_interleaved_people_and_cameras(self):
        rows = [frame(1,"x"),frame(1,"x",camera="b"),frame(2,hidden=True),frame(2,"y",camera="b"),frame(3,"z")]
        rows[2]["people"].append(dict(person="other",track="y"))
        mark_returns(rows)
        self.assertEqual(summarize(rows)["changed"],1)
        self.assertEqual(rows[-1]["returns"][0]["before"],"x")

    def test_bad_hidden_labels(self):
        for hidden in (["a"], ["b","b"], [1], "b", None):
            with self.assertRaises(ValueError):
                check_hidden(dict(hidden=hidden), {"a"})
