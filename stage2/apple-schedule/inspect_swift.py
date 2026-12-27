"""Recover Swift field names directly from the Tahoe AutoMix binary and dyld cache."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
from mmap import ACCESS_READ, mmap
from pathlib import Path
import struct

from build import IMAGE_HASH


def field_metadata_range(image):
    offset = 32
    for _ in range(struct.unpack_from("<I", image, 16)[0]):
        command, size = struct.unpack_from("<II", image, offset)
        if command == 0x19:  # LC_SEGMENT_64
            for index in range(struct.unpack_from("<I", image, offset + 64)[0]):
                section = offset + 72 + 80 * index
                if image[section:section + 16].rstrip(b"\0") == b"__swift5_fieldmd":
                    return struct.unpack_from("<QQ", image, section + 32)
        offset += size
    raise ValueError("No Swift reflection section found")


class CacheReader:
    def __init__(self, caches):
        self.mappings = []
        self.shared_base = struct.unpack_from("<Q", caches[0], 224)[0]
        for cache in caches:
            offset, count = struct.unpack_from("<II", cache, 16)
            for index in range(count):
                start, size, file_offset = struct.unpack_from("<QQQ", cache, offset + 32 * index)
                self.mappings.append((start, start + size, file_offset, cache))

    def locate(self, address, size=1):
        for start, end, offset, cache in self.mappings:
            if start <= address and address + size <= end:
                return cache, offset + address - start
        raise ValueError(f"Unmapped address {address:#x}")

    def unpack(self, layout, address):
        cache, offset = self.locate(address, struct.calcsize(layout))
        return struct.unpack_from(layout, cache, offset)

    def text(self, address):
        cache, offset = self.locate(address)
        end = cache.find(b"\0", offset, offset + 1024)
        if end < 0:
            raise ValueError("Unterminated Swift name")
        return cache[offset:end].decode("ascii")

    def relative_target(self, address):
        return address + self.unpack("<i", address)[0]

    def context_name(self, address):
        names = []
        for _ in range(12):
            flags, parent, name = self.unpack("<Iii", address)
            if flags & 31 not in (0, 3, 16, 17, 18):
                break
            names.append(self.text(address + 8 + name))
            if not parent:
                break
            address += 4 + (parent & ~1)
            if parent & 1:
                raw, = self.unpack("<Q", address)
                if raw >> 63 != 1:
                    break
                # Authenticated dyld arm64e rebase stores the cache-relative target in the low 32 bits.
                address = self.shared_base + (raw & 0xffffffff)
        return ".".join(reversed(names))


def schedules(image, cache, contains=None):
    start, size = field_metadata_range(image)
    cursor = start
    while cursor < start + size:
        relative_type, _, _, stride, count = cache.unpack("<iiHHI", cursor)
        end = cursor + 16 + stride * count
        if stride < 12 or end > start + size:
            raise ValueError("Invalid Swift field metadata")
        type_address = cursor + relative_type
        if relative_type and cache.unpack("<B", type_address)[0] == 1:
            try:
                name = cache.context_name(cache.relative_target(type_address + 1))
            except (UnicodeDecodeError, ValueError):
                name = ""
            matches = contains in name if contains else (
                "SteppedSchedule" in name or name.endswith((".SongTime", ".StretchedSongTime", ".TransitionTime"))
            )
            if matches:
                fields = []
                for index in range(count):
                    name_ptr = cursor + 16 + stride * index + 8
                    fields.append(cache.text(cache.relative_target(name_ptr)))
                yield cursor, name, fields
        cursor = end


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("planner", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--contains", help="Select Swift type names containing this text")
    args = parser.parse_args()
    image = args.planner.read_bytes()
    if sha256(image).hexdigest() != IMAGE_HASH:
        raise SystemExit("Expected the extracted Tahoe 25A354 ARM64e planner")
    with ExitStack() as stack:
        files = [stack.enter_context(path.open("rb")) for path in (args.cache, Path(str(args.cache) + ".01"))]
        cache = CacheReader([stack.enter_context(mmap(file.fileno(), 0, access=ACCESS_READ)) for file in files])
        rows = list(schedules(image, cache, args.contains))
    if args.contains and not rows:
        raise SystemExit(f"No Swift types matched {args.contains!r}")
    if not args.contains and not any(name.endswith(".SteppedSchedule") for _, name, _ in rows):
        raise SystemExit("Expected the Apple SteppedSchedule descriptor")
    for address, name, fields in rows:
        short_name = name.split(".", 1)[-1]
        print(f"{address:#x} {short_name} {', '.join(fields)}")
