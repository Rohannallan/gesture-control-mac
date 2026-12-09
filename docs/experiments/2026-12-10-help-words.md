# P6 first pass: calls for help in English, Hindi and Telugu, in noise (10 December 2026)

Real-world plan P6: calls for help from anyone; the check-in's answer tied to the right person;
help words measured with synthetic voices mixed into background noise.

## What was built

- `emergency/help_words.py`: "help", "okay" and "not okay" in English, Hindi and Telugu, in every
  script Whisper writes them (Devanagari, Urdu, Telugu, Latin). Calls for help are also matched by
  sound (anyascii to Latin, aspirates folded, vowels cheap) when the phrase has at least four
  consonants. Okay and not okay are matched exactly only: in Hindi they differ by one sound, and a
  wrongly heard okay would end a check-in.
- `incidents.heard`: a microphone's words tied to people. Help from anyone answers the one check-in
  running on that microphone's cameras, or opens a call for help from that room. Okay ends a
  check-in only when it is the one running there and that person is the only one in view.
- `experiments/help_words_bench.py` and `whisper_batch.py`: the Mac's Indian voices (Aman, Rishi:
  Indian English; Lekha: Hindi; Geeta: Telugu) saying calls for help, okay, and ordinary talk
  (including sound-alikes: "where are the children", "madam has come", "Mother Dairy", Telugu
  "evening" and "drink coffee"), mixed into a crowd of the same voices at 20, 10, 5, 0 dB, written
  down by Whisper large-v3-turbo on its own guess of the language ("auto") and told it ("told").

## Results (490 clips; calls caught / ordinary talk misread)

| | clean | 20 dB | 10 dB | 5 dB | 0 dB |
|---|---|---|---|---|---|
| English help | 8/8 | 8/8 | 6/8 | 6/8 | 3/8 |
| Hindi help (told) | 2/3 | 3/3 | 3/3 | 2/3 | 0/3 |
| Telugu help (told) | 3/3 | 3/3 | 3/3 | 2/3 | 0/3 |
| Telugu help (auto) | 1/3 | 1/3 | 2/3 | 1/3 | 0/3 |
| Ordinary talk misread, all languages | 0 of 290 transcriptions |

- Telugu needs Whisper told the site's language: on its own guess it writes Telugu in Hindi
  letters or as other languages. A site sets its languages.
- Exact spellings alone caught Hindi 1/3 and Telugu 0-2/3 clean; matching by sound brought both to
  3/3 down to 10 dB.
- HELP_NEAR 0.34 heard "Mother Dairy" as "madad karo" (7 times); 0.3 removed that and lost one
  Telugu catch. Chosen on this same bench, not on held-out voices.
- "Okay" in Hindi and Telugu is often missed (spelt too freely to match exactly). A missed okay
  only lets the check-in go on.
- Whisper: about 1 s a clip; in noise it sometimes loops ("I like the video" repeated) and once took
  30 s. The live listener must cut a transcription short.

## Limits

Five synthetic voices, short clips, a synthetic crowd. Not yet: real background noise (a gym's
music, a classroom, a street: the bench takes a folder of 16 kHz WAVs with --noise), real people
shouting, distance from the microphone, a live listener (VAD and Whisper on a stream). Sound cues
(scream, impact) are not built.
