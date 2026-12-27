"""Pin the 25G83 planner scheduler protocol/type model.

The schedule-selection function body is stripped, but the scheduler shape is
fully reflected in __swift5_protos / __swift5_types:

  protocols : TransitionPlannerTransitionScheduler,
              TransitionPlannerContinuousTransitionScheduler,
              TransitionPlannerSteppedTransitionScheduler,
              TransitionPlannerContinuousTransitionScheduleCalculator
  types     : DesignTimeTransitionScheduler,
              DesignTimeContinuousTransitionScheduler,
              DesignTimeSteppedTransitionScheduler,
              StructuredScheduleCalculator, UnstructuredScheduleCalculator

This pins the exact protocol/type identities the missing
`complexity -> Schedule` branch has to implement.
"""
import argparse
import struct
from hashlib import sha256
from pathlib import Path

from build import IMAGE_HASH

BASE = 0x27ECA7000
PROTOS_OFF, PROTOS_SIZE = 0x9AE9C, 0x60
TYPES_OFF, TYPES_SIZE = 0x9D798, 0x3D0

REQUIRED_PROTOCOLS = (
    'TransitionPlannerTransitionScheduler',
    'TransitionPlannerContinuousTransitionScheduler',
    'TransitionPlannerSteppedTransitionScheduler',
    'TransitionPlannerContinuousTransitionScheduleCalculator',
)

REQUIRED_TYPES = (
    'DesignTimeTransitionScheduler',
    'DesignTimeContinuousTransitionScheduler',
    'DesignTimeSteppedTransitionScheduler',
    'StructuredScheduleCalculator',
    'UnstructuredScheduleCalculator',
)


def cstr(image, va):
    offset = va - BASE
    if not 0 <= offset < len(image):
        return None
    end = image.find(b'\x00', offset)
    if end <= offset:
        return None
    return image[offset:end].decode('ascii', 'ignore')


def context_name(image, descriptor):
    offset = descriptor - BASE
    if not 0 <= offset + 12 < len(image):
        return None
    _flags, _parent, name_relative = struct.unpack_from('<Iii', image, offset)
    return cstr(image, descriptor + 8 + name_relative)


def entries(image, offset, size):
    for index in range(size // 4):
        slot = offset + 4 * index
        relative, = struct.unpack_from('<i', image, slot)
        yield BASE + slot + relative


def verify(planner):
    image = planner.read_bytes()
    if sha256(image).hexdigest() != IMAGE_HASH:
        raise ValueError('Expected Tahoe 25G83 planner')
    protocols = {context_name(image, descriptor)
                 for descriptor in entries(image, PROTOS_OFF, PROTOS_SIZE)}
    absent = set(REQUIRED_PROTOCOLS) - protocols
    if absent:
        raise ValueError(f'Missing scheduler protocols: {sorted(absent)}')
    print('PASS: scheduler protocols: ' + ' | '.join(REQUIRED_PROTOCOLS))
    types = set()
    for descriptor in entries(image, TYPES_OFF, TYPES_SIZE):
        offset = descriptor - BASE
        if not 0 <= offset + 12 < len(image):
            continue
        flags, _parent, _name = struct.unpack_from('<Iii', image, offset)
        if flags & 0x1F == 17:
            name = context_name(image, descriptor)
            if name:
                types.add(name)
    absent = set(REQUIRED_TYPES) - types
    if absent:
        raise ValueError(f'Missing scheduler types: {sorted(absent)}')
    print('PASS: scheduler types: ' + ' | '.join(REQUIRED_TYPES))
    print(f'PASS: {len(REQUIRED_PROTOCOLS)} protocols and {len(REQUIRED_TYPES)} types pinned')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('planner', type=Path)
    verify(parser.parse_args().planner)
