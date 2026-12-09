#!/usr/bin/env python3
"""Assemble an in-place Furby Connect GameCode extension for the stock English ROM."""
import argparse
import hashlib
import struct
from pathlib import Path
import zlib

BASE = 0x050000
HOOK = 0x05007A
STOCK_CONTINUATION = 0x050082
ORIGIN = 0x0C0000
MAILBOX = 0x0100
MESSAGE = "HELLO FROM LUMEN"
STOCK_CRC32 = 0x5D549FA5


def emit_payload():
    # push r1 through sr, set DS to segment 12, and point r4 at the mailbox
    words = [0xDCB0, 0xFE0C, 0x990C, MAILBOX]
    for char in MESSAGE + "\0":
        # r1 = immediate16; [ds:r4++] = r1
        words.extend((0x9309, ord(char), 0xD2F4))
    # Restore registers and tail-call the original vector initialization routine.
    words.extend((0x90B0, 0xFE80 | (STOCK_CONTINUATION >> 16),
                  STOCK_CONTINUATION & 0xFFFF))
    return struct.pack(f"<{len(words)}H", *words)


def build(stock):
    if len(stock) != 916974 or zlib.crc32(stock) != STOCK_CRC32:
        raise ValueError("Expected the stock English GameCode from Furbulator 1.1.0")
    offset = (HOOK - BASE) * 2
    if stock[offset:offset + 4] != struct.pack("<HH", 0xF045, 0x0082):
        raise ValueError("Original vector-initialization CALL does not match")
    payload = emit_payload()
    patch_pos = (ORIGIN - BASE) * 2
    image = bytearray(stock)
    image[offset:offset + 4] = struct.pack("<HH", 0xF040 | (ORIGIN >> 16), ORIGIN & 0xFFFF)
    image.extend(b"\xff" * (patch_pos - len(image)))
    image.extend(payload)
    # Reserve the mailbox in the loaded image. Stock and file-overlay controls
    # start with an empty mailbox, so the test can observe native writes.
    end = patch_pos + 2 * (MAILBOX + len(MESSAGE) + 1)
    image.extend(bytes(end - len(image)))
    sectors, = struct.unpack_from("<H", stock, 24)
    if len(image) > min(sectors * 512, 1024 * 1024):
        raise ValueError("Image exceeds the existing boot copy or SPI capacity")
    return bytes(image), payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_gamecode", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.stock_gamecode.resolve().is_relative_to(args.output.resolve()):
        parser.error("Output directory must be separate from the input")
    image, payload = build(args.stock_gamecode.read_bytes())
    args.output.mkdir(parents=True, exist_ok=True)
    for name, data in (("Lumen-startup.unsp.bin", payload), ("Lumen-GameCode.bin", image)):
        with (args.output / name).open("xb") as output:
            output.write(data)
        print(f"{name}: {len(data)} bytes, SHA-256 {hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()

