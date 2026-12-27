"""Pin the 25G83 playback end-state model.

25A354 executed the ContinuousSchedule playbackEndState getter fragment.  In
25G83 that fragment was recompiled and the model is reflected in
__swift5_fieldmd, so this migrates the check to the type layouts:

  SteppedSchedule            : playbackAlignmentSchedule, timeStretchingSchedule,
                               automationSchedule, playbackEndState
  PlaybackAlignmentSchedule  : timeMap, timeCalculator
  TimeStretchingSchedule     : outgoingStepTimeCalculator,
                               outgoingPlaybackTimeCalculator,
                               incomingStepTimeCalculator,
                               incomingPlaybackTimeCalculator
  TransitionTimeMap          : outgoingTransitionTimeRange,
                               incomingTransitionTimeRange,
                               midpointTransitionTime
  ContinuousSchedule         : outgoingSongSchedule, incomingSongSchedule
  SchedulingSong             : previousPlaybackEndState
  SchedulingSongPair         : outgoingSong, incomingSong
  SchedulingContext          : songPair, style, automationValues, regionPair
"""
import argparse
import struct
from hashlib import sha256
from pathlib import Path

from build import IMAGE_HASH

BASE = 0x27ECA7000
TYPES_OFF, TYPES_SIZE = 0x9D798, 0x3D0

LAYOUTS = {
    'SteppedSchedule': ['playbackAlignmentSchedule', 'timeStretchingSchedule',
                        'automationSchedule', 'playbackEndState'],
    'PlaybackAlignmentSchedule': ['timeMap', 'timeCalculator'],
    'TimeStretchingSchedule': ['outgoingStepTimeCalculator',
                               'outgoingPlaybackTimeCalculator',
                               'incomingStepTimeCalculator',
                               'incomingPlaybackTimeCalculator'],
    'TransitionTimeMap': ['outgoingTransitionTimeRange', 'incomingTransitionTimeRange',
                          'midpointTransitionTime'],
    'ContinuousSchedule': ['outgoingSongSchedule', 'incomingSongSchedule'],
    'SchedulingSong': ['previousPlaybackEndState'],
    'SchedulingSongPair': ['outgoingSong', 'incomingSong'],
    'SchedulingContext': ['songPair', 'style', 'automationValues', 'regionPair'],
}


def cstr(image, va):
    offset = va - BASE
    if not 0 <= offset < len(image):
        return None
    end = image.find(b'\x00', offset)
    if end <= offset:
        return None
    return image[offset:end].decode('ascii', 'ignore')


def nominal_layouts(image):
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
        fields_relative, = struct.unpack_from('<i', image, offset + 16)
        field_descriptor = descriptor + 16 + fields_relative
        record = field_descriptor - BASE
        _mt, _sup, _kind, record_size, count = struct.unpack_from('<iiHHI', image, record)
        if record_size != 12:
            continue
        names = []
        for field in range(count):
            entry = field_descriptor + 16 + field * record_size
            _type, _mangled, field_name = struct.unpack_from('<iii', image, entry - BASE)
            names.append(cstr(image, entry + 8 + field_name))
        yield name, names


def verify(planner):
    image = planner.read_bytes()
    if sha256(image).hexdigest() != IMAGE_HASH:
        raise ValueError('Expected Tahoe 25G83 planner')
    found = {}
    for name, names in nominal_layouts(image):
        if name in LAYOUTS:
            found[name] = names
    absent = set(LAYOUTS) - set(found)
    if absent:
        raise ValueError(f'Missing playback end-state types: {sorted(absent)}')
    for name, expected in LAYOUTS.items():
        if found[name] != expected:
            raise ValueError(f'{name} layout changed: {found[name]}')
        print(f'PASS: {name}: {" | ".join(expected)}')
    print(f'PASS: {len(LAYOUTS)} playback end-state types pinned')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('planner', type=Path)
    verify(parser.parse_args().planner)
