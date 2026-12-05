# A closer look at the hands, for held things: rejected

5 December 2026. The owner held a mouse and a remote and Ruby could not name them.

**Idea.** Besides the whole picture, run the object detector (EfficientDet-Lite2) on a square
around each hand, 2.5 times the hand's size, so a held thing fills more of the picture.

**Check.** `gesture_control/object_check.py` (commit 92dd067), live on the MacBook camera, which
looks up from below the owner. He held a mouse, a remote, a phone and other things in view. Twice
a second, for each look with a hand in view, it counted what each way saw in a hand at 0.3 or more:

| thing | picture alone | with the closer look | right? |
|---|---|---|---|
| cell phone | 23 looks, best 0.85 | 24, best 0.85 | yes (the remote was probably counted here too) |
| toothbrush | 1, best 0.39 | 3, best 0.46 | no |
| hair drier | 0 | 2, best 0.41 | no |
| apple | 1, best 0.54 | 1, best 0.54 | no |
| clock | 0 | 1, best 0.54 | no |
| mouse | 0 | 1, best 0.39 | yes |
| tie | 1, best 0.43 | 1, best 0.43 | no |

The owner: only the remote and the phone were right.

**Result.** The closer look added 2 right looks (a phone, a mouse at 0.39) and 5 wrong ones.
Rejected and removed. The phone is found well by the picture alone; a mouse and a remote are
beyond this model from this camera.

**Kept from it.** Ruby says a thing plainly only at 0.7 or more (OBJECT_SURE_SCORE, was 0.5):
every wrong sighting here scored 0.54 or less, the phone 0.85. Below that she says "it might be".

**Next, if held things matter.** Raise the camera so the hands and desk are in view, and check
again; a stronger detector would be a new package and needs the owner's choice.
