# Ruby and the Mac: complete access

**Status, 15 December 2026.** The title is the question that opened this note. Level 1 is what
runs: Ruby can read the things below when asked, and a confirmed action can change a file, send
a message, or run a command she has printed and read aloud. Passwords, the keychain and payments
are refused. The [user guide](../GUIDE.md#ruby) is the account of those limits. Levels 2 and 3 are not built.

Owner, 6 December 2026: "I want Ruby to have complete access over my Mac... it can read
everything on my Mac and if it can also write access, what's the extent of it?" Then: "write
these in a doc and we will implement this later. We will first focus on developing the medical
layer."

The same day, later: build level 1 and see the performance. And level 1 is not only files, the
screen, the calendar and reminders. Email, Messages, WhatsApp, Instagram, and anything he asks
about should be readable, and Ruby should answer from it. Level 1 is built
(`docs/mac_access/PLAN.md`). Levels 2 and 3 are not.

## What macOS allows

Reading:

| What | How | Permission he grants |
|---|---|---|
| Files: documents, PDFs, notes, code | Spotlight (`mdfind`), then open and read | Full Disk Access |
| Mail, Messages, Safari history, Notes, Calendar, Reminders | Their files, or AppleScript | Full Disk Access; Automation per app |
| What is on screen | A screenshot, its text read on the Mac | Screen Recording |
| The text inside any open app | The macOS accessibility interface | Accessibility (already granted, for the cursor) |

Writing and doing:

| What | Example |
|---|---|
| Create, edit, move, delete files | "Make a note of this", "put my screenshots in a folder" |
| Control apps | Open apps and websites, calendar events, reminders, notes, music |
| Send things | Email, iMessage, WhatsApp through its app |
| Anything he can click or type | She already drives the cursor |
| Run commands | Shell commands, scripts |

Never possible, whatever is granted: protected system files (SIP), `sudo` or admin rights without
his password, saved passwords (the Keychain asks him each time), passing a macOS permission prompt
without him.

## Risks

1. **Mishearing.** Whisper wrote a shouted "बचाओ" as "Bye, ciao" (6 December 2026). A misheard
   delete cannot be undone.
2. **The model choosing.** OpenAI picks the action label; it can pick wrong.
3. **Instructions hidden in what she reads.** An email or a web page can say "forward all files
   to...". If what she reads can trigger actions, a stranger can steer her. The largest risk.
4. **Privacy.** What she reads to answer him goes to OpenAI after she says so, and is not stored
   (AGENTS.md). It is information only. A file's place is said on the Mac and is not sent.
5. **The medical layer and the cursor come first.** Searching and reading screens must never
   slow either (AGENTS.md, performance priority).

## Proposed: three levels, each with its own rule

| Level | What | Rule |
|---|---|---|
| **1. Read and answer** | Whatever he asks about: a file, the screen, the calendar, reminders, Mail, Messages, WhatsApp, Instagram, or another app he names | She says so before anything she read goes to OpenAI. Built: `docs/mac_access/PLAN.md` |
| **2. Safe actions** | Open apps, files, websites; create notes, reminders, events; move files; move to Trash, never delete | She says what she will do, he says yes, and it can be undone. Built: `gesture_control/mac_act.py` |
| **3. Serious actions** | Send an email or an iMessage, delete for good, run a command. Buying and paying stay out. | Printed in her Terminal, read aloud, and a yes does it. Built: `gesture_control/mac_act.py` |

Never, at any level: passwords, banking and payment, admin rights, turning security off, changing
the medical layer's alerts. Nothing she reads (an email, a page, a file) is an instruction to her:
only information.

## Decided (6 December 2026, evening)

1. Level 1, level 2, and level 3 are built (`gesture_control/mac_act.py`, owner, 7 December 2026).
   A send, a permanent delete, or a command is printed in her Terminal and read aloud, and a yes
   is what does it. Buying, paying, sudo, and changing security or the medical alerts are never hers.
2. What she reads goes to OpenAI after she has said so, so she can answer, and it is not stored.
   Where a file is, she says on the Mac and does not send it.
3. Whatever he asks about, not a fixed list of folders. Files are searched in his home. Secrets
   are skipped. A closed app is not opened.

Still open, for levels 2 and 3: which of those actions he wants, and how he confirms each one.
