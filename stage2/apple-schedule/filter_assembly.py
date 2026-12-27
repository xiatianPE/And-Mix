"""Relocate the Tahoe 25G83 CoreAudio float32 filter kernel."""

import hashlib
import struct


START = 0x195DC
END = 0x198A0
RELOCATIONS = {
    0x19844: (0xB00007C8, "nop"),
    0x19848: (0xFD444D01, "ldr d1, .Lfilter_min_state"),
    0x19850: (0xB00007C8, "nop"),
    0x19854: (0xFD445102, "ldr d2, .Lfilter_max_state"),
}


def arm64e_image(path):
    image = path.read_bytes()
    if hashlib.sha256(image).hexdigest() != "306a6c57365101637fbd38f20bfa9dd19230027a3ea919cbc0c9017ae02d88f3":
        raise ValueError("Expected the Tahoe 25G83 CoreAudio.component executable")
    count, = struct.unpack_from(">I", image, 4)
    for index in range(count):
        cpu, subtype, offset, size, _ = struct.unpack_from(">5I", image, 8 + 20 * index)
        if cpu == 0x0100000C and subtype & 0xFFFFFF == 2:
            return image[offset:offset + size]
    raise ValueError("Missing ARM64e slice")


def filter_assembly(image):
    lines = [".text", ".p2align 2", ".global am_apple_style8_filter_process",
             ".protected am_apple_style8_filter_process",
             ".type am_apple_style8_filter_process, %function", "am_apple_style8_filter_process:"]
    for address in range(START, END, 4):
        word, = struct.unpack_from("<I", image, address)
        expected, instruction = RELOCATIONS.get(address, (word, f".inst 0x{word:08x}"))
        if word != expected:
            raise ValueError(f"Unexpected filter relocation at {address:#x}")
        lines.append(f"  {instruction}")
    lines.append(".size am_apple_style8_filter_process, .-am_apple_style8_filter_process")
    lines.append(".p2align 3")
    for label, address in (("min", 0x112898), ("max", 0x1128A0)):
        value, = struct.unpack_from("<Q", image, address)
        lines.extend([f".Lfilter_{label}_state:", f"  .quad 0x{value:016x}"])
    return "\n".join(lines) + "\n"
