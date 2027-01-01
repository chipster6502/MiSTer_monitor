# MiSTer FPGA Monitor

A status monitor for the MiSTer FPGA platform. Displays the currently loaded
game artwork, system information, storage status, and network details in real time.

## Contents

- [Demo videos](#demo-videos)
- [Features](#features)
- [Supported Hardware](#supported-hardware)
- [Requirements](#requirements)
- [Installation](#installation)
- [3D-printable stands](#3d-printable-stands)
- [Community ports and builds](#community-ports-and-builds)
- [Architecture](#architecture)
- [M5Stack Tab5 screenshots](#m5stack-tab5-screenshots-1280x720)
- [Cheap Yellow Display screenshots](#28-cheap-yellow-display-cyd-screenshots-320x240)
- [To Do](#to-do)
- [License](#license)

## Demo videos

[![Boot, game loading and artwork display](https://img.youtube.com/vi/2N9_1_c8_N4/maxresdefault.jpg)](https://youtu.be/2N9_1_c8_N4)

*Boot interface, loading an arcade game from the on-screen menu, and loading
console and computer games via the MiSTer Remote web application.*

[![Real-time system statistics](https://img.youtube.com/vi/x4C5lWDXwtM/maxresdefault.jpg)](https://youtu.be/x4C5lWDXwtM)

*Navigating through the real-time system statistics screens.*

## Features

- **Artwork with no scraping** — game images come from the [MiSTer Artwork Pack](https://github.com/chipster6502/MiSTer_artwork_pack) installed through *Update All* (39 systems, three styles, ready on the MiSTer's SD card), and anything the pack does not cover — core images, games outside it — is fetched on demand from ScreenScraper as you play.
- **RetroAchievements** — live progress, points and hardcore breakdown, the full trophy list with per-achievement descriptions, and an unlock popup the moment an achievement triggers. View-only on a stock MiSTer; pairs with the [odelot/Main_MiSTer](https://github.com/odelot/Main_MiSTer) RetroAchievements fork to record unlocks.
- **Game Info panel** — "Now Playing" metadata (year, developer, publisher, genre, players, rating, synopsis) in your preferred language, cached on the SD card.
- **Game manuals** — on the Tab5 and the Guition, read the manual of the running game full screen, from the PDFs of the [Game Manuals databases](https://github.com/ajgowans) by Moondandy installed through *Update All*.
- **Reliable load detection** — an event-driven server state machine tells real game loads from OSD navigation and delivers them to the display atomically.
- **Detection from multiple sources** — recognises games loaded from the OSD, the MiSTer Remote web app, Super Attract Mode (SAM), and front ends such as [Zaparoo Frontend](https://zaparoo.org/docs/frontend/), [Console Mode](https://github.com/Retro-Remake/ConsoleMode_Distribution) and [MisterZine](https://github.com/matijaerceg/misterzine-on-device); auto-discovers the MiSTer on the LAN.
- **Super Attract Mode controls** — while SAM runs, the image screen shows the countdown to the next game and a SAM button that opens its controls: back, pause, next, play this game, favorite, ignore, mute and volume. TV commercials and the M82 lineup are marked on screen. Needs a SAM with the `samd` daemon (December 2026 or later)
- **System monitor** — CPU, memory, uptime, storage, network, and USB device panels, with touch navigation.
- **Web interface** — edit `config.ini` and browse, upload or delete files on the display's SD card from any browser on your network, at `http://<Display-IP>:8080`. Handy for swapping artwork or changing a setting without pulling the card.
- **Updates over WiFi** — each release reaches the display through the MiSTer, together with the server, and installs with a tap on the screen, or by itself with `ota_auto=true`. No cable after the first flash of 2.12.0 or later; see [Updating the firmware](docs/installation.md#updating-the-firmware).
- **Standby with a clock** — when the MiSTer is switched off, or sits in its menu, the display dims to a standby screen: a large seven-segment clock with the date, the outside temperature and the MiSTer's state, or just the MiSTer logo. It wakes on its own when the MiSTer comes back or a core loads, and at a touch.
- **Kiosk mode and display options** — give the whole panel to the artwork, keep it on the game or on the system instead of alternating, or cycle through the game's screenshot, title screen and box (`image_mode`), or upscale small artwork to fill the larger panels. All from `config.ini`; see [`docs/configuration.md`](docs/configuration.md).

<details>
<summary><b>More detail</b></summary>

- **Local-first artwork** — the display's own SD card is checked first, then the artwork pack on the MiSTer, then ScreenScraper. The pack lookup tolerates a differently tagged dump, a renamed file (by CRC and size) and a title-only match, and shared catalogues fall back to each other (Game Boy ↔ Game Boy Color, Famicom Disk System → NES, Satellaview → SNES).
- **Name-based artwork search** for systems whose containers carry no ScreenScraper-indexed hash (e.g. DOS/0MHz packs), used automatically when the CRC route can't resolve.
- **Clear on-screen status** when artwork is unavailable, distinguishing a core absent from ScreenScraper, a game not in the database, and a game catalogued with no artwork.
- **Configurable synopsis** — scroll speed and manual/auto mode adjustable in `config.ini`; the synopsis re-fetches automatically when you change the preferred language.
- **Neo Geo (Darksoft) layouts** — romset ZIPs and unzipped romset folders are recognised as the game itself, bare-romset `.neo` files resolve their title, and RetroAchievements matching works through romset-name hashing.
- **Neo Geo CD as its own console** — the NeoGeo core serves both, so a disc image is identified by its format: it reports as Neo-Geo CD, uses the matching ScreenScraper platform, and keeps its own artwork cache.
- **Backwards-compatible cores resolved by the game's system** — an Atari 2600 cartridge in the 7800 core, Apple II disks on the IIgs, a `.sms` through Genesis, a `.fds` through NES or a `.bs` Satellaview broadcast through SNES get the artwork and achievements of the system they belong to, not the core that runs them.
- **External launchers** — games started by Zaparoo or any launcher that loads a scratch `.mgl` are identified by the ROM inside it, so they get their artwork like an OSD launch.
- **Self-auditing core coverage** — official cores are mapped from their own CONF_STR, a weekly audit proposes mappings for new ones, and unrecognised CORENAMEs are recorded at `/status/unknown_cores`.
- **Automatic Arcade subsystem detection** for correct per-system artwork.
- **Manual SCAN button** on the image screen for the rare case where the CRC couldn't be detected automatically.
- **Automatic MiSTer discovery** via UDP broadcast (no static IP needed), with reconnection if the MiSTer isn't ready at boot. With several MiSTers on the network, `ip=` in `config.ini` pins each display to its own MiSTer.
- **Screenshot capture** of the display over HTTP on the local network (Tab5, Guition and 2.8" CYD boards; not on 3.5"/ST7796 panels, which have no SPI readback).
- **Standby details** — goes to standby after the MiSTer has been unreachable for a few minutes, optionally after a period with no activity, and optionally whenever the MiSTer sits in its menu; the time comes from NTP with a friendly `timezone` name, 12- or 24-hour, and the outside temperature from Open-Meteo once a place is set. The logo breathes on the Tab5 and the Guition, the backlight on the CYD boards.
- **System artwork of your choice** — `core_media_order` drives system images, including the `screenmarquee` style that fills the frame; `screenshot` fetches an in-game shot and `titlescreen` the title screen.
- **Sound options on the Tab5** — mute the boot jingle and touch beeps, or set the volume.

</details>

## Supported Hardware

| Target | Display / Touch | Status |
|---|---|---|
| [M5Stack Tab5 (ESP32-P4)](https://www.digikey.com/en/products/detail/m5stack-technology-co-ltd/C145/26740595) | 5" 1280×720 IPS · capacitive | Stable — reference implementation |
| [Guition JC8012P4A1C 10.1" (ESP32-P4)](https://www.aliexpress.com/item/1005008789890066.html) | 10.1" 1280×800 IPS MIPI-DSI · GSL3680 capacitive | Stable |
| [Cheap Yellow Display 2.8" — ILI9341, usually 1-USB (ESP32-2432S028)](https://a.aliexpress.com/_EJ4r0Hg) | 320×240 ILI9341 · resistive | Stable |
| [Cheap Yellow Display 2.8" — ST7789, usually 2-USB (ESP32-2432S028)](https://a.aliexpress.com/_EJ4r0Hg) | 320×240 ST7789 · resistive | Stable |
| [Cheap Yellow Display 3.5" capacitive (ESP32-3248S035)](https://a.aliexpress.com/_EJ4r0Hg) | 480×320 ST7796 · GT911 capacitive | Stable |
| [Cheap Yellow Display 3.5" resistive (ESP32-3248S035)](https://a.aliexpress.com/_EJ4r0Hg) | 480×320 ST7796 · XPT2046 resistive | Stable |
| [Waveshare ESP32-S3-Touch-LCD-2.8 V2](https://www.waveshare.com/esp32-s3-touch-lcd-2.8.htm) | 2.8" 320×240 ST7789 · CST3530 capacitive | Beta — touch not yet verified on hardware. Port by Rick van Soest |

The two 2.8" variants look identical but use different panel controllers, and
the silkscreen doesn't name them. The USB port count is a **hint, not a rule**:
**1 port** is usually ILI9341 and **2 ports** usually ST7789, but 2-port boards
fitted with an ILI9341 do exist. Guessing wrong costs only a re-flash — the
wrong build leaves the backlight on with a blank, garbled or wrong-coloured
image — so if the picture is wrong, flash the other build before suspecting the
hardware. The two 3.5" variants share the same panel and PCB and differ only in
the touch controller. The
[web flasher](https://chipster6502.github.io/MiSTer_monitor/flasher/) walks you
through picking the right build. Screenshot capture over HTTP is available on
all boards **except the 3.5" (ST7796)**, whose panel has no SPI readback.

**Guition JC8012P4A1C:** Guition changes this board between batches. Units
from batch 2624 onward carry a second LCD panel and need `panel_rev=v2` in
`config.ini` — without it the screen shows horizontal colour banding. The most
recent units (SKU ending in `-V3`) also carry a newer revision of the ESP32-P4
and need their own firmware build, which the web flasher cannot install yet:
it goes on from Espressif's browser tool or with esptool. Some units need a
one-time WiFi coprocessor update, which the display performs by itself from a
file on the card. Flash through the USB-C port marked **USB UART**, and
power the board from a proper 5 V / 2 A supply. All of it is explained in
[`docs/installation.md`](docs/installation.md#guition-jc8012p4a1c) and
[`docs/configuration.md`](docs/configuration.md#guition-jc8012p4a1c).

See `docs/PORTING.md` for porting guidelines.

## Requirements

**Hardware**
- Supported ESP32-based display
- MiSTer FPGA with network connectivity
- microSD card for the display (image storage), formatted as **FAT32** — exFAT is not read by the display
- USB power for the display — a phone charger or a powered USB hub is recommended rather than a USB port on the MiSTer: depending on the setup, the MiSTer's ports may not supply enough current for the display's WiFi, which can leave it stuck on the boot screen

**Software**
- [ScreenScraper](https://www.screenscraper.fr) member account (free, instant signup)
- A standard MiSTer setup with *Update All*
- *Optional:* the [MiSTer Artwork Pack](https://github.com/chipster6502/MiSTer_artwork_pack), enabled from *Update All*, so game artwork is already on the MiSTer instead of downloaded per game

## Installation

Installation has two parts: the **server** on the MiSTer and the **firmware**
on the display.

- **MiSTer side** — enable **MiSTer Monitor** in *Update All* (**Settings →
  Tools & Scripts**, Update All 2.10 or newer) or install it from *MiSTer
  Companion*'s **Install Center**, then run the update. The **Downloader
  database** drop-in `.ini` is still supported for Downloader-only setups.
  Optionally enable the **artwork packs** under *Settings → Extra Content →
  Game Artwork DBs* in the same Update All session.

  > ⚠️ **Then run `MiSTer_Monitor` once from the Scripts menu.**
  >
  > **Downloading the files is not enough.** After the update finishes, go
  > back to the MiSTer's **Scripts** menu and run **`MiSTer_Monitor`** one
  > time. It enables auto-start on boot, sets `log_file_entry=1` in
  > `MiSTer.ini` — which is what lets the server see the loaded game, so
  > **without it no artwork will ever appear** — and starts the server.
  > Running it again later is safe and restarts the server.
- **Display side** — the easiest path is the **web flasher**: open
  [the flasher page](https://chipster6502.github.io/MiSTer_monitor/flasher/)
  in Chrome or Edge on desktop, connect the display via USB, and flash the
  prebuilt firmware in one click — no Arduino IDE needed. Building from source
  is also supported. From 2.12.0 on, later versions arrive over WiFi from the
  MiSTer, so the cable is only needed once.

See **[`docs/installation.md`](docs/installation.md)** for the complete step-by-step
procedure, the web flasher and ScreenScraper account setup, or the illustrated
setup guide PDF if you prefer a walkthrough in one document. It comes in two
versions with the same content:
**[for reading on screen](docs/MiSTer_Monitor_Setup_Guide.pdf)**, dark like the
display's settings page, and
**[for printing](docs/MiSTer_Monitor_Setup_Guide_print.pdf)**, on white pages.

## 3D-printable stands

Printable stands for the M5Stack Tab5 and the 3.5" Cheap Yellow Display are
included in the [`3d-printing/`](3d-printing/) folder. GitHub renders STL files in the
browser, so you can preview the model before downloading. The other stands
are linked from their authors' pages.

**Included in the repository**

- **M5Stack Tab5** — ["M5Stack Tab5 Simple Stand"](https://makerworld.com/en/models/1403228-m5stack-tab5-simple-stand)
  by [hkawakami](https://makerworld.com/es/@hkawakami), licensed under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **3.5" Cheap Yellow Display** — ["Stand for Cheap Yellow Display 3.5 inch"](https://www.printables.com/model/1050896-stand-for-cheap-yellow-display-35-inch)
  by [uli_2035](https://www.printables.com/@uli_2035_28350), licensed under
  [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

**On the authors' pages**

- **M5Stack Tab5, with its battery** — ["【M5STACK】M5TAB5 desktop stand"](https://makerworld.com/en/models/2553631)
  by [user_2566827690](https://makerworld.com/en/@user_2566827690): a desktop
  stand with a bay for the Tab5's NP-F550 battery.
- **Guition JC8012P4A1C, tilted desktop stand** — ["Odin 2 Portal Stand"](https://www.printables.com/model/1417821-odin-2-portal-stand)
  by [Martin Mesa](https://www.printables.com/@MartinMesa_294468). Designed
  for the AYN Odin 2 Portal handheld, but the 10.1" Guition sits in it just
  as well.
- **Guition JC8012P4A1C, wall mount** — ["Guition 10.1" ESP32P4 / JC8012P4A1C wall mount"](https://www.thingiverse.com/thing:7208630)
  by 8bitmcu: a flush wall bracket in landscape and portrait versions, with
  a cable hole; needs six M2.5×8 mm screws.
- **2.8" Cheap Yellow Display, horizontal stand** — ["Cheap Yellow Display (CYD) horizontal stand M3*6 self-tapping"](https://www.printables.com/model/708127-cheap-yellow-display-cyd-horizontal-stand-m36-self)
  by [aibohphobia](https://www.printables.com/@aibohphobia).
- **2.8" Cheap Yellow Display with USB-C and micro-USB, desk stand** — ["Bambu Lab Display Desk Stand (xtouch) USB-C Board"](https://makerworld.com/en/models/62236-bambu-lab-display-desk-stand-xtouch-usb-c-board)
  by [enimatek-nl](https://makerworld.com/en/@enimateknl). Made for the
  xtouch printer display, which runs on the same 2.8" board; this remix
  fits the newer two-port version and widens the opening for its SD slot.

## Community ports and builds

Projects by other people that build on MiSTer Monitor. Each one is maintained
by its author: please report problems there.

| Project | Author | What it is |
|---|---|---|
| [Build your own MiSTer Monitor in a Maclock](https://rickvansoest.nl/mister-monitor-guide.html) | Rick van Soest | Illustrated step-by-step guide to fit the Waveshare 2.8" display inside a miniature Macintosh clock. |
| [MiSTer Monitor for Echo Show](https://github.com/mrchrisster/MiSTer_Monitor_EchoShow) | mrchrisster | Android client for an Amazon Echo Show 5 running LineageOS, with a countdown and controls for Super Attract Mode. |
| [MiSTer Companion](https://github.com/Anime0t4ku/mister-companion) | Anime0t4ku | Desktop app for managing a MiSTer. Its Remote Display shows what MiSTer Monitor is showing, on your computer. |

Built something on top of MiSTer Monitor? Open an issue and it can be listed
here.

## Architecture

Two components work together:

- **`mister_status_server.py`** — a Python HTTP server on the MiSTer that
  tracks what core and game are running and exposes them as JSON.
- **display sketch** — the ESP32 firmware that polls the server, fetches
  artwork from the pack on the MiSTer or from ScreenScraper, and renders the
  HUD on the screen.

<details>
<summary><b>More detail</b></summary>

- **`mister_status_server.py`** (port 8081) watches `/tmp/` state files
  with `inotify` and runs an event-driven state machine: it debounces
  bursts, tells real game loads from OSD navigation, and tags each
  committed change with a sequence number. The display reads core and game
  together from one atomic `/status/snapshot`, so it never shows a mixed
  state, and the server also supplies a cleaned search name for containers
  with no ScreenScraper-indexed hash. When an artwork pack is installed it
  resolves the loaded game against `docs/<System>/Artwork/` on the MiSTer's
  SD card and serves the image at `/media/artwork`. It also serves the
  display firmware that the Downloader puts in `firmware/` next to it, at
  `/firmware/manifest` and `/firmware/<file>`, for updates over WiFi. No
  external helper scripts are needed.
- **display sketch** auto-discovers the MiSTer via UDP broadcast, takes the
  pack image from the server when there is one and otherwise downloads
  artwork from ScreenScraper by hash (or by name when the hash can't
  resolve), and — on the
  Tab5 and 2.8" CYD boards — serves screenshots on port 8080 at
  `http://<Display-IP>:8080` (disabled on 3.5"/ST7796 panels, which have no
  SPI readback).

</details>

## M5Stack Tab5 Screenshots (1280x720)

![Screensaver](images/Tab5/screenshot01_menu.png)
![System Monitor - CPU and Memory](images/Tab5/screenshot02_cpu_memory_status.png)
![System Monitor - Storage](images/Tab5/screenshot02_storage.png)
![System Monitor - Arcade system artwork](images/Tab5/screenshot04_arcade.png)
![System Monitor - Console core artwork](images/Tab5/screenshot07_console.png)
![System Monitor - Console game artwork](images/Tab5/screenshot08_console_game.png)
![Game Info - fields](images/Tab5/screenshot11_game-info1.png)
![Game Info - synopsis](images/Tab5/screenshot12_game-info2.png)
![RetroAchievements - progress](images/Tab5/screenshot13_RA1.png)
![RetroAchievements - trophy list](images/Tab5/screenshot14_RA2.png)
![RetroAchievements - achievement detail](images/Tab5/screenshot15_RA3.png)
![RetroAchievements - unlock popup](images/Tab5/screenshot16_RA4.png)

## 2,8" Cheap Yellow Display (CYD) Screenshots (320x240)

> These are captured at the panel's native 320x240 and upscaled 2x for this
> page. The softness is an artefact of that scaling — text and artwork are
> noticeably crisper on the display itself.

![Screensaver](images/CYD-2432S028R/01_menu.png)
![System Monitor - CPU and Memory](images/CYD-2432S028R/08_main_HUD.png)
![Artwork download in progress](images/CYD-2432S028R/11_download.png)
![System Monitor - Console core artwork](images/CYD-2432S028R/11.2_console-core.png)
![System Monitor - Console game artwork](images/CYD-2432S028R/11.3_console-game.png)
![Game Info - fields](images/CYD-2432S028R/12_game-info1.png)
![Game Info - synopsis](images/CYD-2432S028R/13_game-info2.png)
![RetroAchievements - progress](images/CYD-2432S028R/14_RA1.png)
![RetroAchievements - trophy list](images/CYD-2432S028R/15_RA2.png)
![RetroAchievements - achievement detail](images/CYD-2432S028R/16_RA3.png)
![RetroAchievements - unlock popup](images/CYD-2432S028R/17_RA4.png)

## To Do

### Hardware support

- ~**Cheap Yellow Display (CYD)** — Port to the widely available ESP32-2432S028R family.~
- ~~**Guition 10.1" ESP32-P4 display** — Port to the Guition JC8012P4A1 family (ESP32-P4 + C6, MIPI-DSI capacitive touchscreen).~~ *(shipped in v2.10.0)*
- **5" CYD variant** - Port to the ESP32-S3-8048S050C-I family (800x480 touchscreen).
- ~~**Waveshare ESP32-S3-Touch-LCD-2.8 V2** — Port contributed by Rick van Soest.~~ *(beta)*
- **M5Stack Core Basic support** — Port to the original Core Basic (ESP32, 320×240, physical buttons).
- **M5Stack Core S3 support** — Port to the Core S3 (ESP32-S3, 320×240 touchscreen).

### Data and content enrichment

- ~~**RetroAchievements integration** — Show unlocked achievements and progress, building on [odelot/Main_MiSTer](https://github.com/odelot/Main_MiSTer).~~ *(shipped in v2.7.0)*
- ~~**Enriched game metadata screen** — "Now Playing" view with synopsis, year, publisher, developer, genre.~~ *(shipped: Game Info panel)*
- ~~**Game Manuals access** — Show the manual of the running game from the Game Manuals databases by *Moondandy*.~~ *(Tab5 and Guition)*
- **Regional cover comparison** — Show EU/US/JP versions of the same game's artwork.
- ~~**Multilanguage descriptions** — Info in the user's preferred language via ScreenScraper.~~ *(shipped: `info_lang` in the Game Info panel)*

### AI-powered context layer

- **Historical curiosities** — AI-generated trivia about the loaded game, cached locally.
- **Retro conversation mode** — Activatable AI speech-to-text chat about the loaded game.

### Personal stats and history

- **Playtime tracking** — Hours per game and core, sessions, streaks, most played.
- **Internal achievements** — Device-specific achievements independent of RetroAchievements.

### Touch interaction and control

- **Favorite marking and MGL generation** — Mark the current game as favorite or create an MGL shortcut.
- **Visual core selector** — Touch grid of core and/or game artwork; tap to launch.

### Ambient and connected presence

- **Idle screensaver mode** — Cycle random covers with Ken Burns effect when MiSTer is at menu.
- **MiSTer screenshot reception** — Display native MiSTer screenshots as per-game galleries.
- ~~**External launcher integration** — Show artwork on launches triggered by Zapparoo NFC tags or other web-based launchers.~~ *(shipped in v2.9.0)*
- ~~**Zapparoo launcher integration** — Show artwork on launches triggered by Zapparoo Launcher.~~ *(shipped in v2.9.0)*
- **QR codes for expanded information** — On-screen QR linking to MobyGames database.

### Other

- ~~Apply scaling for small images.~~ *(shipped: `image_upscale`)*

## License

MiSTer Monitor uses a split free-software license:

- **Display firmware** (all `mister_monitor_*` folders) and everything else in
  this repository — [GNU GPL v3.0 or later](LICENSE-GPL-3.0.txt).
- **MiSTer-side server** (`MiSTer/`) —
  [GNU AGPL v3.0 or later](LICENSE-AGPL-3.0.txt).

See [LICENSE](LICENSE) for the overview, including the terms for the **official
pre-built binaries**: they embed private ScreenScraper developer credentials and
may not be redistributed commercially — commercial builds must be compiled from
source with your own credentials. The 3D-printable stands included in the
repository are third-party designs under their own Creative Commons licenses
(see above). The project name
and logo are covered by the [trademark policy](TRADEMARK.md), which also
describes how commercial use can be granted in exchange for contributions.

Releases up to and including v2.6.0 were published under the MIT License and
remain available under those terms.
