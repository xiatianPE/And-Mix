"""Dump a function from the macOS SonicKit image for call-target review."""
import sys
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'stage2/apple-schedule'))
from automation_assembly import BASE  # noqa: E402
from build import IMAGE_HASH, sha256  # noqa: E402


def dump(start, length, name):
    image = (ROOT / 'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes()
    assert sha256(image).hexdigest() == IMAGE_HASH
    decoder = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    lines = [f'0x{i.address:x}: {i.mnemonic:<8} {i.op_str}'
             for i in decoder.disasm(image[start - BASE:start - BASE + length], start)]
    out = ROOT / f'stage2/build/{name}.utf8.asm'
    out.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    targets = sorted({line.split('#')[1].split()[0].rstrip(',')
                      for line in lines if ' bl ' in line and '#' in line})
    print(f'{name}: {len(lines)} instructions -> {out} calls={targets}')


if __name__ == '__main__':
    dump(0x2721c41a4, 0x600, 'c41a4')
