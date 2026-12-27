"""Compare the relocated Tahoe clock mapper with its original ARM64 instructions."""

import argparse
from hashlib import sha256
import math
from pathlib import Path
from random import Random
import struct

from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import UC_ARM64_REG_D0, UC_ARM64_REG_PC, UC_ARM64_REG_X0
from unicorn.arm64_const import UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X3
from unicorn.arm64_const import UC_ARM64_REG_X8, UC_ARM64_REG_X20, UC_ARM64_REG_X30

from build import IMAGE_HASH
from clock_assembly import APPLE_EXP, APPLE_LOG, CLOCK_BLOCKS, CLOCK_CONSTANT, CLOCK_CONSTANT_OFFSET
from verify_boundaries import ARRAY, OUT, PAGE, execute, load_symbol, machine, pod

ORIGIN = ARRAY
RAMP = ARRAY + 0x100
QUERY = ARRAY + 0x200
MATH = ARRAY + 0x300
APPLE_MAP = 0x27ECEE8F8


def bits(number):
    return struct.unpack("<Q", pod([number]))[0]


def add_math(cpu):
    page = APPLE_LOG & -PAGE
    cpu.mem_map(page, PAGE)

    def math_trampoline(uc, pc, _size, _user):
        function = math.log if pc == APPLE_LOG else math.exp
        arg, = struct.unpack("<d", struct.pack("<Q", uc.reg_read(UC_ARM64_REG_D0)))
        uc.reg_write(UC_ARM64_REG_D0, bits(function(arg)))
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    for address in (APPLE_LOG, APPLE_EXP):
        cpu.mem_write(address, bytes.fromhex("c0035fd6"))
        cpu.hook_add(UC_HOOK_CODE, math_trampoline, begin=address, end=address)


def original(image):
    cpu = machine()
    code_base = CLOCK_BLOCKS[0][0] & -PAGE
    cpu.mem_map(code_base, 2 * PAGE)
    for start, end, offset in CLOCK_BLOCKS:
        code = bytearray(image[offset : offset + end - start])
        for i in range(0, len(code), 4):
            word, = struct.unpack_from("<I", code, i)
            if word in (0xD503237F, 0xD50323FF):
                struct.pack_into("<I", code, i, 0xD503201F)
            elif word == 0xD65F0FFF:
                struct.pack_into("<I", code, i, 0xD65F03C0)
        cpu.mem_write(start, bytes(code))
    cpu.mem_map(CLOCK_CONSTANT & -PAGE, PAGE)
    cpu.mem_write(CLOCK_CONSTANT, image[CLOCK_CONSTANT_OFFSET : CLOCK_CONSTANT_OFFSET + 8])
    add_math(cpu)
    return cpu


def compare(planner, library, by_song=False):
    image = planner.read_bytes()
    if sha256(image).hexdigest() != IMAGE_HASH:
        raise ValueError("Expected macOS Tahoe 25G83 ARM64e")
    apple = original(image)
    port = machine()
    entry = load_symbol(port, library, "am_apple_map_song_point" if by_song else "am_apple_map_point")
    apple_entry = 0x27ECEE7F4 if by_song else APPLE_MAP
    add_math(port)
    port.mem_write(MATH, struct.pack("<QQ", APPLE_LOG, APPLE_EXP))
    count = 0
    for origin, ramp, query in cases():
        for cpu in (apple, port):
            cpu.mem_write(ORIGIN, pod(origin) + bytes(40))
            cpu.mem_write(RAMP, pod(ramp) + bytes(8))
            cpu.mem_write(OUT, bytes(24))
        apple.mem_write(QUERY, pod([query]))
        execute(apple, apple_entry, {UC_ARM64_REG_X0: QUERY, UC_ARM64_REG_X1: RAMP,
                                  UC_ARM64_REG_X20: ORIGIN, UC_ARM64_REG_X8: OUT})
        execute(port, entry, {UC_ARM64_REG_D0: bits(query), UC_ARM64_REG_X0: ORIGIN,
                              UC_ARM64_REG_X1: RAMP, UC_ARM64_REG_X2: MATH, UC_ARM64_REG_X3: OUT})
        expected = bytes(apple.mem_read(OUT, 24))
        actual = bytes(port.mem_read(OUT, 24))
        if expected != actual:
            raise AssertionError((origin, ramp, query, struct.unpack("<3d", expected),
                                  struct.unpack("<3d", actual)))
        count += 1
    clock = "original song" if by_song else "transition"
    print(f"PASS: {count} {clock} clock mappings match original Apple ARM64 bit for bit with shared log/exp")


def cases():
    origin = (10.0, 2.0, 5.0)
    for start, end in ((1.0, 2.0), (2.0, 1.0), (1.0, 1.0), (1.0, 1.0000001), (0.9, 0.91)):
        for window in ((11.0, 13.0), (11.0, 11.0), (10.0, 12.0)):
            for t in (3.0, 5.0, 5.5, 6.0, 6.25, 7.0, 8.0, 9.0):
                yield origin, (start, end, *window), t
    random = Random(25)
    for _ in range(400):
        start = random.uniform(0.7, 1.3)
        end = random.uniform(0.7, 1.3)
        start_time = random.uniform(10.0, 14.0)
        yield origin, (start, end, start_time, start_time + random.uniform(0.1, 5)), random.uniform(3.0, 15.0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("planner", type=Path)
    parser.add_argument("library", type=Path)
    options = parser.parse_args()
    compare(options.planner, options.library)
    compare(options.planner, options.library, by_song=True)
