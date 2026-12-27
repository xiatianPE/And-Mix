"""Check Tahoe NewTimePitch's original overlap-add ring addressing."""

import argparse
from pathlib import Path
import struct
from itertools import product

from unicorn.arm64_const import UC_ARM64_REG_SP, UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X4, UC_ARM64_REG_X6

from filter_assembly import arm64e_image
from verify_boundaries import ARRAY, execute, machine
from verify_new_time_pitch_fft import read_floats, write_floats
from verify_style8_filter import return_hook


def verify(path):
    image = arm64e_image(path)
    cpu = machine()
    cpu.mem_map(0x81000, 0x1000)
    cpu.mem_write(0x81000, image[0x81000:0x82000])
    # Match the synthetic return address used by the emulator harness.
    cpu.mem_write(0x81644, bytes.fromhex('1f2003d5'))
    cpu.mem_write(0x81738, bytes.fromhex('c0035fd6'))
    state, channels = ARRAY, ARRAY + 0x1000
    window, pcm = ARRAY + 0x2000, ARRAY + 0x6000
    rings = (ARRAY + 0xA000, ARRAY + 0x12000)
    calls = []

    def multiply_add(cpu):
        args = [cpu.reg_read(UC_ARM64_REG_X0 + i) for i in range(8)]
        a, stride_a, b, stride_b, c, stride_c, dest, stride_dest = args
        assert (stride_a, stride_b, stride_c, stride_dest) == (1, 1, 1, 1)
        assert cpu.reg_read(UC_ARM64_REG_X4) == cpu.reg_read(UC_ARM64_REG_X6)
        count, = struct.unpack("<Q", cpu.mem_read(cpu.reg_read(UC_ARM64_REG_SP), 8))
        calls.append((a, b, dest, count))
        samples = zip(*(read_floats(cpu, ptr, count) for ptr in (a, b, c)))
        write_floats(cpu, dest, [x * y + z for x, y, z in samples])

    return_hook(cpu, 0x118B94, multiply_add)
    for channel, ring in enumerate(rings):
        cpu.mem_write(channels + 0x30 * channel + 8, struct.pack("<Q", ring))
    for offset, value in ((0xA48, window), (0xA50, channels), (0x9C8, pcm)):
        cpu.mem_write(state + offset, struct.pack("<Q", value))

    cases = 0
    for length, channel in product((512, 4096), range(2)):
        capacity = 2 * length
        base = [0.125 * ((i % 7) - 3) for i in range(capacity)]
        weights = [(i % 9) / 8 for i in range(length)]
        source = [((i % 11) - 5) / 16 for i in range(length)]
        write_floats(cpu, window, weights)
        write_floats(cpu, pcm, source)
        cpu.mem_write(state + 0x890, struct.pack("<I", length))
        cpu.mem_write(state + 0x928, struct.pack("<I", capacity))
        cpu.mem_write(state + 0x930, struct.pack("<Q", capacity - 1))
        for start in (0, length, length + 1, capacity - 1):
            calls.clear()
            for ring in rings:
                write_floats(cpu, ring, base)
            cursor = 5 * capacity + start
            cpu.mem_write(state + 0x968, struct.pack("<Q", cursor))
            execute(cpu, 0x81644, {UC_ARM64_REG_X0: state, UC_ARM64_REG_X1: channel})
            expected = base.copy()
            for i, (weight, sample) in enumerate(zip(weights, source)):
                expected[(cursor + i) % capacity] += weight * sample
            first = min(length, capacity - start)
            segments = [(window, pcm, rings[channel] + 4 * start, first)]
            if first < length:
                segments.append((window + 4 * first, pcm + 4 * first, rings[channel], length - first))
            assert calls == segments, (length, channel, start, calls)
            assert read_floats(cpu, rings[channel], capacity) == tuple(expected)
            assert read_floats(cpu, rings[1 - channel], capacity) == tuple(base)
            assert bytes(cpu.mem_read(state + 0x968, 8)) == struct.pack("<Q", cursor)
            cases += 1
    print(f"PASS: {cases} original ARM64 overlap-add ring cases")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core_audio", type=Path)
    verify(parser.parse_args().core_audio)
