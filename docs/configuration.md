# Configuration

## Contents

- [SD Card content](#sd-card-content)
- [config.ini](#configini)
- [MiSTer IP address](#mister-ip-address)
- [Artwork download order](#artwork-download-order)
- [The image screen](#the-image-screen)
- [Standby and clock](#standby-and-clock)
- [Board-specific options](#board-specific-options)
- [Web interface](#web-interface)
- [Firmware updates](#firmware-updates)
- [All keys at a glance](#all-keys-at-a-glance)
- [RetroAchievements](#retroachievements)

## SD Card content

The microSD card must be formatted as **FAT32**. exFAT is not read by the
display, and cards larger than 32 GB are often shipped as exFAT, so reformat
before use if in doubt.

The repository includes a ready-to-use microSD card layout under
`SD_card_content/`. Choose the subfolder that matches your hardware,
copy its contents to the **root** of your microSD card, and edit
`config.ini` with your credentials before first boot.

All other core and game images are downloaded automatically from
ScreenScraper the first time that core or game is detected.
Alphabetical subfolders (`/cores/B/`, `/cores/C/`, …) are created
on demand by the firmware — you do not need to create them manually.

Two files in that layout are worth knowing about when you update a card that
is already in use, because the firmware looks for them by name:

| File | Boards | Purpose |
|---|---|---|
| `/cores/logo_standby.565` | all | The MiSTer logo shown in [standby](#standby-and-clock), as raw pixels. Without it the display falls back to a JPEG logo, which shows faint blotches in flat colours, or to plain text. |
| `/c6_firmware.bin` | Guition | Firmware for the WiFi coprocessor, used only when the one on the board is too old to connect — see [Guition](#guition-jc8012p4a1c). |

The [web interface](#web-interface) can upload both without taking the card
out.

## config.ini

All user configuration lives in a single file placed in the **root** of the
microSD card: `/config.ini`. The sketch reads it at boot before
connecting to WiFi, so no credentials need to be hardcoded in the source.
The same `config.ini` format is used by all hardware targets (Tab5, CYD,
and future ports).

```ini
[wifi]
ssid=YOUR_WIFI_SSID
password=YOUR_WIFI_PASSWORD

[mister]
; IP address of the MiSTer. Blank = auto-discover it on the LAN (recommended
; with a single MiSTer). Set = use that MiSTer and no other.
ip=

[screenscraper]
ss_user=YOUR_SS_USERNAME
ss_pass=YOUR_SS_PASSWORD
; Advanced: only to use your own developer account instead of the built-in one
;ss_dev_user=
;ss_dev_pass=
```

Any key that is absent keeps the built-in default, so a `config.ini` written
for an earlier version keeps working after a firmware update — new options
simply stay at their defaults until you add them. Every key is documented
inside `config.ini` itself, with a comment explaining each option, and
[summarised below](#all-keys-at-a-glance). To adopt new keys, copy their lines
from the `config.ini` under `SD_card_content/` for your board.

Section headers such as `[ui]` only organise the file: the display matches
keys by name, so a key works under whichever section it is written.

After the first boot you no longer need to take the card out to change a
setting: the [web interface](#web-interface) edits the file from a browser.
Settings are read once at startup, so a change takes effect after a reboot.

## MiSTer IP address

The display locates the MiSTer automatically at boot via UDP broadcast —
no static IP is needed on the MiSTer and no value is required in `config.ini`.

With `ip=` blank the display adopts the first MiSTer that answers the
broadcast. That is what you want with a single MiSTer, but with several on
the same network you cannot choose which one answers first.

Setting `ip=` pins the display to that MiSTer: it never adopts a different
one, even while the pinned MiSTer is powered off. Set it when:

- you have **several MiSTers** and want each display to follow a specific one;
- your router blocks UDP broadcast (uncommon in home networks).

```ini
[mister]
; example only — use your MiSTer's actual IP
ip=192.168.1.50
```

To keep that address stable across reboots, give the MiSTer a fixed IP:
reserve a DHCP lease for its MAC in your router's admin panel (simplest, no
changes on the MiSTer), or set a static address by editing
`/etc/dhcpcd.conf` on it.

## Artwork download order

The sketch downloads artwork from ScreenScraper for each core and game it
encounters. If an [artwork pack](installation.md#artwork-packs-optional) is
installed on the MiSTer, the pack image is used first for games and the
settings below only apply when the pack has none; core images always come
from ScreenScraper. You can control which image types are tried and in what
order via keys in the `[images]` section of `config.ini`:

| Key | Used for |
|---|---|
| `core_media_order` | System-level art (non-arcade cores) |
| `arcade_subsystem_media_order` | Arcade subsystem art (CPS1, Sega Classics…) |
| `arcade_media_order` | Arcade game ROMs |
| `game_media_order` | Non-arcade game ROMs (consoles, computers) |

Each value is a comma-separated list of tokens tried left to right until one
download succeeds. Available tokens:

| Token | Description |
|---|---|
| `wheel-steel` | Steel/metallic background logo wheel |
| `wheel-carbon` | Carbon fibre background logo wheel |
| `wheel` | Plain/transparent background logo wheel |
| `box3d` | 3-D rendered box art |
| `box2d` | 2-D flat box scan |
| `fanart` | Fan-made promotional art (often landscape format) |
| `marquee` | Arcade cabinet marquee header |
| `screenshot` | In-game screenshot; falls back to the title screen when there is none |
| `titlescreen` | Title screen only |
| `photo` | Real photograph of the hardware |
| `illustration` | Hardware illustration |
| `mix1` | Recalbox composite mix, version 1 |
| `mix2` | Recalbox composite mix, version 2 (`mix` is accepted as an alias) |
| `screenmarquee` | **System-level only.** Marquee-style system image that fills the frame |
| `background` | **System-level only.** System wallpaper (not in the default order) |

Box and game artwork (`box3d`, `box2d`, `fanart`, `marquee`, `screenshot`,
`titlescreen`, `mix1`, `mix2`) exists per game, not per system, so those tokens
belong in `game_media_order` and `arcade_media_order`. Listing them in
`core_media_order` or `arcade_subsystem_media_order` only spends requests that
cannot succeed. The other way round, `screenmarquee` and `background` only
exist per system.

**Region order within each token** — the `region=` key in `[screenscraper]`
controls which regional variant is tried first. The remaining regions follow
in fixed order, then ScreenScraper's own `ss` region (what an upload carries
when the contributor set none, and often the only region a box exists in),
and the no-region generic variant is tried last. For example, with
`region=eu` and token `box3d` the sequence is:
`box-3D(eu)` → `box-3D(wor)` → `box-3D(us)` → `box-3D(jp)` → `box-3D(ss)` → `box-3D`.

Default orders applied out of the box:

```ini
core_media_order=wheel-steel,wheel-carbon,wheel,screenmarquee,illustration,photo

arcade_subsystem_media_order=wheel-steel,wheel-carbon,wheel,screenmarquee

arcade_media_order=fanart,marquee,wheel-carbon,wheel-steel,wheel,box3d,box2d,screenshot

game_media_order=box3d,box2d,wheel-carbon,wheel-steel,wheel,fanart,marquee,screenshot
```

## The image screen

While a game is loaded the display shows artwork full screen. These keys decide
what it shows and how:

| Key | Default | What it does |
|---|---|---|
| `image_mode` | `rotate` | `rotate` alternates game artwork and system artwork; `game` and `system` stay on one and never switch; `cycle` stays on the game and alternates its screenshot, title screen and box, all from the artwork packs on the MiSTer (the `<system>_snap` and `<system>_title` pack databases are needed; kinds the pack does not have are skipped). A game with no artwork of its own still falls back to the system image. |
| `core_image_timeout` | `30000` | How long (ms) each slide stays up in `rotate` mode. |
| `system_image_timeout` | `0` | A separate dwell (ms) for the system slide. `0` means the same as `core_image_timeout`. |
| `info_in_rotation` | `false` | Adds the GAME INFO panel to the rotation as a third slide: game image → game info → system image. No effect with `image_mode=game` or `system`. |
| `image_upscale` | `false` | Grows artwork that is smaller than the display area until it fills it, aspect preserved. |
| `image_upscale_max` | `2.5` | Ceiling on that growth, as a multiplier (1.0–2.875). |
| `screenshot_scaling` | `fill` | How screenshots and title screens fill the display area. `fill` always fills it: smaller images grow with a sharp bilinear scale (crisp pixels, slight softening on some edges), larger ones shrink by averaging. `integer` grows only by whole multiples, every pixel square, so images can stay small where the area is not quite twice their size. Box art is not affected. |
| `kiosk_mode` | `false` | Gives the whole panel to the artwork and hides the footer strip. |
| `kiosk_hide_delay_ms` | `5000` | How long the footer stays up after a tap in kiosk mode (500–600000). |
| `art_inset_left` | `0` | **Waveshare 2.8" only.** Pixels kept free on the left edge (0–120); the artwork is fitted and centred in the rest. For cases whose window is not centred on the panel — a RayCue Maclock needs about 40. Texts and the footer are not moved. |

**Upscaling** is most visible on the Tab5 and the Guition, whose panels are
larger than the source art: a wheel is 600×300 whatever the game or system, so
filling a 1280-wide panel roughly doubles it and looks blocky up close, while a
1024×512 screen marquee only needs about a quarter more and holds up well. On
the CYD boards ScreenScraper already serves most art at or above the size the
panel asks for, so the setting only reaches the short sources. At the default
ceiling of 2.5 a 600 px wheel reaches the edge of a 1280-wide panel while a
320 px screenshot stops short of it and keeps its border.

**Kiosk mode** starts with the footer hidden. One tap brings it up over the
image for `kiosk_hide_delay_ms`; a second tap then works as usual (open the
monitor, GAME INFO, or the footer buttons on the CYD boards). Artwork is
requested from ScreenScraper at the full panel height in this mode, so images
already cached on the card were fetched shorter and show a black band above and
below until they are fetched again. To refresh them, set
`force_core_redownload` and `force_game_redownload` to `true` for one boot,
then back to `false` — or delete the images you care about from the
[web interface](#web-interface).

## Standby and clock

When the MiSTer is switched off there is nothing to show, so the display dims
to a standby screen; it can do the same while the MiSTer sits in its menu. It
leaves standby on its own as soon as the MiSTer answers again or the core or
game changes, and at a touch.

| Key | Default | What it does |
|---|---|---|
| `standby_screen` | `clock` | `clock`: a large seven-segment clock, the date (with the outside temperature after it, see [Weather](#weather)), whether the MiSTer answers, and the core and game it is running. `minimal`: the MiSTer logo and a small state dot, cyan while the MiSTer answers and orange while it does not. `clock` needs a `timezone`; until one is set and the time has been fetched, `minimal` is shown, with a small *waiting for time* note while the sync is pending. |
| `standby_when_offline` | `true` | Go to standby once the MiSTer has been unreachable for `standby_offline_min` minutes. `false` turns this off. |
| `standby_offline_min` | `3` | Minutes without an answer before the MiSTer counts as switched off (1–1440). A single answer restarts the count. |
| `standby_idle_min` | `0` | Also go to standby after this many minutes without a core change, a game change, a new achievement or a touch — with the MiSTer running too, so a long session on one game will dim the screen. `0` = never. |
| `standby_in_menu` | `false` | Also go to standby whenever the MiSTer is switched on but sitting in its menu, with no core loaded. Loading a core wakes the display; a tap wakes it for half a minute. |
| `standby_menu_delay` | `0` | Seconds the MiSTer has to sit in its menu before that happens (0–86400). `0` = at once. |
| `standby_brightness` | `10` | Backlight level in standby, 0–255. `0` switches the backlight off. |
| `standby_dim` | `100` | Darkens everything the standby screen draws, as a percentage of full colour (5–100). For units whose backlight only switches on and off — see below. |

On the **Tab5 and the Guition** the logo breathes slowly at the centre of the
`minimal` screen, and the `clock` screen carries the logo too. On the **CYD
boards** the logo is fixed and the backlight does the breathing, with
`standby_brightness` as the top of the breath; their `clock` screen has no
logo.

On some Tab5 units the backlight does not dim gradually: `standby_brightness=0`
turns the screen off, but every other value looks the same. If that is what you
see, leave `standby_brightness` alone and lower `standby_dim` instead — `30` is
a good starting point. The Guition and CYD backlights dim properly, so leave
`standby_dim` at `100` there; lowering both darkens the screen twice.

The logo is `/cores/logo_standby.565` on the card: raw pixels, which reach the
screen exactly as drawn. Without it the display uses `/cores/logo_standby.jpg`
(and then `/cores/logo_mister.jpg` on the Tab5 and the Guition), though JPEG
decoding leaves faint blotches in flat colours; with none of them the name is
drawn as text. To use a logo of your own, save it as `logo_standby.jpg` — a
baseline JPEG on a black background, 400×200 at most on the Tab5 and the
Guition — and remove the `.565` file.

### Clock

The display has no clock of its own. It fetches the time from the internet
over WiFi, and it has to be told where it is:

| Key | Default | What it does |
|---|---|---|
| `timezone` | blank | One of the names below, or a POSIX TZ string. Blank: no time is fetched or shown anywhere. |
| `ntp_server` | `pool.ntp.org` | Time server. |
| `clock_24h` | `true` | `false` switches to a 12-hour clock with AM/PM. |

Pick any name whose countries share your time; daylight saving changes are
handled for the ones that have them.

| Name | Covers |
|---|---|
| `uk` | United Kingdom, Ireland |
| `portugal` | Portugal |
| `iceland` | Iceland, Ghana, Senegal, Mali |
| `spain` | Spain, France, Germany, Italy, Netherlands, Poland, Sweden |
| `nigeria` | Nigeria, Algeria, Tunisia, Angola, Cameroon |
| `greece` | Greece, Finland, Romania, Bulgaria, Ukraine, Estonia |
| `southafrica` | South Africa, Zimbabwe, Zambia, Botswana |
| `turkey` | Turkey, Saudi Arabia, Kenya, Russia (Moscow) |
| `dubai` | UAE, Oman, Georgia, Armenia, Azerbaijan |
| `india` | India, Sri Lanka |
| `thailand` | Thailand, Vietnam, Cambodia, Indonesia (Jakarta) |
| `china` | China, Taiwan, Hong Kong, Singapore, Malaysia, Philippines |
| `japan` | Japan, South Korea |
| `sydney` | Australia (Sydney, Melbourne, Hobart) |
| `newzealand` | New Zealand |
| `argentina` | Argentina, Uruguay, Brazil (São Paulo, Rio) |
| `venezuela` | Venezuela, Bolivia, Paraguay, Dominican Republic |
| `colombia` | Colombia, Peru, Ecuador |
| `useastern` | USA (New York, Miami), Canada (Toronto) |
| `mexico` | Mexico, Guatemala, Costa Rica, El Salvador |
| `uscentral` | USA (Chicago, Dallas), Canada (Winnipeg) |
| `usmountain` | USA (Denver), Canada (Edmonton) |
| `uspacific` | USA (Los Angeles, Seattle), Canada (Vancouver) |

Anywhere not listed, write a POSIX TZ string instead. Its sign is the opposite
of the usual UTC offset — UTC+1 is written `-1`:

```ini
[ui]
timezone=CET-1CEST,M3.5.0,M10.5.0/3
```

### Weather

The `clock` standby screen can show the outside temperature after the date,
as `SAT 10 OCT 2026 / 12.3°C`. It comes from [Open-Meteo](https://open-meteo.com),
which is free and needs no account or key, and is fetched only while the
display is in standby: once on entering, then every 15 minutes. Nothing is
fetched, and nothing is shown, until a location is set.

| Key | Default | What it does |
|---|---|---|
| `weather_city` | blank | A place name, looked up once per boot. |
| `weather_lat`, `weather_lon` | blank | Coordinates instead of a place name; they win when both are set. |
| `weather_unit` | `c` | `c` or `f`. |

```ini
[weather]
weather_city=New York City
```

## Board-specific options

### M5Stack Tab5

The Tab5 is the only board with a boot jingle; it and the M5Stack Core + M5GO Bottom can drive a speaker.

| Key | Default | What it does |
|---|---|---|
| `sound` | `true` | `false` silences every tone: the boot jingle and the touch-button beeps. On the M5Stack Core it silences the button tones. |
| `sound_volume` | `128` | Speaker volume, 0–255. |

### M5Stack Core Basic gen.1 + M5GO Bottom

The classic 16 MB Core Basic has no touch controller; its three physical
buttons A/B/C act as the on-screen PREV / SCAN / NEXT touch buttons, and with
the M5GO Bottom base the 10 SK6812 LEDs mirror the display state (boot
rainbow, standby breathing, OTA amber, scan chase, page-transition wipes)
with the `sound` and `sound_volume` keys above driving the GPIO25 speaker
(`sound_volume` defaults to `24` on this board, under a fifth of the Tab5 value,
because the M5GO Bottom speaker is much louder at 128). Each button plays a
soft two-note blip (PREV falls C5→G4, SCAN repeats D5, NEXT rises E5→G5) with
a short attack and an exponential decay instead of a flat square tone.
The 320×240 layout and `SD_card_content/M5StackCore/` artwork are shared with
the CYD 2.8" boards. See [PORTING.md](PORTING.md#m5stack-core-basic-gen1--m5go-bottom)
for the button map and build settings.

### Waveshare ESP32-S3-Touch-LCD-2.8 V2

Port contributed by Rick van Soest, built for a RayCue Maclock case. Beyond
`art_inset_left` above, it adds a desk-clock screen for the time the MiSTer
sits in its menu, drawn as dots on a grey LCD-style background. With
`idle_clock=true` the image screen shows three screens in turn instead of the
menu picture — the time, the year and a smiling face — each for
`idle_clock_seconds`. The time and year screens also show the outside
temperature ([Weather](#weather)), the weekday and the date. Starting a core
or game, or a tap, leaves it as usual. It needs a `timezone`; until one is set
the digits stay unlit.

| Key | Default | What it does |
|---|---|---|
| `idle_clock` | `false` | `true` turns it on. |
| `idle_clock_seconds` | `30` | How long each of the three screens stays up (5–3600). |
| `idle_lcd_left` | `0` | A black border (0–120 px) on the left; the grey area and everything on it are centred in the rest. A RayCue Maclock needs about 34. |
| `idle_day_names` | `SUN,MON,TUE,WED,THU,FRI,SAT` | Seven weekday names, Sunday first, letters A–Z. |
| `idle_date_order` | `md` | `md` shows month.day (`1.24`), `dm` day.month (`24.1`). |
| `idle_face_file` | blank | A face of your own from the SD card, see below. Blank: the built-in face. |

A face file is plain text, one row of dots per line, at most 32 columns by 20
rows: `#` is a dot, `e` an eye dot that disappears when the face blinks every
5 seconds, anything else is empty, and lines starting with `;` are ignored.
The dot size follows the grid. Save it in the root of the card and name it in
`idle_face_file`, for example `/face.txt`.

Where the ST7789 CYD has a resistive touch panel, this board's CST3530 is
capacitive, and in the Maclock case the touch does not reach through the
lens — which is why `kiosk_mode=true` is the natural choice there and why
the touch mapping is still marked beta. The panel has no MISO line, so
`/screenshot.bmp` comes out black.

### Guition JC8012P4A1C

**Chip revision.** The most recent units carry the ESP32-P4 v3 and need their
own firmware build; see
[installation.md](installation.md#guition-jc8012p4a1c) for how to tell and how
to flash it. Nothing in `config.ini` changes between the two.

**Panel revision.** Guition ships this 10.1" board with two different LCD
panels behind the same controller, and the two cannot be told apart by the
firmware. Units from **batch 2624 onward need `panel_rev=v2`**; earlier ones
need `v1`, the default. The batch is the figure in parentheses after the SKU on
the sticker at the back of the device: `101153001-V2 (2631)` is batch 2631, so
`v2`. With the wrong value the screen shows horizontal colour banding instead
of the interface — so this edit has to happen on a computer, in the card's
`config.ini`:

```ini
[ui]
panel_rev=v2
```

**WiFi coprocessor.** The ESP32-P4 has no radio of its own: WiFi runs on an
ESP32-C6 on the same board, with its own firmware. Some units ship with a
version too old to work with the display firmware — it lists your network at
full strength and then never connects. Copy `c6_firmware.bin` from
`SD_card_content/Guition/` to the **root** of the card: at boot the display
compares versions, and when the coprocessor is behind it updates it from that
file and restarts. The image is written to the coprocessor's spare slot and
only made active at the end, so a power cut mid-update leaves the old firmware
in place and the check runs again at the next boot. On a board that is already
up to date the file is ignored.

Keep the file in step with the firmware: each release ships the image its
firmware expects, so replace `c6_firmware.bin` whenever you update. Two checks
keep a mismatched file from causing trouble. An image older than the one the
firmware needs is refused before anything is written, and the connection
screen says which version the card holds and which one is needed. And if an
update completes but the coprocessor still reports its old version afterwards,
the display says so and does not try again with the same file; replacing the
file allows a fresh attempt.

## Web interface

Once the display is on your network it serves a small web interface of its own
on **port 8080**. This is the display's own IP address, not the MiSTer's — the
display shows it on the boot screen once it connects, and on the **Network**
page it is listed as **Monitor IP**, right below the MiSTer's.

| URL | What it does |
|---|---|
| `http://<display-ip>:8080/config` | Edits `config.ini` on the microSD card in a plain text editor, comments and all. Saving keeps the previous file as `config.ini.bak` on the same card, and the page offers a **Reboot** button — settings are read once at startup, so a restart is what applies them. |
| `http://<display-ip>:8080/files` | Browses the microSD card: open folders, download files, upload new ones, create folders, and delete what you no longer need. Deleting a game's artwork makes it be fetched again the next time you load it; uploading your own replaces it. |
| `http://<display-ip>:8080/files/download?path=/settings.html` | A graphical editor for the same `config.ini`: switches, sliders, drop-downs and drag-to-reorder for the media orders, grouped in tabs. Linked from the pages above. See [Settings page](#settings-page) below. |
| `http://<display-ip>:8080/update` | Firmware updates: shows the version running and the one on the MiSTer, installs the MiSTer's with a button, and installs an image uploaded from your computer. See [Firmware updates](#firmware-updates). |
| `http://<display-ip>:8080/` | The screenshot page, on the boards whose panel supports readback (2.8" CYD, Tab5, Guition). On the 3.5" boards this is a landing page instead. |

Artwork uploaded through `/files` must be **baseline** JPEG: progressive JPEGs
are rejected with a message, because the display's decoder (JPEGDEC) cannot
read them. Most image editors offer the choice when exporting. Deleting covers
files and empty folders — empty a folder before removing it.

### Settings page

`settings.html` ships in every `SD_card_content/` folder, contributed by Rick
van Soest. It is a plain HTML file on the card, served by the file browser,
so it needs no firmware support beyond the routes above: it reads
`config.ini` through `/files/download`, saves through the same route as the
text editor (so `config.ini.bak` is kept), and can reboot the display through
`/reboot`, waiting until it is back.

Only the values you change are rewritten; comments, key order and line
endings stay as they are. A commented-out key such as `;ss_dev_user=` becomes
active once you fill it in, and a known key that is missing from an older
`config.ini` is added next to its neighbours. Each field shows the comment
block from `config.ini` under "Notes from config.ini", and keys the page does
not know yet appear under "Other" with a control that fits their value. A
summary of the pending changes can be checked before saving.

On a card that is already in use, upload `settings.html` to the root through
`/files` and open the URL above (bookmark it, or add it to the home screen of
a phone).

Two keys in the `[ui]` section control the interface:

```ini
[ui]
; Disable the whole web interface. Default: true
web_config=true

; Optional password. Blank means no password, which is the usual choice on a
; home network. If set, the browser asks for it, with the username "admin".
web_password=
```

The interface is served over plain HTTP on your LAN, like the MiSTer's own
Samba and FTP shares. Note that the editor shows `config.ini` as it is, so
anyone who can reach the page can read your WiFi and ScreenScraper passwords,
and install firmware through `/update` —
set `web_password`, or `web_config=false`, if that matters on your network.
`/update` sits behind the same password, and `web_config=false` removes it
too; updates are then offered on the display only.

## Firmware updates

From 2.12.0 on, each release ships the display firmware to the MiSTer
together with the server, through the same *Update All*, MiSTer Companion or
Downloader run, into `Scripts/.config/mister_monitor/firmware/`. The display
then updates over WiFi, with no cable:

1. Update the MiSTer as usual and run `MiSTer_Monitor` once from the Scripts
   menu, so the new server is the one running.
2. The display notices that the server is newer than its own firmware and
   that the MiSTer holds an image for its board, and shows a green banner for
   12 seconds: `UPDATE TO x.y.z` / `TAP TO INSTALL`. Tap it. The display shows
   the progress and restarts on the new version; the microSD card is not
   touched.
3. If the banner passes, the version panel on the main screen turns orange
   and reads `UPDATE` / `TAP:x.y.z`. A tap on the main screen, above the
   footer buttons, brings the banner back, and a tap on the banner installs.
   The next boot offers it again too.

The version panel's colour sums it up: cyan, firmware and server match;
orange, an update is waiting; red, they differ and the MiSTer cannot fix it —
the server is older than the firmware, it carries no image for this board, or
the board needs one more flash by cable (see below). `/update` says which.

**Installing without a tap.** For a display whose screen cannot be reached,
in a case or behind a lens:

```ini
[update]
; Install an offered update by itself, without a tap. Default: false
ota_auto=true
```

The banner then reads `INSTALLING...` and the update starts on its own.

**From a browser.** `http://<display-ip>:8080/update` shows the board, the
firmware it runs and the version on the MiSTer, with an **Install from the
MiSTer** button when there is an update; it asks the server afresh each time
it is opened. The same page installs an image uploaded from your computer,
for a display that cannot reach the MiSTer or to try a build before release.
That has to be the app image for the board — the `.ino.bin` an Arduino build
leaves, or the board's `.bin` from the `firmware/` folder on the MiSTer — not
the merged image the web flasher and the release page use, which is refused
with a message.

**Safe without a cable.** The new image is written to the spare app slot
while the running firmware stays in place, and the display switches to it
only once its size, its MD5 and the image's own checksum have been verified.
A download that stops halfway or arrives damaged never starts: the display
keeps the version it had, shows why on screen, and `/update` can try again.
Keep the display powered until it restarts.

**The first update needs a cable.** Firmware 2.11.1 and earlier cannot
update itself: flash 2.12.0 once with the
[web flasher](installation.md#recommended-quick-install-web-flasher); the card
and its settings stay as they are. On the four CYD boards that flash also
moves to a partition layout with two app slots, which an update needs. A CYD
built by hand with the `Huge APP` scheme has a single slot, and the display
asks for one more flash by cable instead of offering the update. Guition
units with the ESP32-P4 v3 take that first flash through esptool-js or
esptool, as described in
[installation.md](installation.md#guition-jc8012p4a1c); after it, each of the
two Guition builds is offered its own image.

**The card is not part of an update.** New `config.ini` keys stay at their
defaults until you add them (see [config.ini](#configini)), and files a
release changes under `SD_card_content/`, such as the Guition's
`c6_firmware.bin`, have to be copied by hand; `/files` can upload them.

**Manual server installs.** The images reach the MiSTer only through the
Downloader database. A server installed by hand has no `firmware/` folder, so
the display has nothing to be offered and `/update` reports *no firmware
images on the MiSTer*: update with the web flasher instead, or upload the
image through `/update`.

## All keys at a glance

Defaults are what the firmware uses when the key is absent. Keys apply to all
eight boards unless noted.

| Section | Key | Default | What it does |
|---|---|---|---|
| `[wifi]` | `ssid`, `password` | — | Your WiFi network. No quotes around the values. |
| `[mister]` | `ip` | blank | Blank: auto-discover the MiSTer. Set: follow that MiSTer and no other — see [MiSTer IP address](#mister-ip-address). |
| `[screenscraper]` | `ss_user`, `ss_pass` | — | Your free ScreenScraper member account. |
| | `ss_dev_user`, `ss_dev_pass` | built in | Advanced: your own developer account instead of the built-in one. |
| | `region` | `wor` | Preferred artwork region, tried first: `wor`, `us`, `eu` or `jp`. |
| | `timeout` | `30000` | HTTP timeout (ms) for API requests. |
| | `retries` | `2` | Retry attempts when ScreenScraper is overloaded. |
| | `use_https` | `false` | Only enable if plain HTTP stops working. |
| `[gameinfo]` | `info_lang` | `en` | Language for synopsis and genre: `en es pt fr de it`. Falls back to English. |
| | `info_synopsis_max` | `2000` | Maximum synopsis characters stored per game (200–2000). A memory limit, not a reading length. |
| | `info_scroll_step_ms` | `2000` | Synopsis auto-scroll speed, ms per line (200–8000). Higher is slower. |
| | `info_scroll_auto` | `true` | `false` shows the synopsis still and holds the panel for 15 s. |
| | `info_in_rotation` | `false` | GAME INFO as a third slide — see [The image screen](#the-image-screen). |
| `[images]` | `base_path`, `default_image` | `/cores`, `/cores/menu.jpg` | Where artwork lives on the card, and the default image. |
| | `core_image_timeout`, `system_image_timeout` | `30000`, `0` | Slide dwell times — see [The image screen](#the-image-screen). |
| | `image_mode` | `rotate` | `rotate`, `game`, `system` or `cycle` — see [The image screen](#the-image-screen). |
| | `art_inset_left` | `0` | **Waveshare 2.8" only.** Pixels kept free on the left edge. |
| | `image_upscale`, `image_upscale_max` | `false`, `2.5` | Grow small artwork to fill the display area. |
| | `screenshot_scaling` | `fill` | `fill` or `integer` — see [The image screen](#the-image-screen). |
| | `alphabetical_folders` | `true` | Organise images in lettered subfolders (`/cores/A/`, `/cores/B/`, …). |
| | `auto_download` | `true` | Download missing artwork from ScreenScraper. |
| | `max_image_size` | `500000` | Largest image (bytes) the display will download. |
| | `download_timeout` | `30000` | HTTP timeout (ms) for image downloads. |
| | `force_core_redownload`, `force_game_redownload` | `false` | Fetch again even when a cached file exists. Set for one boot, then back to `false`. |
| | `core_media_order`, `arcade_subsystem_media_order`, `arcade_media_order`, `game_media_order` | see above | Which image types are tried, and in what order — see [Artwork download order](#artwork-download-order). |
| `[ui]` | `flip_display` | `false` | Rotate the display 180°, touch included, for cases that hold the board upside down. |
| | `touch_invert_x`, `touch_invert_y` | `false` | **CYD 3.5" only.** Mirror a touch axis for boards whose touch layer reports it reversed, such as the LCDwiki E32R35T (`touch_invert_y=true`). |
| | `kiosk_mode`, `kiosk_hide_delay_ms` | `false`, `5000` | Artwork on the whole panel, footer on tap. |
| | `standby_screen`, `standby_when_offline`, `standby_offline_min`, `standby_idle_min`, `standby_in_menu`, `standby_menu_delay`, `standby_brightness`, `standby_dim` | `clock`, `true`, `3`, `0`, `false`, `0`, `10`, `100` | See [Standby and clock](#standby-and-clock). |
| | `timezone`, `ntp_server`, `clock_24h` | blank, `pool.ntp.org`, `true` | The clock. |
| | `sound`, `sound_volume` | `true`, `128` (`24` on M5Stack Core) | **Tab5 and M5Stack Core (speaker) only.** |
| | `panel_rev` | `v1` | **Guition only.** `v2` for batch 2624 onward. |
| | `scroll_speed_ms` | `300` | Footer text scroll, ms per character step. Lower is faster. |
| | `scroll_pause_start_ms`, `scroll_pause_end_ms` | `2000`, `3000` | Pause before a scroll starts and before it resets. |
| | `web_config`, `web_password` | `true`, blank | See [Web interface](#web-interface). |
| `[weather]` | `weather_city`, `weather_lat`, `weather_lon`, `weather_unit` | blank, blank, blank, `c` | Outside temperature on the standby clock — see [Weather](#weather). |
| `[idle]` | `idle_clock`, `idle_clock_seconds`, `idle_lcd_left`, `idle_day_names`, `idle_date_order`, `idle_face_file` | `false`, `30`, `0`, `SUN,…,SAT`, `md`, blank | **Waveshare 2.8" only.** The menu-time desk clock — see [Waveshare](#waveshare-esp32-s3-touch-lcd-28-v2). |
| `[update]` | `ota_auto` | `false` | Install an offered firmware update by itself, without a tap — see [Firmware updates](#firmware-updates). |
| `[debug]` | `debug` | `false` | Verbose output on the serial monitor. |

## RetroAchievements

RetroAchievements is configured **on the MiSTer**, not on the display's
microSD card: the server does the hashing and talks to the RA API, and the
display only renders what the server reports.

### Credentials

The first time the server starts it creates an editable template at:

```
/media/fat/Scripts/.config/mister_monitor/ra_credentials.ini
```

Open it and fill in your RetroAchievements username and your **Web API key**
(retroachievements.org → *Settings* → *Applications*):

```ini
[retroachievements]
username=YourRAUsername
api_key=YourWebAPIKey
```

An existing file is never overwritten by updates, so your configuration
survives every new server version. Without the file the RetroAchievements
page simply reports that it is not configured; everything else works as
before.

### What you get, tier by tier

Each tier is optional and degrades gracefully to the one below it:

| Setup | What the display shows |
|---|---|
| Credentials only, stock MiSTer | The game's achievement set, your cloud progress, points and hardcore breakdown, and the full trophy list — **view-only**: nothing you do on the MiSTer is recorded, and the page says so. |
| [odelot/Main_MiSTer](https://github.com/odelot/Main_MiSTer) RetroAchievements fork | Unlocks are **earned and recorded** while you play on `RA_`-prefixed cores. The display detects the fork and shows a READY FOR RETROACHIEVEMENTS banner when a matched game loads. |
| Fork + `debug=1` in `/media/fat/retroachievements.cfg` | Unlock popups become **instant** (under a second, with title and description), and CD systems the server cannot hash locally — PlayStation, Saturn, Mega CD — resolve through the fork's own hash. |

With the fork but without `debug=1`, unlocks still reach the display within a
few seconds through cloud polling; `log_file_entry=1` in `MiSTer.ini`
shortens that further. The fork's own installation and core setup are
documented in its repository.
