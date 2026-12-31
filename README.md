<!-- markdownlint-disable MD033 MD041 -->
<div align="center">

# GLQS - Girl Life Quick Start

[![Version](https://img.shields.io/github/v/release/xBandaku/GLQS?color=%230567ff&label=Latest%20Release&style=for-the-badge)](https://github.com/xBandaku/GLQS/releases/latest)
![Downloads](https://img.shields.io/github/downloads/xBandaku/GLQS/total?label=Total%20Downloads&style=for-the-badge)
[![License](https://img.shields.io/github/license/xBandaku/GLQS?style=for-the-badge)](LICENSE)

</div>
<!-- markdownlint-enable MD033 MD041 -->

*Girl Life is an 18+ game; this mod and repository are intended for adult audiences.*

GLQS is a quick-setup cheat mod for **Girl Life**. Once installed, you can
open it from your own room, from the game's cheat menu, or from Settings >
Mods. It covers 15 top-level screens - no save editing or outside tools
required.

This guide covers everything a player needs: getting the mod, installing it,
and turning it on in-game. (Developers who want to build GLQS from
source instead should see [REQUIREMENTS.md](REQUIREMENTS.md),
[`CLAUDE.md`](CLAUDE.md) and the
[technical research](research/qsp-technical-reference/README.md).)

## What's in the Menu

- Clothing & Accessories, Body Mods - every outfit, tattoo, and piercing available at once
- Consumables, Money, Skills & Attributes, Grades & Academics
- Health & Energy, Recurrent Cheats - standing toggles like never needing to eat, sleep, or shave
- Relationships - status overview plus marry/divorce controls
- Fame & Reputation, Jobs & Career, Housing & Property - your homes and your car
- Magic, Lifestyle - casino chips, pain, and fetish preferences
- Character Presets - five named slots with export/import between saves

The Consumables screen lists every item Set All touches: stackable items
with their counts, and single items (things you either own or don't) with a
click-to-toggle link. Set All fills stacks to the chosen amount and gives one
of each single item.

**Restock to at Least 1,000** fills smaller stacks and gives missing single items
while preserving quantities you already have above that target.
Each category also has a restock link. Set Quantity beside a stack lets you
change that item alone, including setting it to zero. Money offers custom cash
and bank grants, and Skills & Attributes has a Set Value link for each stat.

The clothing picker can show All, Owned or Unowned items. Give Missing is
available for the shown items, one store or every store. It preserves clothes
you already own, including their condition, fit and storage location.
The picker can also sort and filter items, as the game's shops do.

Use Manage Favorites on the Index to pin common cheats there. Favorites are
stored in the save. Character Presets captures stats, consumables, available
funds and cheat toggles; open a slot and choose which parts to apply. Applying
a preset replaces the selected values. Skills accept 0-100 and maximum
willpower accepts 50-200.

To move a preset to another character, open Show Export Code and copy each
numbered part to a text file. In the destination save, open an empty preset
slot, choose Import into This Slot, and paste the parts in order. Presets do
not copy story progress, clothing, jobs or debts. Incompatible preset schemas
are rejected before anything is applied. Presets saved or exported by GLQS
0.40.0 still work: their old skill names are converted when you use them. A
preset GLQS cannot read stays in its slot.

GLQS [v0.41.2](https://github.com/xBandaku/GLQS/releases/tag/v0.41.2) treats an
unset profile value as 0 when saving, capturing or exporting a preset.

## Contents

- [1. How to Get the Mod](#1-how-to-get-the-mod)
- [2. How to Install the Mod](#2-how-to-install-the-mod)
- [3. How to Enable the Mod In-Game](#3-how-to-enable-the-mod-in-game)
- [Troubleshooting / FAQ](#troubleshooting--faq)
- [Building from source](#building-from-source)

## 1. How to Get the Mod

> **Before you download:** GLQS is a mod for **Girl Life - English
> Community Version (ECV)**. Make sure Girl Life (ECV) is already installed
> and working on its own first - GLQS has nothing to load into by
> itself and cannot be played individually.
>
> GLQS 0.41.0 and newer need **Girl Life 0.9.9.6**. That update renamed most of the
> values GLQS changes, so for Girl Life 0.9.9.2 use
> [GLQS 0.40.0](https://github.com/xBandaku/GLQS/releases/tag/v0.40.0) instead.

GLQS is distributed as a single, ready-to-use file, `GLQS.qsp`:

1. Download **[`GLQS.qsp`](https://github.com/xBandaku/GLQS/releases/download/v0.41.2/GLQS.qsp)**
   from [v0.41.2](https://github.com/xBandaku/GLQS/releases/tag/v0.41.2), or get
   the `GLQS.qsp` asset from the [latest release](https://github.com/xBandaku/GLQS/releases/latest).
2. Ignore the "Source code (zip)" and "Source code (tar.gz)" downloads. They
   are the project source for developers and won't work as a mod on their own.

There's nothing to unzip, install, or run - `GLQS.qsp` is the finished mod
file itself. To build it yourself, see [Building from source](#building-from-source).

## 2. How to Install the Mod

1. Find the folder where **Girl Life** itself is installed.
2. Inside that folder, look for a subfolder named exactly `mod` (all
   lowercase, no "s"). If it doesn't exist yet, create it.
3. Move or copy the `GLQS.qsp` file you downloaded into that `mod` folder.
4. Don't rename the file - it must stay exactly `GLQS.qsp`.

You should now have a file at `<your Girl Life folder>/mod/GLQS.qsp`. That's
the entire install - the next section switches it on inside the game.

## 3. How to Enable the Mod In-Game

Putting the file in the `mod` folder makes it available, but Girl Life won't
use it until you register it once from inside the game:

1. Open Girl Life and get to the **Mods** screen, either:
   - from the very first title screen (before loading or starting a save),
     click **Manage mods**; or
   - from inside an existing save, open your in-game phone, tap the
     gear/Settings icon, then open the **Mods** tab.
2. Click **Install new mod**.
3. A text box asks you to type a mod name. Type `GLQS` exactly - capital
   letters matter - and confirm.
   - The prompt mentions "the example image above" - that's generic wording
     the game shows for installing any mod, not something specific to GLQS.
     Just type `GLQS`.
4. GLQS now appears in your installed mods list and is active immediately -
   no restart needed.

> **About the version number shown:** the Mods list displays version numbers
> in the base game's own major.minor "fix" patch format - so, for example,
> GLQS version 0.41.2 shows up as **"0.41 fix 2"**. It's the same version,
> not a mismatch.

<!-- -->

> **Using an existing save?** Girl Life tracks installed mods per save file.
> If you have older saves from before you installed GLQS, load each one and
> repeat steps 1-3 once, then save again so it sticks.

### Using the mod

Once installed, a bold **MOD Quick Setup MOD** link automatically appears near
the top of the screen whenever you're in your own room - click it to open
GLQS's own cheat menu. It's on by default, so there's nothing else to turn on.

The link only shows up in your own room: your current home's bedroom, your
uni dorm room, or the therapist's hotel room. It intentionally does not
appear anywhere else, including while your character is still being created
or during the game's own scripted story or sex scenes (even ones set in your
bedroom).

You can also open GLQS from anywhere, two ways:

- **Settings > Mods tab:** click **Open GLQS** on the GLQS row.
- **The game's own cheat menu:** every tab has an **Open GLQS** link at the
  bottom.

**Return** in GLQS takes you back to whichever of these you came from. The
switch to hide the room link is on the GLQS Index; the other two ways stay
available either way.

## Troubleshooting / FAQ

**I don't see the "Quick Setup" link anywhere.**
First check you're actually in your own room (home bedroom, dorm room, or the
therapist's hotel room) - the link only appears there. If it's still missing
even in one of those rooms, open GLQS from phone Settings > **Mods** tab >
**Open GLQS** and check the room-link switch on its Index.

**I keep seeing a message like "WARNING: mod_GLQS is not found!", or the Quick
Setup link has disappeared after closing and reopening Girl Life.**
Go to phone Settings > **Mods** tab and click **Update all mods**. Confirm
the "are you sure" prompt by typing anything into it. This reloads every
installed mod's code for your current session and should bring GLQS back.

**I got a message like "GLQS.qsp is not a Girl life ECV mod, please contact
its author for help".**
It means the game couldn't read `GLQS.qsp` as a valid mod. Re-download
the file in case it's corrupted or incomplete, confirm it's named exactly
`GLQS.qsp` inside your `mod` folder, and confirm you're running Girl Life -
English Community Version.

**I got an "ACCESS DENIED... cannot be played individually" message.**
That appears only if `GLQS.qsp` gets opened directly as if it were its own
game, instead of being installed as a mod through the Mods tab. Follow the
installation and enabling steps above instead.

**Where can I see what's new in the latest version?**
Check the [Releases page](https://github.com/xBandaku/GLQS/releases) on
GitHub for the full changelog, or, in-game, click the small info icon next to
GLQS's entry in your installed mods list.

## Building from source

Install Python 3.12 or 3.13, Node.js 24 and Git, and fetch the pinned Girl Life
reference as described in [REQUIREMENTS.md](REQUIREMENTS.md). Then, from the
repository root:

```sh
npm ci --prefix build/tooling --include=dev --no-audit --no-fund
python -m unittest discover -s tests -v
python build.py
```

The compiler in `build/tooling/node_modules/.bin` must be on your `PATH` when
running the build; [REQUIREMENTS.md](REQUIREMENTS.md) gives the Windows, Linux
and macOS commands. The build writes `build/GLQS.qsp`, which you install the
same way as the downloaded file. CI uses Python 3.13 and Node.js 24.

## License

GLQS's own source code is licensed under the [MIT License](LICENSE). This
covers the mod's `.qsps`/`.qsp` files and build tooling only - it has no
bearing on **Girl Life** itself, which remains its own separate, independently
licensed game.
