"""Recover bounded numeric replay snapshots, checking completeness and SHA-256."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re


def extract(lines):
    groups = {}
    for line in lines:
        if " tahoe-replay-input " not in line:
            continue
        fields = dict(re.findall(r"([A-Za-z][A-Za-z0-9]*)=([^ ]+)", line.strip()))
        prefix = line.split(" I AMAutoMixDiag:", 1)[0].split()
        pid = prefix[2]
        key = (pid, fields["snapshot"], fields["sha256"])
        group = groups.setdefault(key, {"parts": int(fields["parts"]), "data": {}})
        part, count = int(fields["part"]), int(fields["parts"])
        if count != group["parts"] or not 0 <= part < count <= 219:
            raise ValueError("Invalid snapshot part inventory")
        chunk = bytes.fromhex(fields["data"])
        if part in group["data"] and group["data"][part] != chunk:
            raise ValueError("Conflicting snapshot part")
        group["data"][part] = chunk
    results = []
    for (pid, snapshot, digest), group in groups.items():
        if len(group["data"]) != group["parts"]:
            continue
        raw = b"".join(group["data"][i] for i in range(group["parts"]))
        if len(raw) > 128 * 1024 or sha256(raw).hexdigest() != digest:
            raise ValueError("Replay input digest mismatch")
        data = json.loads(raw)
        if data.get("schema") != 1 or data.get("snapshot") != int(snapshot):
            raise ValueError("Replay schema/identity mismatch")
        results.append((pid, snapshot, digest, data))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    for pid, snapshot, digest, data in extract(args.log.read_text(encoding="utf-8").splitlines()):
        target = args.output / f"pair-{pid}-{snapshot}-{digest[:12]}.json"
        content = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        if target.exists() and target.read_text(encoding="utf-8") != content:
            raise ValueError("Refusing to replace a different input snapshot")
        target.write_text(content, encoding="utf-8")
        print(target)
