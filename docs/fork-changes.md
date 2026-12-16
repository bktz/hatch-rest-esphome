# What differs from stock

Compared with Hatch's own firmware on a Rest or Rest+ (2nd gen).

## Gone

- The Hatch account, the cloud and the phone app.
- Updates from Hatch.

## The same

- The light, the sounds on the card, the volume and brightness buttons, the clock and the child lock.
- The touch ring: tap to step through your favorites, hold to turn off.
- Rest+: battery, charging base, power button, the status lights underneath when tipped.
- Light and sound fade in and out as before.

## New

| | |
|---|---|
| A page of its own | Set-up, colors, sounds, favorites and schedules from any browser on your Wi-Fi. |
| Everything on the device | Favorites, schedules and the clock work with no internet and no Home Assistant. |
| Schedules | Bedtime and wake-up with a slow light, a slow sound, a length, a wind-down, skip-once and run-once. |
| Wake-up alarm | A schedule can be an alarm with a snooze: tap the top to snooze, hold to end. |
| Sunrise colors | A schedule's slow light can rise from deep red through amber to its own color. |
| Light effects | Rainbow, Candle, Ocean, Breathing and With the sound. |
| My recordings | MP3, WAV, or any audio converted in the browser, sent from the page or the Home Assistant card; Record where the browser allows the microphone. |
| Time zone | Chosen on the page, else Home Assistant's, else the set-up phone's. |
| After a restart or power cut | It goes back to what was on, which ends at its own time. |
| Battery (Rest+) | Level and power source on the page. |
| Status lights (Rest) | Wi-Fi and lock. |
| Travel mode (Rest+) | Wi-Fi off away from home, the page on a button press, back by itself at home. |
| Its own network | Once it has a Wi-Fi, changes over the Hatch's own network need two presses of the bottom button; updates, start over, the page password and recordings only over the home Wi-Fi. |
| Night-light button | Its color and brightness are yours to set. |
| Home Assistant | An ESPHome device; a [dashboard card](https://github.com/redi2001/hatch-rest-card) that keeps the touch ring and schedules on the Hatch; blueprints for the buttons. |
| Music | A media player for Home Assistant and Music Assistant: Spotify, AirPlay, web radio. Web sounds can be kept on the card. |
| Updates | From this repository, signed, on request or nightly, with an early channel. A version that does not prove itself is replaced by the previous one. |
| One image | The same firmware on the Rest and the Rest+. |
| Start over | Hold the buttons to wipe it before handing it on. |

How it is built: [config guide](rest-plus-2-esphome.md), [the page](web-page.md), [releases](release.md),
[Rest+ power](rest-plus-power.md), [Rest+ indicators](rest-plus-indicators.md).

## Change log

| Version | Changes |
|---|---|
| 2026.12.71 | **Bluetooth speaker** keeps the page and Home Assistant available over Wi-Fi. Switch modes with the Bluetooth Speaker button in Home Assistant or three quick presses of the bottom button when unlocked. Each switch restarts the Hatch. After 30 minutes without Bluetooth audio it returns to normal. Sendspin and firmware updates pause in speaker mode. **Playback and Wi-Fi** improve FLAC startup and recovery after interruptions, use less memory for sound lists and retry a weak first access point scan at startup. |
| 2026.12.41 | First release. |
| 2026.12.48 | The original firmware's saved settings are left alone (up to 2026.12.41 they were erased at every start). A restart waits for the bottom button to be let go. The page keeps answering right after a restart with Home Assistant, Music Assistant and a browser connected. Light effects Aurora, Sunset and Twinkle; "With the sound" follows quiet stories too and is the one sound effect; an effect tapped again is off. The page redrawn: what is on now in the top row of every screen, Light as three cards (Color, Effect, Clock), one slider design, the timer on one line, Settings as a list of groups, a 24-hour switch, the clock's own text, early updates as a switch. The battery shows its level on its icon and About says how long a full charge is away. The sound list is read by itself. `/api/stock` hands over the favorites file the original app kept on the card. Bluetooth-speaker mode as a build of its own (`hatch-release-bluetooth.yaml`). |
| 2026.12.50 | The favorites made in Hatch's app can be brought over to the touch ring (Settings, Sound and buttons, Hatch app favorites): the routines the original firmware kept on the card are read in the order of its ring. `/api/stock` hands that file over whole (earlier versions sent one byte of it). |
| 2026.12.52 | Home Assistant is told when the next schedule starts (**Next Schedule**, **Next Schedule Name**) and when what is on turns off (**Turns Off**), as timestamps to show and to start automations from; two buttons start or skip the next schedule. "Favorites" in the page and the messages; the Shake option is now "Next favorite" (an automation that sets it by its old text needs the new one). |
| 2026.12.53 | The favorites made in Hatch's app can be brought over from the Home Assistant card too (card 1.9.0): the action `hatch_stock` hands the file over through Home Assistant. |
| 2026.12.54 | Settings, About is shorter by one line. |
| 2026.12.68 | **Buttons:** Settings has a Buttons screen. Child Lock shows what the buttons are, Unlocked or Locked, and a tap changes it; "Lock automatically" (at set times, or while light or sound is on) replaces "Lock by itself", and tapping Unlocked while it is locked automatically unlocks it until the next time it would lock. Under Program buttons each button has two switches: Control Hatch (off: the button no longer changes the Hatch) and Sent to Home Assistant (its tap, double tap, triple tap and hold, for your own automations). Under Night light button the light that button turns on is chosen on the screen (color, brightness, Save) without lighting the Hatch, or taken from the light as it is. "Sound and buttons" is now "Sound". The Home Assistant card shows the same four screens from the same file (`page/buttons.js`), so the two cannot drift apart. Home Assistant has a new binary sensor, Buttons Locked (on whenever the buttons are locked, by hand or automatically). A button's event now carries the Hatch's own name in `device` (`hatch-1a2b3c`; every Hatch on the release image sent `hatch` before), so an automation can tell one Hatch from another. **Changed for automations:** one that matches `device: hatch` needs the Hatch's own name. **Keep Same Sound** (a switch in Home Assistant, off unless switched on): a schedule or a routine step whose looping sound is already playing keeps it playing and only moves the volume, instead of fading it out and starting it again. **Phone alerts:** a Home Assistant blueprint tells your phone when a Hatch is offline, on battery, low on battery, missed a schedule, restarted itself, lost power, has no sounds or is silent ([Phone alerts](your-hatch.md#phone-alerts)). **The page's tabs:** Play, Schedule, Settings, as in the Home Assistant card. The touch ring is the third part of Play, next to Sound and Light, and Play opens on the part that is on. **The page and the Home Assistant card look the same:** the sound's row (mute, volume, pause) is on every screen, the sounds are large picture tiles, and both draw from one stylesheet and one icon set. **One editor:** the page and the card edit a touch-ring item or a schedule with the same editor; a step's length is chosen from a list ("Other…" takes seconds), and a new schedule can copy a touch-ring item's steps. |
| 2026.12.63 | **Installing:** one download with everything in it (on Windows no Python to install; on a Mac or Linux one script). The installer finds the computer's address, fetches the firmware, chooses the Hatch and the install route by itself. A new Hatch joins the Wi-Fi it was on with Hatch's app by itself and takes its time zone; at set-up the Hatch's address is copied at the tap on Connect. **Spoken messages** have a switch (Settings, Sound and buttons; **Spoken Messages** in Home Assistant): the Hatch speaks for the set-up and for a button on the Hatch, no longer for travel mode or starting over asked from the page or Home Assistant. A button's line is said over a sound that plays, and the sound comes back after it. The travel-mode hold works at once after leaving travel mode. Restarts that are asked for do not count against going back to what was on, nor against the page's own start net. **Starting over** also forgets the Wi-Fi and settings the original firmware kept. **The page:** schedules made in Hatch's app can be brought over (from the Home Assistant card too, 1.10.0 or later); title and artist of music from another app; the battery shows a bolt whenever the Hatch is on power. **Home Assistant:** an **IP Address** sensor; a sound keeps playing when it is asked for again while its volume changes (contributed by rohanpandula). Turning everything off (holding the top, the Off button, Home Assistant) no longer lets a short piece of the sound be heard again after the fade (reported and fixed by bktz). **One sound list everywhere:** Home Assistant's Stock Sound list now has the names the page and the card use, for the same files: White Noise, Ocean, Rain, Birds, Wind, Water, Dryer, Heartbeat, Fan, Thunderstorm, Brahms Lullaby, Twinkle, Rockabye, Crickets, then "Ocean (older recording)", "Rain (older recording)" and "Birds (older recording)". It also says what plays when something else started it. **Changed for automations:** the choices Pink Noise, Stream and Brahms are now White Noise, Water and Brahms Lullaby; Ocean, Rain and Birds are the newer recordings (quieter at the same volume), and the ones they played before are the "(older recording)" choices. Favorites and presets saved before keep the sound they had. With the Home Assistant card, use 1.15.0 or later. |
| 2026.12.55 | The schedules made in Hatch's app can be brought over as well as the favorites, on the Hatch's page and in the Home Assistant card (card 1.10.0): each keeps its time, its days and its length. |
