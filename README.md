# Lumen-furby

**An open-source custom firmware and tooling project for the Furby Connect.**

Lumen extends the stock Furby Connect firmware with native code written for its GeneralPlus GPL162004A (µ'nSP) processor. It adds a startup extension, a custom on-screen menu and storage tooling. All of it is developed and tested safely in an emulator before any hardware is involved.

> **Status: active development, emulator-tested.** No physical Furby has been flashed or modified. See [Safety and status](#safety-and-status).

---

## Highlights

| Component | What it does | Status |
|---|---|---|
| **Lumen startup extension** | 116 bytes of new native code hook the stock boot path, run, and hand control back to the original firmware. | Verified in emulator |
| **Lumen Wake** | Shows a LUMEN title on both LCD eyes at power-on, then restores the stock eye animations. | Verified in emulator |
| **Lumen Menu** | Custom 4-bpp font and palette, a title and sweep animation, then an antenna-controlled menu with a Storage page showing measured figures from the stock dump. | Verified in emulator |
| **File-deletion flow** | A confirm/cancel screen that removes a single test file through the firmware's own FAT routines. | Verified in emulator |
| **TV build line** | The firmware/artifact name for the menu builds. It keeps LUMEN as the on-screen identity and adds the persistent menu and storage page. | Emulator beta |
| **Tiny Ferb** | A storage compactor that builds space-reduced copies of the stock NAND images and records every change in a catalog. | Verified on emulator images |

## What has been demonstrated

- **Boot-path extension.** The build changes one far `CALL` in the stock image to enter new code, which then tail-jumps back to the stock routine. The new code's presence was confirmed in the emulator against an unmodified stock control.
- **Display work.** The renderer packs full labels into 8×8 tiles and draws to both LCD panels. It saves and restores the stock tile and display state, so the original animations resume afterwards.
- **Update path.** The emulator's own DLC upload, staging, watchdog reset and rollback were exercised end to end with a clean-room DLC wrapper. The wrapper reproduced the genuine stock DLC byte for byte in its control.
- **Storage analysis.** A read-only audit of the stock NAND covers FAT consistency and free space: 114,254,336 bytes in the logical volume, with 210,944 bytes free in the stock image.
- **Storage reclamation.** In an emulator image with the non-Base personality files removed (about 60.6 MB of FAT clusters freed), aliasing the DJ paths to Base assets kept one DJ speech action working in a paired test. The control without the alias failed with silent audio. This covers one tested path, not every personality.
- **Reproducibility.** Build outputs are published with SHA-256 hashes, and the shipped binaries were reproduced byte for byte from source.

## How it was built

Lumen is an open-source, community-style project. Much of the code is original work. It was developed **with assistance from AI coding tools, including OpenAI Codex**, under human direction and review. Several parts are custom software written specifically for this project:

- the µ'nSP instruction assembler and image patcher (`build_lumen*.py`)
- the independently implemented DLC wrapper (`wrap_dlc.py`)
- the NAND/FAT storage auditor and the Tiny Ferb compactor
- the custom menu renderer and font

It builds on the work of others and credits it:

- **Furbulator**, the Furby Connect emulator by furblord: https://furblord.itch.io/furbulator
- **furby-connect-emulator**: https://github.com/thatuser84/furby-connect-emulator

## Repository layout

```
notes/      Engineering notes, per-feature write-ups and emulator traces
previews/   Screenshots, GIFs and a demo video captured from the emulator
source/     Build, audit and analysis scripts
```

## Building and reproducing

You need Python 3.10 or newer, Pillow for the menu builders, and **your own** stock firmware files. Stock firmware is not distributed here.

```text
python build_lumen.py PATH_TO_STOCK/GameCode.bin build
python build_lumen_wake.py PATH_TO_STOCK/GameCode.bin Lumen-Wake-GameCode.bin
python build_lumen_menu.py PATH_TO_STOCK/GameCode.bin Lumen-Menu-GameCode.bin
```

Each builder checks the stock image's length and CRC-32 before it patches anything. Notes/Lumen-engineering-notes.txt has the full emulator reproduction steps.

## Safety and status

Lumen is deliberately conservative:

- **Emulator first.** Every feature is verified in Furbulator before anything else is considered.
- **No hardware claims.** Physical update behavior, display timing, Bluetooth recovery and board-revision compatibility are unverified. The project documents what remains before a physical release, and it currently recommends leaving real devices on stock firmware.
- **No firmware images distributed.** Stock firmware and derived images are excluded. Users supply their own.
- **Scoped file operations.** The deletion demo touches only one fixed test path.

## Roadmap

1. Obtain independent, matching dumps of the physical SPI boot flash, NAND and internal ROM.
2. Establish an in-circuit recovery method that does not depend on application firmware or Bluetooth.
3. Add a verified firmware-side API for file listing, sharing and deletion, then build a companion app on top of it.
4. Extend validation to other languages and board revisions.


## Disclaimer

Lumen is an independent hobby project and is not affiliated with or endorsed by Hasbro. "Furby" is a trademark of its owner. Use it only on devices you own, and at your own risk.
