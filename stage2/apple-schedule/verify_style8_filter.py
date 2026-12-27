"""Compare the Android coefficients with the Tahoe CoreAudio ARM64e routines."""

import argparse
import math
from pathlib import Path
import struct

from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import (
    UC_ARM64_REG_D0, UC_ARM64_REG_D1, UC_ARM64_REG_D2, UC_ARM64_REG_PC,
    UC_ARM64_REG_S0, UC_ARM64_REG_S1,
    UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X3,
    UC_ARM64_REG_X4, UC_ARM64_REG_X5, UC_ARM64_REG_X6, UC_ARM64_REG_X7, UC_ARM64_REG_X30,
)

from filter_assembly import START, arm64e_image
from verify_automation import bits, register_value
from verify_boundaries import ARRAY, PAGE, execute, load_symbol, machine


def return_hook(cpu, address, callback):
    def run(cpu, _pc, _size, _data):
        callback(cpu)
        cpu.reg_write(UC_ARM64_REG_PC, cpu.reg_read(UC_ARM64_REG_X30))
    cpu.hook_add(UC_HOOK_CODE, run, begin=address, end=address)


def math_hooks(cpu, addresses):
    for address, function in zip(addresses, (lambda x: 10.0 ** x, math.cos, math.sin)):
        def run(cpu, operation=function):
            cpu.reg_write(UC_ARM64_REG_D0, bits(operation(register_value(cpu, UC_ARM64_REG_D0))))
        return_hook(cpu, address, run)


def float_bits(value):
    return int.from_bytes(struct.pack("<f", value), "little")


def verify_bypass_reset(image):
    cpu = machine()
    for address in (0x109000, 0x22000, 0x26000, 0x27000):
        if address < ARRAY:
            cpu.mem_map(address, PAGE)
        cpu.mem_write(address, bytes(image[address:address + PAGE]))
    # The addresses in this test use relocated vtable slots and run without pointer authentication.
    for address in (0x1099C8, 0x109ABC, 0x109B30, 0x109A2C, 0x109A64, 0x109B64):
        cpu.mem_write(address, struct.pack("<I", 0xD503201F))
    for address in (0x109A4C, 0x109A84, 0x109B78):
        cpu.mem_write(address, struct.pack("<I", 0xD63F0100))  # blr x8
    cpu.mem_write(0x109B90, struct.pack("<I", 0xD65F03C0))

    unit, unit_table = ARRAY, ARRAY + 0x400
    kernel_table, kernels, value = ARRAY + 0x680, ARRAY + 0x780, ARRAY + 0x7a0
    left, right = ARRAY + 0x800, ARRAY + 0x900
    cpu.mem_write(unit, struct.pack("<Q", unit_table))
    cpu.mem_write(unit + 0x210, struct.pack("<QQ", kernels, kernels + 16))
    cpu.mem_write(kernels, struct.pack("<QQ", left, right))
    for channel in (left, right):
        cpu.mem_write(channel, struct.pack("<Q", kernel_table))
    history = struct.pack("<4d", 0.25, -0.5, 0.125, -0.0625)
    cases = (
        (1, 1, 0, 0, True), (1, 0, 0, 0, False),
        (1, 0, 1, 1, False), (1, 1, 1, 1, False),
        (0, 1, 0, 0, False),
    )
    for table, reset_slot in ((0x147558, 0x1477D8), (0x1477F8, 0x147A78)):
        for source, destination in ((table + 0x48, unit_table + 0x48),
                                    (table + 0x248, unit_table + 0x248),
                                    (reset_slot, kernel_table + 0x10)):
            target, = struct.unpack_from("<I", image, source)
            cpu.mem_write(destination, struct.pack("<Q", target))
        for initialized, before, request, expected, resets in cases:
            cpu.mem_write(unit + 0x11, bytes([initialized]))
            cpu.mem_write(unit + 0x228, bytes([before]))
            cpu.mem_write(value, struct.pack("<I", request))
            for channel in (left, right):
                cpu.mem_write(channel + 0x40, history)
            execute(cpu, 0x1099BC, {UC_ARM64_REG_X0: unit, UC_ARM64_REG_X1: 21, UC_ARM64_REG_X2: 0,
                                     UC_ARM64_REG_X3: 0, UC_ARM64_REG_X4: value, UC_ARM64_REG_X5: 4})
            if cpu.reg_read(UC_ARM64_REG_X0) != 0 or cpu.mem_read(unit + 0x228, 1) != bytes([expected]):
                raise ValueError(f"Unexpected Tahoe bypass flag for {table:#x}, {before}->{request}")
            for channel in (left, right):
                if cpu.mem_read(channel + 0x40, 32) != (bytes(32) if resets else history):
                    raise ValueError(f"Unexpected Tahoe filter history for {table:#x}, {before}->{request}")
    print("PASS: initialized Tahoe high-pass and low-pass clear both histories only on bypass exit")


def verify(core_audio, library):
    image = bytearray(arm64e_image(core_audio))
    verify_bypass_reset(image)
    for address in (0x26C30, 0x27564, 0x1A3C4, 0x26CD8, 0x26CE4, 0x2760C, 0x27618):
        struct.pack_into("<I", image, address, 0xD503201F)
    struct.pack_into("<I", image, 0x1A864, 0xD65F03C0)
    apple = machine()
    for address in (0x19000, 0x1A000, 0x22000, 0x26000, 0x27000, 0x118000, 0x119000):
        if address < ARRAY:
            apple.mem_map(address, PAGE)
        apple.mem_write(address, bytes(image[address:address + PAGE]))
    math_hooks(apple, (0x118024, 0x1181D4, 0x118994))
    values = [0.0, 0.0, 0.0]
    return_hook(apple, 0x227CC, lambda cpu: cpu.reg_write(
        UC_ARM64_REG_S0, float_bits(values[cpu.reg_read(UC_ARM64_REG_X1)])))
    return_hook(apple, 0x229F0, lambda cpu: cpu.reg_write(UC_ARM64_REG_D0, bits(values[2])))
    apple.mem_write(ARRAY + 8, struct.pack("<Q", ARRAY))

    android = machine()
    entry = load_symbol(android, library, "am_apple_style8_filter_coefficients")
    math_addresses = (0x50000000, 0x50000004, 0x50000008)
    android.mem_map(math_addresses[0], PAGE)
    math_hooks(android, math_addresses)
    android.mem_write(ARRAY, struct.pack("<3Q", *math_addresses))
    outgoing_coefficients = {}
    count = 0
    for kind, oracle in ((1, 0x27564), (2, 0x26C30)):
        for cutoff in (0.0, 10.0, 99.99, 200.0, 1200.0, 5150.0, 6900.0, 20000.0, 48000.0):
            for resonance in (-12.0, 0.0, 6.0):
                for rate in (32000.0, 44100.0, 48000.0, 96000.0, 192000.0):
                    values[:] = cutoff, resonance, rate
                    execute(apple, oracle, {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X1: ARRAY + 64})
                    execute(android, entry, {UC_ARM64_REG_X0: kind, UC_ARM64_REG_X1: ARRAY,
                                             UC_ARM64_REG_X2: ARRAY + 64, UC_ARM64_REG_S0: float_bits(cutoff),
                                             UC_ARM64_REG_S1: float_bits(resonance),
                                             UC_ARM64_REG_D2: bits(rate)})
                    expected = bytes(apple.mem_read(ARRAY + 64, 40))
                    actual = bytes(android.mem_read(ARRAY + 64, 40))
                    if actual != expected:
                        raise AssertionError((kind, cutoff, resonance, rate,
                                              struct.unpack("<5d", expected), struct.unpack("<5d", actual)))
                    if rate == 44100.0 and resonance == 0.0 and (kind, cutoff) in ((2, 10.0), (1, 200.0)):
                        outgoing_coefficients[kind] = actual
                    count += 1
    print(f"PASS: {count} filter coefficient sets match Tahoe bit for bit with shared math")

    android = machine()
    entry = load_symbol(android, library, "am_apple_style8_filter_process")
    coeffs, input_history, output_history = ARRAY + 64, ARRAY + 112, ARRAY + 128
    source, destination = ARRAY + 256, ARRAY + 4096
    pcm = struct.pack("<512f", *(math.sin(i * 0.47) for i in range(512)))
    count = 0
    for stride in (1, 2):
        for frames in (0, 1, 2, 3, 4, 5, 8, 9, 10, 128):
            for cpu, code in ((apple, START), (android, entry)):
                cpu.mem_write(coeffs, actual)
                cpu.mem_write(input_history, struct.pack("<4d", 0.25, -0.125, 0.5, -0.25))
                cpu.mem_write(source, pcm)
                cpu.mem_write(destination, bytes(len(pcm)))
                execute(cpu, code, {UC_ARM64_REG_X0: frames, UC_ARM64_REG_X1: source,
                                    UC_ARM64_REG_X2: stride, UC_ARM64_REG_X3: destination,
                                    UC_ARM64_REG_X4: stride, UC_ARM64_REG_X5: coeffs,
                                    UC_ARM64_REG_X6: input_history, UC_ARM64_REG_X7: output_history})
            for address, size in ((destination, len(pcm)), (input_history, 32)):
                if apple.mem_read(address, size) != android.mem_read(address, size):
                    raise AssertionError((frames, stride, address))
            count += 1
    print(f"PASS: {count} float32 blocks and their filter histories match Tahoe bit for bit")

    android = machine()
    entry = load_symbol(android, library, "am_apple_style8_filter_pcm")
    reference_pcm, adapter_pcm, state = ARRAY + 4096, ARRAY + 4096, ARRAY + 16384
    coefficients = ARRAY + 64
    for cpu in (apple, android):
        cpu.mem_write(coefficients, outgoing_coefficients[2] + outgoing_coefficients[1])
    count = 0
    for channels in (1, 2, 8):
        for sample_bytes in (2, 4):
            for sections in (1, 2):
                for writes, chunks in (((257,), (128, 128, 1)),
                                       ((1, 63, 128, 65), (1, 63, 128, 65))):
                    frames = 257
                    samples = [round(32000 * math.sin(i * 0.47)) for i in range(frames * channels)]
                    floats = [sample / 32768 for sample in samples]
                    apple.mem_write(reference_pcm, struct.pack(f"<{len(samples)}f", *floats))
                    original = struct.pack(f"<{len(samples)}h", *samples) if sample_bytes == 2 else bytes(
                        apple.mem_read(reference_pcm, len(samples) * 4))
                    android.mem_write(adapter_pcm, original)
                    for cpu in (apple, android):
                        cpu.mem_write(state, bytes(sections * channels * 32))
                    offset = 0
                    for chunk in chunks:
                        for section in range(sections):
                            for channel in range(channels):
                                history = state + 32 * (section * channels + channel)
                                sample = reference_pcm + 4 * (offset * channels + channel)
                                execute(apple, START, {UC_ARM64_REG_X0: chunk,
                                                       UC_ARM64_REG_X1: sample, UC_ARM64_REG_X2: channels,
                                                       UC_ARM64_REG_X3: sample, UC_ARM64_REG_X4: channels,
                                                       UC_ARM64_REG_X5: coefficients + 40 * section,
                                                       UC_ARM64_REG_X6: history, UC_ARM64_REG_X7: history + 16})
                        offset += chunk
                    offset = 0
                    for chunk in writes:
                        execute(android, entry, {
                            UC_ARM64_REG_X0: adapter_pcm + offset * channels * sample_bytes,
                            UC_ARM64_REG_X1: chunk, UC_ARM64_REG_X2: channels,
                            UC_ARM64_REG_X3: sample_bytes, UC_ARM64_REG_X4: coefficients,
                            UC_ARM64_REG_X5: sections, UC_ARM64_REG_X6: state,
                        })
                        if android.reg_read(UC_ARM64_REG_X0) != 1:
                            raise AssertionError((channels, sample_bytes, sections, offset))
                        offset += chunk
                    reference = bytes(apple.mem_read(reference_pcm, len(samples) * 4))
                    if sample_bytes == 2:
                        scaled = (value * 32768 for value, in struct.iter_unpack("<f", reference))
                        integers = [max(-32768, min(32767, int(x + math.copysign(0.5, x)))) for x in scaled]
                        reference = struct.pack(f"<{len(integers)}h", *integers)
                    if (bytes(android.mem_read(adapter_pcm, len(reference))) != reference
                            or apple.mem_read(state, sections * channels * 32)
                            != android.mem_read(state, sections * channels * 32)):
                        raise AssertionError((channels, sample_bytes, sections))
                    count += 1
    print(f"PASS: {count} interleaved PCM adapter cases match the Tahoe kernel for single and split writes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core_audio", type=Path)
    parser.add_argument("library", type=Path)
    args = parser.parse_args()
    verify(args.core_audio, args.library)
