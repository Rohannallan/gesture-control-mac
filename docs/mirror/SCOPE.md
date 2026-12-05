# Ruby's mirror: scope draft

Draft, 5 December 2026. Nothing here is built or bought. Prices were checked on 5 December 2026
from search results and seller pages; they move often (Raspberry Pi prices have risen sharply
since late 2025), so check the live page before buying.

## 1. What we are building

A small display that looks like part of the mirror. Bright text shows through it; everywhere
else it is a mirror. The owner can talk to Ruby at the mirror ("Ruby, what's my morning?") and
see her answer on the glass and hear it. No cable runs to the Mac: the mirror talks to the Mac
over the home Wi-Fi. It still needs a power socket, as the mirror's own light does.

Ruby's brain stays on the Mac: hearing (Whisper), conversation, the medical layer and the
voice. The mirror is a thin "satellite": a screen, a microphone, a speaker and a motion sensor.

### Why a separate panel, not the existing mirror

A screen behind an ordinary mirror cannot be seen: the silver backing blocks it. Smart mirrors
use a **two-way mirror** (glass or acrylic that reflects most light and lets some through) with a
screen behind it. The existing mirror stays as it is. We build a framed panel, about the size of
a 10-inch screen, that is itself a mirror on the front, and mount it on or beside the existing
mirror. Stripping the silver off part of the existing mirror is possible, but it is risky with a
sealed, lit mirror and is not planned.

## 2. In scope and out of scope

In scope:

- The panel: two-way front, screen, frame, mount.
- Showing Ruby's answers as text cards that fade after a while.
- A clock that the panel shows on its own, even when the Mac is off.
- Speaking to Ruby at the mirror, and hearing her reply there.
- Waking the screen when someone comes near (motion sensor), dark otherwise.
- A morning briefing from information already on the Mac: time, Ruby's reminders, what she
  noticed overnight in words, whether the medical layer is watching.

Out of scope for now:

- **No camera at the mirror.** If it is a bathroom, a camera there is a privacy line. The motion
  sensor tells the panel someone is near without seeing them.
- Touch on the panel, and controlling the existing mirror's light (unless it turns out to be a
  smart, app-controlled light).
- Medical alerts at the mirror. The mirror may later say what the medical layer is doing, but it
  does not raise or answer alerts until that is tested in the lab like every other medical rule.
- Internet information (weather, calendar). Each one is a separate owner decision (section 6).
- YouTube Music, genre folders and the posture hype (parked elsewhere).

## 3. How it works

```
 Mirror panel (Raspberry Pi Zero 2 W)               Mac (Ruby)
 ------------------------------------               ----------
 motion sensor -> wakes screen, opens mic
 microphone   -> speech only (voice activity) ---->  Whisper -> Ruby -> reply
 speaker      <----------------------------------  Ruby's voice (Kokoro, rendered on the Mac)
 screen       <----------------------------------  text cards (her answer, the briefing)
 clock        (drawn by the Pi itself)
```

- **Link:** the home Wi-Fi, between the Mac and the Pi only. Nothing goes to the internet. A
  shared key pairs the two, so nothing else on the network can put text on the mirror or listen.
- **Hearing:** the microphone is open only while the motion sensor sees someone, and only stretches
  of speech are sent to the Mac. Nothing is recorded or kept, as with Ruby's hearing today.
- **The screen:** the Pi draws white text on black with a small program of its own (not a web
  browser, which is slow on a Zero 2 W). Black stays mirror; only text shows.
- **When the Mac is asleep or away:** the panel shows the clock and "Ruby is offline". It never
  pretends she heard you.

## 4. Hardware

Economical build: about ₹5,500 to ₹8,000, more if a new screen is bought instead of reused.

| Part | What and why | Price (approx.) | Where to buy |
|---|---|---|---|
| Computer | Raspberry Pi Zero 2 W. Wi-Fi built in, enough for a screen, mic and speaker. | ₹1,550 (₹2,116 with header pins soldered, which the mic board needs) | Robu.in, Robocraze; Amazon.in often costs more |
| Microphone + speaker output | ReSpeaker 2-Mics Pi HAT: two mics and a speaker connector on one board that sits on the Pi. | ₹1,380 at iotwebplanet (often out of stock); ₹1,800 to ₹2,000 elsewhere | iotwebplanet, Tanotis, Robu; avoid import sites asking ₹5,000+ |
| Speaker | A small 3 W, 4 to 8 ohm speaker with a JST plug for the HAT. | ₹100 to ₹250 | Robu, Amazon.in |
| Screen | **Cheapest: reuse an old monitor, laptop screen or tablet you own.** New: 10.1-inch HDMI IPS, 1024×600. A non-touch model is enough. | ₹0 if reused; ₹6,400 (Waveshare 1024×600 at Robocraze); ₹9,900 for 1280×800 | Robocraze, Robu, Evelta, Amazon.in |
| Two-way front | Option A: one-way mirror window film on a clear acrylic or glass sheet cut to size. Option B: ready-made two-way acrylic sheet. | Film ₹250 to ₹350 (Amazon.in); sheet cut locally ₹300 to ₹900 | Film: Amazon.in. Acrylic or glass: a local glass or acrylic shop cuts to size |
| Motion sensor | HC-SR501 PIR sensor. Wakes the screen when you walk up. | ₹50 to ₹150 | Robu, Amazon.in, local electronics shop |
| Storage | 32 GB microSD card (class A1). | ₹350 to ₹500 | Amazon.in |
| Power | Official 5 V 2.5 A micro-USB supply for the Pi, plus the screen's own supply. | ₹500 to ₹700 | Robu, Robocraze, Amazon.in |
| Cables | Short mini-HDMI to HDMI cable (the Zero 2 W has mini-HDMI). | ₹200 to ₹300 | Amazon.in |
| Frame | A shadow-box photo frame or a simple wooden box from a carpenter, deep enough for the screen and Pi. | ₹500 to ₹1,000 | Local frame shop or carpenter, Amazon.in |

**Can everything come from Amazon India?** Almost all of it, but it is not the best place for
the Raspberry Pi: Amazon.in sellers mark Pis up a lot (a Pi 5 2 GB was around ₹11,000 there in
2026). Buy the Pi and the mic board from an Indian electronics store (Robu.in, Robocraze,
ThinkRobotics, Evelta). The film, SD card, cables, PIR and speaker are fine on Amazon.in. The
acrylic or glass is cheapest cut to size at a local shop.

**Cheapest way to test first (about ₹1,000):** if you have an old Android phone or tablet, put it
behind a piece of mirror film in a frame. It already has a screen, a mic, a speaker and Wi-Fi.
This tests the look and the idea before buying the Pi. It is not the final build: a battery left
on charge all day can swell, and a phone is harder to make part of Ruby than a Pi.

## 5. Plan

Each step ends with something to try, as the medical plan does.

1. **Decide and buy** (section 6), then order the parts.
2. **On the desk:** the Pi and the screen on a table, no mirror. Ruby on the Mac sends text, and
   it appears on the screen. Measured: how long from her answer to the text appearing.
3. **Voice at the mirror:** the mic board and speaker. The motion sensor opens the mic; you say
   "Ruby, ..." at the Pi and she answers through its speaker and screen.
4. **The panel:** film or two-way acrylic, frame, mount. Tune brightness so text is clear and the
   rest stays a mirror.
5. **Morning briefing:** what she shows when you walk up in the morning, from what is on the Mac.

## 6. Decisions for the owner

1. **Where is the mirror?** If it is a bathroom: water and mains power need care. The Pi and the
   supplies stay out of splash zones, in a ventilated box, on a properly installed socket; ask an
   electrician if a new socket is needed. Steam can fog the panel.
2. **A screen you already own?** An old monitor, laptop or tablet cuts the cost the most.
3. **The local network exception.** The project's rules allow no networking except Ruby's
   OpenAI turns. The mirror needs a second exception: Mac to Pi over the home Wi-Fi only, never the
   internet. It would be written into `AGENTS.md`.
4. **Keeping the Mac awake in the morning.** Ruby runs on the Mac. If it sleeps overnight, the
   mirror can only show the clock. Options: a scheduled wake (macOS `pmset` can wake the Mac at a
   set time each day), or leaving it awake on power.
5. **Internet information, later:** weather and Google Calendar would each be another exception.
   Decide one at a time, or not at all.
6. **Budget cap**, so the parts list can be cut to fit it.

## Sources for prices

- Raspberry Pi 5 prices in India: [ThinkRobotics guide](https://thinkrobotics.com/blogs/product-reviews-buying-guides/raspberry-pi-5-price-india-complete-cost-analysis-and-buying-guide), [IoTAdda](https://iotadda.com/article/16gb-raspberry-pi-5-price-india-what-to-buy), [Amazon.in price history, Pi 5 2 GB](https://pricehistory.app/p/raspberry-pi-5-2gb-ram-single-board-dhifMJIm)
- Raspberry Pi 4 2 GB: [Robu.in](https://robu.in/product/raspberry-pi-4-model-b-with-2-gb-ram/), [Robocraze](https://robocraze.com/products/raspberry-pi-4-model-b-2gb-ram)
- Raspberry Pi Zero 2 W: [Robu.in category](https://robu.in/product-category/raspberry-pi-zero/), [ThinkRobotics stock guide](https://thinkrobotics.com/es/blogs/product-reviews-buying-guides/raspberry-pi-zero-2-w-stock-availability-guide-and-smart-buying-strategies-in-india)
- ReSpeaker 2-Mics Pi HAT: [iotwebplanet](https://www.iotwebplanet.com/product/respeaker-2-mics-pi-hat), [Tanotis](https://www.tanotis.com/products/seeed-studio-respeaker-2-mics-pi-hat)
- 10.1-inch screens: [Robocraze Waveshare 1024×600](https://robocraze.com/products/waveshare-10-1inch-hdmi-lcd-touch-screen-lcd-1024-600-supports-raspberry-pi), [Robocraze Waveshare 1280×800](https://robocraze.com/products/waveshare-10-1-hdmi-ips-touch-display-1280-800-toughened-glass-optical-bonding), [Evelta](https://evelta.com/10-1inch-hdmi-lcd-b-with-case-1280-800-ips-waveshare)
- Two-way acrylic: [IndiaMART, Ahmedabad](https://www.indiamart.com/proddetail/two-way-acrylic-mirror-sheet-22991267612.html), [Amazon.in search](https://www.amazon.in/two-way-mirror-sheet/s?k=two+way+mirror+sheet)
- Mirror film on Amazon.in: [price history, Sunbird film](https://price-history.in/product/sunbird-window-film-privacy-one-way-mVQsjs2h), [Cosmos Star film](https://www.pricebefore.com/cosmos-star-way-mirror-privacy-window-b0bbrjthxr-m1350426.html)
- PIR sensor: [Indian Hobby Center](https://www.indianhobbycenter.com/products/pir-motion-detector-sensor-module), [IndiaMART listing](https://m.indiamart.com/proddetail/pir-motion-detector-sensor-module-hc-sr501-2856797226612.html)
- Ready-made smart mirrors, for comparison: [buying guide](https://www.lightmirror.in/the-ultimate-smart-mirror-buying-guide-2025-bluetooth-android-touch-control-mirrors-in-india/), [Philips Smart Wi-Fi Mirror](https://in.shop.lighting.philips.com/products/philips-smart-wi-fi-mirror)
