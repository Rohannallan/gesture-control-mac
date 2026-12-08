# Voice recognition

Owner, 7 December 2026: "we have face recognition, body scan recognition, and both are live with
gesture control. I need voice recognition as well."

## V1, built (7 December 2026)

- **Model.** WeSpeaker ResNet34-LM (VoxCeleb2, CC BY 4.0), 26 MB, `models/voice_wespeaker_resnet34_lm.onnx`
  (README.md). onnxruntime was already installed for the wake word, so no package was added.
- **Features.** Kaldi's 80 log-mel filterbanks, written in numpy in `gesture_control/voice_id.py`.
  Checked against kaldi-native-fbank 1.23.3, outside the project: the largest difference was
  0.0001 (`tests/test_voice_id.py` keeps Kaldi's numbers).
- **When.** Each sentence Ruby hears is read for its voice on its own thread, beside Whisper. Measured:
  21 ms for 3 s of speech, so it adds no wait. Start-up adds 68 ms. Nothing touches the camera loop.
- **Learning.** "Ruby, learn my voice, I'm Rohan." She asks for about twenty seconds of speech, keeps
  four sentences of 1.5 s or more, and does not answer them. "Stop learning" stops. One look is four
  voiceprints, 2 KB, one Keychain item, the way a face look is kept. Learning again adds a look.
- **Checks.** named (cosine 0.5 or more), unknown (below 0.3 for everyone learnt) or uncertain
  (between, or a sentence under 1 s). Her Terminal prints `Voice: Rohan 0.71 (2.4 s)`.
  "Ruby, who is speaking?" answers from that check. "Ruby, forget my voice" deletes it.
- **Sanity check with Kokoro's voices** (synthetic, four speakers, four sentences each): the same
  voice scored 0.67 to 0.92, different voices at most 0.30. This shows the chain works. It does not
  set the thresholds for real voices on this microphone.

- **Recognition, before V2 (owner, 8 December 2026: "use it now").** Each check goes to the running
  session (`voices` in its folder). A named voice names the one person in view for `VOICE_LINK_S`
  (10 s) while every open camera's people count is exactly one and no face there is someone
  else's. A face always wins; it authorises nothing; the HUD says "Named by voice." 0.5 is still
  an unmeasured first setting, so a stranger or the TV could be named until V2 sets it.

## Not yet

1. **V2, thresholds from recordings.** His sentences, other people's, and the TV, on this Mac's
   microphone and the Kreo's. 0.5 and 0.3 are first settings until then.
2. **V3, the controller state.** Her personality already reads a `speaker` key ("while the controller
   state says nothing at all about who is speaking, treat the speaker as Rohan"). It is not sent until
   V2, so an untuned check cannot make her treat him as a guest.
3. **V4, what it is used for.** For example, a send or a command only when the voice, or the face,
   is his. The owner decides.
