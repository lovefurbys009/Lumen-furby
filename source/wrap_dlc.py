#!/usr/bin/env python3
"""Wrap Lumen for Furbulator's modeled firmware-update path."""
import argparse
from pathlib import Path
import struct
import zlib

HEADER_SIZE = 648
SECTION_SIZE_OFFSET = 70


def wrap(template, gamecode):
    magic = "FURBY".encode("utf-16le")
    name = "DLCCode.bin".encode("utf-16le")
    if len(template) != 917622 or template[:len(magic)] != magic:
        raise ValueError("Expected the stock fu001680.dlc")
    if template[40:40+len(name)] != name:
        raise ValueError("Expected one firmware section named DLCCode.bin")
    size, = struct.unpack_from("<I", template, SECTION_SIZE_OFFSET)
    checksum, = struct.unpack_from("<I", template, 32)
    if (size != len(template) - HEADER_SIZE
            or zlib.crc32(template[HEADER_SIZE:]) != 0x5D549FA5
            or checksum != zlib.adler32(template[36:])):
        raise ValueError("Stock template length, payload, or Adler-32 mismatch")
    if gamecode[:10] != b"PGpssiipps" or len(gamecode) > 1024 * 1024:
        raise ValueError("Expected a SPI GameCode image at most 1 MiB")
    result = bytearray(template[:HEADER_SIZE] + gamecode)
    struct.pack_into("<I", result, SECTION_SIZE_OFFSET, len(gamecode))
    struct.pack_into("<I", result, 32, zlib.adler32(result[36:]))
    return bytes(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_dlc", type=Path)
    parser.add_argument("gamecode", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    original = args.stock_dlc.read_bytes()
    assert wrap(original, original[HEADER_SIZE:]) == original
    output = wrap(original, args.gamecode.read_bytes())
    with args.output.open("xb") as handle:
        handle.write(output)
    print(f"{args.output.name}: {len(output):,} bytes")

