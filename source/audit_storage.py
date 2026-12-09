#!/usr/bin/env python3
"""Read the FAT32 allocation of the stock English NAND dump without writing it."""
import argparse
from collections import Counter
import mmap
from pathlib import Path
import struct
import zlib

PAGE_DATA = 2048
PAGE_RAW = 2112
PAGES_PER_BLOCK = 64
BLOCK_DATA = PAGE_DATA * PAGES_PER_BLOCK
RAW_SIZE = 1024 * PAGES_PER_BLOCK * PAGE_RAW
STOCK_CRC = 0xA2363B06
STOCK_MAP = 0x03F486C0


def info(raw):
    if len(raw) != RAW_SIZE or zlib.crc32(raw) != STOCK_CRC:
        raise ValueError("Expected stock English NAND from the Furbulator 1.1.0 pack")
    mapping = struct.unpack_from("<1024H", raw, STOCK_MAP)

    def sector(index):
        block, pos = divmod(index * 512, BLOCK_DATA)
        page, within = divmod(pos, PAGE_DATA)
        physical = mapping[block]
        if physical >= 1024:
            raise ValueError(f"Read from unmapped logical block {block}")
        offset = (physical * PAGES_PER_BLOCK + page) * PAGE_RAW + within
        return raw[offset:offset + 512]

    bpb = sector(0)
    if bpb[510:] != b"\x55\xaa" or struct.unpack_from("<H", bpb, 11)[0] != 512:
        raise ValueError("Unsupported FAT boot sector")
    sectors_per_cluster = bpb[13]
    reserved, copies = struct.unpack_from("<HB", bpb, 14)
    total, fat_sectors = struct.unpack_from("<II", bpb, 32)
    data_sector = reserved + copies * fat_sectors
    cluster_count = (total - data_sector) // sectors_per_cluster
    cluster_bytes = 512 * sectors_per_cluster
    fats = [b"".join(sector(reserved + copy * fat_sectors + n) for n in range(fat_sectors))
            for copy in range(copies)]
    words = struct.unpack_from(f"<{cluster_count + 2}I", fats[0])
    counts = Counter()
    for word in words[2:]:
        value = word & 0x0FFFFFFF
        counts["free" if value == 0 else "bad" if value == 0x0FFFFFF7 else "allocated"] += 1

    print(f"NAND payload capacity: {1024 * BLOCK_DATA:,} bytes")
    print(f"FAT logical volume: {total * 512:,} bytes")
    print(f"FAT copies identical: {all(fat == fats[0] for fat in fats[1:])}")
    print(f"FAT cluster size: {cluster_bytes:,} bytes")
    print(f"FAT clusters: {dict(counts)}")
    print(f"FAT free space: {counts['free'] * cluster_bytes:,} bytes")
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nand", type=Path)
    args = parser.parse_args()
    with args.nand.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as raw:
        info(raw)
