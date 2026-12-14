# 17 · Two-camera recording check · 14 December 2026

**Usable for local development review.** A 60-frame check preceded full decoding.
The two files contain 6,891 decodable 1280 × 720 frames and no audio. Every
frame has a matching monotonically increasing receipt timestamp. The first
timestamps differ by 0.80 ms. This is not a measurement of camera exposure sync.

[Private paired replay](../../../runs/medical_layer/phase0/room-20261214-170417-524865/confirmed/paired.mp4) ·
[Confirmed cameras and timing](../../../runs/medical_layer/phase0/room-20261214-170417-524865/confirmed/camera-map.json) ·
[Source frame mapping](../../../runs/medical_layer/phase0/room-20261214-170417-524865/confirmed/paired-frames.json)

| Confirmed camera | Source filename | Frames | Original playback rate | Observed rate | First to last receipt | Longest interval |
|---|---|---:|---:|---:|---:|---:|
| Kreo, higher | mac.mp4 | 4,594 | 30 fps | 60.005 fps | 76.544 s | 32.8 ms |
| MacBook, lower | kreo.mp4 | 2,297 | 15 fps | 29.997 fps | 76.542 s | 38.2 ms |

Both originals play for 153.13 s because the recorder used the rates reported
by the camera backend. The local normal-speed copies preserve every encoded
video packet. Maximum frame-time deviation from each log relative to the first
frame was 14.6 ms and 10.7 ms respectively. The paired replay uses the latest
received frame at each 30 Hz tick rather than equal frame indices. Its median
and p95 inter-view receipt differences were 21.7 and 30.3 ms. All 2,297 output
ticks were checked against the source logs. Original file and log hashes stayed
unchanged. The standalone recorder now measures the elapsed time on completion.
Two simulated feeds with half-rate metadata exercised both camera orders.
A new physical recording has yet to test that change.

**Owner confirmation, 14 December.** The higher view on the left is the 60 fps Kreo.
The lower view on the right is the 30 fps MacBook. The camera filenames were reversed
for this take. Each original log stays with its video. Use the confirmed device map
and replay above for this take only. Exact camera heights remain unknown.

Across 11 sparse checks relative to 3.6 seconds the fixed-view check reported
10 consistent results and one uncertain result for the Kreo and 11 consistent
results for the MacBook. None established a common plane. Scene changes around
14, 29, 43 and 64 seconds are useful review points. These measurements cannot
establish which object moved.

![Ground availability and changing pixels](../../../runs/medical_layer/phase0/room-20261214-170417-524865/confirmed/coverage.jpg)

At 10 checks per second the experimental ground check returned a draft on 357
of 765 Kreo samples and 52 of 766 MacBook samples. Availability cannot establish accuracy. No floor
scale, object identity, training eligibility or normal-time credit was added.
All outputs stay local. This was an offline check of one take within a five-minute
time box. No live camera or reference hardware test ran.
