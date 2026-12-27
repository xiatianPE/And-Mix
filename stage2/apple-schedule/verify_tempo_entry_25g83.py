"""Pin the 25G83 tempo-relationship entry and thresholds.

25A354's verify_tempo.py used entry 0x27219F0E8 and a set of allocation/log/
release hooks.  The 25G83 planner refactored that routine: the relationship is
computed at 0x27ecb305c from `120 / bpm` and a log-domain difference against a
threshold.  Two call sites select 0.16 or 0.287 before calling it.

This script pins the parts the full verify_tempo migration needs:

  * thresholds 0.16 / 0.287 at 0x27ed35ba0 / 0x27ed35ba8;
  * both `adrp/add/ldr d0` selectors (0x27ecd21f4, 0x27ece20d8);
  * the callee prologue, 120.0 constant, log call, and final fcmp/branch.

The full 25A354 hook table is intentionally not re-pinned until the refactored
helper calls are mapped.
"""
import argparse
import struct
from hashlib import sha256
from pathlib import Path

from build import IMAGE_HASH

BASE = 0x27ECA7000
THRESHOLDS = (0x27ED35BA0, 0.16, 0x27ED35BA8, 0.287)
SELECTORS = {
    0x27ECD21F4: (0xF0000309, 0x912E8129, 0xFC686920),
    0x27ECE20D8: (0xF0000289, 0x912E8129, 0xFC686920),
}
CALLEE = 0x27ECB305C
CALLEE_WORDS = {
    0x27ECB305C: 0xD503237F,  # pacibsp
    0x27ECB30C4: 0xD2E809C9,  # mov x9, #0x404e000000000000
    0x27ECB30C8: 0x9E67012A,  # fmov d10, x9
    0x27ECB30CC: 0x1E601941,  # fdiv d1, d10, d0
    0x27ECB30D8: 0x9401ED92,  # bl log
    0x27ECB30FC: 0x1E682000,  # fabd d0, d0, d8
    0x27ECB3100: 0x54000069,  # b.ls
}

# External calls the full emulation must stub (blocked until then).
EXTERNAL_CALLS = {
    0x27ECB30D8: (0x9401ED92, 0x27ED2E720),  # log
    0x27ECB30F4: (0x9401ED8B, 0x27ED2E720),  # log
    0x27ECB33AC: (0x940143BA, 0x27ED04294),  # runtime
    0x27ECB343C: (0x94014396, 0x27ED04294),  # runtime
    0x27ECB3478: (0x9401437F, 0x27ED04274),  # runtime
    0x27ECB34D8: (0x94014367, 0x27ED04274),  # runtime
    0x27ECB3504: (0x9401ED37, 0x27ED2E9E0),  # release
    0x27ECB351C: (0x94014356, 0x27ED04274),  # runtime
}


def word(image, address):
    return struct.unpack_from('<I', image, address - BASE)[0]


def verify(planner):
    image = planner.read_bytes()
    if sha256(image).hexdigest() != IMAGE_HASH:
        raise ValueError('Expected Tahoe 25G83 planner')
    for index in range(0, len(THRESHOLDS), 2):
        address, expected = THRESHOLDS[index], THRESHOLDS[index + 1]
        actual, = struct.unpack_from('<d', image, address - BASE)
        if actual != expected:
            raise ValueError(f'Unexpected tempo threshold at {address:#x}: {actual}')
    print('PASS: tempo thresholds 0.16 / 0.287 at 0x27ed35ba0 / 0x27ed35ba8')
    for address, expected in SELECTORS.items():
        actual = tuple(word(image, address + 4 * step) for step in range(3))
        if actual != expected:
            raise ValueError(f'Unexpected threshold selector at {address:#x}: {actual}')
    print(f'PASS: {len(SELECTORS)} threshold selectors (adrp/add/ldr d0)')
    for address, expected in CALLEE_WORDS.items():
        actual = word(image, address)
        if actual != expected:
            raise ValueError(f'Unexpected tempo callee word at {address:#x}: {actual:#x}')
    print(f'PASS: tempo callee {CALLEE:#x} prologue, 120.0, log, fabd/fcmp/branch')
    for address, (expected, target) in EXTERNAL_CALLS.items():
        actual = word(image, address)
        if actual != expected:
            raise ValueError(f'Unexpected tempo call at {address:#x}: {actual:#x}')
        delta = actual & 0x3FFFFFF
        if delta & 0x2000000:
            delta -= 0x4000000
        if address + 4 * delta != target:
            raise ValueError(f'Unexpected tempo call target at {address:#x}')
    print(f'PASS: {len(EXTERNAL_CALLS)} external calls pinned '
          '(runtime stubs still required for the full comparison)')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('planner', type=Path)
    verify(parser.parse_args().planner)
