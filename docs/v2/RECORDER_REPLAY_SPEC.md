# V2 Recorder and Replay Specification

## Purpose

The recorder turns V2 into a repeatable signal laboratory.

A session should answer:
- what was measured?
- what was derived?
- what was inferred?
- what control command would be emitted?
- how would a different algorithm behave on the same movement?

## Record

- session manifest;
- Level 1 raw signal frames;
- Level 2 derived frames;
- Level 3 intent frames;
- emitted control commands;
- annotations;
- performance counters.

Do not record camera video by default.

## Initial format

```text
recordings/
  <session-id>/
    manifest.json
    signals.jsonl.gz
    annotations.jsonl
```

Reasons:
- standard-library support;
- no database;
- line-oriented recovery;
- compressed;
- human-inspectable after decompression.

Replace only if measurements prove this inadequate.

## Manifest

Include:
- schema version;
- session ID;
- timestamp;
- git commit;
- branch/version;
- camera;
- resolution;
- display dimensions;
- tuning/config snapshot;
- model asset identifiers/checksums when practical;
- experiment label;
- notes.

Do not store unnecessary personal profile data.

## Performance

Recording is lower priority than interaction.

Use:
- bounded queue;
- background writer;
- dropped-frame counter.

If writer falls behind:
- drop recorder samples;
- never backlog pointer control.

## Replay modes

### Level 1 replay
Raw observations → Level 2 → Level 3.

### Level 2 replay
Derived signals → Level 3.

### Dry run
Intent → control commands, but do not post Quartz events.

Automated replay defaults to dry run.

## Determinism

Same:
- recording;
- tuning;
- code version

should produce the same replay outputs.

Use recorded timestamps, not wall clock.

## Regression corpus

Curate recordings for:
- V1 pointer;
- click;
- double-click;
- scroll;
- scroll-end edge case;
- drag;
- loose drag;
- stationary low micro-motion;
- stationary high micro-motion;
- deliberate slow movement;
- two hands;
- crossing hands;
- pointer ownership transfer;
- head facing;
- head away;
- approach/recede.

Large personal recordings should not be assumed safe for any future public repo.
