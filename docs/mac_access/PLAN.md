# Ruby reads the Mac (level 1)

Owner, 6 December 2026: level 1 first, and then see the performance. The same evening he widened
it. It is not only files, the screen, the calendar and reminders. Email, Messages, WhatsApp,
Instagram, and anything he asks about should be readable, and Ruby should answer from it.

Level 2 and level 3 are built (`gesture_control/mac_act.py`). A send, a permanent delete, or a
command is printed in her Terminal and read aloud, and only a yes does it. Buying, paying, sudo,
and changing security or the medical alerts are never hers.

## What she does

He asks in the conversation he already has with her ("check my email", "any WhatsApp
messages?", "what did Mom say?", "what's on my screen?", "where's my insurance pdf?", "check
Slack"). The words decide where she looks. The model does not choose the place.

- **WhatsApp** is read from its store on the Mac, so the app can be closed. A general ask is the
  recent inbox: the latest message in each recent chat, with how many are unread. One person is
  that conversation. The whole history stays on the Mac.
- **Messages** is read from its store when Full Disk Access allows it. Otherwise she reads
  Messages only while it is open, and otherwise she says it needs that permission.
- **Mail, Calendar, Reminders, Notes** are read while that app is open.
- **Instagram**, and Mail when the Mail app is closed, are read from a Chrome or Safari tab on
  that site, including a tab behind the front one. The address is not sent. She uses the page's
  own text when it has enough words: it is exact, and it costs nothing. When that text is missing
  or only a scrap, she reads a picture of the window on the Mac and deletes the picture. The
  picture is never sent. Any other named app is read from its front window, while it is open.
- **The screen** is the front window's text.
- **A file** is found with Spotlight, in his home. A place ("where's my insurance pdf?") is said
  on the Mac and is not sent. "Read" it, and the text is sent after she says so.

A closed app stays closed. Opening one is level 2.

She says "I'll read your Mail." Then, only when something was actually read and she can reach
OpenAI, "I'm sending what I read to OpenAI. It isn't stored." Then she answers. What was read
is marked as information. It cannot start an action: the label comes back as none, whatever the
model picks and whatever the text says. Passwords, the keychain and payments are not read.
Nothing she read is kept for the next turn.

The read runs on her conversation thread, in Ruby's own process, never the camera loop. One
source is cut at 4 seconds. The whole question is cut at 8 seconds. Her Terminal prints the
time: `Mac read: WhatsApp 3 ms, 400 characters; 3 ms total`.

## Performance, measured 6 December 2026

On this Mac, before the feature was wired in:

| Read | Time |
|---|---|
| AppleScript starting | 0.05 s |
| An empty Spotlight search | 0.21 s |
| The front app's name | 0.33 s |
| The latest WhatsApp messages, as she reads them | 0.21 s |

Messages' store is on the Mac and is blocked without Full Disk Access. Instagram has no message
store here, so it is the open app or the front browser tab.

The cursor does not wait on any of this: gesture control is the other process. A slow app is
killed at the limit above, and she says it took too long and sends nothing.

## Not in this level

Opening an app, sending a message, deleting, running a command, passwords, banking, and anything
she read being treated as an instruction.
