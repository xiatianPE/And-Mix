"""Verify the pinned Tahoe graph and the Style 8 effect table used by Android."""

import argparse
from hashlib import sha256
from pathlib import Path
import re
import struct

from fallback_style import emit_style8_effects, read_styles


def verify(graph_path, styles_path, generated_path):
    graph = graph_path.read_bytes()
    if sha256(graph).hexdigest() != "8326e890fd6905a0fba94176ed57ae200fe38c206dbac1c07d8355c278dafd2a":
        raise ValueError("Expected Tahoe 25A354 DSPGraph.dspg")
    text = graph.decode()
    lines = {line.rstrip() for line in text.splitlines()}
    wires = set(re.findall(r"^wire \( (\w+) \d+ \) \( (\w+) \d+ \) audioFormat$", text, re.M))
    dry = ("Input", "Gain1", "AUFilter", "AUHipass1", "AULowpass1", "Gain3", "Mixer", "Output")
    alternatives = {target for source, target in wires if source == "Input"}
    if alternatives != {"Gain1"} or set(zip(dry, dry[1:])) - wires:
        raise ValueError("Unexpected dry graph route")
    for param, default, unit in (("HP1f", 10, "AUHipass1"), ("LP1f", 22000, "AULowpass1"),
                                 ("HP1r", 0, "AUHipass1"), ("LP1r", 0, "AULowpass1")):
        index = 0 if param.endswith("f") else 1
        if f"param {param} {default} in" not in text or f"wireGraphParam {param} ({unit} {index} 0)" not in text:
            raise ValueError(f"Unexpected mapping for {param}")
    for unit in ("AUFilter", "AUHipass1", "AULowpass1"):
        if f"wireProperty (BypassProperty ui32 output) ({unit} 21 global)" not in text:
            raise ValueError(f"Unexpected bypass mapping for {unit}")
    for line in ("param bypa 1 in", "box BypassProperty property_cast 0 0",
                 "wireGraphParam bypa (BypassProperty 0 input)",
                 "param Ga3g 1 in", "param Ga4g 0 in", "param Fcg1 0 in"):
        if line not in lines:
            raise ValueError(f"Missing graph default: {line}")
    styles = read_styles(styles_path)
    incoming = {effect["name"]: effect["automations"][0]
                for effect in styles[8]["instructions"]["incoming"]}
    for name, start, end, curve in (("AUHipass", 20000, 10, "ease-out-2"),
                                    ("AULowpass", 1200, 20000, "ease-in-4")):
        effect = incoming[name]
        if (effect["startValue"]["default"], effect["endValue"]["default"],
                effect["interpolation"]) != (start, end, curve):
            raise ValueError(f"Unexpected Style 8 automation: {name}")
    if emit_style8_effects(styles) != generated_path.read_text(encoding="utf-8"):
        raise ValueError("Generated effect table differs from the pinned Style 8 resource")
    print("PASS: Tahoe dry path, filter bindings, bypass/defaults and generated Style 8 effect table")


def verify_bypass_cast(path):
    from unicorn.arm64_const import (
        UC_ARM64_REG_S0, UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2,
        UC_ARM64_REG_X3, UC_ARM64_REG_X4, UC_ARM64_REG_X5,
    )
    from verify_boundaries import ARRAY, PAGE, execute, machine

    image = path.read_bytes()
    if sha256(image).hexdigest() != "2dc709819b3c9147faa7597b00d18b6be87e27444e1938a2f3e50caf67c7f7a0":
        raise ValueError("Expected the extracted Tahoe 25A354 AudioToolboxCore image")
    segments = []
    command = 32
    for _ in range(struct.unpack_from("<I", image, 16)[0]):
        kind, size = struct.unpack_from("<II", image, command)
        if kind == 0x19:  # LC_SEGMENT_64
            start, _, offset, length = struct.unpack_from("<QQQQ", image, command + 24)
            segments.append((start, start + length, offset))
        command += size

    def read_image(address, length):
        for start, end, offset in segments:
            if start <= address and address + length <= end:
                position = offset + address - start
                return image[position:position + length]
        raise ValueError(f"Unmapped AudioToolboxCore address {address:#x}")

    # Registration, wire attachment and the property tap executed before AUBox processing.
    for caller, callee in ((0x1831C485C, 0x1831C5040), (0x1832D8768, 0x183243088),
                           (0x1831F8818, 0x18322E3FC), (0x183117604, 0x183117E9C)):
        instruction, = struct.unpack("<I", read_image(caller, 4))
        offset = (instruction & 0x03ffffff) ^ 0x02000000
        if instruction >> 26 != 0b100101 or caller + 4 * (offset - 0x02000000) != callee:
            raise ValueError(f"Unexpected call at {caller:#x}")
    for slot, target in ((0x1EE7984A0, 0x183117450),
                         (0x1EE7AB458, 0x183237BA8),
                         (0x1EE7AB4F8, 0x183236ED0)):
        pointer, = struct.unpack("<Q", read_image(slot, 8))
        if pointer >> 63 != 1 or (pointer & 0xffffffff) + 0x180000000 != target:
            raise ValueError(f"Unexpected graph endpoint at {slot:#x}")

    cpu = machine()
    for address in (0x182FD4000, 0x183117000, 0x183118000, 0x183119000, 0x1EE798000):
        cpu.mem_map(address, PAGE)
        cpu.mem_write(address, read_image(address, PAGE))
    # Model the process canary and relocate the two authenticated ui32 visitors.
    cpu.mem_map(0x1E6B21000, PAGE)
    cpu.mem_write(0x1E6B211E8, struct.pack("<Q", ARRAY + 0x380))
    for address, target in ((0x1EE7987C0, 0x183118D34), (0x1EE7987C8, 0x183118D28)):
        pointer, = struct.unpack("<Q", cpu.mem_read(address, 8))
        if (pointer & 0xffffffff) + 0x180000000 != target:
            raise ValueError(f"Unexpected ui32 visitor at {address:#x}")
        cpu.mem_write(address, struct.pack("<Q", target))
    for address in (0x183117450, 0x183117A50, 0x183117E9C, 0x1831195BC):
        cpu.mem_write(address, struct.pack("<I", 0xD503201F))  # nop (PAC)
    for address in (0x183117650, 0x183117E2C, 0x1831181EC, 0x183119618):
        cpu.mem_write(address, struct.pack("<I", 0xD65F03C0))  # ret (PAC)
    cpu.mem_write(0x183117CC4, struct.pack("<I", 0xD63F0120))  # blr x9

    # State produced by the property_cast registration: parameter input, property output, identity.
    cpu.mem_write(ARRAY + 0x308, struct.pack("<III", 0, 1, 8))
    cpu.mem_write(ARRAY + 0x338, struct.pack("<Q", 1))
    size_address = ARRAY + 0x400
    result_address = ARRAY + 0x408
    for value, expected in ((1.0, 1), (0.0, 0), (0.75, 0), (1.75, 1), (2.0, 2), (0.0, 0), (1.0, 1)):
        value_bits, = struct.unpack("<I", struct.pack("<f", value))
        execute(cpu, 0x1831195BC, {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X1: 0,
                                  UC_ARM64_REG_X2: 1, UC_ARM64_REG_X3: 0,
                                  UC_ARM64_REG_S0: value_bits})
        cpu.mem_write(size_address, struct.pack("<III", 4, 0, 0xffffffff))
        execute(cpu, 0x183117450, {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X1: 0x75693332,
                                  UC_ARM64_REG_X2: 2, UC_ARM64_REG_X3: 0,
                                  UC_ARM64_REG_X4: size_address, UC_ARM64_REG_X5: result_address})
        result = struct.unpack("<III", cpu.mem_read(size_address, 12))
        if cpu.reg_read(UC_ARM64_REG_X0) != 0 or result != (4, 0, expected):
            raise ValueError(f"Unexpected property_cast result for {value}")
    print("PASS: Tahoe property_cast converts float parameters to four-byte ui32 bypass values")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("graph", type=Path)
    parser.add_argument("styles", type=Path)
    parser.add_argument("generated_effects", type=Path)
    parser.add_argument("--audio-toolbox-core", type=Path)
    args = parser.parse_args()
    try:
        verify(args.graph, args.styles, args.generated_effects)
        if args.audio_toolbox_core is not None:
            verify_bypass_cast(args.audio_toolbox_core)
    except (OSError, ValueError) as error:
        parser.error(str(error))
