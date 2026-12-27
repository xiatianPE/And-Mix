"""Verify the 25G83 Smart style-selection function (VA 0x27ECD9860).

The planner tries the four Smart catalog entries in order 3, 33, 4, 44 and
derives two booleans before the lookups:

    tst  w3, #0xff          -> d8/d9   (eq)
    fcmp d0, #5.0           -> d10/d11 (mi)

The four catalog parameter blocks combine them as

    3:(d9,d10)  33:(d9,d11)  4:(d8,d10)  44:(d8,d11)

which is exactly the Java mapping

    (incomingTag & 0xff) == 0 ? (longTail ? 3 : 33) : (longTail ? 4 : 44)

with longTail = outgoingNonSilentSeconds >= 5.0.  Neutral 0x80, unavailable
0xFE and rising/falling codes are all nonzero and therefore select 4/44.
This script pins the instructions and the catalog call targets so a planner
rebuild cannot drift silently.
"""
import argparse
import struct
from hashlib import sha256
from pathlib import Path

from build import IMAGE_HASH

BASE = 0x27ECA7000
ENTRY = 0x27ECD9860
CATALOG = 0x27ECD6D00

# VA -> exact instruction word, captured from the pinned 25G83 planner.
TST = (0x27ECD989C, 0x72001C7F)          # tst w3, #0xff
FMOV_FIVE = (0x27ECD98B0, 0x1E629003)    # fmov d3, #5.0
FCMP = (0x27ECD98B4, 0x1E632000)         # fcmp d0, d3
FCSEL_EQ = ((0x27ECD98A8, 0x1E610C48),   # fcsel d8, d2, d1, eq
            (0x27ECD98AC, 0x1E620C29))   # fcsel d9, d1, d2, eq
FCSEL_MI = ((0x27ECD98B8, 0x1E614C4A),   # fcsel d10, d2, d1, mi
            (0x27ECD98BC, 0x1E624C2B))   # fcsel d11, d1, d2, mi
STYLE_MOV = {3: (0x27ECD99A8, 0x52800061),
             33: (0x27ECD9A9C, 0x52800421),
             4: (0x27ECD9BA4, 0x52800081),
             44: (0x27ECD9C70, 0x52800581)}
STYLE_BL = {3: 0x27ECD99B0, 33: 0x27ECD9AA4, 4: 0x27ECD9BAC, 44: 0x27ECD9C78}


def word(image, address):
    return struct.unpack_from('<I', image, address - BASE)[0]


def bl_target(address, encoded):
    delta = encoded & 0x3FFFFFF
    if delta & 0x2000000:
        delta -= 0x4000000
    return address + 4 * delta


def verify(planner):
    image = planner.read_bytes()
    if sha256(image).hexdigest() != IMAGE_HASH:
        raise ValueError('Expected Tahoe 25G83 planner')
    entry = word(image, ENTRY)
    if entry != 0xD503237F:
        raise ValueError(f'Unexpected function prologue at {ENTRY:#x}: {entry:#08x}')
    for address, expected in (TST, FMOV_FIVE, FCMP, *FCSEL_EQ, *FCSEL_MI):
        actual = word(image, address)
        if actual != expected:
            raise ValueError(f'Unexpected instruction at {address:#x}: {actual:#08x}')
    for style, (address, expected) in STYLE_MOV.items():
        actual = word(image, address)
        if actual != expected or actual != (0x52800001 | (style << 5)):
            raise ValueError(f'Unexpected style move for {style}: {actual:#08x}')
        target = bl_target(STYLE_BL[style], word(image, STYLE_BL[style]))
        if target != CATALOG:
            raise ValueError(f'Unexpected catalog target for style {style}: {target:#x}')
    print('PASS: 25G83 style selection entry 0x27ecd9860')
    print('PASS: tst w3 / fcmp d0,#5.0 / four fcsel encodings')
    print('PASS: four catalog lookups (3,33,4,44) -> 0x27ecd6d00')
    print('PASS: mapping 3:(d9,d10) 33:(d9,d11) 4:(d8,d10) 44:(d8,d11)')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('planner', type=Path)
    verify(parser.parse_args().planner)
