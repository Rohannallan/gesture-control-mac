# Safety words in Hindi and Telugu: for the owner to fill in

Owner, 6 December 2026: "I will" write them. Until this file is filled in, checked and measured,
alerts are answered and started only in English. Ruby says so, in English, when someone speaks
Hindi or Telugu while an alert is open (`gesture_control/languages.py`).

## How to fill it in

- Write each line the way the person would really say it, not a textbook translation. Add a second
  or third way if people say it differently ("ठीक हूँ", "मैं ठीक हूँ", "सब ठीक है").
- Write it in its own script (Devanagari for Hindi, Telugu script for Telugu). If you can, also
  write it in English letters underneath, so I can check what Whisper writes down.
- Leave a box empty if you are not sure. An empty box stays English-only. A guess is worse than
  nothing here.

Then the person (or you) records each line a few times, and I measure how often Ruby hears it
right, as for the wake word. A word is used only when it is heard right and never mistaken for
another.

## 1. What the person says to Ruby

| Meaning | What it does | Hindi | Telugu |
|---|---|---|---|
| I'm okay | Stops a check-in before the alert | | |
| I need help | Sends the alert at once | | |
| Send the alert | Sends after a reported symptom | | |
| No / don't send | Cancels her offer | | |
| Help! (shouted, one word) | Sends the alert at once | | |
| My chest hurts | Chest pain card | | |
| I can't breathe | Breathing card | | |
| I fell | Fall card | | |
| I feel faint / dizzy | Faint card | | |

## 2. What Ruby says in a check-in

| English (said today) | Hindi | Telugu |
|---|---|---|
| Are you okay? Do you need help? | | |
| Are you okay? Say I'm okay, or I need help. | | |
| I haven't heard from you. I'll message your emergency contacts in 10 seconds. Say I'm okay to stop me. | | |
| I can't see you. | | |
| I'm glad. I'm watching. | | |
| I'm telling your contacts that you are okay. | | |
| Call 112 from your phone if you need an ambulance. | | |

## 3. Ruby's lines already written (please check)

These were written on 6 December 2026 and are used now, outside alerts:

| Meaning | Hindi | Telugu |
|---|---|---|
| All right, I'll speak in this language now. | ठीक है, अब मैं हिंदी में बात करूँगी। | సరే, ఇప్పుడు నేను తెలుగులో మాట్లాడతాను. |
