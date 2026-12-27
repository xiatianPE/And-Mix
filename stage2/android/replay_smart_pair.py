"""Replay exported inputs on this PC. This is the reconstructed Smart branch only."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "stage2/apple-schedule"))
from build import APPLE_LOUDNESS, APPLE_LOUDNESS_OFFSET, IMAGE_HASH
from verify_boundaries import machine, execute, PAGE
from unicorn.arm64_const import UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_D0


def frequency_oracle():
    image_path = Path(os.environ.get("AM_PLANNER_IMAGE",
        ROOT / "stage2/build/frameworks/_SonicKit_MusicKit_Packages"))
    image = image_path.read_bytes()
    if sha256(image).hexdigest() != IMAGE_HASH or image[APPLE_LOUDNESS_OFFSET:APPLE_LOUDNESS_OFFSET+len(APPLE_LOUDNESS)] != APPLE_LOUDNESS:
        raise ValueError("Pinned Tahoe original frequency routine mismatch")
    address = 0x2721AB73C
    cpu = machine()
    cpu.mem_map(address & -PAGE, PAGE)
    cpu.mem_write(address, APPLE_LOUDNESS)
    def frequency(count, seconds):
        bits = struct.unpack("<Q", struct.pack("<d", seconds))[0]
        execute(cpu, address, {UC_ARM64_REG_X0: count, UC_ARM64_REG_D0: bits})
        if cpu.reg_read(UC_ARM64_REG_X1):
            raise ValueError("Original frequency routine rejected input")
        return struct.unpack("<d", struct.pack("<Q", cpu.reg_read(UC_ARM64_REG_X0)))[0]
    return frequency


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    raw = args.snapshot.read_bytes()
    data = json.loads(raw)
    if data.get("schema") != 1:
        raise ValueError("Unsupported snapshot")
    run = ROOT / "stage2/build/decision-replays" / uuid.uuid4().hex
    run.mkdir(parents=True)
    frequency = frequency_oracle()
    frequencies = {}
    with (run / "input.bin").open("wb") as output:
        for lane in ("lead", "follow"):
            duration = data[lane + "CatalogMs"]
            values = data[lane]["loudness"]
            events = data[lane]["events"]
            if not values or len(values)>10000 or len(events)>10000:
                raise ValueError("Missing or oversized analysis")
            hz = frequency(len(values), duration / 1000.0)
            frequencies[lane] = hz
            output.write(struct.pack(">qdi", duration, hz, len(events)))
            for time, scale, amplitude in events:
                output.write(struct.pack(">did", time, scale, amplitude))
            output.write(struct.pack(">i", len(values)))
            for value in values:
                output.write(struct.pack(">f", value))
    android = ROOT / "stage2/android"
    deps = ROOT / "stage2/build/deps"
    jdk = deps / "zulu21.54.201-ca-jdk21.0.13.1-win_x64/bin"
    fixture = run / "FallbackPlaybackFixture.java"
    fixture.write_text("package dev.amautomix.diagnostics; final class FallbackPlaybackFixture {static final boolean ENABLED=false;}",encoding="utf-8")
    stub = run / "TransitionDiagnostics.java"
    stub.write_text("package dev.amautomix.diagnostics; final class TransitionDiagnostics {"
                    " static void emit(String message) {} }",encoding="utf-8")
    duration_stub = run / "TahoeDuration.java"
    duration_stub.write_text("package dev.amautomix.diagnostics; final class TahoeDuration {"
                    " record TempoSegment(long firstBeat, long endBeatExclusive, double bpm) {} }",
                    encoding="utf-8")
    names = ("TahoeFlexEvent", "TahoeSmartCrossFade")
    sources = [android / "src" / (name + ".java") for name in names]
    sources += [fixture, stub, duration_stub, android / "tools/DecisionReplay.java"]
    jar = deps / "android-36/android.jar"
    subprocess.run([str(jdk/"javac.exe"),"--release","17","-encoding","UTF-8","-cp",str(jar),"-d",str(run),*map(str,sources)],check=True)
    result = subprocess.run([str(jdk/"java.exe"),"-cp",str(run)+";"+str(jar),"dev.amautomix.diagnostics.DecisionReplay",str(run/"input.bin")],check=True,capture_output=True,text=True)
    report = json.loads(result.stdout)
    report.update(snapshotSha256=sha256(raw).hexdigest(),
        leadCatalogMs=data["leadCatalogMs"],followCatalogMs=data["followCatalogMs"],
        frequenciesFromOriginalTahoe=frequencies,
        sourceSha256={str(path.relative_to(ROOT)):sha256(path.read_bytes()).hexdigest() for path in sources if path.is_relative_to(android)})
    report["fullOriginalSelectorVerified"] = False
    report["comparisonReference"] = "User-described video: incoming about18sec at outgoing exit; video itself not inspected"
    content = json.dumps(report,indent=2)+"\n"
    (run/"report.json").write_text(content,encoding="utf-8")
    print(content)
    print("Report:",run/"report.json")


if __name__ == "__main__":
    main()
