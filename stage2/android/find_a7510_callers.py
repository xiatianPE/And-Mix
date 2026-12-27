"""Find direct callers of a7510 in the SonicKit image."""
import sys
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'stage2/apple-schedule'))
from automation_assembly import BASE  # noqa: E402
from build import IMAGE_HASH, sha256  # noqa: E402

TARGET = 0x2721a7510
image = (ROOT / 'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes()
assert sha256(image).hexdigest() == IMAGE_HASH
decoder = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
callers = []
for ins in decoder.disasm(image, BASE):
    if ins.mnemonic == 'bl' and ins.op_str == f'#0x{TARGET:x}':
        callers.append(ins.address)
print('callers', [hex(a) for a in callers])
