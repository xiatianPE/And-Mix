"""Decode two raw ARM64 CoreMedia CMTimeMapping arrays without rounding their timestamps."""

import argparse
from fractions import Fraction
import json
from pathlib import Path
from struct import Struct

TIME = Struct("<qiIq")
MAPPING_SIZE = 4 * TIME.size
VALID = 1
ROUNDED = 2
IMPLIED_VALUE = 4 | 8 | 16


def timestamp(data, offset):
    value, scale, flags, epoch = TIME.unpack_from(data, offset)
    return {"value": value, "timescale": scale, "flags": flags, "epoch": epoch}


def numeric_seconds(time):
    if not (time["flags"] & VALID) or time["flags"] & IMPLIED_VALUE or time["timescale"] <= 0:
        return None
    return Fraction(time["value"], time["timescale"])


def rational(value):
    return {"numerator": value.numerator, "denominator": value.denominator}


def mappings(data):
    if len(data) % MAPPING_SIZE:
        raise ValueError(f"Expected contiguous {MAPPING_SIZE}-byte CMTimeMapping records")
    for index, offset in enumerate(range(0, len(data), MAPPING_SIZE)):
        source_start, source_duration, target_start, target_duration = (
            timestamp(data, offset + i * TIME.size) for i in range(4)
        )
        yield mapping(index, source_start, source_duration, target_start, target_duration)


def mapping(index, source_start, source_duration, target_start, target_duration):
    origin = numeric_seconds(source_start)
    destination = numeric_seconds(target_start)
    source_span = numeric_seconds(source_duration)
    target_span = numeric_seconds(target_duration)
    result = {
        "index": index, "source": {"start": source_start, "duration": source_duration},
        "target": {"start": target_start, "duration": target_duration},
        "rounded": any(time["flags"] & ROUNDED for time in
                       (source_start, source_duration, target_start, target_duration)),
    }
    if (origin is None or destination is None or source_span is None or target_span is None or
            source_span <= 0 or target_span <= 0 or source_duration["epoch"] or target_duration["epoch"]):
        result["status"] = "nonpositive-or-nonnumeric-range"
    else:
        result["status"] = "numeric"
        result["source_end"] = rational(origin + source_span)
        result["target_end"] = rational(destination + target_span)
        result["source_over_target_duration"] = rational(source_span / target_span)
    return result


def read_capture(path, outgoing, incoming):
    selected = {}
    with path.open(encoding="utf-8") as stream:
        header = json.loads(next(stream, "null"))
        if header != {"schema": 1, "build": "25A354", "record_size": MAPPING_SIZE,
                      "source": "AVPlayerItem.setSpeedRamp"}:
            raise ValueError("Unrecognized AVFCore capture header")
        for line in stream:
            event = json.loads(line)
            sequence = event["sequence"]
            if sequence not in (outgoing, incoming):
                continue
            if sequence in selected:
                raise ValueError(f"Duplicate setter call {sequence}")
            raw = bytes.fromhex(event["bytes_hex"])
            count = event["record_count"]
            if (event["complete"] is not True or type(count) is not int or
                    count != event["expected_count"] or len(raw) != count * MAPPING_SIZE):
                raise ValueError(f"Incomplete mapping data for setter call {sequence}")
            selected[sequence] = (event, raw)
    if outgoing not in selected or incoming not in selected:
        raise ValueError("Both selected setter calls must be present")
    out, inc = selected[outgoing], selected[incoming]
    if out[0]["item"] == inc[0]["item"]:
        raise ValueError("The selected setter calls must belong to distinct player items")
    return {
        "outgoing": list(mappings(out[1])),
        "incoming": list(mappings(inc[1])),
        "capture_events": {lane: {key: value for key, value in event.items() if key != "bytes_hex"}
                           for lane, (event, _) in zip(("outgoing", "incoming"), (out, inc))},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outgoing", type=Path)
    parser.add_argument("--incoming", type=Path)
    parser.add_argument("--capture", type=Path, help="JSONL from the macOS LLDB capture")
    parser.add_argument("--outgoing-event", type=int)
    parser.add_argument("--incoming-event", type=int)
    args = parser.parse_args()
    try:
        if args.capture:
            if (args.outgoing or args.incoming or args.outgoing_event is None or args.incoming_event is None or
                    args.outgoing_event == args.incoming_event):
                parser.error("Capture mode requires two distinct setter call numbers and no raw files")
            result = read_capture(args.capture, args.outgoing_event, args.incoming_event)
        else:
            if not args.outgoing or not args.incoming or args.outgoing_event is not None or args.incoming_event is not None:
                parser.error("Raw mode requires --outgoing and --incoming files only")
            result = {"outgoing": list(mappings(args.outgoing.read_bytes())),
                      "incoming": list(mappings(args.incoming.read_bytes()))}
    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
