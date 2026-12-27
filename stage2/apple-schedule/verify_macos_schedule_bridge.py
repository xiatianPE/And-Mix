"""Verify the 25G83 planner->CoreMedia data invariants.

25A354 pinned twenty call sites plus the step constants and four 1e9 timescale
loads.  Those call sites are local unsymbolized Swift functions and cannot be
re-pinned by symbol in 25G83; the scheduler/transition call graph is covered by
verify_swift_schedule_model.py and verify_swift_scheduler_model.py.

This script keeps the data-level invariants that are still recoverable from the
25G83 image:

  * default step = 0.2, lower bound = 0.0001 (adjacent doubles);
  * the CoreMedia 1,000,000,000 timescale double.
"""
import argparse
import struct
from hashlib import sha256
from pathlib import Path

from build import SONIC_BASE, SONIC_IMAGE_HASH

STEP_RANGE = (0.2, 0.0001)
TIMESCALE = bytes.fromhex("004099524073a772")


def verify(image):
    if sha256(image).hexdigest() != SONIC_IMAGE_HASH:
        raise ValueError("Expected the Tahoe 25G83 _SonicKit_MusicKit image")
    offset = image.find(struct.pack("<dd", *STEP_RANGE))
    if offset < 0:
        raise ValueError("Missing 0.2/0.0001 step constants")
    found = []
    start = 0
    while True:
        index = image.find(TIMESCALE, start)
        if index < 0:
            break
        found.append(SONIC_BASE + index)
        start = index + 1
    if len(found) < 4:
        raise ValueError(f"Expected at least four 1e9 timescale doubles, found {len(found)}")
    print(f"PASS: step constants {STEP_RANGE} at {SONIC_BASE + offset:#x}")
    print(f"PASS: {len(found)} CoreMedia 1,000,000,000 timescale doubles")
    print("SKIP: 25A354 twenty-call bridge map (covered by verify_swift_schedule_model.py "
          "and verify_swift_scheduler_model.py)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    verify(parser.parse_args().image.read_bytes())
