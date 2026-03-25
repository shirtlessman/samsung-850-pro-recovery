#!/usr/bin/env python3
"""
Analyze a Samsung SSD Service Area dump.

The Service Area is the internal firmware/metadata region exposed when
the SSD is in ROM safe mode (~436MB on 850 PRO).

Usage:
  python3 analyze_service_area.py <sa_image.bin>
"""

import os
import sys
import math
from collections import Counter


def analyze(path: str):
    size = os.path.getsize(path)
    print(f"File: {path}")
    print(f"Size: {size:,} bytes ({size / 1024 / 1024:.1f} MB)")
    print()

    with open(path, "rb") as f:
        # Sector 0
        sector0 = f.read(512)
        print(f"Sector 0 MBR signature: 0x{sector0[510]:02x}{sector0[511]:02x}")

        # GPT check
        sector1 = f.read(512)
        if sector1[:8] == b"EFI PART":
            print("GPT header found at sector 1")
        else:
            print("No GPT header")

        # Samsung module signatures
        print("\nSearching for Samsung SA module signatures...")
        f.seek(0)
        sample_size = min(size, 10 * 1024 * 1024)
        data = f.read(sample_size)

        for sig in [b"SECU", b"MIT\x00", b"FW\x00\x00", b"CERT", b"KEYS", b"TRIM"]:
            pos = data.find(sig)
            if pos >= 0:
                print(f"  Found \"{sig.decode(errors='replace').strip()}\" at offset 0x{pos:08x}")
            else:
                print(f"  \"{sig.decode(errors='replace').strip()}\" not found")

        # Entropy
        f.seek(0)
        sample = f.read(1024 * 1024)
        c = Counter(sample)
        total = len(sample)
        entropy = -sum(
            (count / total) * math.log2(count / total)
            for count in c.values()
            if count > 0
        )
        print(f"\nEntropy of first 1MB: {entropy:.4f} bits/byte")
        print("  (0 = uniform, ~4 = compressed text, 8 = random/encrypted)")

        # Non-zero content
        f.seek(0)
        full = f.read()
        nonzero = sum(1 for b in full if b != 0)
        pct = nonzero * 100 / len(full)
        print(f"\nNon-zero bytes: {nonzero:,} / {len(full):,} ({pct:.1f}%)")

        # Sample offsets
        print("\nSample data at key offsets:")
        for offset in [0, 0x200, 0x1000, 0x100000, 0x200000, 0x1000000]:
            if offset < len(full):
                chunk = full[offset : offset + 16]
                nz = sum(1 for b in chunk if b != 0)
                print(f"  0x{offset:08x}: {chunk.hex()}  ({nz}/16 non-zero)")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} <sa_image.bin>")
        sys.exit(1)
    analyze(sys.argv[1])
