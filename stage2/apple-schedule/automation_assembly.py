"""Relocate Tahoe 25G83's continuous automation ramp evaluator."""

import struct


BASE = 0x27ECA7000
START = 0x27ED155D4
END = 0x27ED15790
RETURN_END = 0x27ED15774
# 26.6.2 replaces the two libm sqrt calls with the hardware FSQRT instruction,
# so only log2, pow and exp2 remain as external calls.
RELOCATIONS = {
    START: (0xD503237F, "nop"),
    0x27ED156BC: (0x9400641D, "bl .Lautomation_log2"),
    0x27ED156C8: (0x9400641A, "bl .Lautomation_log2"),
    0x27ED156FC: (0x9400642D, "bl .Lautomation_pow"),
    0x27ED15710: (0x94006428, "bl .Lautomation_pow"),
    0x27ED1575C: (0xD50323FF, "nop"),
    0x27ED15760: (0xCA1E07D0, "nop"),
    0x27ED15764: (0xB6F00050, "nop"),
    0x27ED15768: (0xD4388E20, "nop"),
    0x27ED1576C: (0x140063E9, "b .Lautomation_exp2"),
    0x27ED15788: (0xD65F0FFF, "ret"),
    0x27ED1578C: (0xD4200020, "b .Lautomation_invalid"),
}


def automation_assembly(image):
    body = [
        ".p2align 2",
        ".global am_apple_automation_ramp_value",
        ".type am_apple_automation_ramp_value, %function",
        "am_apple_automation_ramp_value:",
        "  stp x20, x21, [sp, #-32]!",
        "  str x30, [sp, #16]",
        "  str d0, [sp, #24]",
        "  mov x20, x0",
        "  mov x21, x1",
        "  add x0, sp, #24",
        "  bl .Lautomation_original",
        "  ldr x30, [sp, #16]",
        "  ldp x20, x21, [sp], #32",
        "  ret",
        ".Lautomation_original:",
    ]
    for address in range(START, END, 4):
        if address == RETURN_END:
            body.append(".Lautomation_return_end:")
        word, = struct.unpack_from("<I", image, address - BASE)
        expected, instruction = RELOCATIONS.get(address, (word, f".inst 0x{word:08x}"))
        if word != expected:
            raise ValueError(f"Unexpected automation relocation at {address:#x}")
        body.append(f"  {instruction}")
    body.extend([
        ".Lautomation_invalid:",
        "  mov x8, #0x7ff8000000000000",
        "  fmov d9, x8",
        "  b .Lautomation_return_end",
    ])
    for slot, name in enumerate(("log2", "sqrt", "pow", "exp2")):
        body.extend([f".Lautomation_{name}:", f"  ldr x16, [x21, #{8 * slot}]", "  br x16"])
    body.append(".size am_apple_automation_ramp_value, .-am_apple_automation_ramp_value")
    return body
