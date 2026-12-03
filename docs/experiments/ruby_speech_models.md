# Experiment R1: a speech model for Ruby

**Date:** 3 December 2026 · **Code:** branch `ruby` after `e56069b` · **Decision: ADOPT Whisper large-v3-turbo
behind Silero VAD as Ruby's hearing, at the owner's request before their own recordings. After a
live session the owner had Vosk removed entirely, wake check included. Parakeet and the
command-word prompt are REJECTED.**

## Why

In the live session of 3 December, Vosk (`vosk-model-en-in-0.5`) misheard most commands ("turn of",
"third of", "killed", "ravi"), took long to finish a sentence, and passed room noise on as words.
The model's own files explain much of it:

- `conf/mfcc.conf`: `--sample-frequency=8000`, `--high-freq=3700`. It is a telephone model. Ruby's
  16 kHz microphone audio is reduced to 100–3,700 Hz, which drops most of the energy of "f", "s" and "th".
- `graph/` has `HCLG.fst` and no `HCLr.fst`, so it cannot be given Ruby's command list. It writes
  free dictation from a 476,355-word vocabulary.
- `conf/model.conf`: a sentence ends only after 0.5, 1.0 or 2.0 s of trailing silence.

## Method

`experiments/ruby_voice_eval.py asr`, extended to run MLX models through `experiments/ruby_asr_mlx.py`
in a separate `.venv-ear`, each model loaded once and warmed before timing. The test set: the 26
spoken lines of `experiments/ruby_record_voice.py` in the macOS voices Rishi (Indian English) and
Samantha (US English), 52 clips and 260 words, and 3 quiet clips (3 s of digital silence, of hiss,
and of a 120 Hz hum with hiss). A word heard on a quiet clip counts as invented.

`ready_s` is the time from the end of speech to text. For Vosk it is the silence it waits for (its
decoding runs while the person speaks). For Whisper it is decoding only; a live end-of-speech
detector adds its own pause on top (0.5 s is the intended setting).

Apple M5, 16 GB, nothing else loaded.

## Results

| Method | Word errors | Exact clips | Invented on quiet clips | `ready_s` p50 / p95 |
|---|---|---|---|---|
| Vosk en-in 0.5 (current) | 53 / 260 (20.4 %) | 29 / 52 | 0 | 1.42 / 2.33 s |
| Whisper large-v3-turbo | 4 / 260 (1.5 %) | 48 / 52 | 4 words, all 3 clips ("Thank you.", "you") | 0.36 / 0.39 s |
| Whisper + Silero VAD | 4 / 260 (1.5 %) | 48 / 52 | 0 | 0.37 / 0.40 s |
| Whisper + command-word prompt | 0 / 260 | 52 / 52 | 64 words, all 3 clips (multilingual nonsense) | 0.37 / 2.42 s |
| Parakeet TDT 0.6B v2 | 1,494 / 260 | 41 / 52 | 0 | 0.10 / 0.39 s |

Whisper's four errors: "two hand mode" as "to hand mode" (twice) and "five" as "5" (twice, a
formatting difference). Vosk's errors included "turn on the mars control", "turned on her gang"
(clicking), "is ka king kaun" (is clicking on), "start the meghalaya" (medical layer), and
"killed gesture control" for "kill the gesture control".

## Reading

1. **Whisper is far more accurate** on both voices and needs about a quarter of Vosk's time after
   speech, before the end-of-speech pause.
2. **Whisper invents words in silence and noise.** Its own no-speech score is no help here: 0.00 on
   all three quiet clips, the same as on speech, and the quiet clips' log-probabilities (-0.21 to
   -0.72) overlap the speech clips' (down to -0.58). **Silero VAD in front removed every invented
   word** and changed no speech result.
3. **The command-word prompt is rejected.** It fixed "to hand mode" but made Whisper invent long
   nonsense on every quiet clip. A prompt that makes commands more likely is unsafe for a listener
   that controls the mouse.
4. **Parakeet is rejected for now.** Per clip it is the fastest and was exact on most lines, but
   in one of three identical runs of the same 55 clips it returned only `<unk>` tokens for 7 clips.
   That is parakeet-mlx 0.8.0's fault, not the audio's. It is not acceptable in a voice assistant.

## In Ruby

`gesture_control/whisper_ear.py`: a sentence starts after 64 ms of speech, keeps 0.3 s from just
before it, and ends after 0.5 s below the VAD's quiet threshold. Whisper runs in its own process
and on its own thread, so the microphone loop never waits. Played in real time through the real
ear, the 26 Rishi clips gave text 0.92 s (median, 1.17 s at most) after speech ended, against
Vosk's 1.42 s median before decoding; no sentence was split; the three quiet clips produced
nothing. Whisper writes "two hand mode" as "to hand mode", which `correct_hearing` now repairs.

## Not yet known

- **The owner's voice, microphone and room.** Synthetic voices are clean and evenly paced. Record
  with `experiments/ruby_record_voice.py` and repeat the comparison to confirm the switch.
- **Whisper beside Qwen 3.5 9B on the GPU.** Both use the M5's GPU and the 16 GB of shared memory.
  Whisper large-v3-turbo adds about 1.6 GB; removing Vosk frees about 1.5 GB.
- **The end-of-speech pause.** 0.5 s is the plan. The owner's recordings show how long their pauses
  inside a sentence are.

## Repeat

```sh
uv venv --python 3.12 .venv-ear
uv pip install --python .venv-ear/bin/python mlx-whisper parakeet-mlx onnxruntime
mkdir -p models/vad
curl -L -o models/vad/silero_vad.onnx \
  https://github.com/snakers4/silero-vad/raw/master/src/silero_vad/data/silero_vad.onnx
.venv/bin/python -m experiments.ruby_record_voice
.venv/bin/python -m experiments.ruby_voice_eval asr recordings/ruby-voice/<time>/manifest.jsonl \
  --mlx-engines whisper whisper+vad parakeet
```

Vosk has since been removed from the repository; its row above is from `439fd1e`.

The first MLX run downloads the Whisper model from Hugging Face. After that everything is local.
