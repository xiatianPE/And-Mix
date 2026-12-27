"""Pin the 25G83 Smart candidate diagnostic sites.

The planner reports seven candidate-rejection reasons.  Each is a C string in
__TEXT referenced by an ADRP+ADD pair.  Pinning the strings and their
xrefs makes the candidate pipeline explicit and survives planner rebuilds.

This is the skeleton of the Java TahoeSmartCrossFade stages:
  incoming map -> last outgoing section -> first incoming section ->
  outgoing region -> incoming region -> outgoing trend -> incoming trend ->
  incoming styling region -> truncated styling pair
"""
import argparse
import struct
from hashlib import sha256
from pathlib import Path

from build import IMAGE_HASH

BASE = 0x27ECA7000
_PREFIX = b'%s: No candidate result. '
MESSAGES = tuple(_PREFIX + text for text in (
    b'Incoming loudness map not available.',
    b'Last outgoing song section not available.',
    b'First incoming song section not available.',
    b'Outgoing loudness region not identified.',
    b'Incoming loudness region not identified.',
    b'Outgoing loudness region not end section with fading out trend.',
    b'Incoming loudness region not start section.',
    b'Incoming styling region not identified.',
    b'Truncated styling region pair not identified.',
))


def adrp_target(pc, word):
    immlo = (word >> 29) & 3
    immhi = (word >> 5) & 0x7FFFF
    imm = (immhi << 2) | immlo
    if imm & (1 << 20):
        imm -= 1 << 21
    return (pc & ~0xFFF) + (imm << 12)


def add_imm(word):
    return (word >> 10) & 0xFFF if (word & 0xFFC00000) == 0x91000000 else -1


def find_xrefs(image, target):
    hits = []
    for offset in range(0, 0xAC000, 4):
        pc = BASE + offset
        word = struct.unpack_from('<I', image, offset)[0]
        if word & 0x9F000000 != 0x90000000:
            continue
        if adrp_target(pc, word) != target & ~0xFFF:
            continue
        # The ADD normally follows immediately; allow one intervening word.
        for step in (4, 8):
            follow = struct.unpack_from('<I', image, offset + step)[0]
            if add_imm(follow) == (target & 0xFFF):
                hits.append(pc)
                break
    return hits


def verify(planner):
    image = planner.read_bytes()
    if sha256(image).hexdigest() != IMAGE_HASH:
        raise ValueError('Expected Tahoe 25G83 planner')
    sites = []
    for message in MESSAGES:
        found = None
        start = 0
        while True:
            offset = image.find(message, start)
            if offset < 0:
                break
            address = BASE + offset
            xrefs = find_xrefs(image, address)
            if xrefs:
                found = (address, message, xrefs)
                break
            start = offset + 1
        if found is None:
            raise ValueError(f'No ADRP+ADD xref for {message!r}')
        sites.append(found)
    sites.sort(key=lambda site: site[2][0])
    for address, message, xrefs in sites:
        print(f'  {address:#x}  xref={xrefs[0]:#x}  {message.decode()}')
    if not any(b'fading out trend' in m for _, m, _ in sites):
        raise ValueError('Outgoing trend diagnostic missing')
    if not any(b'not start section' in m for _, m, _ in sites):
        raise ValueError('Incoming start-section diagnostic missing')
    print(f'PASS: {len(sites)} 25G83 Smart candidate diagnostics pinned with xrefs')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('planner', type=Path)
    verify(parser.parse_args().planner)
