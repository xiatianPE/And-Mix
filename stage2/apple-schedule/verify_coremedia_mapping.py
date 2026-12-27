"""Compare the Android step projection with Tahoe's original CoreMedia ARM64 code."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
from math import inf, nan, nextafter
from mmap import ACCESS_READ, mmap
from pathlib import Path
from random import Random
from struct import pack, unpack

from unicorn.arm64_const import UC_ARM64_REG_D0, UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X8

from inspect_swift import CacheReader
from verify_boundaries import ARRAY, OUT, PAGE, execute, load_symbol, machine, pod


MAKE_TIME = 0x18CA2B3DC
MAKE_RANGE = 0x18CA58EA8
GUARD_SLOT = 0x1E6B211E8
GUARD = ARRAY + 0x100
TIMESCALE = 1_000_000_000
CODE_HASH = "38d4586762130df7a38954b027807dbda9ede28e71e1f468071e488790b2b4e4"
INSTRUCTIONS = {
    0xD503237F: 0xD503201F,  # pacibsp on a synthetic return address
    0xD65F0FFF: 0xD65F03C0,  # retab to the synthetic caller
}


def oracle(cache):
    cpu = machine()
    digest = sha256()
    # Pages contain MakeWithSeconds, Compare (0x18ca2dd68), Subtract and RangeFromTimeToTime.
    for page in (0x18CA2B000, 0x18CA2D000, 0x18CA2E000, 0x18CA58000):
        source, offset = cache.locate(page, PAGE)
        page_bytes = source[offset:offset + PAGE]
        digest.update(page_bytes)
        words = unpack(f"<{PAGE // 4}I", page_bytes)
        cpu.mem_map(page, PAGE)
        cpu.mem_write(page, pack(f"<{len(words)}I", *(INSTRUCTIONS.get(word, word) for word in words)))
    if digest.hexdigest() != CODE_HASH:
        raise ValueError("Expected CoreMedia ARM64e instructions from macOS Tahoe 25A354")
    cpu.mem_map(GUARD_SLOT & -PAGE, PAGE)
    cpu.mem_write(GUARD_SLOT, pack("<Q", GUARD))
    cpu.mem_write(GUARD, pack("<Q", 0xA21F3D9904B88AB2))
    return cpu


def original_range(cpu, start, end):
    for address, endpoint in ((ARRAY, start), (ARRAY + 24, end)):
        execute(cpu, MAKE_TIME, {UC_ARM64_REG_X0: TIMESCALE, UC_ARM64_REG_X8: address,
                                 UC_ARM64_REG_D0: unpack("<Q", pod([endpoint]))[0]})
    execute(cpu, MAKE_RANGE, {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X1: ARRAY + 24, UC_ARM64_REG_X8: OUT})
    return bytes(cpu.mem_read(OUT, 48))


def cases():
    values = [0.0, -0.0, 0.9e-9, -0.9e-9, 1e-9, -1e-9, 1.9e-9, -1.9e-9, 0.25, -0.25,
              1 / 3, nextafter(1.0, 0.0), nextafter(1.0, inf), 6000.0]
    for start in values:
        for end in values:
            yield start, end, -end, -start
    for start, end in ((-4e9, 4e9), (0.0, nextafter(2**63 / TIMESCALE, 0.0)),
                       (-8e9, -7e9), (7e9, 8e9)):
        yield start, end, -end, -start
    random = Random(250354)
    for _ in range(400):
        start = random.uniform(-30, 6000)
        stretched = random.uniform(-30, 6000)
        interval = random.uniform(0.0001, 1.0)
        yield start, start + interval, stretched, stretched + interval * random.uniform(0.7, 1.3)


def compare(cache_path, library):
    android = machine()
    entry = load_symbol(android, library, "am_apple_step_to_media_mapping")
    with ExitStack() as stack:
        caches = []
        for path in (cache_path, cache_path.with_name(cache_path.name + ".01")):
            file = stack.enter_context(path.open("rb"))
            caches.append(stack.enter_context(mmap(file.fileno(), 0, access=ACCESS_READ)))
        apple = oracle(CacheReader(caches))
        count = 0
        for source_start, source_end, target_start, target_end in cases():
            expected = (original_range(apple, source_start, source_end) +
                        original_range(apple, target_start, target_end))
            data = pod((source_start, source_end, target_start, target_end, 0, 1))
            android.mem_write(ARRAY, data)
            execute(android, entry, {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X1: OUT})
            actual = bytes(android.mem_read(OUT, 96))
            if android.reg_read(UC_ARM64_REG_X0) or expected != actual:
                raise AssertionError((unpack("<6d", data), expected.hex(), actual.hex()))
            count += 1
    for start, end in ((nan, 1), (0, inf), (-inf, 1), (0, 1e10), (-8e9, 8e9)):
        sentinel = b"\x5a" * 96
        android.mem_write(OUT, sentinel)
        android.mem_write(ARRAY, pod((start, end, 0.0, 1.0, 0.0, 1.0)))
        execute(android, entry, {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X1: OUT})
        if android.reg_read(UC_ARM64_REG_X0) != 1 or bytes(android.mem_read(OUT, 96)) != sentinel:
            raise AssertionError((start, end, "expected rejected input with untouched output"))
    print(f"PASS: {count} complete mappings match Apple CoreMedia byte for byte, 5 out-of-domain inputs rejected")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("library", type=Path)
    args = parser.parse_args()
    compare(args.cache, args.library)
