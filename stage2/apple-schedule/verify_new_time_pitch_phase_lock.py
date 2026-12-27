"""Verify Tahoe NewTimePitch peak selection and phase locking."""

import argparse
from pathlib import Path
from random import Random
import struct

from unicorn.arm64_const import UC_ARM64_REG_S0, UC_ARM64_REG_X0, UC_ARM64_REG_X1

from filter_assembly import arm64e_image
from verify_boundaries import ARRAY, execute, load_symbol, machine
from verify_new_time_pitch_fft import read_floats, write_floats


def verify(path, library):
    image = arm64e_image(path)
    cpu = machine()
    cpu.mem_map(0x80000, 0x2000)
    cpu.mem_write(0x80000, image[0x80000:0x82000])
    cpu.mem_write(0x119000, image[0x119000:0x11A000])
    channels, magnitude, shifts, residual, peaks, starts, ends = range(
        ARRAY + 0x1000, ARRAY + 0x1700, 0x100
    )
    for offset, pointer in (
        (0xA50, channels), (0x9B8, magnitude), (0x9E8, shifts), (0xA20, residual),
        (0xA30, peaks), (0xA38, starts), (0xA40, ends),
    ):
        cpu.mem_write(ARRAY + offset, struct.pack("<Q", pointer))

    cases = (
        ([2, 3, 5, 9, 5, 4, 2, 1, 2, 4, 6, 8, 5, 3, 2, 1], (3, 11), (0, 7), (6, 15)),
        ([2, 3, 5, 9, 5, 4, 2, 1, 2, 4, 6, 9, 5, 3, 2, 1], (3, 11), (0, 7), (6, 15)),
        ([2, 3, 5, 9000, 5, 4, 2, 1, 2, 4, 6, 8, 5, 3, 2, 1], (3,), (0,), (15,)),
        ([2, 3, 5, 9, 9, 4, 2, 1, 2, 4, 6, 8, 5, 3, 2, 1], (3, 11), (0, 7), (6, 15)),
        ([0] * 16, (1,), (0,), (15,)),
        ([0, 1, 2, 3], (1,), (0,), (3,)),
    )
    checks = 0
    for samples, wanted_peaks, wanted_starts, wanted_ends in cases:
        bins = len(samples)
        phase = [(k - bins / 2) / 64 for k in range(bins)]
        cpu.mem_write(ARRAY + 0x894, struct.pack("<I", bins))
        write_floats(cpu, magnitude, samples)
        for channel, pitch in ((0, 1.0), (1, 0.5), (1, 1.5)):
            cpu.mem_write(ARRAY + 0x888, struct.pack("<f", pitch))
            for pointer in (shifts, peaks, starts, ends):
                cpu.mem_write(pointer, bytes([0xFF]) * (4 * bins))
            for index in range(2):
                cpu.mem_write(channels + index * 0x30 + 0x28, struct.pack("<I", 0xDEAD))
            write_floats(cpu, residual, phase)
            execute(cpu, 0x80B88, {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X1: channel})

            count = len(wanted_peaks)
            for pointer, expected in zip((peaks, starts, ends), (wanted_peaks, wanted_starts, wanted_ends)):
                assert bytes(cpu.mem_read(pointer, 4 * count)) == struct.pack(f"<{count}I", *expected)
            assert bytes(cpu.mem_read(ARRAY + 0x8E8, 4)) == struct.pack("<I", samples.index(max(samples)))
            for index in range(2):
                assert bytes(cpu.mem_read(channels + index * 0x30 + 0x28, 4)) == struct.pack(
                    "<I", count if index == channel else 0xDEAD
                )

            expected_bins, expected_residual = [], []
            for peak, begin, end in zip(wanted_peaks, wanted_starts, wanted_ends):
                offset = int(pitch * peak + 0.5) - peak
                for bin_index in range(begin, end + 1):
                    shifted = bin_index + offset
                    expected_bins.append(shifted if 0 <= shifted < bins else 0)
                    expected_residual.append(phase[peak])
            assert bytes(cpu.mem_read(shifts, bins * 4)) == struct.pack(f"<{bins}I", *expected_bins)
            assert read_floats(cpu, residual, bins) == tuple(expected_residual)
            checks += 1
    print(f"PASS: {checks} original ARM64 phase-locking cases")
    if library is not None:
        verify_port(cpu, library, channels, cases)


def verify_port(oracle, library, channels, cases):
    port = machine()
    entry = load_symbol(port, library, "am_new_time_pitch_lock_phase")
    random = Random(25)
    inputs = [case[0] for case in cases]
    for bins in (2, 4, 8, 32, 128, 256, 2048):
        inputs.extend([[random.randrange(20) / 4 for _ in range(bins)] for _ in range(8)])
    # The original fixture has compact buffers for its handcrafted cases.
    # Install independent, non-overlapping storage for larger spectra.
    magnitude, shifts, residual, peaks, starts, ends = range(ARRAY + 0x3000, ARRAY + 0xF000, 0x2000)
    for offset, ptr in ((0x9B8, magnitude), (0x9E8, shifts), (0xA20, residual),
                        (0xA30, peaks), (0xA38, starts), (0xA40, ends)):
        oracle.mem_write(ARRAY + offset, struct.pack("<Q", ptr))
    port.mem_write(ARRAY, struct.pack("<6Q", magnitude, residual, shifts, peaks, starts, ends))
    checks = 0
    for values in inputs:
        bins = len(values)
        phase = [(index % 97 - 48) / 64 for index in range(bins)]
        oracle.mem_write(ARRAY + 0x894, struct.pack("<I", bins))
        write_floats(oracle, magnitude, values)
        write_floats(port, magnitude, values)
        for pitch in (0.5, 0.998, 1., 1.125, 1.5):
            pitch_bytes = struct.pack("<f", pitch)
            oracle.mem_write(ARRAY + 0x888, pitch_bytes)
            write_floats(oracle, residual, phase)
            write_floats(port, residual, phase)
            execute(oracle, 0x80B88, {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X1: 0})
            execute(port, entry, {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X1: bins,
                                  UC_ARM64_REG_S0: int.from_bytes(pitch_bytes, "little")})
            count, = struct.unpack("<I", oracle.mem_read(channels + 0x28, 4))
            assert port.reg_read(UC_ARM64_REG_X0) == count
            assert bytes(port.mem_read(ARRAY + 48, 4)) == bytes(oracle.mem_read(ARRAY + 0x8E8, 4))
            for ptr, size in ((peaks, count), (starts, count), (ends, count), (shifts, bins), (residual, bins)):
                assert bytes(port.mem_read(ptr, size * 4)) == bytes(oracle.mem_read(ptr, size * 4)), (bins, pitch, hex(ptr))
            checks += 1
    print(f"PASS: {checks} Android ARM64 phase-locking cases match Tahoe byte for byte")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core_audio", type=Path)
    parser.add_argument("--library", type=Path)
    args = parser.parse_args()
    verify(args.core_audio, args.library)
