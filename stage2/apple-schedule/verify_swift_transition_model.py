"""Verify the macOS 25G83 Swift transition type layouts.

`_SonicKit_MusicKit` is stripped, but __swift5_types points at type context
descriptors that in turn reference __swift5_fieldmd.  Each FieldRecord in this
ABI is 12 bytes: FieldType (relative to +0), MangledTypeName (relative to +4),
FieldName (relative to +8).

Pinned layouts (field order is the ABI order used by the Swift runtime):

  MFSmartTransitionParameters      : complexity
  SmartTransitionSongTime          : sourceTime, targetTime
  SmartTransitionAlignmentTime     : transitionTime, outgoingSongTime, incomingSongTime
  FullSmartTransitionData          : transitionDuration, transitionStartTime,
                                     transitionEndTime, transitionPlaybackEndState,
                                     transitionProvided, transitionStrategy
  SmartTransitionSongData          : speedRampMappings, advanceTimeForOverlappedPlayback,
                                     transitionStartTime, transitionEndTime,
                                     transitionPivotPoint,
                                     averagePlaybackRateAsDominantTrack, downbeats
  SmartTransitionRequestSongData   : identifier, transitionInfo, isSpatialized,
                                     isSubscriptionAsset, isMissingEditList,
                                     loadedAssetDuration, currentSourceTime, safetyMargin
  SmartTransitionRenderer          : transitionPlanner

Builtin type manglings are also pinned for the scalar fields (Sd = Double,
Sb = Bool, SS = String, Sg = Optional).
"""
import argparse
import struct
from hashlib import sha256
from pathlib import Path

from build import SONIC_IMAGE_HASH

BASE = 0x27EBA5000
TYPES_OFF, TYPES_SIZE = 0xE801C, 0x3CC

LAYOUTS = {
    'MFSmartTransitionParameters': ['complexity'],
    'SmartTransitionSongTime': ['sourceTime', 'targetTime'],
    'SmartTransitionAlignmentTime': ['transitionTime', 'outgoingSongTime', 'incomingSongTime'],
    'FullSmartTransitionData': ['transitionDuration', 'transitionStartTime', 'transitionEndTime',
                                'transitionPlaybackEndState', 'transitionProvided',
                                'transitionStrategy'],
    'SmartTransitionSongData': ['speedRampMappings', 'advanceTimeForOverlappedPlayback',
                                'transitionStartTime', 'transitionEndTime', 'transitionPivotPoint',
                                'averagePlaybackRateAsDominantTrack', 'downbeats'],
    'SmartTransitionRequestSongData': ['identifier', 'transitionInfo', 'isSpatialized',
                                       'isSubscriptionAsset', 'isMissingEditList',
                                       'loadedAssetDuration', 'currentSourceTime', 'safetyMargin'],
    'SmartTransitionRenderer': ['transitionPlanner'],
}

SCALARS = {
    ('SmartTransitionSongTime', 'sourceTime'): 'Sd',
    ('SmartTransitionSongTime', 'targetTime'): 'Sd',
    ('SmartTransitionAlignmentTime', 'transitionTime'): 'Sd',
    ('FullSmartTransitionData', 'transitionDuration'): 'Sd',
    ('FullSmartTransitionData', 'transitionStrategy'): 'SS',
    ('SmartTransitionRequestSongData', 'identifier'): 'SS',
    ('SmartTransitionRequestSongData', 'isSpatialized'): 'Sb',
    ('SmartTransitionRequestSongData', 'isSubscriptionAsset'): 'Sb',
    ('SmartTransitionRequestSongData', 'isMissingEditList'): 'Sb',
}


def cstr(image, va):
    offset = va - BASE
    if not 0 <= offset < len(image):
        return None
    end = image.find(b'\x00', offset)
    if end <= offset:
        return None
    return image[offset:end].decode('ascii', 'ignore')


def nominal_types(image):
    for index in range(TYPES_SIZE // 4):
        slot = TYPES_OFF + 4 * index
        relative, = struct.unpack_from('<i', image, slot)
        descriptor = BASE + slot + relative
        offset = descriptor - BASE
        if not 0 <= offset + 20 < len(image):
            continue
        flags, _parent, name_relative = struct.unpack_from('<Iii', image, offset)
        name = cstr(image, descriptor + 8 + name_relative)
        if name:
            yield name, descriptor, flags & 0x1F


def fields(image, descriptor):
    offset = descriptor - BASE
    fields_relative, = struct.unpack_from('<i', image, offset + 16)
    field_descriptor = descriptor + 16 + fields_relative
    record = field_descriptor - BASE
    _mt, _sup, _kind, record_size, count = struct.unpack_from('<iiHHI', image, record)
    if record_size != 12:
        return []
    result = []
    for index in range(count):
        entry = field_descriptor + 16 + index * record_size
        entry_offset = entry - BASE
        _type, mangled, name_relative = struct.unpack_from('<iii', image, entry_offset)
        result.append((cstr(image, entry + 8 + name_relative),
                       cstr(image, entry + 4 + mangled)))
    return result


def verify(image_path):
    image = image_path.read_bytes()
    if sha256(image).hexdigest() != SONIC_IMAGE_HASH:
        raise ValueError('Expected Tahoe 25G83 _SonicKit_MusicKit')
    seen = set()
    for name, descriptor, kind in nominal_types(image):
        if kind != 17 or name not in LAYOUTS:
            continue
        actual = fields(image, descriptor)
        expected = LAYOUTS[name]
        names = [field for field, _ in actual]
        if names != expected:
            raise ValueError(f'{name} layout changed: {names}')
        for field, mangled in actual:
            expected_scalar = SCALARS.get((name, field))
            if expected_scalar and mangled != expected_scalar:
                raise ValueError(f'{name}.{field} type changed: {mangled!r}')
        print(f'PASS: {name}: {" | ".join(names)}')
        seen.add(name)
    missing = set(LAYOUTS) - seen
    if missing:
        raise ValueError(f'Missing transition types: {sorted(missing)}')
    print(f'PASS: {len(seen)} transition types and {len(SCALARS)} scalar type manglings pinned')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    verify(parser.parse_args().image)
