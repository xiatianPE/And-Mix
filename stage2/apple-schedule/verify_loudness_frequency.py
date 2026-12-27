"""Check Android's C ABI adapter against the original Swift ARM64 return value."""

import argparse
from hashlib import sha256
from math import inf, nan, nextafter
from pathlib import Path
from random import Random
from struct import iter_unpack, pack, unpack

from elftools.elf.elffile import ELFFile
from unicorn.arm64_const import UC_ARM64_REG_D0, UC_ARM64_REG_D8
from unicorn.arm64_const import UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2
from unicorn.arm64_const import UC_ARM64_REG_X3, UC_ARM64_REG_X8, UC_ARM64_REG_X25, UC_ARM64_REG_X26

from build import APPLE_DURATION, APPLE_DURATION_DIVISOR, APPLE_LOUDNESS, APPLE_LOUDNESS_OFFSET
from build import IMAGE_HASH, SONIC_BASE, SONIC_IMAGE_HASH
from automation_assembly import BASE
from verify_boundaries import ARRAY, ELF_BASE, OUT, PAGE, execute, load_symbol, machine


ORIGINAL = 0x27ECC0D7C
UNTOUCHED = b"\x5a" * 8


def cases():
    for count in (0, 1, 2, 3, 36, 100, 400, 100000, 2**53 + 1, 2**63 - 1):
        for duration in (0, -0.0, -1, nan, inf, -inf, 30.0, 0.125, 0.5, 0.6, 1, 28):
            yield count, duration
        for ratio in (1.5, 2.0, 2.5):
            duration = count / ratio
            yield count, duration
            yield count, nextafter(duration, inf)
            yield count, nextafter(duration, -inf)
    random = Random(25)
    for _ in range(350):
        yield random.randrange(1, 20_000), random.uniform(0.2, 10_000)


def compare(image, library):
    offset = APPLE_LOUDNESS_OFFSET
    apple_code = image[offset:offset + len(APPLE_LOUDNESS)]
    if sha256(image).hexdigest() != IMAGE_HASH or apple_code != APPLE_LOUDNESS:
        raise ValueError("Expected the Tahoe 25G83 ARM64e planner")
    apple = machine()
    apple.mem_map(ORIGINAL & -PAGE, PAGE)
    apple.mem_write(ORIGINAL, apple_code)
    android = machine()
    entry = load_symbol(android, library, "am_apple_infer_loudness_frequency")
    count = 0
    for sample_count, seconds in cases():
        registers = {UC_ARM64_REG_X0: sample_count, UC_ARM64_REG_D0: unpack("<Q", pack("<d", seconds))[0]}
        execute(apple, ORIGINAL, registers)
        present = not apple.reg_read(UC_ARM64_REG_X1)
        expected = pack("<Q", apple.reg_read(UC_ARM64_REG_X0)) if present else UNTOUCHED
        android.mem_write(OUT, UNTOUCHED)
        execute(android, entry, {**registers, UC_ARM64_REG_X1: OUT})
        if android.reg_read(UC_ARM64_REG_X0) != present or bytes(android.mem_read(OUT, 8)) != expected:
            raise AssertionError((sample_count, seconds, present, expected.hex()))
        count += 1
    execute(android, entry, {UC_ARM64_REG_X0: 1, UC_ARM64_REG_D0: 0x3FF0000000000000, UC_ARM64_REG_X1: 0})
    if android.reg_read(UC_ARM64_REG_X0):
        raise AssertionError("NULL output must be rejected")
    print(f"PASS: {count} loudness-frequency cases match the original value and optional tag")


def compare_loudness_timeline(image, library):
    apple = machine()
    apple.mem_map(ORIGINAL & -PAGE, PAGE)
    apple.mem_write(ORIGINAL, APPLE_LOUDNESS)
    page = 0x27ED40000
    apple.mem_map(page, PAGE)
    # Use the original period division followed by the original index conversion and multiplication.
    instructions = b"".join(image[address - BASE:address - BASE + 4]
                            for address in (0x27ECBCD34, 0x27ECBCD44, 0x27ECBCDB4, 0x27ECBCDB8))
    apple.mem_write(page, instructions + bytes.fromhex("c0035fd6"))
    android = machine()
    entry = load_symbol(android, library, "am_apple_build_loudness_map")
    with library.open("rb") as file:
        elf = ELFFile(file)
        relocations = elf.get_section_by_name(".rela.plt")
        symbols = elf.get_section(relocations["sh_link"])
        for relocation in relocations.iter_relocations():
            symbol = symbols.get_symbol(relocation["r_info_sym"])
            if symbol.name == "am_apple_infer_loudness_frequency":
                android.mem_write(ELF_BASE + relocation["r_offset"],
                                  pack("<Q", ELF_BASE + symbol["st_value"]))
    random = Random(0xA9054)
    checked = 0
    for case in range(80):
        count = random.randrange(1, 81)
        duration = count / random.uniform(1.51, 2.49) if case % 2 else random.uniform(0.1, 200)
        duration_bits, = unpack("<Q", pack("<d", duration))
        values = pack(f"<{count}f", *(random.uniform(-100, 0) for _ in range(count)))
        android.mem_write(ARRAY, values)
        execute(android, entry, {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X1: count,
                                 UC_ARM64_REG_D0: duration_bits, UC_ARM64_REG_X2: OUT,
                                 UC_ARM64_REG_X3: count})
        if not android.reg_read(UC_ARM64_REG_X0):
            raise AssertionError((count, duration, "map missing"))
        execute(apple, ORIGINAL, {UC_ARM64_REG_X0: count, UC_ARM64_REG_D0: duration_bits})
        frequency = apple.reg_read(UC_ARM64_REG_X0)
        for index, (value,) in enumerate(iter_unpack("<f", values)):
            execute(apple, page, {UC_ARM64_REG_D8: frequency, UC_ARM64_REG_X26: index})
            expected = pack("<dQ", value, apple.reg_read(UC_ARM64_REG_D0))
            if bytes(android.mem_read(OUT + index * 16, 16)) != expected:
                raise AssertionError((count, duration, index))
            checked += 1
    print(f"PASS: {checked} loudness samples match Tahoe timeline arithmetic bit for bit")


def compare_catalog_duration(image, library):
    if sha256(image).hexdigest() != SONIC_IMAGE_HASH:
        raise ValueError("Expected the Tahoe 25G83 ARM64e _SonicKit_MusicKit image")
    apple = machine()
    apple.mem_map(APPLE_DURATION & -PAGE, PAGE)
    apple.mem_map(APPLE_DURATION_DIVISOR & -PAGE, PAGE)
    offset = APPLE_DURATION - SONIC_BASE
    constant = APPLE_DURATION_DIVISOR - SONIC_BASE
    # Stop after the four original instructions by returning to the harness.
    apple.mem_write(APPLE_DURATION, image[offset:offset + 16] + bytes.fromhex("c0035fd6"))
    apple.mem_write(APPLE_DURATION_DIVISOR, image[constant:constant + 8])
    android = machine()
    entry = load_symbol(android, library, "am_apple_catalog_duration_seconds")
    durations = [-(2**63), -1001, -1, 0, 1, 999, 1000, 1001, 180004, 2**53 - 1, 2**53 + 1, 2**63 - 1]
    random = Random(354)
    durations.extend(random.randrange(1, 86_400_000) for _ in range(400))
    saved_d8 = 0x401699999999999A
    for milliseconds in durations:
        bits = milliseconds & ((1 << 64) - 1)
        execute(apple, APPLE_DURATION, {UC_ARM64_REG_X8: bits})
        execute(android, entry, {UC_ARM64_REG_X0: bits, UC_ARM64_REG_D8: saved_d8})
        if (apple.reg_read(UC_ARM64_REG_D8) != android.reg_read(UC_ARM64_REG_D0) or
                android.reg_read(UC_ARM64_REG_D8) != saved_d8):
            raise AssertionError((milliseconds, "catalog duration result or C ABI mismatch"))
    print(f"PASS: {len(durations)} catalog durations match Apple's original conversion bit for bit")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("planner", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("--sonic", type=Path, help="_SonicKit_MusicKit image, defaulting to the planner's sibling")
    args = parser.parse_args()
    compare(args.planner.read_bytes(), args.library)
    compare_loudness_timeline(args.planner.read_bytes(), args.library)
    sonic = args.sonic or args.planner.with_name("_SonicKit_MusicKit")
    compare_catalog_duration(sonic.read_bytes(), args.library)
