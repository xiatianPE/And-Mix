"""Relocate the numerical decisions in Tahoe 25G83's duration policy."""

import struct


PLANNER_BASE = 0x27ECA7000
# 25G83 computes the absolute duration delta in a single FABD and then compares
# it against the 2.0-second High-confidence threshold.  The surrounding Swift
# logging grew in 26.6.2 but the decision itself did not change.
DELTA = 0x27ECBE620
CONFIDENCE = 0x27ECBE6C8
FALLBACK = 0x27ECD6898
BLOCKS = {
    DELTA: "08d5e97e",                    # fabd d8, d8, d9
    CONFIDENCE: "0010601e0021601e",       # fmov d0, #2.0; fcmp d8, d0
    FALLBACK: "0110601e0020611e",         # fmov d1, #2.0; fcmp d0, d1
    0x27ECD5BAC: "0010601e0021601e",      # fmov d0, #2.0; fcmp d8, d0
    0x27ECD5C2C: "2021601e",              # fcmp d9, d0
    0x27ECD5CC0: "0010701e0929601e0021691e",  # fmov d0, #-2.0; fadd d9, d8, d0; fcmp d8, d9
}


def duration_assembly(image):
    for address, expected in BLOCKS.items():
        offset = address - PLANNER_BASE
        if image[offset:offset + len(expected) // 2] != bytes.fromhex(expected):
            raise ValueError(f"Unexpected duration policy instructions at {address:#x}")

    def instructions(address, count):
        return [f"  .inst 0x{word:08x}" for word in
                struct.unpack_from(f"<{count}I", image, address - PLANNER_BASE)]

    return [
        ".p2align 2",
        ".global am_apple_duration_complexities",
        ".type am_apple_duration_complexities, %function",
        "am_apple_duration_complexities:",
        "  cbz w0, .Lduration_all",
        "  stp d8, d9, [sp, #-16]!",
        "  fmov d8, d0",
        "  fmov d9, d1",
        *instructions(DELTA, 1),
        *instructions(CONFIDENCE, 2),
        "  ldp d8, d9, [sp], #16",
        "  b.mi .Lduration_all",
        "  mov w0, #1",
        "  ret",
        ".Lduration_all:",
        "  mov w0, #15",
        "  ret",
        ".size am_apple_duration_complexities, .-am_apple_duration_complexities",
        ".p2align 2",
        ".global am_apple_fallback_duration",
        ".type am_apple_fallback_duration, %function",
        "am_apple_fallback_duration:",
        "  cbz w0, .Lfallback_return",
        "  fmov d2, d0",
        "  fmov d0, d1",
        *instructions(FALLBACK, 2),
        "  b.ge .Lfallback_return",
        "  fmov d0, d2",
        ".Lfallback_return:",
        "  ret",
        ".size am_apple_fallback_duration, .-am_apple_fallback_duration",
        ".p2align 2",
        ".global am_apple_fallback_regions",
        ".type am_apple_fallback_regions, %function",
        "am_apple_fallback_regions:",
        "  stp d8, d9, [sp, #-16]!",
        "  fmov d8, d0",
        "  fmov d9, d1",
        *instructions(0x27ECD5BAC, 2),
        "  b.lt .Lregions_no_candidate",
        *instructions(0x27ECD5C2C, 1),
        "  b.lt .Lregions_no_candidate",
        *instructions(0x27ECD5CC0, 3),
        "  b.mi .Lregions_invalid",
        "  stp d9, d8, [x0]",
        "  ldr q0, .Lregions_incoming",
        "  str q0, [x0, #16]",
        "  mov w0, #1",
        "  b .Lregions_return",
        ".Lregions_no_candidate:",
        "  mov w0, #0",
        "  b .Lregions_return",
        ".Lregions_invalid:",
        "  mov w0, #-1",
        ".Lregions_return:",
        "  ldp d8, d9, [sp], #16",
        "  ret",
        ".size am_apple_fallback_regions, .-am_apple_fallback_regions",
        ".p2align 4",
        ".Lregions_incoming:",
        "  .quad 0x0, 0x4000000000000000",
    ]
