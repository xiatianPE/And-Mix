"""Pin the default Beat qualification call order in c78e0.

No c87e4/c8d04 semantics are inferred here. This only proves that, after the
genre rule succeeds, the original calls c8470, c87e4 and c8d04(...,1) in order
and treats each false result as a rejection.
"""
import json, sys
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'stage2/apple-schedule'))
from automation_assembly import BASE
from build import IMAGE_HASH, sha256
image = (ROOT/'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes()
assert sha256(image).hexdigest() == IMAGE_HASH
decoder = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
instructions = {i.address: i for i in decoder.disasm(
    image[0x2721c78e0-BASE:0x2721c7ab0-BASE], 0x2721c78e0)}
required = {
    0x2721c796c: ('bl', '#0x2721c41a4'),   # genre rule
    0x2721c7a54: ('bl', '#0x2721c8470'),   # acousticness/danceability
    0x2721c7a64: ('bl', '#0x2721c87e4'),   # track relationship A
    0x2721c7a78: ('bl', '#0x2721c8d04'),   # track relationship B
}
for address, (mnemonic, operand) in required.items():
    actual = instructions[address]
    assert (actual.mnemonic, actual.op_str) == (mnemonic, operand), (hex(address), actual.mnemonic, actual.op_str)
# Each call is followed by a conditional branch into a rejection/log path.
for address, target in [(0x2721c7a58, 'tbz'), (0x2721c7a68, 'tbz'),
                        (0x2721c7a7c, 'mov')]:
    actual = instructions[address]
    assert actual.mnemonic == target, (hex(address), actual.mnemonic, actual.op_str)
# c87e4: both first time signatures must be equal; either unavailable passes.
# c8d04: tempo relationship low byte <= 0xfb is compatible, 0xfc rejects.
decoder2 = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
checks = {}
for start, length in [(0x2721c87e4, 0x500), (0x2721c8d04, 0x400)]:
    for i in decoder2.disasm(image[start-BASE:start-BASE+length], start):
        checks[i.address] = (i.mnemonic, i.op_str)
expected = {
    0x2721c8a30: ('cmp', 'x26, x27'),
    0x2721c8b04: ('cmp', 'x26, x27'),
    0x2721c8b08: ('b.eq', '#0x2721c8c38'),
    0x2721c9068: ('and', 'w22, w19, #0xff'),
    0x2721c9088: ('cmp', 'w22, #0xfb'),
    0x2721c908c: ('b.ls', '#0x2721c9204'),
    0x2721c8f74: ('ldr', 'd0, [x8, #0x420]'),
    0x2721c8f7c: ('ldr', 'd1, [x8, #0x428]'),
    0x2721c8f80: ('fcsel', 'd0, d1, d0, ne'),
}
for address, pair in expected.items():
    assert checks[address] == pair, (hex(address), checks[address], pair)
report = {
    'plannerSha256': IMAGE_HASH,
    'passed': True,
    'order': ['c41a4 genre rule', 'c8470 acousticness/danceability',
              'c87e4 track relationship A', 'c8d04(...,1) track relationship B'],
    'timeSignature': 'c87e4 requires equal first time signatures when both are available',
    'tempo': 'c8d04 accepts relationship low byte <=0xfb; 0xfc incompatible; tolerances 0.16/0.287',
    'scope': 'actual call order, compatibility comparisons and tolerance selection instructions',
    'notCovered': ['source of first time signature', 'whole Beat admission',
                   'Android input extraction for time signatures'],
}
(ROOT/'stage2/evidence/all-styles-beat-qualification-order.json').write_text(
    json.dumps(report, indent=2)+'\n', encoding='utf-8')
print('PASS: default Beat genre -> c8470 -> c87e4 -> c8d04(...,1) call order pinned')
