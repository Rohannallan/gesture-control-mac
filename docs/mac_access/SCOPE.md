# Ruby and the Mac: complete access (scope draft, for later)

Owner, 6 December 2026: "I want Ruby to have complete access over my Mac... it can read
everything on my Mac and if it can also write access, what's the extent of it?" Then: "write
these in a doc and we will implement this later. We will first focus on developing the medical
layer." Nothing here is built. The open decisions are at the end.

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
4. **Privacy.** Today only conversation text goes to OpenAI. Reading files to answer about them
   sends what she read; that needs a new owner exception in AGENTS.md.
5. **The medical layer and the cursor come first.** Searching and reading screens must never
   slow either (AGENTS.md, performance priority).

## Proposed: three levels, each with its own rule

| Level | What | Rule |
|---|---|---|
| **1. Read and answer** | Find files ("where's my insurance PDF?"), read a document or the screen to summarise, calendar and reminders | She says so before anything she read goes to OpenAI (as for the close-up snapshot), if he allows it at all |
| **2. Safe actions** | Open apps, files, websites; create notes, reminders, events; move files; move to Trash, never delete | She says what she will do, he says yes, and it can be undone |
| **3. Serious actions** | Send email or messages, delete for good, run commands, buy anything | Shown on screen and confirmed by voice every time, or never |

Never, at any level: passwords, banking and payment, admin rights, turning security off, changing
the medical layer's alerts. Nothing she reads (an email, a page, a file) is an instruction to her:
only information.

## Open decisions (ask the owner before building)

1. Which levels? Suggested: 1 and 2 first, 3 later.
2. Level 1: may what she reads go to OpenAI to understand it, said first each time? Or local
   search and reading aloud only?
3. Which folders: the whole Mac, or some (Documents, Desktop, Downloads)?

When decided: a plan like docs/rooms/PLAN.md, the rules in AGENTS.md, then level 1 first.
