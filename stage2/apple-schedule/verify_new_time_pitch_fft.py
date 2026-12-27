"""Verify NewTimePitch's original FFT wrappers with a portable reference backend."""

import argparse
import cmath
import ctypes
import math
from pathlib import Path
import struct

from unicorn.arm64_const import (
    UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X3,
    UC_ARM64_REG_X4, UC_ARM64_REG_W4, UC_ARM64_REG_X5, UC_ARM64_REG_X6, UC_ARM64_REG_X19, UC_ARM64_REG_X7, UC_ARM64_REG_SP, UC_ARM64_REG_S0,
    UC_ARM64_REG_S3, UC_ARM64_REG_D1, UC_ARM64_REG_D2,
)

from filter_assembly import arm64e_image
from verify_boundaries import ARRAY, execute, load_symbol, machine
from verify_style8_filter import return_hook


def fft(values, direction):
    """Unnormalized radix-2 FFT used only by the offline oracle."""
    result = list(values)
    length = len(result)
    reverse = 0
    for index in range(1, length):
        bit = length >> 1
        while reverse & bit:
            reverse ^= bit
            bit >>= 1
        reverse ^= bit
        if index < reverse:
            result[index], result[reverse] = result[reverse], result[index]
    width = 2
    while width <= length:
        half = width // 2
        roots = [cmath.exp(-direction * 2j * math.pi * k / width) for k in range(half)]
        for start in range(0, length, width):
            for k, root in enumerate(roots):
                even = result[start + k]
                odd = root * result[start + k + half]
                result[start + k] = even + odd
                result[start + k + half] = even - odd
        width *= 2
    return result


def read_floats(cpu, address, count):
    return struct.unpack(f"<{count}f", cpu.mem_read(address, count * 4))


def write_floats(cpu, address, samples):
    cpu.mem_write(address, struct.pack(f"<{len(samples)}f", *samples))


class NativeFft:
    def __init__(self, library):
        self.forward_cpu = machine()
        self.inverse_cpu = machine()
        for cpu in (self.forward_cpu, self.inverse_cpu):
            cpu.mem_map(0x300000, 0x42000)
        self.forward = load_symbol(self.forward_cpu, library, "am_new_time_pitch_fft_forward")
        self.inverse = load_symbol(self.inverse_cpu, library, "am_new_time_pitch_fft_inverse")
        self.plan, self.pcm, self.real, self.imag, self.roots, self.work = (
            0x300000 + offset for offset in (0, 0x1000, 0x9000, 0xD000, 0x12000, 0x22000)
        )

    def configure(self, length):
        self.length = length
        # The device smoke test separately exercises libm-backed initialization.
        roots = [cmath.exp(-2j * math.pi * k / length) for k in range(length // 2)]
        table = struct.pack(f"<{length}d", *(x for z in roots for x in (z.real, z.imag)))
        for cpu in (self.forward_cpu, self.inverse_cpu):
            cpu.mem_write(self.plan, struct.pack("<I4xQQ", length, self.roots, self.work))
            cpu.mem_write(self.roots, table)

    def check_forward(self, source, real, imag):
        cpu = self.forward_cpu
        write_floats(cpu, self.pcm, source)
        execute(cpu, self.forward, {
            UC_ARM64_REG_X0: self.plan, UC_ARM64_REG_X1: self.pcm,
            UC_ARM64_REG_X2: self.real, UC_ARM64_REG_X3: self.imag,
        }, instruction_limit=4000000)
        for ptr, expected in ((self.real, real), (self.imag, imag)):
            actual = read_floats(cpu, ptr, self.length // 2)
            assert all(math.isclose(a, b, abs_tol=5e-8, rel_tol=2e-7) for a, b in zip(actual, expected)), (
                self.length, ptr, max(abs(a - b) for a, b in zip(actual, expected))
            )

    def check_inverse(self, real, imag, expected):
        cpu = self.inverse_cpu
        write_floats(cpu, self.real, real)
        write_floats(cpu, self.imag, imag)
        execute(cpu, self.inverse, {
            UC_ARM64_REG_X0: self.plan, UC_ARM64_REG_X1: self.real,
            UC_ARM64_REG_X2: self.imag, UC_ARM64_REG_X3: self.pcm,
        }, instruction_limit=4000000)
        actual = read_floats(cpu, self.pcm, self.length)
        error = max(abs(a - b) for a, b in zip(actual, expected)) / (2 * self.length)
        assert error < 2e-7


def verify(core_audio, library=None, renderer=None):
    image = arm64e_image(core_audio)
    cpu = machine()
    cpu.mem_map(0x80000, 0x3000)
    cpu.mem_write(0x80000, image[0x80000:0x83000])
    # Replace pointer authentication for the emulator's synthetic return.
    for address in (0x807C4, 0x80860):
        cpu.mem_write(address, bytes.fromhex("1f2003d5"))
    state, pcm = ARRAY, ARRAY + 0x1000
    forward = ARRAY + 0x10000, ARRAY + 0x14000
    inverse = ARRAY + 0x24000, ARRAY + 0x28000

    def read_pair(pointer):
        return struct.unpack("<QQ", cpu.mem_read(pointer, 16))

    def deinterleave(cpu):
        src, stride, dest, dest_stride, count = (
            cpu.reg_read(reg) for reg in (UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2,
                                         UC_ARM64_REG_X3, UC_ARM64_REG_X4)
        )
        assert (src, stride, dest, dest_stride) == (pcm, 2, state + 0x9F0, 1)
        samples = read_floats(cpu, src, count * 2)
        real, imag = read_pair(dest)
        write_floats(cpu, real, samples[::2])
        write_floats(cpu, imag, samples[1::2])

    def transform(cpu):
        pointer, stride, exponent = (
            cpu.reg_read(reg) for reg in (UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X3)
        )
        direction = cpu.reg_read(UC_ARM64_REG_W4)
        assert stride == 1 and direction in (1, 0xFFFFFFFF)
        half = 1 << (exponent - 1)
        real, imag = read_pair(pointer)
        a, b = read_floats(cpu, real, half), read_floats(cpu, imag, half)
        if direction == 1:
            assert pointer == state + 0x9F0
            spectrum = fft([x for pair in zip(a, b) for x in pair], 1)
            write_floats(cpu, real, [2 * x.real for x in spectrum[:half]])
            write_floats(cpu, imag, [2 * spectrum[half].real] + [2 * x.imag for x in spectrum[1:half]])
        else:
            assert pointer == state + 0xA00
            bins = [complex(x, y) for x, y in zip(a[1:], b[1:])]
            spectrum = [a[0], *bins, b[0], *(x.conjugate() for x in reversed(bins))]
            samples = fft(spectrum, -1)
            write_floats(cpu, real, [x.real for x in samples[::2]])
            write_floats(cpu, imag, [x.real for x in samples[1::2]])

    def interleave(cpu):
        src, stride, dest, dest_stride, count = (
            cpu.reg_read(reg) for reg in (UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2,
                                         UC_ARM64_REG_X3, UC_ARM64_REG_X4)
        )
        assert (src, stride, dest, dest_stride) == (state + 0xA00, 1, pcm, 2)
        real, imag = read_pair(src)
        samples = zip(read_floats(cpu, real, count), read_floats(cpu, imag, count))
        write_floats(cpu, dest, [x for pair in samples for x in pair])

    for address, hook in ((0x118B14, deinterleave), (0x118B54, transform), (0x118C54, interleave)):
        return_hook(cpu, address, hook)
    native_fft = NativeFft(library) if library is not None else None
    cases = 0
    for exponent in (9, 11, 12, 13):
        length = 1 << exponent
        cpu.mem_write(state + 0x894, struct.pack("<I", length // 2))
        cpu.mem_write(state + 0x910, struct.pack("<I", exponent))
        cpu.mem_write(state + 0x9C8, struct.pack("<Q", pcm))
        cpu.mem_write(state + 0x9F0, struct.pack("<4Q", *forward, *inverse))
        signals = (
            [0.125] * length,
            [0.25, -0.25] * (length // 2),
            [0.0, 1.0] + [0.0] * (length - 2),
            [0.1 * math.sin(2 * math.pi * 17 * i / length) for i in range(length)],
        )
        if native_fft is not None:
            native_fft.configure(length)
        for signal, samples in enumerate(signals):
            write_floats(cpu, pcm, samples)
            source = read_floats(cpu, pcm, length)
            execute(cpu, 0x80874, {UC_ARM64_REG_X0: state})
            real, imag = (read_floats(cpu, address, length // 2) for address in forward)
            if signal == 0:
                assert real[0] == length * 0.25 and not any(imag)
            elif signal == 1:
                assert imag[0] == length * 0.5 and not any(real)
            elif signal == 2:
                assert abs(complex(real[17], imag[17]) - 2 * cmath.exp(-34j * math.pi / length)) < 1e-7
            else:
                assert abs(imag[17] + 0.1 * length) < 1e-4 and abs(real[17]) < 1e-6
            if native_fft is not None:
                native_fft.check_forward(source, real, imag)
            for src, dest in zip(forward, inverse):
                cpu.mem_write(dest, bytes(cpu.mem_read(src, length * 2)))
            execute(cpu, 0x815E8, {UC_ARM64_REG_X0: state})
            if native_fft is not None:
                native_fft.check_inverse(real, imag, read_floats(cpu, pcm, length))
            error = max(abs(a / (2 * length) - b) for a, b in zip(read_floats(cpu, pcm, length), source))
            if error > 2e-7:
                raise AssertionError((length, cases, error))
            cases += 1
    print(f"PASS: {cases} original ARM64 wrapper round trips with the portable FFT backend")

    if native_fft is not None:
        print(f"PASS: {cases} Android real FFTs and inverse FFTs agree with the wrapper oracle")

    def copy(cpu):
        dest, src, size = (cpu.reg_read(reg) for reg in (UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2))
        cpu.mem_write(dest, bytes(cpu.mem_read(src, size)))

    def apply_window(cpu):
        src, stride, weights, weight_stride, dest, dest_stride, count = (
            cpu.reg_read(reg) for reg in range(UC_ARM64_REG_X0, UC_ARM64_REG_X6 + 1)
        )
        expected_window, = struct.unpack("<Q", cpu.mem_read(state + 0xA48, 8))
        assert (src, stride, weights, weight_stride, dest, dest_stride) == (pcm, 1, expected_window, 1, pcm, 1)
        write_floats(cpu, dest, [x * y for x, y in zip(read_floats(cpu, src, count),
                                                     read_floats(cpu, weights, count))])

    return_hook(cpu, 0x118604, copy)
    return_hook(cpu, 0x118BA4, apply_window)
    channels = ARRAY + 0x30000
    window = ARRAY + 0x31000
    rings = ARRAY + 0x33000, ARRAY + 0x35000
    length, capacity = 512, 2048
    cpu.mem_write(state + 0x890, struct.pack("<II", length, length // 2))
    cpu.mem_write(state + 0x910, struct.pack("<III", 9, length * 4, capacity))
    cpu.mem_write(state + 0x920, struct.pack("<Q", capacity - 1))
    cpu.mem_write(state + 0xA48, struct.pack("<QQ", window, channels))
    weights = [(0.5 - 0.5 * math.cos(6.2831854820251465 * n / length)) for n in range(length)]
    write_floats(cpu, window, weights)
    weights = read_floats(cpu, window, length)
    for channel, ring in enumerate(rings):
        cpu.mem_write(channels + channel * 0x30, struct.pack("<Q", ring))
        source = [((i * (7 + channel)) % 31 - 15) / 32 for i in range(capacity)]
        write_floats(cpu, ring, source)
        for start in (0, capacity - length, capacity - length + 1, capacity - 1):
            cursor = 2**32 + start
            cpu.mem_write(state + 0x958, struct.pack("<Q", cursor))
            execute(cpu, 0x807C4, {UC_ARM64_REG_X0: state, UC_ARM64_REG_X1: channel})
            expected = [source[(start + i) % capacity] for i in range(length)]
            assert read_floats(cpu, pcm, length) == tuple(expected)
            cpu.reg_write(UC_ARM64_REG_X19, state)
            cpu.emu_start(0x82764, 0x82784, count=16)
            actual_pcm = read_floats(cpu, pcm, length)
            assert actual_pcm == tuple(struct.unpack("<512f", struct.pack("<512f", *(
                sample * weight for sample, weight in zip(expected, weights)
            ))))
            execute(cpu, 0x80874, {UC_ARM64_REG_X0: state})
            real, imag = (read_floats(cpu, address, length // 2) for address in forward)
            for k in (0, 7, 23, length // 2):
                reference = 2 * sum(x * cmath.exp(-2j * math.pi * k * n / length)
                                    for n, x in enumerate(actual_pcm))
                actual = imag[0] if k == length // 2 else real[0] if k == 0 else complex(real[k], imag[k])
                assert abs(actual - reference) < 2e-6
            assert read_floats(cpu, ring, capacity) == tuple(source)
            assert bytes(cpu.mem_read(state + 0x958, 8)) == struct.pack("<Q", cursor)
    print("PASS: 8 original ARM64 input-ring windows through the forward FFT")

    def split_magnitude(cpu):
        split, stride, dest, dest_stride, count = (
            cpu.reg_read(reg) for reg in range(UC_ARM64_REG_X0, UC_ARM64_REG_X4 + 1)
        )
        assert (split, stride, dest_stride) == (state + 0x9F0, 1, 1)
        real, imag = (read_floats(cpu, address, count) for address in read_pair(split))
        write_floats(cpu, dest, [math.hypot(x, y) for x, y in zip(real, imag)])

    # The fast analysis branch computes phase directly in ARM64 SIMD;
    # only the magnitude vector primitive is provided by the harness.
    cpu.mem_map(0x7F000, 0x1000)
    cpu.mem_write(0x7F000, image[0x7F000:0x80000])
    cpu.mem_write(0x119000, image[0x119000:0x11C000])
    cpu.mem_write(0x808D0, bytes.fromhex("1f2003d5"))
    cpu.mem_write(0x80B84, bytes.fromhex("c0035fd6"))
    return_hook(cpu, 0x118C64, split_magnitude)
    def split_phase(cpu):
        split, stride, dest, dest_stride, count = (
            cpu.reg_read(reg) for reg in range(UC_ARM64_REG_X0, UC_ARM64_REG_X4 + 1)
        )
        assert (split, stride, dest_stride) == (state + 0x9F0, 1, 1)
        real, imag = (read_floats(cpu, address, count) for address in read_pair(split))
        write_floats(cpu, dest, [math.atan2(y, x) for x, y in zip(real, imag)])

    def scale_phase(cpu):
        src, stride, scalar, dest, dest_stride, count = (
            cpu.reg_read(reg) for reg in range(UC_ARM64_REG_X0, UC_ARM64_REG_X5 + 1)
        )
        assert (stride, dest, dest_stride) == (1, src, 1)
        gain, = read_floats(cpu, scalar, 1)
        write_floats(cpu, dest, [value * gain for value in read_floats(cpu, src, count)])

    return_hook(cpu, 0x118C84, split_phase)
    return_hook(cpu, 0x118C44, scale_phase)
    verify_fast_analysis(cpu, state, channels, forward, library)

    def multiply_spectrum(cpu):
        a, sa, b, sb, dest, sd, count, sign = (
            cpu.reg_read(reg) for reg in range(UC_ARM64_REG_X0, UC_ARM64_REG_X7 + 1)
        )
        assert (a, sa, b, sb, dest, sd, sign) == (
            state + 0x9F0, 1, state + 0xA10, 1, state + 0x9F0, 1, 1
        )
        xr, xi = (read_floats(cpu, ptr, count) for ptr in read_pair(a))
        yr, yi = (read_floats(cpu, ptr, count) for ptr in read_pair(b))
        real, imag = read_pair(dest)
        write_floats(cpu, real, [x * y - u * v for x, u, y, v in zip(xr, xi, yr, yi)])
        write_floats(cpu, imag, [x * v + u * y for x, u, y, v in zip(xr, xi, yr, yi)])

    def clear(cpu):
        dest, size = (cpu.reg_read(reg) for reg in (UC_ARM64_REG_X0, UC_ARM64_REG_X1))
        cpu.mem_write(dest, bytes(size))

    return_hook(cpu, 0x118C74, multiply_spectrum)
    return_hook(cpu, 0x1181A4, clear)
    for entry, exit_address in ((0x81254, 0x81490), (0x81494, 0x815E4)):
        cpu.mem_write(entry, bytes.fromhex("1f2003d5"))
        cpu.mem_write(exit_address, bytes.fromhex("c0035fd6"))
    verify_synthesis(cpu, state, channels, forward, inverse, pcm, library)

    def overlap_add(cpu):
        a, sa, b, sb, c, sc, dest, sd = (
            cpu.reg_read(reg) for reg in range(UC_ARM64_REG_X0, UC_ARM64_REG_X7 + 1)
        )
        count, = struct.unpack("<Q", cpu.mem_read(cpu.reg_read(UC_ARM64_REG_SP), 8))
        assert (sa, sb, sc, sd, c) == (1, 1, 1, 1, dest)
        vectors = (read_floats(cpu, ptr, count) for ptr in (a, b, c))
        write_floats(cpu, dest, [x * y + z for x, y, z in zip(*vectors)])

    return_hook(cpu, 0x118614, copy)
    return_hook(cpu, 0x118B94, overlap_add)
    for entry, exit_address in ((0x81644, 0x81738), (0x82408, 0x827F4)):
        cpu.mem_write(entry, bytes.fromhex("1f2003d5"))
        cpu.mem_write(exit_address, bytes.fromhex("c0035fd6"))
    for address in (0x81D0C, 0x8208C):
        cpu.mem_write(address, bytes.fromhex("1f2003d5"))
    verify_stream(cpu, state, channels, window, rings[0])
    verify_stereo_stream(cpu, state, channels, forward, inverse, pcm, renderer)


def verify_fast_analysis(cpu, state, channels, forward, library):
    def f32(value):
        return struct.unpack("<f", struct.pack("<f", value))[0]

    length = 512
    bins = length // 2
    magnitude, phase, previous, residual = [ARRAY + offset for offset in (0x38000, 0x39000, 0x3A000, 0x3B000)]
    cpu.mem_write(state + 0x888, struct.pack("<f", 1.0))
    cpu.mem_write(state + 0x8A0, struct.pack("<f", 1 / length))
    cpu.mem_write(state + 0x9B8, struct.pack("<Q", magnitude))
    cpu.mem_write(state + 0xA20, struct.pack("<Q", residual))
    cpu.reg_write(UC_ARM64_REG_X19, state)
    cpu.emu_start(0x7FE8C, 0x7FEA8, count=12)
    assert bytes(cpu.mem_read(state + 0x9A5, 2)) == bytes((0, 1))
    cpu.mem_write(channels + 0x18, struct.pack("<QQ", phase, previous))
    if library is not None:
        port = machine()
        entry = load_symbol(port, library, "am_new_time_pitch_analyze")
        port.mem_write(state, struct.pack("<6Q", *forward, phase, previous, magnitude, residual))
    spectrum = (0j, 3 + 0j, 4j, -5 + 0j, -6j, 1 + 1j, -2 + 2j, -3 - 3j, 4 - 4j, 1 + 2j)
    for source in (spectrum * (bins // len(spectrum)) + spectrum[:bins % len(spectrum)],
                   tuple(complex(x, y) for x, y in zip(*(read_floats(cpu, ptr, bins) for ptr in forward)))):
        write_floats(cpu, forward[0], [z.real for z in source])
        write_floats(cpu, forward[1], [z.imag for z in source])
        for input_hop, output_hop in ((128, 128), (144, 128), (96, 128)):
            cpu.mem_write(state + 0x900, struct.pack("<dd", input_hop, output_hop))
            prior = [(i % 8 - 4) / 16 for i in range(bins)]
            predicted = [(4 - i % 8) / 16 for i in range(bins)]
            write_floats(cpu, phase, prior)
            write_floats(cpu, previous, predicted)
            execute(cpu, 0x808D0, {UC_ARM64_REG_X0: state, UC_ARM64_REG_X1: 0})
            phase_result = read_floats(cpu, phase, bins)
            magnitude_result = read_floats(cpu, magnitude, bins)
            residual_result = read_floats(cpu, residual, bins)
            for k, z in enumerate(source):
                # Fit constants from the original phase polynomial.
                large, small = max(abs(z.real), abs(z.imag)), min(abs(z.real), abs(z.imag))
                if large == 0:
                    turns = 0
                else:
                    t = small / large
                    approx = 0.1684810072183609 * t - 0.04348195344209671 * t * t
                    if abs(z.real) <= abs(z.imag):
                        approx = 0.25 - approx
                    turns = approx + (-0.5 if z.real <= 0 else 0)
                    if z.real * z.imag <= 0:
                        turns = -turns
                assert abs(phase_result[k] - turns) < 2e-6
                delta = f32(f32(phase_result[k] - prior[k]) - f32(k * input_hop / length))
                delta = f32(delta - math.floor(f32(delta + 0.5)))
                rate_correction = f32(f32(delta * f32(length / input_hop)) * (output_hop / length)
                                      + f32(k * output_hop / length))
                expected = f32(f32(predicted[k] + rate_correction) - phase_result[k])
                assert abs(residual_result[k] - expected) < 2e-6, (k, z, residual_result[k], expected)
                assert math.isclose(magnitude_result[k], abs(z), rel_tol=1e-7, abs_tol=1e-8)
            assert read_floats(cpu, previous, bins) == tuple(predicted)
            if library is not None:
                for pointer, values in ((forward[0], [z.real for z in source]),
                                        (forward[1], [z.imag for z in source]),
                                        (phase, prior), (previous, predicted)):
                    write_floats(port, pointer, values)
                execute(port, entry, {
                    UC_ARM64_REG_X0: state, UC_ARM64_REG_X1: bins,
                    UC_ARM64_REG_S0: int.from_bytes(struct.pack("<f", 1 / length), "little"),
                    UC_ARM64_REG_D1: int.from_bytes(struct.pack("<d", input_hop), "little"),
                    UC_ARM64_REG_D2: int.from_bytes(struct.pack("<d", output_hop), "little"),
                    UC_ARM64_REG_S3: int.from_bytes(struct.pack("<f", 1.0), "little"),
                })
                for pointer in (phase, magnitude, residual, previous):
                    assert bytes(port.mem_read(pointer, 4 * bins)) == bytes(cpu.mem_read(pointer, 4 * bins)), (
                        input_hop, output_hop, hex(pointer)
                    )
    print("PASS: original ARM64 initializer default and 6 fast spectral analysis hops")
    if library is not None:
        print("PASS: Android fast spectral analysis matches Tahoe byte for byte across 6 hops")

    phase_scratch = ARRAY + 0x3C000
    cpu.mem_write(state + 0x9E0, struct.pack("<Q", phase_scratch))
    cpu.mem_write(state + 0x9A6, bytes((0,)))
    input_hop, output_hop = 144, 128
    cpu.mem_write(state + 0x900, struct.pack("<dd", input_hop, output_hop))
    magnitude_threshold = f32(1e-5 / f32(output_hop * 1.3333 / length**2))
    for level, flag in ((0., 0), (1e-3, 0), (2., 1)):
        source = [complex(level * (i % 3 - 1), level * (i % 5 - 2)) for i in range(bins)]
        write_floats(cpu, forward[0], [z.real for z in source])
        write_floats(cpu, forward[1], [z.imag for z in source])
        write_floats(cpu, phase, prior)
        write_floats(cpu, previous, predicted)
        cpu.mem_write(state + 0x9A1, bytes((1 - flag,)))
        execute(cpu, 0x808D0, {UC_ARM64_REG_X0: state, UC_ARM64_REG_X1: 0})
        phases = read_floats(cpu, phase, bins)
        for k, (z, angle, error) in enumerate(zip(source, phases, read_floats(cpu, residual, bins))):
            expected_phase = f32(f32(cmath.phase(z)) * f32(0.15915493667125702))
            assert angle == expected_phase
            delta = f32(f32(angle - prior[k]) - f32(k * input_hop / length))
            delta = f32(delta - math.floor(f32(delta + 0.5)))
            increment = f32(f32(f32(delta * f32(length / input_hop)) + k) * (output_hop / length))
            assert error == f32(f32(predicted[k] + increment) - angle)
        assert (max(map(abs, source)) >= magnitude_threshold) == bool(flag)
        assert bytes(cpu.mem_read(state + 0x9A1, 1)) == bytes((flag,))
    print("PASS: 3 original ARM64 fallback spectral analysis hops with activity detection")


def verify_synthesis(cpu, state, channels, forward, inverse, pcm, library):
    length = 512
    bins = length // 2
    phase, previous, residual, mapping, rotation_real, rotation_imag = (
        ARRAY + offset for offset in (0x39000, 0x3A000, 0x3B000, 0x3D000, 0x3E000, 0x3F000)
    )
    cpu.mem_write(channels + 0x18, struct.pack("<QQ", phase, previous))
    cpu.mem_write(state + 0xA10, struct.pack("<QQQ", rotation_real, rotation_imag, residual))
    cpu.mem_write(state + 0x9E8, struct.pack("<Q", mapping))
    cpu.mem_write(state + 0x908, struct.pack("<d", 128.))
    gain = 128 * 1.3333 / length**2
    if library is not None:
        port = machine()
        entry = load_symbol(port, library, "am_new_time_pitch_synthesize")
        port.mem_write(state, struct.pack(
            "<10Q", *forward, phase, previous, residual, mapping, rotation_real, rotation_imag, *inverse
        ))

    def wrap(turns):
        return turns - math.floor(turns + 0.5)

    def approximate_sine(turns):
        p = wrap(turns)
        base = 8 * p - 16 * p * abs(p)
        return base + 0.225 * (abs(base) * base - base)

    source = [complex((k % 9 - 4) / 16, (k % 5 - 2) / 16) for k in range(bins)]
    residuals = [(k % 15 - 7) / 16 for k in range(bins)]
    phases = [(k % 11 - 5) / 8 for k in range(bins)]
    for fast in (0, 1):
        cpu.mem_write(state + 0x9A6, bytes((fast,)))
        for collide in (False, True):
            indices = list(range(bins))
            if collide:
                # One collision within a four-bin SIMD block, one across blocks.
                indices[5] = indices[6] = indices[10] = 5
                indices[11] = 0
            mapping_bytes = struct.pack(f"<{bins}I", *indices)
            cpu.mem_write(mapping, mapping_bytes)
            if library is not None:
                port.mem_write(mapping, mapping_bytes)
                for pointer, values in ((phase, phases), (residual, residuals),
                                        (forward[0], [z.real for z in source]),
                                        (forward[1], [z.imag for z in source])):
                    write_floats(port, pointer, values)
            write_floats(cpu, phase, phases)
            write_floats(cpu, residual, residuals)
            write_floats(cpu, forward[0], [z.real for z in source])
            write_floats(cpu, forward[1], [z.imag for z in source])
            execute(cpu, 0x81254, {UC_ARM64_REG_X0: state, UC_ARM64_REG_X1: 0, UC_ARM64_REG_X2: 1})
            assert read_floats(cpu, previous, bins) == tuple(wrap(a + b) for a, b in zip(phases, residuals))
            expected_rotation = [
                gain * complex(approximate_sine(p + 0.25), approximate_sine(p)) for p in residuals
            ]
            factors = zip(read_floats(cpu, rotation_real, bins), read_floats(cpu, rotation_imag, bins))
            for (re, im), factor in zip(factors, expected_rotation):
                assert abs(complex(re, im) - factor) < 1e-10, (fast, re, im, factor)
            rotated = [z * factor for z, factor in zip(source, expected_rotation)]
            rotated[0] = source[0] * gain
            execute(cpu, 0x81494, {UC_ARM64_REG_X0: state})
            expected = [0j] * bins
            if fast:
                for start in range(0, bins, 4):
                    block = {indices[k]: expected[indices[k]] + rotated[k] for k in range(start, start + 4)}
                    for index, value in block.items():
                        expected[index] = value
            else:
                for k in range(1, bins):
                    expected[indices[k]] += rotated[k]
            expected[0] = rotated[0]
            spectrum = tuple(complex(a, b) for a, b in zip(*(read_floats(cpu, ptr, bins) for ptr in inverse)))
            assert max(abs(a - b) for a, b in zip(spectrum, expected)) < 1e-10
            if library is not None:
                args = {
                    UC_ARM64_REG_X0: state, UC_ARM64_REG_X1: bins,
                    UC_ARM64_REG_X2: fast, UC_ARM64_REG_X3: 1,
                    UC_ARM64_REG_S0: int.from_bytes(struct.pack("<f", 1 / length), "little"),
                    UC_ARM64_REG_D1: int.from_bytes(struct.pack("<d", 128.), "little"),
                }
                execute(port, entry, args)
                for pointer in (previous, rotation_real, rotation_imag, *inverse):
                    assert bytes(port.mem_read(pointer, bins * 4)) == bytes(cpu.mem_read(pointer, bins * 4)), (
                        fast, collide, hex(pointer)
                    )
            execute(cpu, 0x815E8, {UC_ARM64_REG_X0: state})
            samples = read_floats(cpu, pcm, length)
            for n in range(length):
                expected_pcm = expected[0].real + (-1)**n * expected[0].imag
                expected_pcm += 2 * sum((z * cmath.exp(2j * math.pi * n * k / length)).real
                                        for k, z in enumerate(expected[1:], start=1))
                assert abs(samples[n] - expected_pcm) < 2e-8, (fast, collide, n)
            if library is not None:
                # The paired channel uses fresh PCM bins and the same rotation/map.
                for emulator in (cpu, port):
                    write_floats(emulator, forward[0], [z.imag for z in source])
                    write_floats(emulator, forward[1], [-z.real for z in source])
                    write_floats(emulator, previous, [0.25] * bins)
                execute(cpu, 0x81254, {UC_ARM64_REG_X0: state, UC_ARM64_REG_X1: 0, UC_ARM64_REG_X2: 0})
                execute(cpu, 0x81494, {UC_ARM64_REG_X0: state})
                args[UC_ARM64_REG_X3] = 0
                execute(port, entry, args)
                for pointer in (previous, rotation_real, rotation_imag, *inverse):
                    assert bytes(port.mem_read(pointer, bins * 4)) == bytes(cpu.mem_read(pointer, bins * 4))
                assert read_floats(port, previous, bins) == (0.25,) * bins
    print("PASS: 4 original ARM64 spectral synthesis and inverse PCM cases")
    if library is not None:
        print("PASS: 8 Android spectral synthesis cases match Tahoe byte for byte")


def verify_stream(cpu, state, channels, window, input_ring):
    """Run successive original mono render hops and drains on synthetic PCM."""
    output_ring, previous_input, group, timing_object, indirect, request, buffers, dest, timestamp = (
        ARRAY + offset for offset in
        (0x42000, 0x45000, 0x46000, 0x46100, 0x46200, 0x46300, 0x46400, 0x46500, 0x46800)
    )

    def put(address, fmt, *values):
        cpu.mem_write(address, struct.pack("<" + fmt, *values))

    def get(address, fmt):
        return struct.unpack("<" + fmt, cpu.mem_read(address, struct.calcsize("<" + fmt)))

    length, hop, in_capacity, out_capacity = 512, 128, 2048, 1024
    phase, previous, residual = (ARRAY + offset for offset in (0x39000, 0x3A000, 0x3B000))
    magnitude, mapping, peaks, starts, ends = (
        ARRAY + offset for offset in (0x38000, 0x3D000, 0x47000, 0x47400, 0x47800)
    )
    put(channels, "5Q", input_ring, output_ring, previous_input, phase, previous)
    put(group, "III", 0, 0, 1)
    put(timing_object + 0x68, "Q", indirect)
    put(indirect, "Q", 0)
    put(buffers + 16, "Q", dest)
    for offset, address in ((0x860, group), (0xA88, timing_object), (0xA48, window),
                            (0x9B8, magnitude), (0xA20, residual), (0x9E8, mapping),
                            (0xA30, peaks), (0xA38, starts), (0xA40, ends)):
        put(state + offset, "Q", address)
    put(state + 0x878, "I", 1)
    put(state + 0x928, "I", out_capacity)
    put(state + 0x930, "Q", out_capacity - 1)
    put(state + 0x8B0, "fI", 4., 1)

    def waveform(index):
        return 0.25 * math.sin(2 * math.pi * 17 * index / length)

    unity = (1.,) * 14
    changing = (1.,) * 5 + (1.125,) * 5 + (0.875,) * 5 + (1.,) * 5
    split_reference = None
    for rates, requests in ((unity, (37, 128)), (changing, (37, 128)), (changing, (128,))):
        # The fixture's sine is periodic in the input ring. Reusing it
        # across a wrap is equivalent to refilling it with the same PCM.
        write_floats(cpu, input_ring, [waveform(i) for i in range(in_capacity)])
        write_floats(cpu, previous_input, [0.] * length)
        write_floats(cpu, output_ring, [0.] * out_capacity)
        for ptr in (phase, previous):
            write_floats(cpu, ptr, [0.] * (length // 2))
        put(state + 0x958, "6q", 0, 0, 0, 0, 0, 0)
        put(state + 0x8C0, "4d", 0., 0., 0., 0.)
        put(state + 0x8F8, "3d", 0., 0., 0.)
        put(state + 0x9A1, "6B", 0, 0, 0, 0, 0, 1)
        put(timestamp, "d", 0.)
        input_frames = 0
        all_samples = []
        for index, rate in enumerate(rates):
            put(state + 0x8A8, "d", rate)
            execute(cpu, 0x82408, {UC_ARM64_REG_X0: state, UC_ARM64_REG_X1: 1, UC_ARM64_REG_X2: 0})
            input_frames += int(hop * rate + 0.5)
            assert get(state + 0x958, "q") == (input_frames,)
            assert get(state + 0x968, "qq") == ((index + 1) * hop, index * hop)
            # Issue requests above and below the published amount.
            remaining = hop
            for wanted in requests:
                got = min(wanted, remaining)
                remaining -= got
                put(request, "I", wanted)
                put(state + 0x988, "I", 0)
                write_floats(cpu, dest, [-99.] * wanted)
                execute(cpu, 0x81CEC, {UC_ARM64_REG_X0: state, UC_ARM64_REG_X1: request,
                                       UC_ARM64_REG_X2: buffers, UC_ARM64_REG_X3: timestamp})
                assert get(request, "I") == (wanted - got,)
                rendered = read_floats(cpu, dest, wanted)
                assert rendered[got:] == (-99.,) * (wanted - got)
                assert all(math.isfinite(sample) for sample in rendered[:got])
                all_samples.extend(rendered[:got])
            assert get(state + 0x970, "q") == ((index + 1) * hop,)
        assert get(timestamp, "d") == (len(rates) * hop,)
        if all(rate == 1. for rate in rates):
            for i, sample in enumerate(all_samples[length:], start=length):
                assert abs(sample - waveform(i)) < 2e-7
        else:
            assert max(abs(sample) for sample in all_samples) < 0.35
            assert all(max(abs(x) for x in all_samples[k:k + hop]) > 0.1
                       for k in range(length, len(all_samples), hop))
            if split_reference is None:
                split_reference = all_samples
            else:
                assert split_reference == all_samples
    print("PASS: original ARM64 continuous render/drain and PCM equality across drain sizes")


def verify_stereo_stream(cpu, state, channels, forward, inverse, pcm, renderer):
    """Run the paired render branch at the 44.1/48 kHz window geometry."""
    depth = 0x300000
    cpu.mem_map(depth, 0x90000)
    length, hop, capacity = 4096, 1024, 8192
    window, group, timing, indirect, request, buffers, timestamp = (
        depth + offset for offset in (0, 0x4000, 0x4100, 0x4200, 0x4300, 0x4400, 0x4500)
    )
    input_rings = (depth + 0x08000, depth + 0x10000)
    output_rings = (depth + 0x18000, depth + 0x20000)
    old_input = (depth + 0x28000, depth + 0x2C000)
    measured = (depth + 0x30000, depth + 0x32000)
    predicted = (depth + 0x34000, depth + 0x36000)
    magnitude, mapping, residual, peaks, starts, ends = (
        depth + offset for offset in (0x38000, 0x3A000, 0x3C000, 0x3E000, 0x40000, 0x42000)
    )
    rotation, dest = (depth + 0x44000, depth + 0x46000), (depth + 0x48000, depth + 0x4A000)

    def put(address, fmt, *values):
        cpu.mem_write(address, struct.pack("<" + fmt, *values))

    def get(address, fmt):
        return struct.unpack("<" + fmt, cpu.mem_read(address, struct.calcsize("<" + fmt)))

    assert pcm + length * 4 <= min(forward)
    assert all(a + length * 2 <= b for a, b in zip((*forward, *inverse), (*forward[1:], *inverse, depth)))
    put(state + 0x890, "II", length, length // 2)
    put(state + 0x888, "f", 1.)
    put(state + 0x8A0, "f", 1 / length)
    put(state + 0x910, "III", 12, length * 4, capacity)
    put(state + 0x920, "Q", capacity - 1)
    put(state + 0x928, "I", capacity)
    put(state + 0x930, "Q", capacity - 1)
    put(state + 0x8B0, "fI", 4., 2)
    put(state + 0xA10, "QQ", *rotation)
    for offset, pointer in ((0x860, group), (0xA88, timing), (0xA48, window),
                            (0x9B8, magnitude), (0x9E8, mapping), (0xA20, residual),
                            (0xA30, peaks), (0xA38, starts), (0xA40, ends)):
        put(state + offset, "Q", pointer)
    put(group, "III", 0, 1, 2)
    put(timing + 0x68, "Q", indirect)
    put(indirect, "Q", 0)
    put(state + 0x878, "I", 1)
    put(state + 0x958, "6q", 0, 0, 0, 0, 0, 0)
    put(state + 0x8C0, "4d", 0., 0., 0., 0.)
    put(state + 0x8F8, "3d", 0., 0., 0.)
    put(state + 0x9A1, "6B", 0, 0, 0, 0, 0, 1)
    put(timestamp, "d", 0.)
    write_floats(cpu, window, [0.5 - 0.5 * math.cos(6.2831854820251465 * n / length) for n in range(length)])

    def mid(index):
        return 0.18 * math.sin(2 * math.pi * 37 * index / length)

    def side(index):
        return 0.06 * math.sin(2 * math.pi * 53 * index / length)

    for ch, signal in enumerate((mid, side)):
        put(channels + ch * 0x30, "5Q", input_rings[ch], output_rings[ch],
            old_input[ch], measured[ch], predicted[ch])
        put(buffers + 16 + ch * 0x10, "Q", dest[ch])
        write_floats(cpu, input_rings[ch], [signal(i) for i in range(capacity)])

    def stereo_combine(cpu, sign):
        a, sa, b, sb, gain_ptr, dst, sd, count = (
            cpu.reg_read(reg) for reg in range(UC_ARM64_REG_X0, UC_ARM64_REG_X7 + 1)
        )
        assert (sa, sb, sd) == (1, 1, 1)
        gain, = read_floats(cpu, gain_ptr, 1)
        write_floats(cpu, dst, [
            (x + sign * y) * gain for x, y in zip(read_floats(cpu, a, count), read_floats(cpu, b, count))
        ])

    return_hook(cpu, 0x118B84, lambda cpu: stereo_combine(cpu, 1))
    return_hook(cpu, 0x118C04, lambda cpu: stereo_combine(cpu, -1))
    cpu.mem_write(0x81C60, bytes.fromhex("1f2003d5"))
    cpu.mem_write(0x81CE8, bytes.fromhex("c0035fd6"))
    rates = (1.,) * 5 + (1.125,) * 3 + (0.875,) * 3 + (1.,) * 4
    if renderer is not None:
        native = HostRenderer(renderer, length, capacity)
        ring_input = [read_floats(cpu, pointer, capacity) for pointer in input_rings]
        errors = []
    input_frames = 0
    for index, rate in enumerate(rates):
        put(state + 0x8A8, "d", rate)
        execute(cpu, 0x82408, {UC_ARM64_REG_X0: state, UC_ARM64_REG_X1: 1, UC_ARM64_REG_X2: 0})
        if renderer is not None:
            source = [[ring[(input_frames + i) % capacity] for i in range(length)] for ring in ring_input]
            actual = native.render(source, rate, hop)
        input_frames += round(hop * rate)
        assert get(state + 0x958, "q") == (input_frames,)
        assert get(state + 0x968, "qq") == ((index + 1) * hop, index * hop)
        put(request, "I", hop)
        put(state + 0x988, "I", 0)
        execute(cpu, 0x81CEC, {UC_ARM64_REG_X0: state, UC_ARM64_REG_X1: request,
                               UC_ARM64_REG_X2: buffers, UC_ARM64_REG_X3: timestamp})
        assert get(request, "I") == (0,)
        assert get(timestamp, "d") == ((index + 1) * hop,)
        left, right = (read_floats(cpu, pointer, hop) for pointer in dest)
        if renderer is not None:
            errors.append(max(abs(a - b) for x, y in zip((left, right), actual) for a, b in zip(x, y)))
        assert all(math.isfinite(x) for x in (*left, *right))
        if index == 4:
            gain, = struct.unpack("<f", struct.pack("<I", 0x3F3504F3))
            for n, (l, r) in enumerate(zip(left, right), start=index * hop):
                assert abs(l - gain * (mid(n) + side(n))) < 2e-7
                assert abs(r - gain * (mid(n) - side(n))) < 2e-7
        if index >= 4:
            assert 0.07 < max(map(abs, left)) < 0.35
            assert 0.07 < max(map(abs, right)) < 0.35
            assert max(abs(l - r) for l, r in zip(left, right)) > 0.03
    assert any(read_floats(cpu, predicted[0], length // 2))
    assert not any(read_floats(cpu, predicted[1], length // 2))
    print("PASS: 15 original ARM64 paired stereo render/drain hops at N=4096")
    if renderer is not None:
        assert max(errors) < 2e-5, errors
        print(f"PASS: native paired stereo PCM agrees with Tahoe; max error {max(errors):.3g}")


class HostRenderer:
    def __init__(self, path, length, capacity):
        library = ctypes.CDLL(str(path.resolve()))
        pointer = ctypes.c_void_p
        samples = ctypes.POINTER(ctypes.c_float)
        uint = ctypes.c_uint
        library.am_new_time_pitch_render_storage_size.restype = ctypes.c_ulonglong
        library.am_new_time_pitch_render_init.argtypes = (pointer, uint, samples, samples, uint)
        library.am_new_time_pitch_render_hop.argtypes = (pointer, samples, samples, ctypes.c_double)
        library.am_new_time_pitch_render_hop.restype = uint
        library.am_new_time_pitch_render_drain.argtypes = (pointer, samples, samples, uint)
        library.am_new_time_pitch_render_drain.restype = uint
        self.library = library
        self.storage = ctypes.create_string_buffer(library.am_new_time_pitch_render_storage_size())
        self.rings = [(ctypes.c_float * capacity)() for _ in range(2)]
        assert library.am_new_time_pitch_render_init(self.storage, length, *self.rings, capacity)

    def render(self, source, rate, hop):
        inputs = [(ctypes.c_float * len(channel))(*channel) for channel in source]
        advance = self.library.am_new_time_pitch_render_hop(self.storage, *inputs, rate)
        assert advance == round(hop * rate)
        outputs = [(ctypes.c_float * hop)() for _ in source]
        assert self.library.am_new_time_pitch_render_drain(self.storage, *outputs, hop) == hop
        return outputs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core_audio", type=Path)
    parser.add_argument("--library", type=Path)
    parser.add_argument("--renderer", type=Path, help="Host build of the portable C renderer")
    args = parser.parse_args()
    verify(args.core_audio, args.library, args.renderer)
