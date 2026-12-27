"""Execute full Tahoe ContinuousSchedule construction with no-rate array fixtures.

Automation generation is a controlled boundary returning empty arrays. Real
unstructured timing witnesses and rate-extraction code execute. This isolates
the complete constructor's assembly of lane ranges, source origins and previous
states; it does not execute Swift JSON decoding or automation generation.
"""
import argparse
from hashlib import sha256
from pathlib import Path
from random import Random
import struct

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
from elftools.elf.elffile import ELFFile
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import (UC_ARM64_REG_X0, UC_ARM64_REG_X1,
    UC_ARM64_REG_X2, UC_ARM64_REG_X8, UC_ARM64_REG_X21,
    UC_ARM64_REG_X30, UC_ARM64_REG_PC, UC_ARM64_REG_D0, UC_ARM64_REG_D1,
    UC_ARM64_REG_D8, UC_ARM64_REG_D9, UC_ARM64_REG_X19,
    UC_ARM64_REG_X24, UC_ARM64_REG_X26, UC_ARM64_REG_W25)
from build import IMAGE_HASH
from verify_boundaries import ARRAY, OUT, PAGE, ELF_BASE, execute, pod, machine, load_symbol
from verify_unstructured_end import oracle


def constructor(image):
    cpu = oracle(image)
    cpu.mem_map(0x27ecaa000, PAGE)
    start, end = 0x27eca8000, 0x27ecab000
    code = bytearray(image[start-0x27eca7000:end-0x27eca7000])
    decoder = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    for offset in range(0, len(code), 4):
        ins = next(decoder.disasm(bytes(code[offset:offset+4]), start+offset), None)
        if ins is None:
            continue
        word, = struct.unpack('<I', ins.bytes)
        if ins.mnemonic == 'retab':
            word = 0xd65f03c0
        elif ins.mnemonic.startswith(('pac', 'aut', 'xpac')):
            word = 0xd503201f
        elif ins.mnemonic == 'blraa':
            word = 0xd63f0000 | (word & 0x3e0)
        struct.pack_into('<I', code, ins.address-start, word)
    cpu.mem_write(start, bytes(code))
    regions, witness, metadata, empty = [ARRAY+n for n in (0x400, 0x500, 0x600, 0x700)]
    targets = (0, 0x27eca9418, 0x27eca941c, 0x27eca8b40, 0x27eca8b4c,
               0x27eca8598, 0x27eca8b58, 0x27eca8b58, 0x27eca8598,
               0x27eca8b70, 0x27eca9438, 0x27eca9438, 0x27eca8ba8)
    cpu.mem_write(witness, struct.pack('<13Q', *targets))
    cpu.mem_write(empty, bytes(32))

    def boundary(uc, pc, size, user):
        if pc == 0x27eca94ac:
            uc.mem_write(uc.reg_read(UC_ARM64_REG_X8),
                         struct.pack('<5Q', regions, 0, 0, metadata, witness))
        elif pc == 0x27eca9298:
            uc.reg_write(UC_ARM64_REG_X0, regions)
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))
            return
        elif pc in (0x27eca95fc, 0x27eca9638):
            uc.reg_write(UC_ARM64_REG_X0, empty)
        elif pc == 0x27ecaa0cc:
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))
            return
        elif pc == 0x27eca8ce8:
            dst, src, length = (uc.reg_read(r) for r in
                                (UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2))
            uc.mem_write(dst, bytes(uc.mem_read(src, length)))
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))
            return
        else:
            return
        uc.reg_write(UC_ARM64_REG_PC, pc+4)

    for address in (0x27eca94ac, 0x27eca9298, 0x27eca95fc, 0x27eca9638,
                    0x27ecaa0cc, 0x27eca8ce8):
        cpu.hook_add(UC_HOOK_CODE, boundary, begin=address, end=address)

    def run(values, previous):
        cpu.mem_write(regions, pod(values))
        context = bytearray(0x120)
        for lane, state in enumerate(previous):
            struct.pack_into('<ddB', context, lane*24,
                             *(state if state is not None else (0., 0.)), int(state is None))
        struct.pack_into('<QQQ', context, 0x58, empty, empty, 0)
        cpu.mem_write(ARRAY+0x1000, bytes(context))
        cpu.mem_write(OUT, bytes(0xa0))
        try:
            execute(cpu, 0x27eca9464, {UC_ARM64_REG_X0: ARRAY+0x1000,
                                     UC_ARM64_REG_X8: OUT, UC_ARM64_REG_X21: 0})
        except Exception as error:
            raise RuntimeError(f'Constructor failed at {cpu.reg_read(UC_ARM64_REG_PC):#x}') from error
        if cpu.reg_read(UC_ARM64_REG_X21):
            raise ValueError('Unexpected constructor error')
        return bytes(cpu.mem_read(OUT, 0x99))
    return run


def verify(path, library=None):
    image = path.read_bytes()
    if sha256(image).hexdigest() != IMAGE_HASH:
        raise ValueError('Expected Tahoe 25G83 planner')
    run = constructor(image)
    # 25G83 recompiled the origin arithmetic routine (87 -> 206 instructions),
    # so the pinned 25A354 fragment cannot be executed here. The compiled
    # clock/origin path is covered by verify_unstructured_end and
    # verify_synchronized_clock.
    origin_pinned = image[0x6bcd0:0x6bcf0] == struct.pack(
        '<8I', 0x9e670340, 0x9e670301, 0x1e613800, 0x1e602920,
        0x7200033f, 0x1e601d20, 0x6d000269, 0xfd000a68)
    if library and origin_pinned:
        port = machine()
        entry = load_symbol(port, library, 'am_apple_prepare_unstructured_clock')
        with library.open('rb') as file:
            elf = ELFFile(file)
            relocations = elf.get_section_by_name('.rela.plt')
            symbols = elf.get_section(relocations['sh_link'])
            for relocation in relocations.iter_relocations():
                symbol = symbols.get_symbol(relocation['r_info_sym'])
                if symbol['st_shndx'] != 'SHN_UNDEF':
                    port.mem_write(ELF_BASE+relocation['r_offset'],
                                   struct.pack('<Q', ELF_BASE+symbol['st_value']))
        origin_cpu = machine()
        origin_cpu.mem_map(0x2721fe000, PAGE)
        origin_cpu.mem_write(0x2721fecd0, image[0x6bcd0:0x6bcf0])
        origin_cpu.mem_write(0x2721fecf0, bytes.fromhex('c0035fd6'))

        def bits(value):
            return struct.unpack('<Q', pod((value,)))[0]
    rng = Random(354139)
    cases = [((184.69, 189.69, 0., 5.), (None, None))]
    for n in range(200):
        values = []
        for lane in range(2):
            start = rng.uniform(0, 230)
            values += [start, start+rng.uniform(0, 35)]
        previous = tuple(None if (n+lane)%3 == 0 else
                         (rng.uniform(0, 200), rng.uniform(0, 200)) for lane in range(2))
        cases.append((values, previous))
    for values, previous in cases:
        result = run(values, previous)
        span = max(values[1]-values[0], values[3]-values[2])
        for lane in range(2):
            offset = lane*0x50
            playback = result[offset+0x10:offset+0x20]
            if playback != pod((0., span)):
                raise AssertionError(('playback', values, lane, playback.hex()))
            if result[offset+0x30:offset+0x38] != pod((values[lane*2],)):
                raise AssertionError('Source origin changed')
            if result[offset+0x48] != int(previous[lane] is None):
                raise AssertionError('Previous-state optional flag changed')
            if previous[lane] and result[offset+0x38:offset+0x48] != pod(previous[lane]):
                raise AssertionError('Previous-state values changed')
        if library and origin_pinned:
            expected = bytearray()
            pointers = []
            for lane in range(2):
                offset = lane*0x50
                song, = struct.unpack('<d', result[offset+0x30:offset+0x38])
                transition, = struct.unpack('<d', result[offset+0x10:offset+0x18])
                old_song, old_stretched = struct.unpack('<dd', result[offset+0x38:offset+0x48])
                absent = result[offset+0x48]
                execute(origin_cpu, 0x2721fecd0, {
                    UC_ARM64_REG_D9: bits(song), UC_ARM64_REG_D8: bits(transition),
                    UC_ARM64_REG_X24: bits(old_song), UC_ARM64_REG_X26: bits(old_stretched),
                    UC_ARM64_REG_W25: absent, UC_ARM64_REG_X19: OUT})
                expected += bytes(origin_cpu.mem_read(OUT, 24))+bytes(40)
                address = ARRAY+0x400+lane*0x20
                port.mem_write(address, pod((old_song, old_stretched)))
                pointers.append(0 if absent else address)
            expected += result[0x10:0x20]
            port.mem_write(ARRAY, pod(values))
            port.mem_write(ARRAY+0x100, struct.pack('<QQ', *pointers))
            execute(port, entry, {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X1: ARRAY+0x100,
                                  UC_ARM64_REG_X2: OUT})
            if port.reg_read(UC_ARM64_REG_X0) or bytes(port.mem_read(OUT, 144)) != bytes(expected):
                raise AssertionError(('Native clock construction mismatch', values, previous))
    print(f'PASS: {len(cases)} whole original ContinuousSchedule constructors preserve '
          'source origins/previous states and use shared [0,max(lane spans)] playback ranges')
    print('Scope: unstructured no-rate fixtures; automation generation is a controlled boundary')
    if library and origin_pinned:
        print(f'PASS: {len(cases)} compiled ARM64 timing plans match constructor fields '
              'and original origin arithmetic bit for bit (144 bytes)')
    elif library:
        print('SKIP: 25G83 recompiled the origin arithmetic fragment; '
              'covered by verify_unstructured_end and verify_synchronized_clock')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('planner', type=Path)
    parser.add_argument('--library', type=Path)
    args = parser.parse_args()
    verify(args.planner, args.library)
