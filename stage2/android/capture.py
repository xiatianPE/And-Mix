"""Capture only diagnostic events from an explicitly identified USB or wireless device."""

import argparse
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
ADB = ROOT / "materials/tools/android/platform-tools/adb.exe"
EVENT = re.compile(
    r"^\d{2}-\d{2} \d\d:\d\d:\d\d\.\d+\s+\d+\s+\d+ I AMAutoMixDiag: "
    r"tNs=\d+ [a-z][a-z0-9-]*(?: [A-Za-z][A-Za-z0-9]*=(?:[A-Za-z0-9_.+-]+|\[[0-9]+(?:,[0-9]+)*\]))*$"
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--transport", help="Exact wireless ADB transport from adb devices")
    parser.add_argument("--port", type=int, default=5037)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    adb = [str(ADB), "-P", str(args.port)]
    adb.extend(["-s", args.transport] if args.transport else ["-d"])
    serial = subprocess.check_output([*adb, "shell", "getprop", "ro.serialno"], text=True).strip()
    if serial != args.serial:
        raise SystemExit("The selected device does not match --serial")
    seen = set(args.output.read_text(encoding="utf-8").splitlines()) if args.output.exists() else set()
    with args.output.open("a", encoding="utf-8", buffering=1) as output:
        with subprocess.Popen(
            [*adb, "logcat", "-v", "threadtime", "-s", "AMAutoMixDiag:I", "*:S"],
            stdout=subprocess.PIPE, text=True, encoding="utf-8",
        ) as stream:
            try:
                for line in stream.stdout:
                    clean = line.strip()
                    if clean not in seen and EVENT.fullmatch(clean):
                        output.write(clean + "\n")
                        seen.add(clean)
            except KeyboardInterrupt:
                stream.terminate()
    return stream.returncode


if __name__ == "__main__":
    raise SystemExit(main())
