"""Verify the 25G83 Smart style catalog lookups and rate constraints.

25A354 pinned the four catalog lookups at 0x2721c1bc0.. and the ts_rate
initializer at 0x2721f3980.  25G83 moved them: the four lookups are
0x27ecd99b0 / 0x27ecd9aa4 / 0x27ecd9bac / 0x27ecd9c78 and all call
0x27ecd6d00.  The style-selection booleans and the 5.0 threshold are pinned by
verify_smart_style_selection.py.

Checks that were tied to 25A354-only fragments and are now covered elsewhere
are reported as SKIP instead of silently passing:

  * ts_rate initializer   -> verify_style_lookup.py (all four styles declare
                             no rate automation)
  * witness slots         -> verify_unstructured_end.py
  * rate getters          -> verify_continuous_unstructured.py
  * clock origin fragment -> verify_synchronized_clock.py
"""
import argparse
import struct
from hashlib import sha256
from pathlib import Path

from build import IMAGE_HASH

BASE = 0x27ECA7000
CATALOG = 0x27ECD6D00
STYLE_LOOKUPS = {
    3: (0x27ECD99A8, 0x27ECD99B0),
    33: (0x27ECD9A9C, 0x27ECD9AA4),
    4: (0x27ECD9BA4, 0x27ECD9BAC),
    44: (0x27ECD9C70, 0x27ECD9C78),
}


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
    for style, (move, call) in STYLE_LOOKUPS.items():
        moved = word(image, move)
        if moved != (0x52800001 | (style << 5)):
            raise ValueError(f'Unexpected style move for {style}: {moved:#x}')
        target = bl_target(call, word(image, call))
        if target != CATALOG:
            raise ValueError(f'Unexpected catalog target for style {style}: {target:#x}')
    print('PASS: 25G83 Smart catalog lookups 3/33/4/44 -> 0x27ecd6d00')
    print('SKIP: 25A354 ts_rate initializer (covered by verify_style_lookup.py)')
    print('SKIP: 25A354 witness slots (covered by verify_unstructured_end.py)')
    print('SKIP: 25A354 rate getters (covered by verify_continuous_unstructured.py)')
    print('SKIP: 25A354 clock origin fragment (covered by verify_synchronized_clock.py)')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('planner', type=Path)
    verify(parser.parse_args().planner)
