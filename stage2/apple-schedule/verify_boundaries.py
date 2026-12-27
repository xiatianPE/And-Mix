"""Differential test of Android step boundaries against pinned Apple machine code."""

import argparse
from hashlib import sha256
from pathlib import Path
from random import Random
import struct

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2
from unicorn.arm64_const import UC_ARM64_REG_X3, UC_ARM64_REG_X4, UC_ARM64_REG_X30
from unicorn.arm64_const import UC_ARM64_REG_D0, UC_ARM64_REG_SP, UC_ARM64_REG_PC

from build import IMAGE_HASH

PAGE = 4096
APPLE = 0x27ECF437C
APPLE_END = 0x27ECF44DC
APPLE_OFFSET = 0x4D37C
RETAB = 0x27ECF44D8
CONSTANT_PAGE = 0x27ED33000
CONSTANT_ADDRESS = 0x27ED33310
CONSTANT_OFFSET = 0x8C310
ARRAY = 0x100000
OUT = 0x110000
STACK = 0x120000
STOP = 0x140000
ELF_BASE = 0x200000
MAX_BOUNDARIES = 4096


def pod(values):
    values = tuple(values)
    return struct.pack(f"<{len(values)}d", *values)


def machine():
    cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    cpu.mem_map(ARRAY, 0x50000)
    return cpu


def execute(cpu, entry, registers, *, instruction_limit=150000):
    cpu.reg_write(UC_ARM64_REG_SP, STACK + 0x10000)
    cpu.reg_write(UC_ARM64_REG_X30, STOP)
    for reg, value in registers.items():
        cpu.reg_write(reg, value)
    cpu.emu_start(entry, STOP, count=instruction_limit)
    if cpu.reg_read(UC_ARM64_REG_PC) != STOP:
        raise RuntimeError("Boundary routine did not return")


def apple_oracle(image):
    cpu = machine()
    cpu.mem_map(APPLE & -PAGE, 2 * PAGE)
    code = bytearray(image[APPLE_OFFSET : APPLE_OFFSET + APPLE_END - APPLE])
    # The harness replaces signing and authentication of its synthetic return address.
    code[:4] = bytes.fromhex("1f2003d5")
    code[RETAB - APPLE : RETAB - APPLE + 4] = bytes.fromhex("c0035fd6")
    cpu.mem_write(APPLE, bytes(code))
    cpu.mem_map(CONSTANT_PAGE, PAGE)
    cpu.mem_write(CONSTANT_ADDRESS, image[CONSTANT_OFFSET : CONSTANT_OFFSET + 16])

    def swift_storage(uc, pc, _size, _user):
        if pc == 0x27ECF43C8:
            uc.mem_write(OUT + 16, struct.pack("<Q", 0))
            uc.reg_write(UC_ARM64_REG_X3, OUT)
            uc.reg_write(UC_ARM64_REG_PC, 0x27ECF44B8)
        elif pc == 0x27ECF43D4:
            uc.reg_write(UC_ARM64_REG_X0, OUT)
            uc.reg_write(UC_ARM64_REG_PC, 0x27ECF43F4)
        elif pc == 0x27ECF4408:
            # Expand capacity to the already mapped storage, retaining the initialized count.
            uc.mem_write(OUT + 24, struct.pack("<Q", 2 * MAX_BOUNDARIES))

    cpu.hook_add(UC_HOOK_CODE, swift_storage, begin=APPLE, end=APPLE_END - 1)

    def generate(anchors, step):
        cpu.mem_write(ARRAY + 16, struct.pack("<Q", len(anchors)))
        cpu.mem_write(ARRAY + 32, pod(anchors))
        execute(cpu, APPLE, {
            UC_ARM64_REG_X0: ARRAY,
            UC_ARM64_REG_D0: struct.unpack("<Q", pod([step]))[0],
        })
        count, = struct.unpack("<Q", cpu.mem_read(OUT + 16, 8))
        return bytes(cpu.mem_read(OUT + 32, 8 * count))

    return generate


def load_symbol(cpu, library, name):
    with library.open("rb") as file:
        elf = ELFFile(file)
        for load in elf.iter_segments(type="PT_LOAD"):
            size = load["p_memsz"]
            if size:
                start = ELF_BASE + load["p_vaddr"]
                base = start & -PAGE
                cpu.mem_map(base, (start - base + size + PAGE - 1) & -PAGE)
                cpu.mem_write(start, load.data())
        symbol, = elf.get_section_by_name(".dynsym").get_symbol_by_name(name)
        return ELF_BASE + symbol["st_value"]


def android_port(library):
    cpu = machine()
    entry = load_symbol(cpu, library, "am_apple_generate_boundaries")

    def generate(anchors, step):
        cpu.mem_write(ARRAY, pod(anchors))
        execute(cpu, entry, {
            UC_ARM64_REG_X0: ARRAY,
            UC_ARM64_REG_X1: len(anchors),
            UC_ARM64_REG_D0: struct.unpack("<Q", pod([step]))[0],
            UC_ARM64_REG_X2: OUT,
            UC_ARM64_REG_X3: MAX_BOUNDARIES,

            # The output count pointer in this C ABI is the fifth integer argument.
            UC_ARM64_REG_X4: OUT + 0x9000,
        })
        status = cpu.reg_read(UC_ARM64_REG_X0)
        if status:
            raise AssertionError(f"Android port returned {status}")
        count, = struct.unpack("<Q", cpu.mem_read(OUT + 0x9000, 8))
        return bytes(cpu.mem_read(OUT, 8 * count))

    return generate


def samples():
    yield from [
        ([], 0.2), ([1.0], 0.2), ([0.0, 0.125], 0.25),
        ([0.0, 0.25], 0.25), ([0.0, 0.5], 0.25),
        ([0.0, 0.125, 0.375, 0.5], 0.25),
        ([0.0, 0.25, 0.5, 0.75], 0.25),
        ([0.1, 0.3, 0.72, 1.13], 0.2),
        ([-0.5, -0.25, 0.0, 0.14], 0.2),
    ]
    rng = Random(254)
    for _ in range(300):
        anchors = [rng.randrange(-40, 41)]
        for _ in range(rng.randrange(1, 20)):
            anchors.append(anchors[-1] + rng.randrange(1, 130))
        yield [anchor / 100 for anchor in anchors], rng.choice([0.05, 0.1, 0.2, 0.25, 0.5, 1.0])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("planner", type=Path)
    parser.add_argument("library", type=Path)
    args = parser.parse_args()
    image = args.planner.read_bytes()
    if sha256(image).hexdigest() != IMAGE_HASH:
        raise SystemExit("Expected the extracted Tahoe 25G83 ARM64e planner")
    reference = apple_oracle(image)
    port = android_port(args.library)
    count = 0
    for anchors, step in samples():
        expected = reference(anchors, step)
        actual = port(anchors, step)
        if expected != actual:
            raise AssertionError((anchors, step, list(struct.iter_unpack("<d", expected)),
                                  list(struct.iter_unpack("<d", actual))))
        count += 1
    print(f"PASS: {count} boundary sets match the original Apple ARM64 output bit for bit")
