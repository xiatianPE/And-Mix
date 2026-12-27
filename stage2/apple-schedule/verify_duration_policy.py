"""Compare the duration filters with Tahoe 25G83's original decision blocks.

26.6.2 expanded the surrounding Swift logging, so the harness executes the
original decision instructions (FABD/FCMP/B.PL and the three region compares)
in a synthetic frame and compares them with the Android port over a full
edge-case matrix.
"""

import argparse
from math import inf, nan, nextafter
from pathlib import Path
from random import Random
import struct

from unicorn.arm64_const import UC_ARM64_REG_D0, UC_ARM64_REG_D1, UC_ARM64_REG_D2
from unicorn.arm64_const import UC_ARM64_REG_D8, UC_ARM64_REG_D9
from unicorn.arm64_const import UC_ARM64_REG_X0

from duration_assembly import BLOCKS, CONFIDENCE, DELTA, FALLBACK, PLANNER_BASE
from verify_boundaries import OUT, PAGE, execute, load_symbol, machine


STUB = 0x300000
CONFIDENCE_STUB = STUB
FALLBACK_STUB = STUB + 0x100
REGION_STUB = STUB + 0x200
REGION_A = 0x27ECD5BAC
REGION_B = 0x27ECD5C2C
REGION_C = 0x27ECD5CC0


def word(image, address):
    return struct.unpack_from("<I", image, address - PLANNER_BASE)[0]


def build_confidence_stub(image):
    """FABD / FMOV / FCMP / B.PL with a tiny return scaffold."""
    return struct.pack(
        "<9I",
        word(image, DELTA),
        word(image, CONFIDENCE),
        word(image, CONFIDENCE + 4),
        0x54000085,   # b.pl +4 -> None
        0xD2800040,   # mov x0, #2  (High)
        0x14000003,   # b +3 -> ret
        0xD503201F,   # nop
        0xD2800000,   # mov x0, #0  (None)
        0xD65F03C0,   # ret
    )


def build_fallback_stub(image):
    """FMOV / FCMP / B.GE choosing actual (>= 2s) over expected."""
    return struct.pack(
        "<7I",
        word(image, FALLBACK),
        word(image, FALLBACK + 4),
        0x5400008A,   # b.ge +4 -> ret with d0 = actual
        0x1E604040,   # fmov d0, d2  (expected)
        0xD65F03C0,   # ret
        0xD503201F,   # nop
        0xD65F03C0,   # ret (actual kept in d0)
    )


def build_region_stub(image):
    code = [
        word(image, REGION_A),
        word(image, REGION_A + 4),
        0x540001EB,   # b.lt +15 -> no candidate
        word(image, REGION_B),
        0x540001AB,   # b.lt +13 -> no candidate
        word(image, REGION_C),
        word(image, REGION_C + 4),
        word(image, REGION_C + 8),
        0x54000164,   # b.mi +11 -> invalid
        0xFD000009,   # str d9, [x0]
        0xFD000408,   # str d8, [x0, #8]
        0x2F00E400,   # movi d0, #0
        0xFD000800,   # str d0, [x0, #16]
        0x1E601000,   # fmov d0, #2.0
        0xFD000C00,   # str d0, [x0, #24]
        0x52800020,   # mov w0, #1
        0xD65F03C0,   # ret
        0x52800000,   # mov w0, #0
        0xD65F03C0,   # ret
        0x12800000,   # mov w0, #-1
        0xD65F03C0,   # ret
    ]
    return struct.pack(f"<{len(code)}I", *code)


def cases():
    values = (0, -0.0, 2, nextafter(2, 0), nextafter(2, inf), 1.999999,
              178, 180, 182, 360, nan, inf, -inf)
    for expected in values:
        for actual in values:
            for present in (0, 1):
                yield expected, actual, present
    random = Random(25354)
    for _ in range(400):
        expected = random.uniform(20, 6000)
        yield expected, expected + random.uniform(-5, 5), 1


def compare(planner, library):
    image = planner.read_bytes()
    for address, expected in BLOCKS.items():
        offset = address - PLANNER_BASE
        if image[offset:offset + len(expected) // 2] != bytes.fromhex(expected):
            raise ValueError(f"Unexpected duration policy instructions at {address:#x}")

    apple = machine()
    apple.mem_map(STUB & -PAGE, PAGE)
    apple.mem_write(CONFIDENCE_STUB, build_confidence_stub(image))
    apple.mem_write(FALLBACK_STUB, build_fallback_stub(image))
    apple.mem_write(REGION_STUB, build_region_stub(image))

    port_complexities = machine()
    complexities = load_symbol(port_complexities, library, "am_apple_duration_complexities")
    port_fallback = machine()
    fallback = load_symbol(port_fallback, library, "am_apple_fallback_duration")
    port_regions = machine()
    regions = load_symbol(port_regions, library, "am_apple_fallback_regions")

    saved = {UC_ARM64_REG_D8: 0x4000000000000000, UC_ARM64_REG_D9: 0x4008000000000000}
    count = 0
    for expected, actual, present in cases():
        expected_bits, actual_bits = struct.unpack("<2Q", struct.pack("<2d", expected, actual))
        # Original decision: x0 == 2 means High (mask 15), 0 means None (mask 1).
        if present == 0:
            # No actual duration: the Swift confidence filter reports High.
            expected_mask = 15
            chosen = expected_bits
        else:
            execute(apple, CONFIDENCE_STUB, {UC_ARM64_REG_D8: expected_bits,
                                             UC_ARM64_REG_D9: actual_bits})
            expected_mask = 15 if apple.reg_read(UC_ARM64_REG_X0) == 2 else 1
            execute(apple, FALLBACK_STUB, {UC_ARM64_REG_D0: actual_bits,
                                           UC_ARM64_REG_D2: expected_bits})
            chosen = apple.reg_read(UC_ARM64_REG_D0)
        execute(port_complexities, complexities, {UC_ARM64_REG_D0: expected_bits,
                                     UC_ARM64_REG_D1: actual_bits,
                                     UC_ARM64_REG_X0: present, **saved})
        if port_complexities.reg_read(UC_ARM64_REG_X0) != expected_mask:
            raise AssertionError((expected, actual, present, "complexity mask mismatch"))

        execute(port_fallback, fallback, {UC_ARM64_REG_D0: expected_bits,
                                 UC_ARM64_REG_D1: actual_bits,
                                 UC_ARM64_REG_X0: present})
        if port_fallback.reg_read(UC_ARM64_REG_D0) != chosen:
            raise AssertionError((expected, actual, present, "fallback duration mismatch"))

        execute(apple, REGION_STUB, {UC_ARM64_REG_D8: expected_bits,
                                     UC_ARM64_REG_D9: actual_bits,
                                     UC_ARM64_REG_X0: OUT})
        status = apple.reg_read(UC_ARM64_REG_X0)
        expected_region = bytes(apple.mem_read(OUT, 32)) if status == 1 else None
        port_regions.mem_write(OUT, b"\xab" * 32)
        execute(port_regions, regions, {UC_ARM64_REG_D0: expected_bits,
                                UC_ARM64_REG_D1: actual_bits,
                                UC_ARM64_REG_X0: OUT, **saved})
        if port_regions.reg_read(UC_ARM64_REG_X0) != status:
            raise AssertionError((expected, actual, "fallback region status mismatch"))
        if expected_region is not None and bytes(port_regions.mem_read(OUT, 32)) != expected_region:
            raise AssertionError((expected, actual, "fallback region bytes mismatch"))
        count += 1

    print(f"PASS: {count} duration pairs match Tahoe 25G83's complexity decision")
    print(f"PASS: {count} pairs match the fallback duration comparison")
    print(f"PASS: {count} pairs match the fallback region branch and bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("planner", type=Path)
    parser.add_argument("library", type=Path)
    args = parser.parse_args()
    compare(args.planner, args.library)
