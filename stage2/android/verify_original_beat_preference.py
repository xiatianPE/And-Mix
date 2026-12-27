"""Original numeric blocks of Beat c9444 (acousticness) and c94d0
(danceability), plus the Java component predicates.

The Swift witness call and outer c8470 conjunction are bypassed: only the
optional-tag branch and floating comparisons are executed. Absent optional is
the tag-bit-set path. This is a component oracle, not whole-function
emulation or Android input equivalence.
"""
import json, struct, subprocess, sys, tempfile
from pathlib import Path
from random import Random
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'stage2/apple-schedule'))
from verify_boundaries import machine, execute, STACK, STOP
from automation_assembly import BASE
from build import IMAGE_HASH, sha256
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import *
image = (ROOT/'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes()
assert sha256(image).hexdigest() == IMAGE_HASH
cpu = machine()
PAGE = 0x2721c9000
cpu.mem_map(PAGE, 4096)
cpu.mem_write(PAGE, image[PAGE-BASE:PAGE-BASE+4096])
CONST = 0x27221e000
cpu.mem_map(CONST, 4096)
cpu.mem_write(CONST, image[CONST-BASE:CONST-BASE+4096])
STOPS = {0x2721c94bc, 0x2721c9550}
def hook(uc, pc, size, user):
    if pc in STOPS:
        uc.reg_write(UC_ARM64_REG_PC, STOP)
cpu.hook_add(UC_HOOK_CODE, hook)

def bits(value):
    return struct.unpack('<Q', struct.pack('<d', value))[0]

def run(entry, tag, value):
    # The optional tag byte is at struct+0x21; the scalar at +0x10.
    cpu.mem_write(STACK + 0x10000 + 0x18, struct.pack('<d', value) if tag == 0 else b'\0'*8)
    cpu.mem_write(STACK + 0x10000 + 0x29, bytes([tag]))
    execute(cpu, entry, {})
    return cpu.reg_read(UC_ARM64_REG_X0) & 0xff

cases = [None, 0.0, 0.29999999999999993, 0.3, 0.5, 0.8499999999999999, 0.85,
         0.9, 1.0, 1.0000000000000002, 1.5, -0.0, -1.0]
cases += [float('nan'), float('inf'), float('-inf')]
r = Random(0x8470)
for _ in range(256):
    cases.append(r.uniform(-0.5, 2.0))
cases += [r.uniform(0.8, 1.1) for _ in range(64)]

acoustic_rows, acoustic_expected = [], []
dance_rows, dance_expected = [], []
for value in cases:
    if value is None:
        acoustic_rows.append('absent')
        acoustic_expected.append(run(0x2721c948c, 1, 0.0))
        dance_rows.append('absent')
        dance_expected.append(run(0x2721c9518, 1, 0.0))
        continue
    row = f'{bits(value):016x}'
    acoustic_rows.append(row)
    acoustic_expected.append(run(0x2721c948c, 0, value))
    dance_rows.append(row)
    dance_expected.append(run(0x2721c9518, 0, value))

harness = """package dev.amautomix.diagnostics;
import java.io.*;
public class BeatPreferenceOracleRunner {
 public static void main(String[] args)throws Exception{var r=new BufferedReader(new InputStreamReader(System.in));String l;
  while((l=r.readLine())!=null){var v=l.split(",");var absent=v[0].equals("absent");
   Double value=absent?null:Double.longBitsToDouble(Long.parseUnsignedLong(v[0],16));
   System.out.println(v[1].equals("a")
    ?(TahoePolicyQualification.acousticnessGate(true,value)?"1":"0")
    :(TahoePolicyQualification.danceabilityGate(true,value)?"1":"0"));}}
}"""
jdk = ROOT/'stage2/build/deps/zulu21.54.201-ca-jdk21.0.13.1-win_x64/bin'
sources = [ROOT/'stage2/android/src'/name for name in
           ('TahoePolicyQualification.java','TahoePolicySelector.java')]
with tempfile.TemporaryDirectory(prefix='beat-preference-', dir=ROOT/'stage2/build') as tmp:
    source = Path(tmp)/'BeatPreferenceOracleRunner.java'
    source.write_text(harness, encoding='utf-8')
    subprocess.run([str(jdk/'javac.exe'), '-d', tmp, str(source), *map(str, sources)], check=True)
    rows = [f'{row},a' for row in acoustic_rows] + [f'{row},d' for row in dance_rows]
    result = subprocess.run([str(jdk/'java.exe'), '-cp', tmp,
                             'dev.amautomix.diagnostics.BeatPreferenceOracleRunner'],
                            input='\n'.join(rows)+'\n', capture_output=True, text=True, check=True)
expected = [str(v) for v in acoustic_expected] + [str(v) for v in dance_expected]
if result.stdout.splitlines() != expected:
    for index, (actual, want) in enumerate(zip(result.stdout.splitlines(), expected)):
        if actual != want:
            print('first mismatch', index, actual, want,
                  (acoustic_rows+dance_rows)[index], len(acoustic_rows))
            break
assert result.stdout.splitlines() == expected
report = {
    'plannerSha256': IMAGE_HASH,
    'passed': True,
    'acousticnessCases': len(acoustic_rows),
    'danceabilityCases': len(dance_rows),
    'background': 'c8470 calls c9444 on both lanes then c94d0 on both lanes',
    'acousticnessBlock': {'entry': '0x2721c948c', 'optionalTagOffset': '0x29',
                          'valueOffset': '0x18', 'band': '[0.85,1.0] rejects'},
    'danceabilityBlock': {'entry': '0x2721c9518', 'optionalTagOffset': '0x29',
                          'valueOffset': '0x18', 'minimum': '0.3', 'maximum': '1.0'},
    'scope': 'original optional-tag branch and floating comparison instructions vs compiled Java',
    'notCovered': ['witness getter call', 'c8470 outer sequence', 'Android dialect/model binding',
                   'whole Beat eligibility', 'c87e4/c8d04 genre relationship checks'],
}
(ROOT/'stage2/evidence/all-styles-beat-preference-oracle.json').write_text(
    json.dumps(report, indent=2)+'\n', encoding='utf-8')
print('PASS:', len(acoustic_rows), 'acousticness and', len(dance_rows),
      'danceability original branch cases match Java')
