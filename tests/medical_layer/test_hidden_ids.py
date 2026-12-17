"""A matching ID before and after a gap can conceal a transfer to a bystander."""

import unittest

from medical_layer.dataset.occlusion import mark_returns, summarize
from medical_layer.dataset.points import JOINTS
from medical_layer.dataset.score_people import observations_for


def sample(i, visible, hidden=(), *, camera="a", clip="shot"):
    return dict(clip=clip, camera=camera, index=i, pts=2*i, time_base="1/25",
                people=[dict(person=p, track=t) for p, t in visible.items()], hidden=list(hidden))


class HiddenIDs(unittest.TestCase):
    def test_one_frame_transfer_anywhere_in_gap(self):
        for position in range(1, 6):
            rows = [sample(0, {"patient":"x"})]
            for i in range(1, 6):
                rows.append(sample(i, {"helper":"x" if i == position else "y"}, ["patient"]))
            rows.append(sample(6, {"patient":"x"}))
            mark_returns(rows)
            event, = rows[-1]["returns"]
            self.assertEqual(event["outcome"], "reused")
            self.assertEqual(event["first_reuse"],
                             dict(person="patient", track="x", assigned_to="helper",
                                  index=position, pts=2*position, kind="reuse"))
            result = summarize(rows)
            self.assertEqual((result["retention"], result["endpoint_retention"]), (0, 1))
            self.assertEqual(result["reuse_person_frames"], 1)
            self.assertAlmostEqual(event["hidden_seconds"], .4)

    def test_two_people_and_interleaved_cameras(self):
        rows = [sample(0, {"p":"x", "q":"y"}), sample(0, {"q":"x"}, camera="b"),
                sample(1, {"r":"y"}, ["p","q"]), sample(1, {}, ["q"], camera="b"),
                sample(2, {"s":"y"}, ["q","p"]), sample(2, {"q":"x"}, camera="b"),
                sample(3, {"q":"y","p":"x"})]
        mark_returns(rows)
        stats = summarize(rows)
        self.assertEqual((stats["eligible"], stats["retained"], stats["reused"]), (3,2,1))
        self.assertEqual(stats["reuse_person_frames"], 2)
        self.assertEqual(rows[-1]["returns"][0]["first_reuse"]["assigned_to"], "r")
        self.assertEqual(rows[5]["returns"][0]["outcome"], "retained")

    def test_transfer_still_counted_with_changed_missing_or_no_return(self):
        for tag, outcome in ((None,"missing"), ("z","changed")):
            rows = [sample(0, {"p":"x"}), sample(1, {"b":"x"}, ["p"])]
            mark_returns(rows)
            self.assertEqual(summarize(rows)["reuse_person_frames"], 1)
            self.assertEqual(summarize(rows)["total"], 0)
            rows.append(sample(2, {"p":tag}))
            mark_returns(rows)
            stats = summarize(rows)
            self.assertEqual((stats[outcome], stats["returns_with_reuse"]), (1,1))
            self.assertEqual(stats["reused"], 0)

    def test_unmatched_and_ignored_predictions_are_unresolved(self):
        box = [0,0,10,10]
        for ignore in ([], [box]):
            frame = dict(sample(1, {}, ["p"]), ignore=ignore)
            output = dict(detections=[dict(track="x", box=box, points=dict.fromkeys(JOINTS))])
            row = observations_for(frame, output, [20,20])
            self.assertEqual(bool(row["ignored"]), bool(ignore))
            rows = [sample(0, {"p":"x"}), row, sample(2, {"p":"x"})]
            mark_returns(rows)
            result = summarize(rows)
            self.assertEqual((result["unresolved"],result["retained"],result["reused"]), (1,0,0))
            self.assertIsNone(row["hidden_id_evidence"][0]["assigned_to"])

    def test_reuse_takes_precedence_without_erasing_other_evidence(self):
        rows = [sample(0, {"p":"x"}), dict(sample(1, {}, ["p"]), unassigned_tracks=["x"]),
                sample(2, {"b":"x"}, ["p"]), sample(3, {"p":"x"})]
        mark_returns(rows)
        result = summarize(rows)
        self.assertEqual((result["returns_with_reuse"],result["returns_with_unresolved"]), (1,1))
        self.assertEqual((result["reused"], result["unresolved"]), (1,0))

    def test_no_transfer_across_break_or_from_untracked_person(self):
        for row in (sample(2, {"r":"x"}, ["p"]), sample(1, {"r":"x"}, ["p"], clip="other"),
                    sample(1, {"r":"x"}, ["p"], camera="b"), sample(1, {"r":"x"})):
            rows = [sample(0, {"p":"x"}), row, sample(3, {"p":"x"})]
            mark_returns(rows)
            self.assertEqual(summarize(rows)["reuse_person_frames"], 0)
        rows = [sample(0, {"p":None}),sample(1, {"r":None}, ["p"]),sample(2, {"p":None})]
        mark_returns(rows)
        self.assertEqual(summarize(rows)["no_prior_id"], 1)
        self.assertIsNone(summarize(rows)["endpoint_retention"])

    def test_end_to_end_keeps_box_scores_and_localizes_one_frame_id_reuse(self):
        from medical_layer.dataset.labels import digest
        from medical_layer.dataset.score_people import score
        clip = dict(id="shot", camera="a", file="shot.mov", group="shot", sha256="0"*64,
                    source="test", terms="test", place="gym", lighting="day", view="corner",
                    split="development", review="confirmed", kind="event", begin_ms=0,
                    duration_ms=300, end_ms=300, events=[dict(person="p", kind="fall",
                                                              onset_ms=0, down_ms=1, until_ms=300)])
        windows = dict(format="windows-v1", clips=[clip])
        labels = dict(format="people-v1", annotation_version="test", canvas=[80,60], frames=[])
        run = dict(format="observations-v1", model_version="test", canvas=[80,60], frames=[])
        for i in range(3):
            key = dict(clip="shot", camera="a", index=i, pts=i, time_base="1/10")
            label = dict(key, sha256=clip["sha256"], split="development", review="confirmed",
                         people=[], ignore=[], hidden=["p"] if i==1 else [])
            output = dict(key, detections=[])
            for person, x in (("p",0), ("helper",40)):
                if person in label["hidden"]:
                    continue
                geometry = dict(box=[x,0,x+30,30], points=dict.fromkeys(JOINTS))
                label["people"].append(dict(geometry, person=person, posture=None, partial=False))
                output["detections"].append(dict(geometry, track=person if i!=1 else "p"))
            labels["frames"].append(label)
            run["frames"].insert(0, output)
        run["labels_sha256"] = digest(labels)
        report = score(windows, labels, run)
        counts = report["scores"][0]
        self.assertEqual((counts["precision"], counts["recall"]), (1,1))
        self.assertEqual(report["frames"][1]["hidden_id_evidence"][0]["assigned_to"], "helper")
        self.assertEqual(counts["tracking"]["after_occlusion"]["reused"], 1)
        self.assertEqual(counts["tracking"]["after_occlusion"]["retention"], 0)
        self.assertEqual(counts["tracking"]["after_occlusion"]["endpoint_retention"], 1)
        run["frames"][1]["detections"][0]["track"] = "helper"
        clean = score(windows, labels, run)
        self.assertEqual(clean["scores"][0]["tracking"]["after_occlusion"]["retention"], 1)

    def test_repeated_obstructions_do_not_share_the_first_conflict(self):
        rows = [sample(0, {"p":"x"}), sample(1, {"other":"x"}, ["p"]),
                sample(2, {"p":"x"}), sample(3, {}, ["p"]), sample(4, {"p":"x"})]
        mark_returns(rows)
        self.assertEqual(rows[2]["returns"][0]["outcome"], "reused")
        self.assertEqual(rows[4]["returns"][0]["outcome"], "retained")
        self.assertIsNone(rows[4]["returns"][0]["first_reuse"])
        self.assertEqual(summarize(rows)["retention"], .5)
