"""Build Lumen's temporary LCD wake title on the English GameCode image."""
import argparse
from pathlib import Path
import struct

import build_lumen

ORIGIN = 0x0C0000
ARM = 0x0C0120
FRAME = 0x0C0140
COUNTER = 0x0200
SAVED_TILES = 0x0210
TITLE = "LUMEN"
TITLE_TILE = 0x29BE + 64 * 7 + 5
TEXT_CONTROL = 0x7005
SPRITE_CONTROL = 0x7042
PANEL_WRITES = 80


def call(address):
    return (0xF040 | (address >> 16), address & 0xFFFF)


def load(register, value):
    return (0x9108 | (register << 9) | register, value)


def read(register, address):
    return (0x9110 | (register << 9) | register, address)


def write(register, address):
    return (0xD118 | (register << 9) | register, address)


def set_words(image, address, words, expected=None):
    start = (address - build_lumen.BASE) * 2
    data = struct.pack(f"<{len(words)}H", *words)
    if expected is not None and image[start:start + len(data)] != struct.pack(
        f"<{len(expected)}H", *expected
    ):
        raise ValueError(f"Original instructions differ at {address:06X}")
    if len(image) < start + len(data):
        image.extend(bytes(start + len(data) - len(image)))
    image[start:start + len(data)] = data


def frame_routine():
    # Hook executes while the stock panel service has IRQ/FIQ disabled.
    # The counter in SDRAM starts at zero until the stock wake hook arms it.
    words = [0xDCB0, 0xFE00]
    words.extend(read(1, 0x7869))
    words.extend((0xC309, 0x2000))                    # test backlight GPIO
    off = len(words)
    words.extend((0, 0, 0))                         # je original LCD write
    words.extend((0xFE0C, *load(4, COUNTER), 0x92E4))
    words.append(0x4240)                             # cmp r1, 0
    inactive = len(words)
    words.extend((0, 0, 0))                         # je original LCD write
    words.extend((0x2241, 0xD2E4))                   # decrement and store
    words.append(0x4240)                             # compare after store
    restore = len(words)
    words.extend((0, 0, 0))                         # je restore
    words.extend((0x4309, PANEL_WRITES - 1))          # first lit frame?
    already_drawn = len(words)
    words.extend((0, 0, 0))                         # jne draw existing title
    for i, char in enumerate(TITLE):
        words.extend((*read(2, TITLE_TILE + i), *load(4, SAVED_TILES + i), 0xD4E4))
        words.extend((*load(2, ord(char) - 32), *write(2, TITLE_TILE + i)))
    draw = len(words)
    # Save and restore the active display controls around each panel latch.
    # The stock command below uses R2–R4. Keep saved settings on the stack.
    words.extend((*read(1, TEXT_CONTROL), *read(2, SPRITE_CONTROL), 0xD490,
                  0x9501, 0xA448, *write(2, TEXT_CONTROL),
                  *read(2, SPRITE_CONTROL), 0xB50A, 0xFFFE, *write(2, SPRITE_CONTROL),
                  0x946C, 0x970B, 0x705B, 0x9840, 0xF02C, 0xD4E3,
                  0x9090, *write(1, TEXT_CONTROL), *write(2, SPRITE_CONTROL),
                  0x90B0, 0x9A90))
    restore_label = len(words)
    for i in range(len(TITLE)):
        words.extend((*load(4, SAVED_TILES + i), 0x94E4, *write(2, TITLE_TILE + i)))
    original = len(words)
    words.extend((0x90B0, 0x946C, 0x970B, 0x705B, 0x9840, 0xF02C, 0xD4E3, 0x9A90))

    for source, opposite, target in ((off, 0x4E02, original),
                                      (inactive, 0x4E02, original),
                                      (already_drawn, 0x5E02, draw)):
        words[source:source + 3] = (opposite, 0xFE8C, (FRAME + target) & 0xFFFF)
    words[restore:restore + 3] = (0x4E02, 0xFE8C, (FRAME + restore_label) & 0xFFFF)
    return words


def build(stock):
    previous, _ = build_lumen.build(stock)
    image = bytearray(previous)
    set_words(image, 0x061810, call(ARM), call(0x0691BC))
    set_words(image, ARM, (
        0xDCB0, 0xFE0C, *load(4, COUNTER), *load(1, PANEL_WRITES),
        0xD2E4, 0x90B0, 0xFE86, 0x91BC,
    ))
    command = (0x946C, 0x970B, 0x705B, 0x9840, 0xF02C, 0xD4E3)
    for address in (0x07EE97, 0x07EEED):
        set_words(image, address, (*call(FRAME), *(0xF165,) * 4), command)
    panel_code = frame_routine()
    if FRAME + len(panel_code) > ORIGIN + COUNTER:
        raise ValueError("Panel code would overlap its scratch storage")
    set_words(image, FRAME, panel_code)
    set_words(image, ORIGIN + COUNTER, [0] * (SAVED_TILES - COUNTER + len(TITLE)))
    sectors, = struct.unpack_from("<H", stock, 24)
    if len(image) > min(sectors * 512, 1024 * 1024):
        raise ValueError("Wake image exceeds the stock boot copy or SPI capacity")
    return bytes(image)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_gamecode", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    image = build(args.stock_gamecode.read_bytes())
    with args.output.open("xb") as output:
        output.write(image)

