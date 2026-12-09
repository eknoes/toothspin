---
layout: default
title: FAQ
description: Common questions about ToothSpin, Bluetooth adapters and Music Assistant.
lede: Common questions and what to do when something doesn't work.
---

**Setup**

- [Do I need a second Bluetooth dongle?](#second-dongle)
- [How do I keep Home Assistant off ToothSpin's dongle?](#ignore-dongle)
- [Which adapter is hci0, which is hci1?](#which-adapter)
- [Do I need the Music Assistant token?](#token)
- [Which Music Assistant versions work?](#ma-versions)
- [Does it work without Music Assistant?](#without-music-assistant)
- [Where is ToothSpin in Home Assistant?](#sidebar)

**Using it**

- [How do I put ToothSpin on my phone's home screen?](#home-screen)
- [My phone doesn't find ToothSpin](#not-found)
- [The phone shows ToothSpin as a computer](#computer)
- [It's connected, but nothing plays](#no-sound)
- [Why doesn't Music Assistant show the song title?](#metadata)
- [Why no aptX, LDAC or other higher-quality codecs?](#codecs)
- [Why are the speakers off after a long pause?](#long-pause)
- [Can several phones play at once?](#several-phones)
- [Can two speakers play as one, e.g. a stereo pair?](#stereo-pair)
- [How do I stop a speaker from getting too loud?](#max-volume)
- [Can I take phone calls through it?](#calls)

**Trouble**

- [ToothSpin says something is wrong](#setup-problems)
- [Some speakers won't group, or won't leave a group](#grouping)
- [Why does ToothSpin decide about pairing on my other adapters?](#other-adapters)
- [Something else](#other)

## Setup

### Do I need a second Bluetooth dongle? {#second-dongle}

No, but it's recommended. ToothSpin can share an adapter with Home
Assistant, whose Bluetooth integration only scans for small devices like
sensors. While it scans, phones may drop out or stutter. A cheap USB dongle
just for ToothSpin avoids that.

### How do I keep Home Assistant off ToothSpin's dongle? {#ignore-dongle}

In **Settings → Devices & services → Bluetooth**: choose **Ignore** if the
dongle is listed under *Discovered*, or open it and **disable** it (⋮ menu)
if it was added. Then set ToothSpin's **Bluetooth adapter** to it, or to
`auto`.

### Which adapter is hci0, which is hci1? {#which-adapter}

ToothSpin's log names the adapter it uses, and if the configured one
doesn't exist, ToothSpin lists the ones it found. Or set `auto`: it picks
one Home Assistant doesn't use.

### Do I need the Music Assistant token? {#token}

It's strongly recommended. Without it you can't pick speakers in ToothSpin,
the phone's volume buttons don't control the speakers, and you pair each
phone with Music Assistant by hand. Create one in Music Assistant (your
profile → **Tokens** → **Create token**) and paste it into ToothSpin's
configuration.

### Which Music Assistant versions work? {#ma-versions}

2.10.14 or newer. The 2.11 betas ship changing Sendspin versions; if one
doesn't match, ToothSpin says so too.
With an older version, ToothSpin says so in **Finish setup**.

### Does it work without Music Assistant? {#without-music-assistant}

With Sendspin speakers, yes: **ToothSpin Standalone** runs its own Sendspin
server. If all you want is the phones over Bluetooth, on Sendspin speakers
only, it's the simpler choice; for anything else, pair ToothSpin with Music
Assistant. The two side by side:
[ToothSpin or ToothSpin Standalone?]({{ '/install.html#standalone' | relative_url }})

### Where is ToothSpin in Home Assistant? {#sidebar}

In the sidebar. If you removed it: **Settings → Apps → ToothSpin → Show in
sidebar**.

## Using it

### How do I put ToothSpin on my phone's home screen? {#home-screen}

With the Home Assistant Companion app (Android):

1. Open **Settings → Companion app → Manage shortcuts** and add a shortcut,
   e.g. labelled *ToothSpin*.
2. Choose the type **Dashboard**, and enter `/app/8558c230_toothspin` as
   *Dashboard view or Dashboard* (it takes any page, not only dashboards).
   For **ToothSpin Standalone**, enter `/app/8558c230_toothspin_standalone`.
3. Save it, then long-press the shortcut to pin it to the home screen.

That path is ToothSpin's page in Home Assistant; it's in the address bar
when you open ToothSpin from the sidebar. The shortcut uses Home
Assistant's login and also works away from home.

Without the Companion app: set a port for the web interface in the app's
**Network** section (e.g. `8080`) and use "Add to Home screen" in the
phone's browser on `http://<Home Assistant>:8080/`. That page has no login,
so only use it at home.

### My phone doesn't find ToothSpin {#not-found}

Phones can only pair while pairing is open: press **Add device** in
ToothSpin, then search on the phone within two minutes. Paired phones
connect like to any Bluetooth speaker.

### The phone shows ToothSpin as a computer {#computer}

The adapter's device class says "speaker": the Home Assistant Apps set it
when they start, Docker installs through `main.conf`. Phones that paired
before may keep the old icon until they pair again. Audio works either way.

### It's connected, but nothing plays {#no-sound}

- If **Finish setup** asks to *Let ToothSpin receive the phones' audio*, do
  that first: Home Assistant's own audio service grabs it otherwise.
- Switch on a speaker on the phone's card (needs the token), or play the
  phone's input from Music Assistant: select a player, **Browse**, pick the
  input, **Play**.
- The input only exists once the phone is paired with Music Assistant. With
  a token that happens by itself; otherwise press **Allow pairing** on the
  phone's card and enter the code in Music Assistant.

### Why doesn't Music Assistant show the song title? {#metadata}

Sendspin, the protocol between ToothSpin and Music Assistant, can't send an
input's title, artist or cover yet, only its audio. ToothSpin's own app
shows title, artist and cover on the phone's card, as far as the phone
reports them. Support in Sendspin is being discussed
([Sendspin/backlog#56](https://github.com/Sendspin/backlog/issues/56)).

Covers only come from phones that offer them over Bluetooth (Android does).

In [standalone mode]({{ '/install.html#standalone' | relative_url }}),
ToothSpin is the Sendspin server itself and sends title, artist, album,
cover and the track's position to speakers with a display.

### Why no aptX, LDAC or other higher-quality codecs? {#codecs}

ToothSpin offers phones only AAC and SBC, on purpose:

- **Fewer dropouts.** Phones pick the highest-bitrate codec offered. aptX HD
  and LDAC send 500-990 kbit/s, AAC and SBC 200-350. On a USB dongle,
  especially with several phones at once, the high bitrates drop out much
  sooner.
- **Little to gain.** AAC at the bitrates phones use is hard to tell from the
  original. ToothSpin passes the audio on as 48 kHz, 16-bit, so the
  high-resolution extras of LDAC or aptX HD wouldn't reach the speakers.
- **LDAC can't be received at all.** Sony's open-source LDAC library can only
  send, not receive.

iPhones only send AAC and SBC anyway.

### Why are the speakers off after a long pause? {#long-pause}

ToothSpin keeps a paused phone's speakers for 10 minutes. After that, Music
Assistant lets them go, and resuming doesn't switch them back on: switch
them on again in ToothSpin.

That's a known limitation: taking the speakers back by itself could cut off
what someone else started on them meanwhile. It's on our backlog.

In [standalone mode]({{ '/install.html#standalone' | relative_url }}),
nothing else plays on the speakers, so they stay switched on however long
the pause: they go quiet while the phone pauses and play again when it
resumes.

### Can several phones play at once? {#several-phones}

Yes. Each phone is its own input and plays on its own speakers.

### Can two speakers play as one, e.g. a stereo pair? {#stereo-pair}

With Music Assistant: make them a sync group there; ToothSpin then offers
the group like a speaker. In
[standalone mode]({{ '/install.html#standalone' | relative_url }}): under
**Speaker groups** (top right in ToothSpin), group and name them. The
phones' cards then show just the group.

### How do I stop a speaker from getting too loud? {#max-volume}

Set its **Maximum volume** in Music Assistant's player settings.
ToothSpin's **Maximum start volume** also turns a loud speaker down when a
phone starts on it. Speakers showing **Fixed volume** are set on the
speaker or its amplifier.

In standalone mode there's no Music Assistant to cap it: use **Maximum
start volume**, or limit it on the speaker or its amplifier.

### Can I control it from Home Assistant? {#home-assistant-entities}

Yes: with an MQTT broker (the **Mosquitto broker** App and the **MQTT**
integration), ToothSpin adds a **Pair a device** button and, per phone, a
**Speaker** dropdown and a switch per speaker to Home Assistant. With
Docker or Podman, point `MQTT_URL` at the broker Home Assistant uses, e.g.
`mqtt://user:password@192.168.1.10:1883`.

With Music Assistant, the dropdown and switches need the
[token](#token); without, there's only the pairing button.

### Can I take phone calls through it? {#calls}

No. ToothSpin only receives music, no calls.

On Home Assistant, its own audio service offers calls on every Bluetooth
adapter, ToothSpin's included. ToothSpin turns those down, so some phones
say they can't connect even though the music plays. To stop that, turn off
**Phone calls** for ToothSpin in the phone's Bluetooth settings (the gear
next to it).

## Trouble

### ToothSpin says something is wrong {#setup-problems}

Anything left to set up shows up as **Finish setup** at the top of the app.
Tap it for the steps, with links into Home Assistant. It goes away once
done; ToothSpin works meanwhile.

<figure class="shot">
  <img src="{{ '/assets/screenshots/setup-collapsed.png' | relative_url }}" width="448"
    alt="Finish setup, collapsed: two things to do">
</figure>

If ToothSpin can't start at all, it says why instead, also as a Home
Assistant notification, and starts by itself once that's fixed.

<figure class="shot">
  <img src="{{ '/assets/screenshots/setup-blocked.png' | relative_url }}" width="448"
    alt="No Bluetooth adapter found, with steps to fix it">
</figure>

### Some speakers won't group, or won't leave a group {#grouping}

ToothSpin says *Music Assistant didn't group … with …*, or Music Assistant
shows an error like *set_members needs to be implemented*. Often only one
direction fails: the speaker can lead a group, but not join one.

Usually Music Assistant has a stale or reused device: an old player entry
with the same ID, e.g. from a Raspberry Pi that was a Squeezelite player
before it became a Sendspin speaker. Music Assistant then mixes the two up.

Remove the old entry in Music Assistant (**Settings → Players**) and add the
speaker again if needed. If that doesn't help,
[open an issue](https://github.com/eknoes/toothspin/issues).

### Why does ToothSpin decide about pairing on my other adapters? {#other-adapters}

Bluetooth on Linux (BlueZ) asks one program per machine whether a device
may pair, the *default agent*, and it asks about every adapter, not just
one. ToothSpin has to be that agent to keep strangers off its own adapter.
So it also gets asked about the others, e.g. the one Home Assistant uses for
its Bluetooth devices, and has to answer: no answer counts as a refusal.

The option **Pairing on other Bluetooth adapters** (`OTHER_ADAPTERS_PAIRING`)
sets the answer:

- `accept` (default): pairings on the other adapters go through, e.g. ones
  Home Assistant starts. Whether an adapter can be paired with at all stays
  up to whoever uses it.
- `refuse`: no device can pair with them, Home Assistant included. Choose
  it if nothing else on the machine pairs Bluetooth devices.

Devices already paired with another adapter connect either way, and
ToothSpin's own adapter only ever accepts pairing while you've opened it.

### Something else {#other}

Check the log (**Settings → Apps → ToothSpin → Log**) and
[open an issue](https://github.com/eknoes/toothspin/issues) with it.
