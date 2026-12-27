"""Compare unstructured playback range with Tahoe's complete timing routine."""

import argparse
from hashlib import sha256
from pathlib import Path
from random import Random
import struct

from unicorn import UC_HOOK_CODE
from elftools.elf.elffile import ELFFile
from unicorn.arm64_const import (UC_ARM64_REG_X0, UC_ARM64_REG_X1,
    UC_ARM64_REG_X2, UC_ARM64_REG_X3, UC_ARM64_REG_X4,
    UC_ARM64_REG_X8, UC_ARM64_REG_X20, UC_ARM64_REG_PC)
from build import IMAGE_HASH
from verify_boundaries import ARRAY, OUT, PAGE, ELF_BASE, execute, load_symbol, machine, pod
from verify_clock import original, add_math, APPLE_LOG, APPLE_EXP


def oracle(image):
    cpu = original(image)
    cpu.mem_map(0x27eca8000, 2 * PAGE)
    for start, end in ((0x27eca890c, 0x27eca8a84),
                       (0x27eca8d0c, 0x27eca8d2c),
                       (0x27eca9390, 0x27eca9418),
                       (0x27eca943c, 0x27eca9454)):
        code = bytearray(image[start - 0x27eca7000:end - 0x27eca7000])
        for offset in range(0, len(code), 4):
            word, = struct.unpack_from('<I', code, offset)
            if word in (0xD503237F, 0xD50323FF):
                struct.pack_into('<I', code, offset, 0xD503201F)
            elif word == 0xD65F0FFF:
                struct.pack_into('<I', code, offset, 0xD65F03C0)
        cpu.mem_write(start, bytes(code))

    def copy(uc, pc, size, data):
        dst = uc.reg_read(UC_ARM64_REG_X0)
        src = uc.reg_read(UC_ARM64_REG_X1)
        count = uc.reg_read(UC_ARM64_REG_X2)
        uc.mem_write(dst, bytes(uc.mem_read(src, count)))
        uc.reg_write(UC_ARM64_REG_PC, pc + 4)
    cpu.hook_add(UC_HOOK_CODE, copy, begin=0x27eca93c0, end=0x27eca93c0)
    return cpu


def compare(planner, library):
    image = planner.read_bytes()
    if sha256(image).hexdigest() != IMAGE_HASH:
        raise ValueError('Expected Tahoe 25G83 planner')
    apple = oracle(image)
    port = machine()
    entry = load_symbol(port, library, 'am_apple_unstructured_playback_range')
    with library.open('rb') as file:
        elf = ELFFile(file)
        relocations = elf.get_section_by_name('.rela.plt')
        symbols = elf.get_section(relocations['sh_link'])
        for relocation in relocations.iter_relocations():
            symbol = symbols.get_symbol(relocation['r_info_sym'])
            if symbol['st_shndx'] != 'SHN_UNDEF':
                port.mem_write(ELF_BASE + relocation['r_offset'],
                               struct.pack('<Q', ELF_BASE + symbol['st_value']))
    add_math(port)
    regions_ptr, origins_ptr, ramp_ptrs, math_ptr = [ARRAY + n for n in (0x100, 0x200, 0x300, 0x400)]
    ramp_data = ARRAY + 0x500
    port.mem_write(math_ptr, struct.pack('<QQ', APPLE_LOG, APPLE_EXP))
    random = Random(354)
    cases = [((184.69, 189.69, 0., 5.), (None, None)),
             ((10., 10., 20., 20.), (None, None)),
             ((10., 15., 20., 25.), (None, None)),
             ((10., 12., 20., 29.), (None, None)),
             ((10., 19., 20., 22.), (None, None))]
    for n in range(250):
        regions, ramps = [], []
        for lane in range(2):
            start = random.uniform(0, 220)
            end = start + random.uniform(0.1, 30)
            regions.extend((start, end))
            window_start = start + random.uniform(-2, 2)
            window_end = window_start + random.uniform(0, 35)
            ramps.append(None if n % 4 == lane else
                         (random.uniform(.7, 1.3), random.uniform(.7, 1.3), window_start, window_end))
        cases.append((regions, ramps))
    for regions, ramps in cases:
        apple.mem_write(regions_ptr, pod(regions))
        port.mem_write(regions_ptr, pod(regions))
        pointers = []
        for lane in range(2):
            start = regions[lane * 2]
            port.mem_write(origins_ptr + lane * 64, pod((start, start, 0.)) + bytes(40))
            ramp = ramps[lane]
            payload = (pod(ramp) + bytes(8)) if ramp else (bytes(32) + bytes([0xFC]) + bytes(7))
            apple.mem_write(ARRAY + lane * 40, payload)
            address = ramp_data + lane * 40
            port.mem_write(address, payload)
            pointers.append(address if ramp else 0)
        port.mem_write(ramp_ptrs, struct.pack('<QQ', *pointers))
        execute(apple, 0x27eca9390, {UC_ARM64_REG_X0: ARRAY,
                UC_ARM64_REG_X20: regions_ptr, UC_ARM64_REG_X8: OUT})
        execute(port, entry, {UC_ARM64_REG_X0: regions_ptr, UC_ARM64_REG_X1: origins_ptr,
                UC_ARM64_REG_X2: ramp_ptrs, UC_ARM64_REG_X3: math_ptr, UC_ARM64_REG_X4: OUT})
        actual = bytes(port.mem_read(OUT, 16))
        expected = bytes(apple.mem_read(OUT, 16))
        if port.reg_read(UC_ARM64_REG_X0) != 0 or actual != expected:
            raise AssertionError((regions, ramps, struct.unpack('<2d', expected), struct.unpack('<2d', actual)))
    print(f'PASS: {len(cases)} complete unstructured playback ranges match Tahoe ARM64 bit for bit')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('planner', type=Path)
    parser.add_argument('library', type=Path)
    args = parser.parse_args()
    compare(args.planner, args.library)
