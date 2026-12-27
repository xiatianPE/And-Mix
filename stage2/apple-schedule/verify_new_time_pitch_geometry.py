"""Check Tahoe 25A354 NewTimePitch window and hop geometry on raw ARM64e code."""

import argparse
from pathlib import Path
import struct

from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
from unicorn.arm64_const import UC_ARM64_REG_D8, UC_ARM64_REG_W1, UC_ARM64_REG_W8, UC_ARM64_REG_X0, UC_ARM64_REG_X19, UC_ARM64_REG_X28

from filter_assembly import arm64e_image


def verify(path):
    image = arm64e_image(path)
    cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    code = 0x7F000
    code_size = 0x8000
    cpu.mem_map(code, code_size)
    cpu.mem_write(code, image[code:code + code_size])
    cpu.mem_map(0x119000, 0x1000)
    cpu.mem_write(0x119000, image[0x119000:0x11A000])
    state = 0x200000
    cpu.mem_map(state, 0x1000)
    cpu.reg_write(UC_ARM64_REG_X0, state)
    cpu.reg_write(UC_ARM64_REG_X19, state)
    cpu.reg_write(UC_ARM64_REG_X28, state)
    for requested in (257, 511, 512, 513, 2048, 3072, 4097):
        cpu.reg_write(UC_ARM64_REG_W1, requested)
        cpu.emu_start(0x7FD78, 0x7FE10, count=64)
        window, half_window = struct.unpack("<II", cpu.mem_read(state + 0x890, 8))
        expected = 1 << (requested - 1).bit_length()
        fft_log2, = struct.unpack("<I", cpu.mem_read(state + 0x910, 4))
        reciprocal, = struct.unpack("<f", cpu.mem_read(state + 0x8A0, 4))
        if (window, half_window, 1 << fft_log2, reciprocal) != (expected, expected // 2, expected, 1 / expected):
            raise AssertionError((requested, window, half_window, fft_log2))
    cases = 0
    rates = ((8000, 512), (8192, 1024), (16000, 1024), (16384, 2048),
             (32768, 4096), (44100, 4096), (48000, 4096), (65536, 8192),
             (96000, 8192))
    for maximum_frames in (32, 33, 128):
        for rate, nominal_window in rates:
            cpu.reg_write(UC_ARM64_REG_D8, struct.unpack("<Q", struct.pack("<d", rate))[0])
            cpu.reg_write(UC_ARM64_REG_W8, maximum_frames)
            cpu.emu_start(0x86AD8, 0x86B38, count=32)
            window = cpu.reg_read(UC_ARM64_REG_W8)
            if window != nominal_window >> (maximum_frames < 33):
                raise AssertionError((rate, maximum_frames, window))
            for overlap in (3.0, 4.0, 8.0, 32.0):
                cpu.mem_write(state + 0x890, struct.pack("<I", window))
                cpu.mem_write(state + 0x8B0, struct.pack("<f", overlap))
                cpu.mem_write(state + 0x908, bytes(8))
                cpu.emu_start(0x824A0, 0x824C4, count=16)
                hop, = struct.unpack("<d", cpu.mem_read(state + 0x908, 8))
                if hop != int(window / overlap + 0.5):
                    raise AssertionError((rate, maximum_frames, window, overlap, hop))
                cpu.mem_write(state + 0x8A0, struct.pack("<f", 1 / window))
                cpu.mem_write(state + 0x9F0, struct.pack("<QQ", state + 0xB00, state + 0xB04))
                cpu.mem_write(state + 0xB00, struct.pack("<ff", 2.0, -4.0))
                cpu.emu_start(0x81280, 0x812C4, count=32)
                actual = bytes(cpu.mem_read(state + 0x9A8, 8))
                scale, = struct.unpack("<f", struct.pack("<f", hop * 1.3333 / window**2))
                if actual != struct.pack("<ff", 2 * scale, -4 * scale):
                    raise AssertionError((rate, maximum_frames, overlap, actual))
                cases += 1
    print(f"PASS: {cases} window, hop and DC/Nyquist gain combinations and 7 initializer FFT size cases match Tahoe ARM64e")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core_audio", type=Path)
    verify(parser.parse_args().core_audio)
