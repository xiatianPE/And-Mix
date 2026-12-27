"""Execute Tahoe's SongSchedule decoder around a controlled Swift array decode.

This verifies wrapper behavior, not Foundation JSONDecoder or element decoders.
Swift container/metadata/ownership calls are boundary stubs; the original wrapper
must return the decoded array unchanged and propagate either decoding error.
"""
import argparse
from hashlib import sha256
from pathlib import Path
import struct

from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import (UC_ARM64_REG_X0, UC_ARM64_REG_X8,
    UC_ARM64_REG_X21, UC_ARM64_REG_PC)
from build import IMAGE_HASH
from verify_boundaries import machine, execute, PAGE, ARRAY, OUT


def verify(path):
    image = path.read_bytes()
    if sha256(image).hexdigest() != IMAGE_HASH:
        raise ValueError('Expected Tahoe 25G83 planner')
    start, end, entry = 0x27eceb630, 0x27eceb850, 0x27eceb824
    cpu = machine()
    cpu.mem_map(start & -PAGE, 2 * PAGE)
    # Imported Array Decodable conformance pointer, consumed by a stub below.
    cpu.mem_map(0x28fa94000, PAGE)
    code = bytearray(image[start-0x27eca7000:end-0x27eca7000])
    for n in range(0, len(code), 4):
        word, = struct.unpack_from('<I', code, n)
        if word in (0xd503237f, 0xdac10230, 0xdac10a30):
            struct.pack_into('<I', code, n, 0xd503201f)
        elif word == 0xd65f0fff:
            struct.pack_into('<I', code, n, 0xd65f03c0)
    cpu.mem_write(start, bytes(code))
    calls = {pc for pc in range(start, end, 4)
             if struct.unpack_from('<I', image, pc-0x27eca7000)[0] >> 26 == 0b100101}
    state = {}
    error_pointer = ARRAY + 0x900

    def call(uc, pc, size, user):
        if pc not in calls:
            return
        state['calls'].append(pc)
        if pc == 0x27eceb838:
            return  # Execute the actual decoder body, including its return.
        if pc in (0x27eceb65c, 0x27eceb68c):
            uc.reg_write(UC_ARM64_REG_X0, ARRAY)
        elif pc == 0x27eceb674:
            # SingleValueDecodingContainer existential metadata and witness.
            uc.mem_write(uc.reg_read(UC_ARM64_REG_X8),
                         struct.pack('<QQQQQ', 0, 0, 0, ARRAY+0x600, ARRAY+0x700))
            if state['error'] == 'container':
                uc.reg_write(UC_ARM64_REG_X21, error_pointer)
        elif pc in (0x27eceb698, 0x27eceb6d0):
            uc.reg_write(UC_ARM64_REG_X0, ARRAY+0x800)
        elif pc == 0x27eceb6f0:
            state['array_decodes'] += 1
            uc.mem_write(uc.reg_read(UC_ARM64_REG_X8), struct.pack('<Q', state['array']))
            if state['error'] == 'array':
                uc.reg_write(UC_ARM64_REG_X21, error_pointer)
        elif pc not in (0x27eceb700, 0x27eceb708, 0x27eceb734, 0x27eceb73c):
            raise ValueError(f'Unexpected Swift boundary call {pc:#x}')
        uc.reg_write(UC_ARM64_REG_PC, pc+4)

    cpu.hook_add(UC_HOOK_CODE, call, begin=start, end=end-1)
    sentinel = bytes.fromhex('ab'*8)
    for n in range(32):
        array = ARRAY+0x1000+n*0x100
        payload = struct.pack('<QQQQ', 0, 0, n, n*2)+bytes([n])*96
        cpu.mem_write(array, payload)
        for error in (None, 'container', 'array'):
            state.update(array=array, error=error, calls=[], array_decodes=0)
            cpu.mem_write(OUT, sentinel)
            cpu.mem_write(ARRAY, bytes(40))
            execute(cpu, entry, {UC_ARM64_REG_X0: ARRAY,
                    UC_ARM64_REG_X8: OUT, UC_ARM64_REG_X21: 0})
            expected = sentinel if error else struct.pack('<Q', array)
            if bytes(cpu.mem_read(OUT, 8)) != expected:
                raise ValueError(f'Changed decoded reference/error output: {n}, {error}')
            if bytes(cpu.mem_read(array, len(payload))) != payload:
                raise ValueError('Decoded array contents changed')
            if cpu.reg_read(UC_ARM64_REG_X21) != (error_pointer if error else 0):
                raise ValueError('Error was not propagated')
            if state['array_decodes'] != (0 if error == 'container' else 1):
                raise ValueError('Unexpected number of Swift array decodes')
    print('PASS: 32 original SongSchedule wrappers preserve decoded array reference/content; '
          '64 container/array errors propagate without writing output')
    print('Scope: controlled Swift array/container boundaries; element and Foundation decoding not executed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('planner', type=Path)
    verify(parser.parse_args().planner)
