"""Verify hop publication and the empty output drain guard in Tahoe."""

import argparse
import math
from itertools import product
from pathlib import Path
import struct

from unicorn.arm64_const import UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X3, UC_ARM64_REG_X7, UC_ARM64_REG_X19

from filter_assembly import arm64e_image
from verify_boundaries import ARRAY, execute, machine
from verify_style8_filter import return_hook
from verify_new_time_pitch_fft import read_floats, write_floats


def verify(path):
    image = arm64e_image(path)
    cpu = machine()
    cpu.mem_map(0x81000, 0x2000)
    cpu.mem_write(0x81000, image[0x81000:0x83000])
    request = ARRAY + 0x1000

    def put(offset, fmt, *values):
        cpu.mem_write(ARRAY + offset, struct.pack("<" + fmt, *values))

    def get(offset, fmt):
        return struct.unpack("<" + fmt, cpu.mem_read(ARRAY + offset, struct.calcsize("<" + fmt)))

    for input_hop, output_hop in ((1024., 1024.), (1152.75, 1024.), (896., 1024.5)):
        start = 2**32 + 123
        put(0x20, "dq", 712.5, 128)
        put(0x858, "I", 62)
        put(0x8C0, "QQ", 0x11223344, 0x55667788)
        put(0x900, "dd", input_hop, output_hop)
        put(0x938, "d", 999.75)
        put(0x950, "qqq", start + 4096, start, start - 501)
        put(0x968, "qqqq", start, start, start, start - 73)

        for hop in range(3):
            input_before, input_origin = get(0x958, "qq")
            output_before, = get(0x968, "q")
            execute(cpu, 0x82210, {UC_ARM64_REG_X0: ARRAY})
            sequence = 63 + hop
            record = 0x58 + 0x20 * (sequence % 64)
            source_offset = input_before - input_origin
            assert get(0x858, "I") == (sequence,)
            assert get(record, "B") == (1,)
            assert get(record + 8, "dqq") == (
                712.5 + source_offset - 128, source_offset, output_before - (start - 73)
            )
            assert get(0x8D0, "QQ") == (0x11223344, 0x55667788)
            assert get(0x940, "d") == (999.75 - (start + 4096 - input_before),)
            assert get(0x958, "q") == (int(input_before + input_hop),)
            assert get(0x968, "q") == (int(output_before + output_hop),)
            assert get(0x970, "qq") == (start, start)

        end, = get(0x968, "q")
        for published, read, requested in ((end, end, 64), (end, end + 1, 64), (end, start, 0)):
            put(0x968, "qq", published, read)
            cpu.mem_write(request, struct.pack("<I", requested))
            execute(cpu, 0x81CEC, {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X1: request})
            assert get(0x970, "q") == (read,)
            assert bytes(cpu.mem_read(request, 4)) == struct.pack("<I", requested)
    # Match the synthetic link register of the emulator harness.
    for address in (0x81D0C, 0x8208C, 0x81C60):
        cpu.mem_write(address, bytes.fromhex("1f2003d5"))

    cpu.mem_write(0x81CE8, bytes.fromhex("c0035fd6"))

    def copy(cpu):
        dest, src, size = (cpu.reg_read(reg) for reg in (UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2))
        cpu.mem_write(dest, bytes(cpu.mem_read(src, size)))

    def clear(cpu):
        dest, size = (cpu.reg_read(reg) for reg in (UC_ARM64_REG_X0, UC_ARM64_REG_X1))
        cpu.mem_write(dest, bytes(size))

    return_hook(cpu, 0x118604, copy)
    return_hook(cpu, 0x1181A4, clear)
    def combine(cpu, sign):
        a, stride_a, b, stride_b, scalar, dest, stride_dest, count = (
            cpu.reg_read(reg) for reg in range(UC_ARM64_REG_X0, UC_ARM64_REG_X7 + 1)
        )
        assert (stride_a, stride_b, stride_dest) == (1, 1, 1)
        gain, = read_floats(cpu, scalar, 1)
        assert struct.pack("<f", gain) == struct.pack("<I", 0x3F3504F3)
        write_floats(cpu, dest, [
            (x + sign * y) * gain for x, y in zip(read_floats(cpu, a, count), read_floats(cpu, b, count))
        ])

    return_hook(cpu, 0x118B84, lambda cpu: combine(cpu, 1))
    return_hook(cpu, 0x118C04, lambda cpu: combine(cpu, -1))

    group, channel, buffers, time = (0x1100, 0x1200, 0x1400, 0x1600)
    rings, destinations = (0x1300, 0x1340), (0x1500, 0x1540)
    put(0x860, "Q", ARRAY + group)
    put(0x878, "I", 1)
    put(0xA50, "Q", ARRAY + channel)
    for i, (ring, dest) in enumerate(zip(rings, destinations)):
        put(channel + 8 + i * 0x30, "Q", ARRAY + ring)
        put(buffers + 16 + i * 0x10, "Q", ARRAY + dest)
    put(0x928, "I", 16)
    put(0x930, "Q", 15)
    positions = ((4, 3, 6), (4, 6, 3), (14, 5, 8), (14, 8, 2))
    for channels, (read_index, available, wanted) in product((1, 2), positions):
        read = 2**32 + read_index
        count = min(available, wanted)
        sources = [list(range(1, 17)), [(-1) ** i * (i / 2) for i in range(16)]]
        put(group, "III", 0, 1, channels)
        for source, ring, dest in zip(sources, rings, destinations):
            put(ring, "16f", *source)
            put(dest, "16f", *([-99] * 16))
        put(0x968, "qqq", read + available, read, read)
        put(0x988, "I", 2)
        put(0x10, "q", 200)
        put(0x1000, "I", wanted)
        put(time, "d", 300.25)
        execute(cpu, 0x81CEC, {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X1: request,
                               UC_ARM64_REG_X2: ARRAY + buffers, UC_ARM64_REG_X3: ARRAY + time})
        indices = [(read_index + i) % 16 for i in range(count)]
        midpoint, difference = sources
        gain, = struct.unpack("<f", struct.pack("<I", 0x3F3504F3))
        if channels == 2:
            expected = [[gain * (midpoint[i] + sign * difference[i]) for i in indices] for sign in (1, -1)]
        else:
            expected = [[midpoint[i] for i in indices], []]
        for ch, (source, ring, dest, samples) in enumerate(zip(sources, rings, destinations, expected)):
            result = [-99, -99, *samples, *([-99] * (14 - len(samples)))]
            assert get(dest, "16f") == struct.unpack("<16f", struct.pack("<16f", *result))
            if ch < channels:
                for index in indices:
                    source[index] = 0
            assert get(ring, "16f") == tuple(source)
        assert get(0x968, "qqq") == (read + available, read + count, read + count)
        assert get(0x988, "I") == (2 + count,)
        assert get(0x1000, "I") == (wanted - count,)
        assert get(0x10, "q") == (200 + count,)
        assert get(time, "d") == (300.25 + count,)

    steps = 0
    for window, overlap in ((512, 3.), (4096, 4.), (4096, 7.)):
        nominal_output = math.floor(window / overlap + 0.5)
        put(0x890, "I", window)
        put(0x8B0, "f", overlap)
        put(0x8D0, "dd", 5000., 6000.)
        put(0x8F8, "ddd", 0., 0., 0.)
        desired_input = nominal_input = 0
        for rate in (1., 1.07, 1.131, 0.88, 0.93, 1.):
            put(0x8A8, "d", rate)
            put(0x9A1, "B", 1)
            cpu.reg_write(UC_ARM64_REG_X19, ARRAY)
            cpu.emu_start(0x824A0, 0x82508, count=32)
            previous = nominal_input
            nominal_input = math.floor(nominal_output * rate + 0.5)
            desired_input += nominal_input - previous
            assert get(0x8F8, "ddd") == (nominal_input, desired_input, nominal_output)
            assert get(0x8C0, "dd") == (5000 + nominal_input, 6000 + nominal_output)
            assert get(0x9A1, "B") == (0,)
            steps += 1
            # A render-stage adjustment carries into the next hop delta.
            desired_input += 2
            put(0x900, "d", desired_input)
    assert steps == 18
    print("PASS: 18 original ARM64 default hop calculations with rate changes")

    print("PASS: 9 original ARM64 hop publications, 9 empty guards and 8 mono/stereo PCM drains")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core_audio", type=Path)
    verify(parser.parse_args().core_audio)
