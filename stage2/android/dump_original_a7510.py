"""Dump the a7510 genre diagnostic/policy function for manual review.

Usage:
    python stage2/android/dump_original_a7510.py
"""
import sys
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'stage2/apple-schedule'))
from automation_assembly import BASE  # noqa: E402
from build import IMAGE_HASH, sha256  # noqa: E402

START = 0x2721a7510
LENGTH = 0x1000
image = (ROOT / 'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes()
assert sha256(image).hexdigest() == IMAGE_HASH
decoder = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
lines = []
for instruction in decoder.disasm(image[START - BASE:START - BASE + LENGTH], START):
    lines.append(f'0x{instruction.address:x}: {instruction.mnemonic:<8} {instruction.op_str}')
out = ROOT / 'stage2/build/a7510.utf8.asm'
out.write_text('\n'.join(lines) + '\n', encoding='utf-8')
print(f'wrote {out} instructions={len(lines)}')
