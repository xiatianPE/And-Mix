"""Compare original and relocated automation evaluation with shared math."""

import argparse
import hashlib
import math
from pathlib import Path
from random import Random
import struct

from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import (
    UC_ARM64_REG_D0, UC_ARM64_REG_D1, UC_ARM64_REG_PC,
    UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X20,
    UC_ARM64_REG_X21, UC_ARM64_REG_X30,
)

from automation_assembly import BASE, END, RELOCATIONS, START
from build import IMAGE_HASH
from verify_boundaries import ARRAY, PAGE, execute, load_symbol, machine


MATH = (math.log2, math.sqrt, math.pow, math.exp2)
# 25G83 computes sqrt in hardware; only log2, pow and exp2 are external calls.
CALLS = ((0x27ED2E730, math.log2), (0x27ED2E7B0, math.pow), (0x27ED2E710, math.exp2))


def bits(value):
    return int.from_bytes(struct.pack("<d", value), "little")


def register_value(cpu, register):
    return struct.unpack("<d", cpu.reg_read(register).to_bytes(8, "little"))[0]


def hook_math(cpu, calls):
    for page in sorted({address & -PAGE for address, _ in calls}):
        cpu.mem_map(page, PAGE)
    for address, function in calls:
        def call(cpu, _pc, _size, operation):
            x = register_value(cpu, UC_ARM64_REG_D0)
            args = (x, register_value(cpu, UC_ARM64_REG_D1)) if operation is math.pow else (x,)
            cpu.reg_write(UC_ARM64_REG_D0, bits(operation(*args)))
            cpu.reg_write(UC_ARM64_REG_PC, cpu.reg_read(UC_ARM64_REG_X30))
        cpu.hook_add(UC_HOOK_CODE, call, function, begin=address, end=address)


def verify(image, library):
    if hashlib.sha256(image).hexdigest() != IMAGE_HASH:
        raise ValueError("Expected the Tahoe 25G83 ARM64e planner")
    apple = machine()
    code = bytearray(image[START - BASE:END - BASE])
    for address, replacement in ((START, 0xD503201F), (0x27ED1575C, 0xD503201F),
                                 (0x27ED15788, 0xD65F03C0)):
        struct.pack_into("<I", code, address - START, replacement)
    apple.mem_map(START & -PAGE, 2 * PAGE)
    apple.mem_write(START, bytes(code))
    apple.mem_write(ARRAY, bytes(0x400))
    hook_math(apple, CALLS)

    android = machine()
    entry = load_symbol(android, library, "am_apple_automation_ramp_value")
    android_math = tuple(0x50000000 + 4 * i for i in range(4))
    hook_math(android, tuple(zip(android_math, MATH)))
    android.mem_write(ARRAY + 64, struct.pack("<4Q", *android_math))
    random = Random(25354)
    count = 0
    for tag in (0, 1, 2, 64, 65, 66, 128, 129):
        for index in range(100):
            start = random.uniform(0, 500)
            end = start + random.uniform(0.01, 60)
            first, last = (random.uniform(0.01, 8) for _ in range(2))
            time = (start - 1, start, start + (end - start) / 2, end, end + 1)[index % 5]
            ramp = struct.pack("<4dB", first, last, start, end, tag)
            apple.mem_write(ARRAY, struct.pack("<d", time) + ramp)
            execute(apple, START, {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X20: ARRAY + 8})
            android.mem_write(ARRAY, ramp)
            execute(android, entry, {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X1: ARRAY + 64,
                                     UC_ARM64_REG_D0: bits(time), UC_ARM64_REG_X20: 20,
                                     UC_ARM64_REG_X21: 21})
            if (android.reg_read(UC_ARM64_REG_D0) != apple.reg_read(UC_ARM64_REG_D0)
                    or android.reg_read(UC_ARM64_REG_X20) != 20
                    or android.reg_read(UC_ARM64_REG_X21) != 21):
                raise AssertionError((tag, time, start, end))
            count += 1
    # Smart Styles 4 and 44 fade the incoming lane from 0 to 1 over two seconds.
    ramp = struct.pack("<4dB", 0.0, 1.0, 0.0, 2.0, 64)
    android.mem_write(ARRAY, ramp)
    for frame in (-1, 0, 1, 11025, 22050, 44100, 66150, 88199, 88200, 88201):
        time = frame / 44100
        apple.mem_write(ARRAY, struct.pack("<d", time) + ramp)
        execute(apple, START, {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X20: ARRAY + 8})
        execute(android, entry, {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X1: ARRAY + 64,
                                 UC_ARM64_REG_D0: bits(time)})
        if android.reg_read(UC_ARM64_REG_D0) != apple.reg_read(UC_ARM64_REG_D0):
            raise AssertionError(("Smart incoming gain", frame))
        count += 1
    print(f"PASS: {count} automation values match Tahoe bit for bit with shared math")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("planner", type=Path)
    parser.add_argument("library", type=Path)
    args = parser.parse_args()
    verify(args.planner.read_bytes(), args.library)
