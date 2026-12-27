"""Relocate the Tahoe 25G83 finite rate-ramp clock mapper."""

import struct

# Virtual addresses and their offsets in the pinned, SHA-256-checked Mach-O.
CLOCK_BLOCKS = (
    (0x27ECEE7F4, 0x27ECEEA50, 0x477F4),
    (0x27ECEEFF4, 0x27ECEF1F0, 0x47FF4),
    (0x27ECEF6C0, 0x27ECEF6E0, 0x486C0),
    (0x27ECEF6FC, 0x27ECEF720, 0x486FC),
)
CLOCK_CONSTANT = 0x27ED37758
CLOCK_CONSTANT_OFFSET = 0x90758
APPLE_EXP = 0x27ED2E700
APPLE_LOG = 0x27ED2E720


def clock_assembly(image):
    body = []
    for name, target in (("am_apple_map_point", 0x27ECEE8F8),
                         ("am_apple_map_song_point", 0x27ECEE7F4)):
        body.extend([
        ".p2align 2",
        f".global {name}",
        f".type {name}, %function",
        f"{name}:",
        "  sub sp, sp, #32",
        "  stp x20, x28, [sp, #8]",
        "  str x30, [sp, #24]",
        "  str d0, [sp]",
        "  mov x20, x0",
        "  mov x28, x2",
        "  mov x8, x3",
        "  mov x0, sp",
        f"  bl .Lclock_{target:x}",
        "  ldr x30, [sp, #24]",
        "  ldp x20, x28, [sp, #8]",
        "  add sp, sp, #32",
        "  ret",
        f".size {name}, .-{name}",
        ])
    body.extend([
        ".Landroid_log:",
        "  ldr x16, [x28]",
        "  br x16",
        ".Landroid_exp:",
        "  ldr x16, [x28, #8]",
        "  br x16",
    ])
    for first, end, offset in CLOCK_BLOCKS:
        body.append(".p2align 2")
        for addr in range(first, end, 4):
            body.append(f".Lclock_{addr:x}:")
            word, = struct.unpack_from("<I", image, offset + addr - first)
            if word in (0xD503237F, 0xD50323FF):
                operation = "nop"  # ARM64e return-address signing
            elif word == 0xD65F0FFF:
                operation = "ret"
            elif addr in (0x27ECEF044, 0x27ECEF188):
                operation = "nop"  # Replace the ADRP/LDR pair with a local literal load.
            elif addr in (0x27ECEF048, 0x27ECEF18C):
                register = "d4" if addr == 0x27ECEF048 else "d1"
                operation = f"ldr {register}, .Lclock_slope_epsilon"
            elif word & 0x7C000000 == 0x14000000:
                displacement = word & 0x03FFFFFF
                if displacement >= 0x02000000:
                    displacement -= 0x04000000
                target = addr + displacement * 4
                instruction = "bl" if word & 0x80000000 else "b"
                if target == APPLE_EXP:
                    label = ".Landroid_exp"
                elif target == APPLE_LOG:
                    label = ".Landroid_log"
                elif any(start <= target < stop for start, stop, _ in CLOCK_BLOCKS):
                    label = f".Lclock_{target:x}"
                else:
                    raise ValueError(f"Unexpected clock branch {addr:#x} to {target:#x}")
                operation = f"{instruction} {label}"
            else:
                operation = f".inst 0x{word:08x}"
            body.append(f"  {operation}")
    bits, = struct.unpack_from("<Q", image, CLOCK_CONSTANT_OFFSET)
    body.extend([".p2align 3", ".Lclock_slope_epsilon:", f"  .quad 0x{bits:016x}"])
    return body
