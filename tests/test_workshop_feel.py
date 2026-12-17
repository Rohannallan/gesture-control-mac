"""The workshop understood in his own words, a whole hand as a grip, and hands between the camera's pictures."""

import io
import json
import math
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np
from scipy.signal import resample_poly
from scipy.spatial.transform import Rotation

from gesture_control.assembly import Pose
from gesture_control.bench import Bench
from gesture_control.config import ENGINE_RPM_LIMITS, WORKSHOP_LEAD, WORKSHOP_LEAD_MOST_S, WORKSHOP_POINTED_S
from gesture_control.engine_model import engine
from gesture_control.hand_rig import Fist
from gesture_control.lead import Lead
from gesture_control.manipulate import Hand
from gesture_control.openai_ruby import OpenAIRuby
from gesture_control.ruby import RubyListener
from gesture_control.speech_vad import FRAME, SPEECH, Vad
from gesture_control.workshop_sound import RATE, SOUNDS, Mixer, Sounds, open_stream
from gesture_control.workshop_words import steps

PARTS = [part.name for part in engine()]
MODELS = ("engine", "jet engine", "drone")


def commands(said):
    found = steps(said, PARTS, MODELS)
    return None if found is None else [command for command, _ in found]


class HisOwnWords(unittest.TestCase):
    def test_what_was_misheard_on_16_december_2026(self):
        for said, means in (("ruby red store everything", "reset"), ("ruby rio order", "ordered"),
                            ("start the bell challenge", "build"), ("Ruby, reorder.", "ordered"),
                            ("Close the cuff.", "close cut")):
            self.assertEqual(commands(said), [means], said)

    def test_many_ways_to_ask(self):
        for said, means in (
                ("can you take off the head cover for me", "off"), ("Ruby, take the fly wheel out", "off"),
                ("Ruby, put the head cover back on", "on"), ("Ruby, where is the crankshaft?", "find"),
                ("Ruby, could you show me the back of it please", "turn"), ("show me the top", "view"),
                ("make it bigger", "size"), ("Ruby, make it a little smaller", "size"), ("I want to see inside", "cut"),
                ("let me see it running", "run"), ("kill the engine", "stop"), ("put everything back", "together"),
                ("take the whole thing apart", "apart"), ("Ruby, tell me what the flywheel does", "what"),
                ("let's work on the drone", "open"), ("get rid of the engine block", "hide"),
                ("I'd like to see only the pistons", "isolate"), ("let me have a closer look at the flywheel", "zoom"),
                ("where does this go", "hint"), ("put it back to normal", "reset"),
                ("Ruby, what can I say?", "commands")):
            self.assertEqual(commands(said), [means], said)

    def test_parts_are_found_by_name_kind_and_sound(self):
        self.assertEqual(steps("take off the head cover and the oil pan", PARTS), (("off", ["head cover", "oil pan"]),))
        self.assertEqual(steps("hide the pistons", PARTS), (("hide", [f"piston {n}" for n in range(1, 5)]),))
        self.assertEqual(steps("Ruby, isolate the crankchaft", PARTS), (("isolate", "crankshaft"),))

    def test_several_things_at_once(self):
        self.assertEqual(steps(
            "take the head cover off then take the intake camshaft and the exhaust camshaft off", PARTS),
                         (("off", "head cover"), ("off", ["intake camshaft", "exhaust camshaft"])))
        self.assertEqual(commands("take the head cover off and show me the pistons"), ["off", "isolate"])
        self.assertEqual(commands("put it back together and run it"), ["together", "run"])
        self.assertIsNone(commands("run it and call my brother"))  # all of it, or nothing

    def test_said_to_ruby_it_may_be_said_in_any_words(self):
        for said, means in (
                ("Ruby, yank the flywheel off there", ["off"]), ("Ruby, drop the pistons back in", ["on"]),
                ("Ruby, what's the point of the oil pan", ["what"]), ("Ruby, where can I find the camshafts", ["find"]),
                ("Ruby, show the pistons and nothing else", ["isolate"]), ("Ruby, get the engine going", ["run"]),
                ("Ruby, I made a mistake, undo that", ["undo"]), ("Ruby, let's go back to the drone", ["open"]),
                ("Ruby, I don't want to see the engine block", ["hide"]),
                ("Ruby, zoom in on the third piston", ["zoom"]),
                ("Ruby, can you spin it around so I can see the back", ["turn"]), ("Ruby, get it running", ["run"]),
                ("Ruby, take off the head cover, then the cylinder head", ["off", "off"])):
            self.assertEqual(commands(said), means, said)
        self.assertIsNone(commands("yank the flywheel off there"))  # not said to her: only the plain ways

    def test_leaving_only_the_pistons_never_hides_them(self):
        said = "Ruby, I don't want all this stuff in the way, just leave the pistons"
        self.assertNotIn("hide", commands(said) or [])

    def test_with_the_conversation_model_there_only_plain_requests_are_taken_here(self):
        for said, means in (("Ruby, take the flywheel off", "off"), ("Ruby, cut it open", "cut")):
            self.assertEqual(steps(said, PARTS, MODELS, alone=False)[0][0], means)
        for said in ("Ruby, spin it so I'm looking at the flywheel side", "Ruby, yank the flywheel off there",
                     "Ruby, that's enough for today, shut this down"):
            self.assertIsNone(steps(said, PARTS, MODELS, alone=False), said)

    def test_talk_and_calls_for_help_are_not_for_the_workshop(self):
        for said in ("the other side", "I took the head off yesterday", "don't take it apart", "Ruby, help me",
                     "I need help", "Ruby, I can't breathe, I can see the head", "Ruby, don't hide the flywheel",
                     "he said run the engine", "that is so", "what you can do", "close the door",
                     "we need to start up", "what time is it", "Ruby, what's the weather like", "take it off my list",
                     "Ruby, open Mail", "Ruby, send the message", "make it a better offer", "show me the email",
                     "put the kettle on", "Ruby, close the workshop", "Ruby, remind me to run"):
            self.assertIsNone(commands(said), said)


class OnTheBench(unittest.TestCase):
    def setUp(self):
        self.bench, self.now = Bench(), 0.0

    def ask(self, said):
        texts = [self.bench.do(command, self.now, {}, what)
                 for command, what in steps(said, PARTS, tuple(self.bench.models()))]
        for _ in range(500):
            self.now += 0.02
            self.bench.workshop.advance(self.now, 0.02)
        return texts

    def test_a_part_comes_off_and_it_goes_back(self):
        moved = self.bench.workshop.assembly.moved
        self.ask("take the head cover off")
        self.assertEqual(set(moved), {"head cover"})
        self.assertGreater(np.linalg.norm(moved["head cover"].position), 2.0)
        self.assertEqual(self.ask("put it back on"), ["Back on: head cover"])
        self.assertFalse(moved)

    def test_real_order_takes_off_and_puts_back_what_is_in_the_way(self):
        self.ask("Ruby, real order")
        self.assertEqual(self.ask("take the piston 1 off")[0].split(" and ")[-1], "piston 1")
        moved = self.bench.workshop.assembly.moved
        self.assertTrue({"head cover", "cylinder head", "oil pan"} <= set(moved))
        self.ask("put the head cover back on")
        self.assertNotIn("cylinder head", moved)  # it has to be on before its cover
        self.assertNotIn("head cover", moved)
        self.assertTrue(self.bench.workshop.assembly.moved is moved)

    def test_undo_brings_it_back(self):
        self.ask("take the flywheel off")
        self.ask("undo that")
        self.assertFalse(self.bench.workshop.assembly.moved)

    def test_a_part_is_sent_off_the_engine_in_his_hand(self):
        shop = self.bench.workshop
        for i in range(30):
            shop.hands(i / 30, 1 / 30, {"a": Hand(np.zeros(3), Rotation.identity(), True)})
        self.now = 1.0
        self.assertEqual(shop.mode, "hold")
        self.assertEqual(self.ask("take the head cover off"), ["Off: head cover"])
        self.assertEqual((shop.mode, set(shop.assembly.moved)), ("hold", {"head cover"}))

    def test_it_is_forgotten_after_a_while(self):
        self.ask("take the flywheel off")
        self.now += WORKSHOP_POINTED_S
        self.assertEqual(self.ask("put it back on"), ["Put a hand on a part first"])

    def test_size_side_and_several_shown(self):
        self.ask("make it bigger")
        self.assertAlmostEqual(self.bench.workshop.pose.scale, 1.4)
        self.ask("show me the top")
        self.assertGreater(self.bench.workshop.pose.turn.apply((0, 1, 0))[2], 0.9)  # its top is towards him
        self.ask("show me only the pistons")
        self.assertEqual(set(self.bench.workshop.matrices()), {f"piston {n}" for n in range(1, 5)})

    def test_a_part_is_turned_towards_him(self):
        shop = self.bench.workshop
        for part in ("flywheel", "crank pulley"):
            self.ask(f"turn the {part} towards me")
            at = shop.pose.turn.apply(shop.assembly.pose(part).position)
            self.assertGreater(at[2], abs(at[0]) * 10, part)

    def test_close_it_closes_the_cut_when_nothing_else_is_open(self):
        self.ask("cut it open")
        self.ask("close it up")
        self.assertIsNone(self.bench.cut)

    def test_a_build_is_not_done_by_words(self):
        self.bench.do("build", self.now, {}, "easy")
        self.assertIn("The build is on", self.ask("put the head cover back on")[0])


class WithTheModel(unittest.TestCase):
    """What the conversation model is told of the bench, and what it may do there."""

    def reply(self, text, status, said="hello", history=()):
        sent = []

        def opener(request, timeout):
            sent.append(json.loads(request.data))
            event = {"type": "response.output_text.delta", "delta": text}
            return io.BytesIO(("data: " + json.dumps(event) + '\ndata: {"type": "response.completed"}\n').encode())
        return OpenAIRuby("sk-test", opener).reply(said, history, status), json.dumps(sent[0])

    def test_it_asks_in_sentences_the_mac_reads(self):
        bench = Bench()
        answer, sent = self.reply("DO: BENCH take the head cover off then show me the top\nOff it comes.",
                                  {"bench": bench.told({})})
        self.assertEqual((answer["label"], answer["say"]), ("BENCH", "Off it comes."))
        self.assertEqual(steps("ruby " + answer["bench"], PARTS, MODELS, alone=False),
                         (("off", "head cover"), ("view", "top")))
        self.assertIn("camshafts", sent)
        self.assertNotIn("3D workshop is open", self.reply("DO: NONE\nHi.", {})[1])

    def test_his_own_models_stay_on_the_mac(self):
        bench = Bench()
        bench.name = "secret arm"
        status = {"bench": bench.told({}), "own_models": ["secret arm"], "workshop": {"models": ["secret arm"]}}
        _, sent = self.reply("DO: NONE\nHi.", status, "is the Secret Arm any good",
                             [{"role": "user", "content": "open the secret-arm"}])
        self.assertNotIn("secret", sent.lower())

    def listener(self, answer, phrase="do something"):
        listener = RubyListener()
        status = {"vertical": "workshop", "gesture_layer": "running", "workshop": {"parts": PARTS, "models": MODELS}}
        with mock.patch.object(listener, "gesture_status", return_value=status), listener._condition:
            listener._respond(listener._turn, phrase, True, status, answer)
        return [json.loads(entry.argument) for entry in listener._commands], [reply.text for reply in listener._replies]

    def test_her_line_goes_with_the_request_and_is_not_said_before_it_is_done(self):
        asked, spoken = self.listener({"say": "Off it comes.", "label": "BENCH", "bench": "take the flywheel off"})
        self.assertEqual(asked, [{"steps": [["off", "flywheel"]], "say": "Off it comes."}])
        self.assertEqual(spoken, [])

    def test_what_the_mac_cannot_read_is_not_done(self):
        asked, spoken = self.listener({"say": "Sent!", "label": "BENCH", "bench": "email the flywheel to my brother"})
        self.assertEqual(asked, [])
        self.assertNotIn("Sent!", spoken)

    def test_without_a_connection_the_words_alone_are_tried(self):
        self.assertEqual(self.listener(None, "yank the flywheel off there")[0], [[["off", "flywheel"]]])


class Sound(unittest.TestCase):
    def test_what_happens_is_heard(self):
        bench, mixer, played = Bench(), Mixer(), []
        mixer.play = played.append
        sounds, shop = Sounds(mixer), bench.workshop
        sounds.step(bench)
        shop.assembly.put("flywheel", Pose(np.array((9.0, 0, 0)), Rotation.identity(), 1.0))
        sounds.step(bench)
        shop.assembly.put("flywheel", None)
        sounds.step(bench)
        self.assertEqual(played, ["home"])

    def test_the_engine_fires_twice_a_turn_and_can_be_silenced(self):
        mixer = Mixer()
        mixer.speed = 360.0
        heard = np.concatenate([mixer.block(512) for _ in range(4 * RATE // 512)])
        loud = np.abs(heard) > 0.05
        begins = np.flatnonzero(np.diff(loud.astype(int)) == 1)
        self.assertEqual(1 + int((np.diff(begins) > RATE / 4).sum()), 7)  # the first after half a turn
        self.assertLessEqual(float(np.abs(heard).max()), 1.0)
        mixer.on = False
        self.assertFalse(mixer.block(512).any())


    def test_rubys_speech_detector_takes_none_of_it_for_speech(self):
        try:
            vad = Vad()
        except (FileNotFoundError, ImportError) as error:
            self.skipTest(str(error))
        engine = [(None, 6.0 * rpm) for rpm in (*ENGINE_RPM_LIMITS, 48)]
        for name, speed in [*((name, 0.0) for name in SOUNDS), *engine]:
            mixer = Mixer()
            mixer.speed = speed
            blocks = []
            for i in range(240):
                if name is not None and i % 60 == 0:
                    mixer.play(name)
                blocks.append(mixer.block(512))
            heard = resample_poly(np.concatenate(blocks), 2, 3).astype(np.float32)
            vad.reset()
            most = max(vad.score(heard[at:at + FRAME]) for at in range(0, len(heard) - FRAME, FRAME))
            self.assertLess(most, SPEECH, (name, speed))


def landmarks(reach):
    """A hand whose fingertips are `reach` times as far from the wrist as their middle joints."""
    points = [SimpleNamespace(x=0.0, y=0.0, z=0.0) for _ in range(21)]
    for tip, joint in ((8, 6), (12, 10), (16, 14), (20, 18)):
        points[joint], points[tip] = (SimpleNamespace(x=0.0, y=-0.1 * far, z=0.0) for far in (1.0, reach))
    return points


class AWholeHand(unittest.TestCase):
    def closed(self, *reaches):
        fist, t, seen = Fist(), 0.0, []
        for reach, pictures in reaches:
            for _ in range(pictures):
                t += 1 / 30
                seen.append(fist.update(None if reach is None else landmarks(reach), t))
        return seen

    def test_it_closes_from_open_and_opens_again(self):
        self.assertTrue(self.closed((1.3, 5), (0.8, 3))[-1])
        self.assertFalse(self.closed((1.3, 5), (0.8, 2))[-1])
        self.assertFalse(self.closed((1.3, 5), (0.8, 5), (1.3, 3))[-1])
        self.assertTrue(self.closed((1.3, 5), (0.8, 5), (1.05, 20))[-1])  # loosened is not let go

    def test_a_hand_that_came_closed_or_is_gone_holds_nothing(self):
        self.assertFalse(any(self.closed((0.8, 60))))
        self.assertFalse(self.closed((1.3, 5), (0.8, 5), (None, 60))[-1])


class BetweenPictures(unittest.TestCase):
    def moving(self, pictures, seen=True):
        lead = Lead()
        for i in range(pictures):
            turn = Rotation.from_euler("y", 2.0 * i, degrees=True)
            lead.see(i / 30, {"a": Hand(np.array((i * 1.0, 0, 0)), turn, True, seen)})
        return lead, (pictures - 1) / 30

    def test_a_moving_hand_goes_on(self):
        lead, last = self.moving(5)
        hand = lead.at(last + 0.05)["a"]
        self.assertAlmostEqual(hand.point[0], 4 + 30 * 0.05 * WORKSHOP_LEAD)
        self.assertAlmostEqual(math.degrees(hand.turn.magnitude()), 8 + 60 * 0.05 * WORKSHOP_LEAD)
        far = lead.at(last + 5.0)["a"].point[0]
        self.assertAlmostEqual(far, 4 + 30 * WORKSHOP_LEAD_MOST_S * WORKSHOP_LEAD)  # and no further

    def test_one_not_seen_or_just_come_stays(self):
        for pictures, seen in ((5, False), (3, True)):
            lead, last = self.moving(pictures, seen)
            self.assertEqual(lead.at(last + 0.05)["a"].point[0], pictures - 1)


class Loudspeaker(unittest.TestCase):
    def test_no_python_runs_in_the_macs_audio_thread(self):
        """A callback there waits while a picture is drawn, and all that the Mac plays crackles, Ruby's voice too."""
        stream, heard = mock.MagicMock(), threading.Event()
        stream.write.side_effect = lambda block: (heard.set() if np.abs(block).max() > 0 else None, time.sleep(0.001))
        mixer = Mixer()
        with mock.patch("sounddevice.OutputStream", return_value=stream) as opened:
            speaker = open_stream(mixer)
            self.assertNotIn("callback", opened.call_args.kwargs)
            mixer.play("home")
            self.assertTrue(heard.wait(2))
            speaker.close()
        stream.__exit__.assert_called_once()


if __name__ == "__main__":
    unittest.main()
