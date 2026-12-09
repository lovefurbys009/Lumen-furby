"""Assemble Lumen's native startup and persistent menu for Furbulator."""
import argparse
from pathlib import Path
import struct

from PIL import Image, ImageDraw, ImageFont

import build_lumen
from build_lumen_wake import ARM, ORIGIN, call, load, read, set_words, write

FRAME = ORIGIN + 0x300
TICKS = 0x0200
SELECTION = 0x0201
HELD = 0x0202
PAGE = 0x0203
TILEMAP = 0x29BE
TEXT_CONTROL = 0x7005
SPRITE_CONTROL = 0x7042
BACKGROUND = 0x73F1
FOREGROUND = 0x73F2
GRAPHICS = ORIGIN + 0x2000
GRAPHICS_LOW = 0x7023
GRAPHICS_HIGH = 0x702E
ANTENNA = 0x0035                 # debounced active-high stock input mask
DOWN = 0x0100                    # Furbulator antenna 1 (IOA8)
UP = 0x0200                      # Furbulator antenna 2 (IOA9)
SELECT = 0x0400                  # Furbulator antenna 3 (IOA10)
TITLE_DURATION = 84
WHITE_HOLD = 6
FLASH_DURATION = 17 + WHITE_HOLD
BLANK_TILE = 95
WHITE_TILE = 96
LCD_WRITE = (0x946C, 0x970B, 0x705B, 0x9840, 0xF02C, 0xD4E3)


def jump(address):
    return (0xFE80 | (address >> 16), address & 0xFFFF)


def scratch_load(register, index):
    return (*load(4, index), 0x90E4 | (register << 9))


def scratch_store(register, index):
    return (*load(4, index), 0xD0E4 | (register << 9))


def compare(register, value):
    return (0x4108 | (register << 9) | register, value)


def immediate_store(address, value):
    return (*load(2, value), *write(2, address))


class Program:
    def __init__(self):
        self.words = []
        self.labels = {}
        self.fixups = []
        self.tiles = {}
        self.font = ImageFont.load_default(size=10)

    def emit(self, *words):
        self.words.extend(words)

    def label(self, name):
        self.labels[name] = FRAME + len(self.words)

    def go(self, name, unless=None):
        if unless is not None:
            self.emit(unless | 2)
        self.fixups.append((len(self.words), name))
        self.emit(0, 0)

    def line(self, row, text, column=None):
        # Lay out the whole label before slicing it into hardware tiles so
        # letters retain their natural widths and spacing.
        width = int(self.font.getlength(text) + 0.999)
        x = (128 - width) // 2 if column is None else column * 8
        if x < 0 or x + width > 128:
            raise ValueError(f"Label does not fit the LCD: {text!r}")
        first, last = x // 8, (x + width + 7) // 8
        label = Image.new("L", ((last - first) * 8, 8))
        top = self.font.getbbox(text)[1]
        ImageDraw.Draw(label).text((x % 8, -top), text, font=self.font, fill=255)
        for offset in range(first, last):
            tile_x = (offset - first) * 8
            tile = label.crop((tile_x, 0, tile_x + 8, 8))
            packed = tuple(pack_tile(tile))
            if packed == (0x1111,) * 16:
                index = BLANK_TILE
            else:
                index = self.tiles.setdefault(packed, WHITE_TILE + 1 + len(self.tiles))
            self.emit(*immediate_store(TILEMAP + row * 64 + offset, index))

    def clear_tiles(self, label):
        self.emit(*load(2, BLANK_TILE), *load(3, 1024), *load(4, TILEMAP))
        self.label(label)
        self.emit(0xD4D4, 0x2641, *compare(3, 0))
        self.go(label, unless=0x5E00)

    def finish(self):
        for index, name in self.fixups:
            self.words[index:index+2] = jump(self.labels[name])
        return self.words


def panel_code(program_type=None):
    p = (program_type or Program)()
    p.emit(0xDCB0)                              # save r1 through sr
    p.emit(0xFE0C, *scratch_load(1, TICKS), *compare(1, 0))
    p.go("original", unless=0x4E00)
    p.emit(*read(2, 0x7869), 0xA50A, 0x2000, *write(2, 0x7869))
    p.emit(*compare(1, 1))
    p.go("menu_input", unless=0x4E00)
    p.emit(0x2241, *scratch_store(1, TICKS))     # countdown saturates at 1
    p.emit(*compare(1, FLASH_DURATION + 1))
    p.go("flash_init", unless=0x4E00)
    p.emit(*compare(1, TITLE_DURATION + FLASH_DURATION))
    p.go("title_init", unless=0x4E00)
    p.emit(*compare(1, 1))
    p.go("menu_init", unless=0x4E00)
    p.emit(*compare(1, FLASH_DURATION + 1))
    p.go("flash", unless=0x1E00)                # flash if below threshold
    p.go("dark")

    p.label("title_init")
    p.clear_tiles("clear_title")
    p.line(7, "LUMEN")
    p.go("dark")

    p.label("flash_init")
    p.emit(*load(1, FLASH_DURATION))
    p.go("flash")

    p.label("menu_init")
    p.clear_tiles("clear_menu")
    p.line(2, "LUMEN")
    p.line(5, "STORAGE", 2)
    p.line(8, "REMOVE FURBY FILES", 2)
    p.line(11, "FILE SHARING", 2)
    p.line(14, "PREVIEW ONLY")

    p.label("menu_input")
    p.emit(*read(1, ANTENNA), 0xB309, DOWN | UP | SELECT)
    p.emit(*compare(1, 0))
    p.go("release", unless=0x4E00)
    p.emit(*scratch_load(2, HELD), *compare(2, 0))
    p.go("markers", unless=0x5E00)
    p.emit(*scratch_store(1, HELD), *compare(1, SELECT))
    p.go("select", unless=0x4E00)
    p.emit(*scratch_load(2, PAGE), *compare(2, 0))
    p.go("dark", unless=0x5E00)
    p.emit(*compare(1, DOWN))
    p.go("down", unless=0x4E00)
    p.emit(*compare(1, UP))
    p.go("up", unless=0x4E00)
    p.go("markers")

    p.label("release")
    p.emit(*load(1, 0), *scratch_store(1, HELD))
    p.go("markers")

    p.label("select")
    p.emit(*scratch_load(1, PAGE), *compare(1, 0))
    p.go("back", unless=0x5E00)
    p.emit(*scratch_load(1, SELECTION), *compare(1, 0))
    p.go("markers", unless=0x5E00)
    p.emit(*load(1, 1), *scratch_store(1, PAGE))
    p.clear_tiles("clear_storage")
    p.line(2, "STORAGE")
    p.line(5, "NAND  128 MIB", 1)
    p.line(7, "FAT   109 MIB", 1)
    p.line(9, "FREE  206 KIB", 1)
    p.line(12, "STOCK DUMP")
    p.line(14, "3  BACK", 4)
    p.go("dark")

    p.label("back")
    p.emit(*load(1, 0), *scratch_store(1, PAGE))
    p.go("menu_init")

    p.label("down")
    p.emit(*scratch_load(1, SELECTION), *compare(1, 2))
    p.go("markers", unless=0x4E00)
    p.emit(0x0241, *scratch_store(1, SELECTION))
    p.go("markers")

    p.label("up")
    p.emit(*scratch_load(1, SELECTION), *compare(1, 0))
    p.go("markers", unless=0x4E00)
    p.emit(0x2241, *scratch_store(1, SELECTION))

    p.label("markers")
    p.emit(*scratch_load(2, PAGE), *compare(2, 0))
    p.go("dark", unless=0x5E00)
    for row in (5, 8, 11):
        p.line(row, " ", 0)
    p.emit(*scratch_load(1, SELECTION), *compare(1, 0))
    p.go("first", unless=0x4E00)
    p.emit(*compare(1, 1))
    p.go("second", unless=0x4E00)
    p.line(11, ">", 0)
    p.go("dark")
    p.label("second")
    p.line(8, ">", 0)
    p.go("dark")
    p.label("first")
    p.line(5, ">", 0)

    p.label("dark")
    p.emit(*load(3, 0x08A7))                   # dark blue-green RGB555
    p.go("paint")
    p.label("flash")
    # Move a white edge across the tilemap from right to left.
    p.emit(*compare(1, WHITE_HOLD + 2))
    p.go("dark", unless=0x1E00)
    p.emit(*load(4, TILEMAP - 2 - WHITE_HOLD), 0x0901, *load(2, WHITE_TILE))
    for _ in range(16):
        p.emit(0xD4C4, 0x090C, 64)
    p.emit(*load(3, 0x08A7))
    p.label("paint")
    # Save the stock layer and palette controls for this one panel transfer.
    p.emit(*read(1, TEXT_CONTROL), *read(2, SPRITE_CONTROL), 0xD490)
    p.emit(*read(1, GRAPHICS_LOW), *read(2, GRAPHICS_HIGH), 0xD490)
    p.emit(*immediate_store(GRAPHICS_LOW, GRAPHICS & 0xFFFF),
           *immediate_store(GRAPHICS_HIGH, 0x8000 | (GRAPHICS >> 16)))
    p.emit(*read(1, 0x703A), *load(2, 0), 0xD490)
    p.emit(*read(2, 0x703A), 0xB50A, 0xFFF3, 0xA448, *write(2, 0x703A))
    p.emit(*read(1, BACKGROUND), *read(2, FOREGROUND), 0xD490)
    p.emit(*write(3, BACKGROUND), *immediate_store(FOREGROUND, 0x7FFF))
    p.emit(*read(2, TEXT_CONTROL), 0xA448, *write(2, TEXT_CONTROL))
    p.emit(*read(2, SPRITE_CONTROL), 0xB50A, 0xFFFE, *write(2, SPRITE_CONTROL))
    p.emit(*LCD_WRITE)
    p.emit(0x9090, *write(1, BACKGROUND), *write(2, FOREGROUND))
    p.emit(0x9090, *write(1, 0x703A))
    p.emit(0x9090, *write(1, GRAPHICS_LOW), *write(2, GRAPHICS_HIGH))
    p.emit(0x9090, *write(1, TEXT_CONTROL), *write(2, SPRITE_CONTROL), 0x90B0, 0x9A90)
    p.label("original")
    p.emit(0x90B0, *LCD_WRITE, 0x9A90)
    return p


def pack_tile(tile):
    for y in range(8):
        for first in (0, 4):
            word = 0
            for x in range(first, first + 4):
                word = (word << 4) | (2 if tile.getpixel((x, y)) >= 96 else 1)
            yield ((word & 255) << 8) | (word >> 8)


def build(stock, program_type=None):
    base, _ = build_lumen.build(stock)
    image = bytearray(base)
    set_words(image, 0x061810, call(ARM), call(0x0691BC))
    set_words(image, ARM, (
        0xDCB0, 0xFE0C, *load(1, TITLE_DURATION + FLASH_DURATION + 1),
        *scratch_store(1, TICKS), 0x90B0, *jump(0x0691BC),
    ))
    for address in (0x07EE97, 0x07EEED):
        set_words(image, address, (*call(FRAME), *(0xF165,) * 4), LCD_WRITE)
    set_words(image, ORIGIN + TICKS, (0, 0, 0, 0))
    panel = panel_code(program_type)
    set_words(image, FRAME, panel.finish())
    tiles = [0] * (BLANK_TILE * 16)
    tiles.extend((0x1111,) * 16)
    tiles.extend((0x2222,) * 16)
    for bitmap in panel.tiles:
        tiles.extend(bitmap)
    set_words(image, GRAPHICS, tiles)
    sectors, = struct.unpack_from("<H", stock, 24)
    if len(image) > min(sectors * 512, 1024 * 1024):
        raise ValueError("Menu image exceeds the boot copy or SPI capacity")
    return bytes(image)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_gamecode", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = build(args.stock_gamecode.read_bytes())
    with args.output.open("xb") as output:
        output.write(data)
