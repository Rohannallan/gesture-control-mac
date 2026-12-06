# An image classifier on close-ups of the hands: rejected

6 December 2026. With the Kreo webcam at 1080p, a square around each hand (twice the hand) was
cut from the full picture and given to MediaPipe's image classifier (EfficientNet-Lite2, 1000
ImageNet kinds, including mouse and remote control), in commit 98ba537.

**What the owner saw.** "It gets all the things wrong."

**Why.** Six close-ups, both cameras, the owner's hand near his face holding nothing. The square
is mostly hand, face, glasses, hair and shirt, and ImageNet has no "hand" or "person":

| camera | top three (score) |
|---|---|
| Kreo | wig 0.13, bow tie 0.11, loupe 0.07 |
| Mac | harmonica 0.12, loupe 0.05, Band Aid 0.03 |
| Kreo | sunglasses 0.07, loupe 0.06, paintbrush 0.05 |
| Mac | stethoscope 0.17, loupe 0.05, harmonica 0.05 |

A classifier trained on centred object photos names the picture, not the thing in the hand.

**Instead.**
- His own things, taught ("Ruby, this is my remote"), by the image embedder's fingerprints
  (things.py), compared per camera and against his empty hand: two empty-hand close-ups through
  one camera were already 0.69 to 0.77 alike, the same hand through the other camera 0.24 to 0.42.
- For anything not taught, a detailed look he asks for: one close-up, faces blurred, to OpenAI
  (vision.py), after Ruby says she is sending it. A test picture cost 120 tokens.
