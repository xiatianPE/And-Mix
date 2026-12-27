"""Pin the 25G83 playback-alignment field layout.

25A354 pinned raw `ldr d8,[x20,#offset]` instructions.  25G83 keeps the same
data model, so this migrates the check to the Swift type layouts instead of
chasing moved instructions:

  SynchronizedPlaybackTimeRange : outgoingSongTimeRange,
                                  stretchedOutgoingSongTimeRange,
                                  incomingSongTimeRange,
                                  stretchedIncomingSongTimeRange,
                                  transitionTimeRange
  SmartTransitionAlignmentTime  : transitionTime, outgoingSongTime, incomingSongTime
  SmartTransitionSongTime       : sourceTime, targetTime

The synchronized mapping arithmetic itself is covered by
verify_synchronized_clock.py (800 cases) and no longer needs a pinned 25A354
instruction fragment.
"""
import argparse
import struct
from hashlib import sha256
from pathlib import Path

from build import IMAGE_HASH, SONIC_IMAGE_HASH

PLANNER_BASE = 0x27ECA7000
PLANNER_TYPES = (0x9D798, 0x3D0)
FRAMEWORK_BASE = 0x27EBA5000
FRAMEWORK_TYPES = (0xE801C, 0x3CC)

PLANNER_LAYOUTS = {
    'SynchronizedPlaybackTimeRange': ['outgoingSongTimeRange',
                                      'stretchedOutgoingSongTimeRange',
                                      'incomingSongTimeRange',
                                      'stretchedIncomingSongTimeRange',
                                      'transitionTimeRange'],
}
FRAMEWORK_LAYOUTS = {
    'SmartTransitionAlignmentTime': ['transitionTime', 'outgoingSongTime', 'incomingSongTime'],
    'SmartTransitionSongTime': ['sourceTime', 'targetTime'],
}


def cstr(image, base, va):
    offset = va - base
    if not 0 <= offset < len(image):
        return None
    end = image.find(b'\x00', offset)
    if end <= offset:
        return None
    return image[offset:end].decode('ascii', 'ignore')


def layouts(image, base, types_offset, types_size):
    for index in range(types_size // 4):
        slot = types_offset + 4 * index
        relative, = struct.unpack_from('<i', image, slot)
        descriptor = base + slot + relative
        offset = descriptor - base
        if not 0 <= offset + 20 < len(image):
            continue
        flags, _parent, name_relative = struct.unpack_from('<Iii', image, offset)
        if flags & 0x1F != 17:
            continue
        name = cstr(image, base, descriptor + 8 + name_relative)
        fields_relative, = struct.unpack_from('<i', image, offset + 16)
        field_descriptor = descriptor + 16 + fields_relative
        record = field_descriptor - base
        _mt, _sup, _kind, record_size, count = struct.unpack_from('<iiHHI', image, record)
        if record_size != 12:
            continue
        names = []
        for field in range(count):
            entry = field_descriptor + 16 + field * record_size
            _type, _mangled, field_name = struct.unpack_from('<iii', image, entry - base)
            names.append(cstr(image, base, entry + 8 + field_name))
        yield name, names


def verify(planner):
    image = planner.read_bytes()
    if sha256(image).hexdigest() != IMAGE_HASH:
        raise ValueError('Expected Tahoe 25G83 planner')
    found = dict(layouts(image, PLANNER_BASE, *PLANNER_TYPES))
    for name, expected in PLANNER_LAYOUTS.items():
        if found.get(name) != expected:
            raise ValueError(f'{name} layout changed: {found.get(name)}')
        print(f'PASS: planner {name}: {" | ".join(expected)}')
    framework_path = planner.with_name('_SonicKit_MusicKit')
    if not framework_path.exists():
        raise ValueError('Missing sibling _SonicKit_MusicKit')
    framework = framework_path.read_bytes()
    if sha256(framework).hexdigest() != SONIC_IMAGE_HASH:
        raise ValueError('Expected Tahoe 25G83 _SonicKit_MusicKit')
    found = dict(layouts(framework, FRAMEWORK_BASE, *FRAMEWORK_TYPES))
    for name, expected in FRAMEWORK_LAYOUTS.items():
        if found.get(name) != expected:
            raise ValueError(f'{name} layout changed: {found.get(name)}')
        print(f'PASS: framework {name}: {" | ".join(expected)}')
    print('PASS: alignment data model pinned; mapping arithmetic covered by '
          'verify_synchronized_clock.py')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('planner', type=Path)
    verify(parser.parse_args().planner)
