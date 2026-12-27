"""Exercise Tahoe NewTimePitch transient hop substitution and compensation."""

import argparse
from pathlib import Path
import struct

from unicorn.arm64_const import UC_ARM64_REG_X0, UC_ARM64_REG_X1

from filter_assembly import arm64e_image
from verify_boundaries import ARRAY, execute, machine


def verify(path):
    image = arm64e_image(path)
    cpu = machine()
    for base, length in ((0x80000, 0x3000), (0x119000, 0x2000)):
        if base < ARRAY:
            cpu.mem_map(base, length)
        cpu.mem_write(base, image[base:base + length])

    def put(offset, fmt, *values):
        cpu.mem_write(ARRAY + offset, struct.pack("<" + fmt, *values))

    def get(offset, fmt):
        return struct.unpack("<" + fmt, cpu.mem_read(ARRAY + offset, struct.calcsize("<" + fmt)))

    # Four single-bin bands with equal magnitudes and positive phase slopes.
    channel, magnitude, phase, phase_diff, begins, ends = range(0x1000, 0x1600, 0x100)
    put(0xA50, "Q", ARRAY + channel)
    put(channel + 0x18, "Q", ARRAY + phase)
    put(channel + 0x28, "I", 4)
    for offset, data in ((0x9B8, magnitude), (0xA28, phase_diff), (0xA38, begins), (0xA40, ends)):
        put(offset, "Q", ARRAY + data)
    put(begins, "4I", 1, 2, 3, 4)
    put(ends, "4I", 1, 2, 3, 4)
    put(magnitude, "5f", 1, 1, 1, 1, 1)
    put(phase, "5f", 0, 0.375, 0.75, 1.125, 1.5)
    put(0x890, "IIdf", 4096, 5, 4096., 1 / 4096)
    put(0x8A8, "d", 0.875)
    put(0x8E0, "fB", 0., 0)
    put(0x8EC, "i", 0)
    put(0x8F8, "ddd", 896., 896., 1024.)
    execute(cpu, 0x80D84, {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X1: 0})
    assert get(phase_diff, "5f") == (0., 0.375, 0.375, 0.375, 0.375)
    assert get(0x8E0, "fB") == (0.59375, 1)
    assert get(0x900, "d") == (1024.,)
    assert get(0x8EC, "i") == (128,)

    put(0x958, "q", 5000)
    put(0x968, "q", 6000)
    execute(cpu, 0x82210, {UC_ARM64_REG_X0: ARRAY})
    assert (get(0x958, "q"), get(0x968, "q")) == ((6024,), (7024,))
    execute(cpu, 0x8120C, {UC_ARM64_REG_X0: ARRAY})
    assert get(0x900, "d") == (768.,)
    assert get(0x8EC, "i") == (0,)
    execute(cpu, 0x82210, {UC_ARM64_REG_X0: ARRAY})
    assert (get(0x958, "q"), get(0x968, "q")) == ((6792,), (8048,))

    # Isolate the correction tail after the transient ceases. An enforced
    # nominal hop substitution can leave signed debt in either direction.
    repayments = 0
    for nominal in (896., 1024., 1153.):
        cap = int(nominal / 4)
        for debt in (-2 * cap, -cap, -17, 0, 17, cap, 2 * cap):
            put(0x8EC, "i", debt)
            put(0x8F8, "dd", nominal, nominal)
            execute(cpu, 0x8120C, {UC_ARM64_REG_X0: ARRAY})
            adjustment = -max(-cap, min(cap, debt))
            assert get(0x900, "d") == (nominal + adjustment,)
            assert get(0x8EC, "i") == (debt + adjustment,)
            repayments += 1

    print(f"PASS: original ARM64 synthetic transient and {repayments} signed hop debt repayments")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core_audio", type=Path)
    verify(parser.parse_args().core_audio)
