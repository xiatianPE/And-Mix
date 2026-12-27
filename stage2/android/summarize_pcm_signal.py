"""Summarize accepted-block signal snapshots; never infer unsampled audio or audibility."""
import argparse
import json
import math
import re
from pathlib import Path


def summarize(lines):
    groups = {}
    for line in lines:
        if " tahoe-shared-pcm-signal " not in line:
            continue
        fields = dict(re.findall(r"([A-Za-z]+)=([^ ]+)", line.strip()))
        # AudioTrack diagnostic IDs are process-local, so never merge across PIDs.
        prefix = line.split(" I AMAutoMixDiag:", 1)[0].split()
        pid = prefix[2] if len(prefix) >= 4 else "unknown"
        key = (pid, fields.get("track", "unknown"))
        group = groups.setdefault(key, dict(pid=pid, track=key[1], snapshots=0,
            acceptedSnapshotFrames=0, incomingNonzeroSnapshots=0,
            outputNonzeroSnapshots=0, nonzeroIncomingWithZeroOutput=0,
            firstFrame=None, lastFrame=None, invalidSnapshots=0,
            peakMax={lane: 0 for lane in ("outgoing", "incoming", "output")}))
        try:
            frame, count = int(fields["frame"]), int(fields["frames"])
            values = {lane: (float(fields[lane + "Rms"]), int(fields[lane + "Peak"]),
                            int(fields[lane + "Nonzero"]))
                      for lane in ("outgoing", "incoming", "output")}
            if frame < 0 or count <= 0 or any(not math.isfinite(v[0]) or v[0] < 0
                    or not 0 <= v[1] <= 32768 or v[2] < 0 for v in values.values()):
                raise ValueError("invalid signal")
        except (ValueError, KeyError):
            group["invalidSnapshots"] += 1
            continue
        group["snapshots"] += 1
        group["acceptedSnapshotFrames"] += count
        group["firstFrame"] = frame if group["firstFrame"] is None else min(frame, group["firstFrame"])
        group["lastFrame"] = frame if group["lastFrame"] is None else max(frame, group["lastFrame"])
        group["incomingNonzeroSnapshots"] += values["incoming"][2] > 0
        group["outputNonzeroSnapshots"] += values["output"][2] > 0
        # A diagnostic flag, not a failure verdict: lane cancellation/gain may explain it.
        group["nonzeroIncomingWithZeroOutput"] += values["incoming"][2] > 0 and values["output"][2] == 0
        for lane in values:
            group["peakMax"][lane] = max(group["peakMax"][lane], values[lane][1])
    return dict(scope="accepted block snapshots only; gaps unsampled; software PCM before physical gain",
                tracks=list(groups.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(args.log.read_text(encoding="utf-8").splitlines()), indent=2))
