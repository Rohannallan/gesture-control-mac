# The workshop: how it follows the hand, and how it understands him (16 December 2026)

He tried everything live and asked for it to be more intuitive, and for Ruby to understand his normal language. No hand
points were kept from that session, so the hands were measured on ten earlier takes (26 minutes).

## Following the hand

The screen is drawn about 70 times a second. The camera gives 28 to 30 pictures a second, each about 45 ms old when it is used
(assumed, not measured). Error: how far the drawn point is from where the hand really was at that moment, in mm of hand.

| | Still | Slow | Middling | Fast |
|---|---|---|---|---|
| Before | 2.3 | 6.1 | 15.6 | 43.7 |
| Across and along the line of sight smoothed apart | 1.5 | 4.4 | 12.0 | 37.5 |
| The same, and led by 0.6 of the time since the picture (kept) | 1.3 | 3.6 | 8.6 | 29.7 |
| Led by all of it (rejected: half as much shake again) | 1.8 | 4.6 | 9.1 | 29.5 |

A still hand trembles as much as before (0.53 against 0.52 mm a picture). Turning is led too: 10 to 15% nearer up to
150 degrees a second. Replayed through the whole workshop, the takes have 310 grips against 308, and 30 that close again
within 0.35 s, as before.

**A whole hand as a grip** (`hand_rig.Fist`). He never made one in a take, so it is only known not to go off by itself:
twice in those ten takes. Whether it feels right is not known. It is a fist with the thumb anywhere; the Signal for Help
is one with the thumb inside, made from an open palm, so with a medical watch on, a grab might be read as that. Not tested.

## Understanding him

In his session she heard "red store everything", "rio order" and "the bell challenge", and did nothing.

- **Telling Whisper the workshop's words beforehand: rejected.** It wrote 12 of 144 sentences wrongly against 17, but wrote down
  plain noise as "Cut it open" every time.
- **Fixed ways of asking.** 144 of 150 sentences in three of the Mac's voices, against 10 before. They were written along with
  the rules, so that says little.
- **Sentences not seen before,** 30 to 40 a time, each set written after the rules for the last: 16, 28, 17 and 25 of 40, then
  23 of 30 once the words' meaning counts in any order (`_loosely`). Expect about three in four, when said to Ruby by name. Most
  of the rest do nothing; 2 of the last 30 did the wrong thing. They were written by the author of the rules, not by him.
- **Going off by accident.** Of 5,584 different sentences her wake check overheard on this Mac, 10 ask the workshop for
  something; 8 of those were said to it or about it, and the other two are "we will zoom into this".
- **A fault found by that:** "I can't breathe. I can see your head" hid the cylinder head. The workshop hears first while it
  is open, so it now leaves alone any sentence with a symptom or a call for help (`ruby._for_workshop`, with a test).

What is left is people saying things in ways no list has.

**Her conversation model for the rest** (he agreed the same evening). Plain sentences are still done on the Mac at once. The others go
to OpenAI with what is on the bench, and come back as plain sentences the Mac reads. Three sets of live calls, 52 sentences as
people talk ("yo get that lid thing off", "swap this for the flying one"), judged by the author. In the second, 18 of 20 were
right at the first try, one could not be read by the Mac and one turned the wrong way; both were then put right. Most
answers began within 1 to 1.5 s, an action about 1.1 s; the first few calls took 5. Sound, speech and his voice were not part of
this. Without a connection she falls back on the words alone.

The first set showed the Mac's own rules hiding the pistons at "I don't want all this stuff in the way, just leave the pistons".
With the model there they now take only the plainest sentences.

## Sound

A click, a seat, a knock and the engine firing. Her speech detector scored every one under 0.5, where speech begins; several
first versions were over it and were changed. Not tried with the Mac's own loudspeaker and microphone.
