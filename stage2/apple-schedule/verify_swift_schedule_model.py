"""Pin the 25G83 planner Swift schedule/consumer model.

The planner returns `Transition { summary, schedule, audioGraph }`.
`Summary.strategy` is `Strategy { algorithm, styleID }`, and the plan's
strategy/complexity enumerations are reflected in __swift5_reflstr:

  algorithm cases : beatMatchedFilteredCrossFade | smartCrossFade |
                    deadAirRemoval | fallbackCrossFade
  schedule cases  : fallback | crossFade | crossFadeWithEffects |
                    timeStretchedCrossFadeWithEffects

The script parses the planner Mach-O itself, so a rebuild that changes the
field order or the enum cases fails immediately.
"""
import argparse
import struct
from hashlib import sha256
from pathlib import Path

from build import IMAGE_HASH

BASE = 0x27ECA7000
TYPES_OFF, TYPES_SIZE = 0x9D798, 0x3D0
REFLSTR_OFF, REFLSTR_SIZE = 0x9AF00, 0x1C4C

LAYOUTS = {
    'Strategy': ['algorithm', 'styleID'],
    'Summary': ['strategy', 'outgoingSongTimeRange', 'incomingSongTimeRange',
                'musicalCompatibility', 'timingAccuracy'],
    'Transition': ['summary', 'schedule', 'audioGraph'],
    'LinearRegressionObservation': ['x', 'y'],
    'LoudnessMap': ['sampleRange'],
    'LoudnessSampleRange': ['samples'],
    'LoudnessSample': ['value', 'songTime'],
    'LoudnessValue': ['rawValue'],
    'StructuredScheduleCalculator': ['regionPair'],
    'UnstructuredScheduleCalculator': ['regionPair'],
    'DesignTimeTransitionScheduler': ['continuousTransitionScheduler',
                                      'steppedTransitionScheduler'],
}

REQUIRED_ENUMS = ('Schedule', 'Complexity', 'FailureReason', 'TransitionSchedulingPolicy',
                  'TransitionComplexityConfidence')

SEQUENCES = (
    ('algorithm cases', ['beatMatchedFilteredCrossFade', 'smartCrossFade',
                         'deadAirRemoval', 'fallbackCrossFade']),
    ('schedule cases', ['fallback', 'crossFade', 'crossFadeWithEffects',
                        'timeStretchedCrossFadeWithEffects']),
)


def cstr(image, va):
    offset = va - BASE
    if not 0 <= offset < len(image):
        return None
    end = image.find(b'\x00', offset)
    if end <= offset:
        return None
    return image[offset:end].decode('ascii', 'ignore')


def fields(image, descriptor):
    offset = descriptor - BASE
    relative, = struct.unpack_from('<i', image, offset + 16)
    field_descriptor = descriptor + 16 + relative
    record = field_descriptor - BASE
    _mt, _sup, _kind, record_size, count = struct.unpack_from('<iiHHI', image, record)
    if record_size != 12:
        return []
    result = []
    for index in range(count):
        entry = field_descriptor + 16 + index * record_size
        _type, _mangled, name_relative = struct.unpack_from('<iii', image, entry - BASE)
        result.append(cstr(image, entry + 8 + name_relative))
    return result


def verify(planner):
    image = planner.read_bytes()
    if sha256(image).hexdigest() != IMAGE_HASH:
        raise ValueError('Expected Tahoe 25G83 planner')
    seen = set()
    for index in range(TYPES_SIZE // 4):
        slot = TYPES_OFF + 4 * index
        relative, = struct.unpack_from('<i', image, slot)
        descriptor = BASE + slot + relative
        offset = descriptor - BASE
        if not 0 <= offset + 20 < len(image):
            continue
        flags, _parent, name_relative = struct.unpack_from('<Iii', image, offset)
        if flags & 0x1F != 17:
            continue
        name = cstr(image, descriptor + 8 + name_relative)
        if name not in LAYOUTS:
            continue
        actual = fields(image, descriptor)
        if actual != LAYOUTS[name]:
            raise ValueError(f'{name} layout changed: {actual}')
        print(f'PASS: {name}: {" | ".join(actual)}')
        seen.add(name)
    missing = set(LAYOUTS) - seen
    if missing:
        raise ValueError(f'Missing schedule types: {sorted(missing)}')
    enums = set()
    for index in range(TYPES_SIZE // 4):
        slot = TYPES_OFF + 4 * index
        relative, = struct.unpack_from('<i', image, slot)
        descriptor = BASE + slot + relative
        offset = descriptor - BASE
        if not 0 <= offset + 12 < len(image):
            continue
        flags, _parent, name_relative = struct.unpack_from('<Iii', image, offset)
        if flags & 0x1F == 18:
            name = cstr(image, descriptor + 8 + name_relative)
            if name:
                enums.add(name)
    absent = set(REQUIRED_ENUMS) - enums
    if absent:
        raise ValueError(f'Missing enum types: {sorted(absent)}')
    print('PASS: enum types: ' + ' | '.join(REQUIRED_ENUMS))
    names = [s.decode('ascii', 'ignore')
             for s in image[REFLSTR_OFF:REFLSTR_OFF + REFLSTR_SIZE].split(b'\x00') if s]
    for label, expected in SEQUENCES:
        window = len(expected)
        if not any(names[i:i + window] == expected for i in range(len(names) - window + 1)):
            raise ValueError(f'{label} changed: {expected}')
        print(f'PASS: {label}: {" | ".join(expected)}')
    print(f'PASS: {len(seen)} schedule types and {len(SEQUENCES)} enum case sequences pinned')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('planner', type=Path)
    verify(parser.parse_args().planner)
