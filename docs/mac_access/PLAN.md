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

## Sending by name, and his own words for a serious action (7 December 2026)

Owner, 7 December 2026: he says a name, never a number or a whole address. When he names the app
she uses it and does not ask again. When he does not, and the person can be reached more than one
way, she asks "On WhatsApp or by email?". WhatsApp is the main app; iMessage is used only when he
says it.

- **The name** is looked up on the Mac, read-only, in his WhatsApp chats (a chat with a person
  carries the number) and his Contacts (a phone with its country code, an email, a nickname)
  (`gesture_control/mac_people.py`). An exact name wins over a first name. Two people, or two
  numbers, are a question ("Which one: Priya Sharma or Priya Rao?"); he answers with the name,
  "the second one", or the number's last digits. A number found inside a message is never a
  recipient. Measured on this Mac: 2 to 42 ms a name.
- **The words** of the message are taken from the sentence as heard, so his capitals and
  apostrophes stay. Nothing is cut: what is printed is what is sent. An email takes "about ..." as
  its subject, otherwise its first six words.
- **WhatsApp** is sent with the emergency alerts' own step (`sender.send_whatsapp`). The two
  processes share one lock on WhatsApp. An alert waits for it; Ruby does not, and says WhatsApp is
  busy.
- **His own words, to her.** A send, a permanent delete, emptying the Trash or a command is done
  only by "Ruby, send the message", "Ruby, send the email", "Ruby, delete it", "Ruby, empty it"
  or "Ruby, run it", within the 15 s. A plain yes, okay or sure, or those words from the room
  without her name, keep the offer and she says what to say. "Send it" stays the medical alert's.
- **The Trash** is Finder's, so Finder's Put Back works, and so does "Ruby, put it back".
- **Several sources** ("what did Mom say?") are read at the same time, each still cut at 4 s.
- **Commands**: the block list also refuses a delete anywhere in the command, an inline script
  (`python -c`, `osascript`) and `dd`. It is a speed bump; the guard is the printed command and
  his words.

Not yet: a WhatsApp group by name (the alerts can already send to one), and knowing that the
voice is his (voice recognition is not built).

## Any order, and a proactive Ruby (7 December 2026)

Owner, 7 December 2026: "the phrases have to be adaptive. I can say the message first and then
WhatsApp or any other app, or the name, the message and then the app." A send is read in any
order: "Send I'm on my way to Amma on WhatsApp", "Message Amma I'm on my way on WhatsApp", "I'm on
my way, send it to Amma on WhatsApp", "WhatsApp Amma saying I'm on my way". Each way of reading the
sentence is checked against his WhatsApp chats and Contacts, and the first whose person is found is
the send; the longest name found wins. A sentence that is not plainly a send ("tell me a joke") stays
conversation. The words keep his capitals and apostrophes, and "please" inside the message stays.

The same day he agreed that Ruby is proactive across the levels: what she read may lead her to offer
an action, but only his words and his yes start it, and a recipient, address, link or command found
in what she read is never used (AGENTS.md). The proactive offers themselves are not built yet.
