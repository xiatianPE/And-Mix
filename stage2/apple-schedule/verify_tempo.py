"""Compare Android tempo relationships with the original Tahoe routine."""

import argparse
from math import exp, log, nextafter, inf
from pathlib import Path
from random import Random
import struct

from elftools.elf.elffile import ELFFile
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import (
    UC_ARM64_REG_D0, UC_ARM64_REG_D1, UC_ARM64_REG_D2, UC_ARM64_REG_D3, UC_ARM64_REG_D4,
    UC_ARM64_REG_D5, UC_ARM64_REG_D6, UC_ARM64_REG_D7, UC_ARM64_REG_D8,
    UC_ARM64_REG_D9, UC_ARM64_REG_D10, UC_ARM64_REG_D11, UC_ARM64_REG_D13, UC_ARM64_REG_D14,
    UC_ARM64_REG_PC,
    UC_ARM64_REG_SP, UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X3,
    UC_ARM64_REG_X8, UC_ARM64_REG_X19, UC_ARM64_REG_X20,
    UC_ARM64_REG_X21, UC_ARM64_REG_X22, UC_ARM64_REG_X23, UC_ARM64_REG_X24,
    UC_ARM64_REG_X25, UC_ARM64_REG_X26, UC_ARM64_REG_X28, UC_ARM64_REG_X4, UC_ARM64_REG_X5,
    UC_ARM64_REG_X6,
)

from automation_assembly import BASE
from build import IMAGE_HASH, sha256
from verify_boundaries import ARRAY, ELF_BASE, PAGE, STACK, STOP, execute, machine, load_symbol


ENTRY = 0x27219F0E8
TAG_PAGE = 0x29A900000
LOG_CALLBACK = ARRAY + 0x800


def bits(value):
    return struct.unpack("<Q", struct.pack("<d", value))[0]


def emulate_log(cpu):
    operand = struct.unpack("<d", struct.pack("<Q", cpu.reg_read(UC_ARM64_REG_D0)))[0]
    cpu.reg_write(UC_ARM64_REG_D0, bits(log(operand)))


def original(image):
    if sha256(image).hexdigest() != IMAGE_HASH:
        raise ValueError("Expected Tahoe 25A354")
    cpu = machine()
    page = ENTRY & -PAGE
    code = bytearray(image[page - BASE:page - BASE + PAGE])
    for address in (0x27219F0E8, 0x27219F3F8):
        struct.pack_into("<I", code, address - page, 0xD503201F)
    for address in (0x27219F1BC, 0x27219F6F8):
        struct.pack_into("<I", code, address - page, 0xD65F03C0)
    cpu.mem_map(page, PAGE)
    cpu.mem_write(page, bytes(code))
    cpu.mem_map(TAG_PAGE, PAGE)
    cpu.mem_write(TAG_PAGE + 0x38, bytes((0, 1, 2)))

    allocations = {
        0x27219F430: (0x27219F448, ARRAY),
        0x27219F508: (0x27219F520, ARRAY + 0x100),
        0x27219F5BC: (0x27219F5D4, ARRAY + 0x200),
    }
    log_calls = {0x27219F16C, 0x27219F184, 0x27219F5F4, 0x27219F618}
    releases = {0x27219F5B0, 0x27219F678, 0x27219F6D0}

    def runtime(cpu, address, _size, _user):
        if address in allocations:
            continuation, target = allocations[address]
            cpu.mem_write(target + 0x10, struct.pack("<2Q", 0, 6))
            cpu.mem_write(cpu.reg_read(UC_ARM64_REG_SP) + 0x18, struct.pack("<Q", target))
            cpu.reg_write(UC_ARM64_REG_PC, continuation)
        elif address in log_calls:
            emulate_log(cpu)
            cpu.reg_write(UC_ARM64_REG_PC, address + 4)
        elif address in releases:
            cpu.reg_write(UC_ARM64_REG_PC, address + 4)

    cpu.hook_add(UC_HOOK_CODE, runtime)
    return cpu


def cases():
    for threshold in (0.16, 0.287):
        for sign in (-1, 1):
            edge = 120 * exp(sign * threshold)
            yield from ((120, value) for value in (nextafter(edge, 0), edge, nextafter(edge, inf)))
    yield from ((120, follow) for follow in (60, 120, 240, 120 * 2 ** 0.5))
    random = Random(25354)
    for _ in range(180):
        yield random.uniform(30, 300), random.uniform(30, 300)


def verify(image, library):
    apple = original(image)
    android = machine()
    address = load_symbol(android, library, "am_apple_tempo_relationship")
    android.mem_write(LOG_CALLBACK, struct.pack("<I", 0xD65F03C0))
    android.hook_add(UC_HOOK_CODE, lambda cpu, *_: emulate_log(cpu),
                     begin=LOG_CALLBACK, end=LOG_CALLBACK)
    count = 0
    for lead, follow in cases():
        for lead_period in (0, 1):
            for follow_period in (0, 1):
                for expanded in (0, 1):
                    a = bits(60 / lead if lead_period else lead)
                    b = bits(60 / follow if follow_period else follow)
                    execute(apple, ENTRY, {UC_ARM64_REG_X0: a, UC_ARM64_REG_X1: lead_period,
                                           UC_ARM64_REG_X2: b, UC_ARM64_REG_X3: follow_period,
                                           UC_ARM64_REG_D0: bits(0.287 if expanded else 0.16)})
                    execute(android, address, {UC_ARM64_REG_D0: a, UC_ARM64_REG_D1: b,
                                               UC_ARM64_REG_D2: 0, UC_ARM64_REG_X0: lead_period,
                                               UC_ARM64_REG_X1: follow_period, UC_ARM64_REG_X2: expanded,
                                               UC_ARM64_REG_X3: LOG_CALLBACK})
                    expected = apple.reg_read(UC_ARM64_REG_X0) & 0xFF
                    actual = android.reg_read(UC_ARM64_REG_X0)
                    if actual != expected:
                        raise AssertionError((lead, follow, lead_period, follow_period, expanded,
                                              expected, actual))
                    count += 1
    print(f"PASS: {count} tempo relationships match Tahoe's ARM64 result")


def verify_nearest_multiplier(image, library):
    apple = original(image)
    android = machine()
    address = load_symbol(android, library, "am_apple_nearest_tempo_multiplier")
    android.mem_write(LOG_CALLBACK, struct.pack("<I", 0xD65F03C0))
    android.hook_add(UC_HOOK_CODE, lambda cpu, *_: emulate_log(cpu),
                     begin=LOG_CALLBACK, end=LOG_CALLBACK)
    count = 0
    for lead, follow in cases():
        execute(apple, 0x27219F3F8, {UC_ARM64_REG_X0: bits(lead), UC_ARM64_REG_X1: 0,
                                    UC_ARM64_REG_X2: bits(follow), UC_ARM64_REG_X3: 0})
        execute(android, address, {UC_ARM64_REG_D0: bits(lead), UC_ARM64_REG_D1: bits(follow),
                                   UC_ARM64_REG_X0: LOG_CALLBACK})
        expected = apple.reg_read(UC_ARM64_REG_X0)
        actual = android.reg_read(UC_ARM64_REG_X0)
        if actual != expected:
            raise AssertionError((lead, follow, expected, actual))
        count += 1
    print(f"PASS: {count} nearest tempo multipliers match Tahoe's ARM64 result")


def verify_candidate_bpm(image, library):
    apple = machine()
    page = 0x2721B8000
    apple.mem_map(page, PAGE)
    apple.mem_write(page, image[page - BASE:page - BASE + PAGE])
    for exit_address in (0x2721B8320, 0x2721B8340):
        apple.hook_add(UC_HOOK_CODE, lambda cpu, *_: cpu.reg_write(UC_ARM64_REG_PC, STOP),
                       begin=exit_address, end=exit_address)
    android = machine()
    calculate = load_symbol(android, library, "am_apple_candidate_mean_bpm")
    random = Random(25)
    for _ in range(200):
        spans = []
        result = bits(0.0)
        for _ in range(random.randint(1, 24)):
            first = random.uniform(0, 300)
            last = first + random.uniform(0.1, 8)
            intervals = random.randint(1, 24)
            spans.append(struct.pack("<ddq", first, last, intervals))
            execute(apple, 0x2721B8308, {
                UC_ARM64_REG_D8: result, UC_ARM64_REG_D9: bits(first),
                UC_ARM64_REG_D10: bits(last), UC_ARM64_REG_X8: intervals,
                UC_ARM64_REG_X28: bits(60.0),
            })
            result = apple.reg_read(UC_ARM64_REG_D8)
        execute(apple, 0x2721B8338, {UC_ARM64_REG_D8: result, UC_ARM64_REG_X8: len(spans)})
        android.mem_write(ARRAY, b"".join(spans))
        output = ARRAY + PAGE
        execute(android, calculate, {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X1: len(spans),
                                     UC_ARM64_REG_X2: output})
        expected = struct.pack("<Q", apple.reg_read(UC_ARM64_REG_D0))
        if android.reg_read(UC_ARM64_REG_X0) != 1 or android.mem_read(output, 8) != expected:
            raise AssertionError("Candidate BPM does not match Tahoe")
    print("PASS: 200 candidate mean BPM values match Tahoe bit for bit")


def verify_segment_bpm(image, library):
    entry = 0x27219E7D8
    page = entry & -PAGE
    apple = machine()
    apple.mem_map(page, PAGE)
    apple.mem_write(page, image[page - BASE:page - BASE + PAGE])
    android = machine()
    calculate = load_symbol(android, library, "am_apple_segment_bpm")
    random = Random(25)
    cases = [(240.0, 481), (240.0, 483)]
    for _ in range(500):
        intervals = random.randint(1, 1 << 54)
        bpm = random.uniform(20.0, 400.0)
        cases.append((60.0 * intervals / bpm, intervals))
    for elapsed, intervals in cases:
        execute(apple, entry, {UC_ARM64_REG_D8: bits(elapsed), UC_ARM64_REG_X19: intervals})
        twice_bpm = struct.unpack("<d", struct.pack("<Q", apple.reg_read(UC_ARM64_REG_D0)))[0]
        execute(android, calculate, {
            UC_ARM64_REG_D0: bits(elapsed), UC_ARM64_REG_X0: intervals, UC_ARM64_REG_X1: ARRAY,
        })
        if android.reg_read(UC_ARM64_REG_X0) != 1 or android.mem_read(ARRAY, 8) != struct.pack("<d", twice_bpm * 0.5):
            raise AssertionError((elapsed, intervals))
    print(f"PASS: {len(cases)} segment BPM values match Tahoe bit for bit")


def verify_candidate_tempo_lookup(image, library):
    entry = 0x27219E008
    match = 0x27219E050
    skip = 0x27219E024
    page = entry & -PAGE
    apple = machine()
    apple.mem_map(page, PAGE)
    apple.mem_write(page, image[page - BASE:page - BASE + PAGE])
    def finish_lookup(cpu, pc, *_):
        cpu.reg_write(UC_ARM64_REG_X0, int(pc == match))
        cpu.reg_write(UC_ARM64_REG_PC, STOP)

    for address in (match, skip):
        apple.hook_add(UC_HOOK_CODE, finish_lookup, begin=address, end=address)
    android = machine()
    lookup = load_symbol(android, library, "am_apple_tempo_at_candidate_start")
    cases = 0
    for spans in ((), ((0, 5),), ((0, 5), (5, 9)), ((0, 7), (3, 9)), ((2, 5), (7, 9))):
        android.mem_write(ARRAY + 0x100, b"".join(
            struct.pack("<qqdi4x", start, end, 120.0 + index, 0)
            for index, (start, end) in enumerate(spans)
        ))
        for beat in range(-2, 12):
            expected = 0
            for index, (start, end) in enumerate(spans):
                execute(apple, entry, {
                    UC_ARM64_REG_X0: end, UC_ARM64_REG_X23: start,
                    UC_ARM64_REG_X21: beat & 0xffffffffffffffff,
                })
                if apple.reg_read(UC_ARM64_REG_X0):
                    expected = ARRAY + 0x100 + index * 32 + 16
                    break
            android.mem_write(ARRAY, struct.pack("<QQq", ARRAY + 0x100, len(spans), beat))
            execute(android, lookup, {UC_ARM64_REG_X0: ARRAY})
            if android.reg_read(UC_ARM64_REG_X0) != expected:
                raise AssertionError((spans, beat))
            cases += 1
    print(f"PASS: {cases} candidate tempo lookups match Tahoe range branches")


def verify_scaled_boundary(image, library):
    apple = machine()
    page = 0x2721B8000
    apple.mem_map(page, PAGE)
    apple.mem_write(page, image[page - BASE:page - BASE + PAGE])
    end_ordinal = 0

    def skip_lookup(cpu, _address, _size, _user):
        cpu.reg_write(UC_ARM64_REG_X0, end_ordinal)
        cpu.reg_write(UC_ARM64_REG_PC, 0x2721B8464)

    apple.hook_add(UC_HOOK_CODE, skip_lookup, begin=0x2721B8434, end=0x2721B8434)
    for address in (0x2721B846C, 0x2721B88E4):
        apple.hook_add(UC_HOOK_CODE, lambda cpu, *_: cpu.reg_write(UC_ARM64_REG_PC, STOP),
                       begin=address, end=address)
    # The witness call returns the last original incoming beat ordinal.
    def halve_lookup(cpu, _address, _size, _user):
        cpu.reg_write(UC_ARM64_REG_X0, end_ordinal)
        cpu.reg_write(UC_ARM64_REG_PC, 0x2721B88DC)

    apple.hook_add(UC_HOOK_CODE, halve_lookup, begin=0x2721B88B0, end=0x2721B88B0)
    apple.hook_add(UC_HOOK_CODE, lambda cpu, *_: cpu.reg_write(UC_ARM64_REG_PC, 0x2721B88AC),
                   begin=0x2721B88A8, end=0x2721B88A8)
    android = machine()
    calculate = load_symbol(android, library, "am_apple_scaled_incoming_boundary")
    random = Random(25354)
    for test in range(300):
        end_ordinal = random.randrange(200, 800)
        span = random.randrange(200)
        available = random.randrange(250)
        tag = (0, 2)[test % 2]
        if tag == 0:
            execute(apple, 0x2721B841C, {UC_ARM64_REG_X0: span, UC_ARM64_REG_X23: available})
            target = apple.reg_read(UC_ARM64_REG_X26)
        else:
            execute(apple, 0x2721B88A4, {UC_ARM64_REG_X20: span})
            target = apple.reg_read(UC_ARM64_REG_X24)
        ordinal = target if test % 3 < 2 else target + 1
        android.mem_write(ARRAY, struct.pack("<4Q", target + 2, ordinal, ordinal, target + 3))
        output = ARRAY + PAGE
        sentinel = struct.pack("<Q", 99)
        android.mem_write(output, sentinel)
        execute(android, calculate, {
            UC_ARM64_REG_X0: tag, UC_ARM64_REG_X1: end_ordinal, UC_ARM64_REG_X2: span,
            UC_ARM64_REG_X3: available, UC_ARM64_REG_X4: ARRAY, UC_ARM64_REG_X5: 4,
            UC_ARM64_REG_X6: output,
        })
        found = ordinal == target
        if (android.reg_read(UC_ARM64_REG_X0) != found or
                android.mem_read(output, 8) != (struct.pack("<Q", 1) if found else sentinel)):
            raise AssertionError((tag, end_ordinal, span, available, target))
    print("PASS: 300 scaled boundary selections match Tahoe's original target arithmetic")


def verify_rate_ramp_window(image, library):
    apple = machine()
    page = 0x272195000
    apple.mem_map(page, PAGE)
    apple.mem_write(page, image[page - BASE:page - BASE + PAGE])
    apple.hook_add(UC_HOOK_CODE, lambda cpu, *_: cpu.reg_write(UC_ARM64_REG_PC, STOP),
                   begin=0x2721959D8, end=0x2721959D8)
    android = machine()
    entry = load_symbol(android, library, "am_apple_resolve_rate_ramp")
    stack_top = STACK + 0x10000
    arguments = (UC_ARM64_REG_D0, UC_ARM64_REG_D1, UC_ARM64_REG_D2, UC_ARM64_REG_D3,
                 UC_ARM64_REG_D4, UC_ARM64_REG_D5, UC_ARM64_REG_D6, UC_ARM64_REG_D7)
    random = Random(195718)
    for _ in range(350):
        start = random.uniform(0, 700)
        span = random.uniform(0, 40)
        end = start + span
        a, b, c, d = (random.uniform(-2, 2) for _ in range(4))
        first_rate, last_rate = (random.uniform(0.5, 2) for _ in range(2))
        apple.mem_write(stack_top + 0x70, struct.pack("<2d", span, end))
        apple.mem_write(stack_top + 0x98, struct.pack("<2d", c, d))
        execute(apple, 0x272195974, {UC_ARM64_REG_D14: bits(start),
                                   UC_ARM64_REG_D13: bits(a), UC_ARM64_REG_D8: bits(b)})
        expected = struct.pack("<2Q", apple.reg_read(UC_ARM64_REG_D8),
                               apple.reg_read(UC_ARM64_REG_D9))
        android.mem_write(stack_top, struct.pack("<d", last_rate))
        registers = dict(zip(arguments, map(bits, (start, end, span, a, b, c, d, first_rate))))
        execute(android, entry, {**registers, UC_ARM64_REG_X0: ARRAY})
        if (android.reg_read(UC_ARM64_REG_X0) != 1
                or android.mem_read(ARRAY, 33) != struct.pack("<2d", first_rate, last_rate)
                + expected + b"\x80"):
            raise AssertionError("Tahoe rate ramp endpoint mismatch")
    print("PASS: 350 rate-ramp windows match Tahoe bit for bit")


def verify_beat_matched_rates(image, library):
    apple = machine()
    for page in (0x272194000, 0x2721FB000, 0x27221B000):
        apple.mem_map(page, PAGE)
        apple.mem_write(page, image[page - BASE:page - BASE + PAGE])
    for address in (0x272194D80, 0x272194ED4, 0x272194C48, 0x272194CA4):
        apple.hook_add(UC_HOOK_CODE, lambda cpu, *_: cpu.reg_write(UC_ARM64_REG_PC, STOP),
                       begin=address, end=address)
    apple.mem_write(0x2721FB4EC, struct.pack("<I", 0xD503201F))
    apple.mem_write(0x2721FB6A4, struct.pack("<I", 0xD65F03C0))
    incoming_start = 0.0

    def resolved_region(cpu, _address, _size, _user):
        cpu.mem_write(cpu.reg_read(UC_ARM64_REG_X8), struct.pack("<d", incoming_start))
        cpu.reg_write(UC_ARM64_REG_PC, 0x272194D6C)

    apple.hook_add(UC_HOOK_CODE, resolved_region, begin=0x272194D68, end=0x272194D68)
    android = machine()
    entry = load_symbol(android, library, "am_apple_beat_matched_rates")
    # Resolve the internal dynamic call as Android's ELF loader does.
    with library.open("rb") as stream:
        elf = ELFFile(stream)
        relocations = elf.get_section_by_name(".rela.plt")
        symbols = elf.get_section(relocations["sh_link"])
        for relocation in relocations.iter_relocations():
            symbol = symbols.get_symbol(relocation["r_info_sym"])
            if symbol.name == "am_apple_automation_ramp_value":
                android.mem_write(ELF_BASE + relocation["r_offset"],
                                  struct.pack("<Q", ELF_BASE + symbol["st_value"]))
    random = Random(0x194CB8)
    for index in range(300):
        lead_start, incoming_start = (random.uniform(3, 200) for _ in range(2))
        lead_end = lead_start + random.uniform(0.2, 20)
        incoming_end = incoming_start + random.uniform(0.2, 20)
        lead_count, follow_count = (random.randint(1, 96) for _ in range(2))
        tag = index % 3
        apple.mem_write(ARRAY + 0xA9, bytes((tag,)))
        execute(apple, 0x272194EB4, {
            UC_ARM64_REG_X19: ARRAY, UC_ARM64_REG_X20: follow_count, UC_ARM64_REG_X21: lead_count,
        })
        ratio = apple.reg_read(UC_ARM64_REG_D0)
        execute(apple, 0x272194CA0, {
            UC_ARM64_REG_D0: ratio, UC_ARM64_REG_D8: bits(incoming_end - incoming_start),
        })
        adjusted_bits = apple.reg_read(UC_ARM64_REG_D0)
        adjusted = struct.unpack("<d", struct.pack("<Q", adjusted_bits))[0]
        execute(apple, 0x272194C30, {
            UC_ARM64_REG_D8: bits(lead_end - lead_start), UC_ARM64_REG_D0: adjusted_bits,
        })
        lead_rate = apple.reg_read(UC_ARM64_REG_D0)
        execute(apple, 0x272194D24, {
            UC_ARM64_REG_D0: bits(incoming_end), UC_ARM64_REG_D8: adjusted_bits,
            UC_ARM64_REG_D9: bits(lead_start), UC_ARM64_REG_D10: bits(lead_end),
            UC_ARM64_REG_D11: bits(incoming_start - adjusted),
        })
        follow_rate = apple.reg_read(UC_ARM64_REG_D0)
        execute(android, entry, {
            UC_ARM64_REG_D0: bits(lead_start), UC_ARM64_REG_D1: bits(lead_end),
            UC_ARM64_REG_D2: bits(incoming_start), UC_ARM64_REG_D3: bits(incoming_end),
            UC_ARM64_REG_X0: lead_count, UC_ARM64_REG_X1: follow_count,
            UC_ARM64_REG_X2: tag, UC_ARM64_REG_X3: ARRAY,
        })
        if (android.reg_read(UC_ARM64_REG_X0) != 1
                or android.mem_read(ARRAY, 32) != struct.pack("<4Q", bits(1.0), lead_rate,
                                                             follow_rate, bits(1.0))):
            raise AssertionError("Tahoe beat-matched rates differ")
    print("PASS: 300 beat-matched rate sets match Tahoe bit for bit")


def verify_candidate_bars(image, library):
    apple = machine()
    for page in (0x2721BA000, 0x2721BB000):
        apple.mem_map(page, PAGE)
        apple.mem_write(page, image[page - BASE:page - BASE + PAGE])
    completions = {
        0x2721BA9B0: 0, 0x2721BAA9C: 1,
        0x2721BB2BC: 0, 0x2721BB348: 0, 0x2721BB404: 1,
    }

    def stop(cpu, address, _size, _user):
        if address in completions:
            cpu.reg_write(UC_ARM64_REG_X1, completions[address])
            cpu.reg_write(UC_ARM64_REG_PC, STOP)

    apple.hook_add(UC_HOOK_CODE, stop)
    android = machine()
    entry = load_symbol(android, library, "am_apple_candidate_bars")
    random = Random(0x1BA7CC)
    for index in range(360):
        incoming = random.randrange(0, 96)
        tag = index % 3
        outgoing = (incoming // 2, incoming, incoming * 2)[tag]
        if index % 2:
            outgoing = random.randrange(0, 96)
        apple.mem_write(ARRAY + 0xA9, bytes((tag,)))
        execute(apple, 0x2721BA83C, {
            UC_ARM64_REG_X19: outgoing, UC_ARM64_REG_X21: incoming, UC_ARM64_REG_X22: ARRAY,
        })
        has_ratio = apple.reg_read(UC_ARM64_REG_X1)
        ratio = apple.reg_read(UC_ARM64_REG_X0) if has_ratio else 0
        scaled = apple.reg_read(UC_ARM64_REG_X24)
        execute(apple, 0x2721BB2B8, {UC_ARM64_REG_X0: outgoing,
                                     UC_ARM64_REG_X1: int(outgoing != scaled)})
        compatible = apple.reg_read(UC_ARM64_REG_X1)
        execute(android, entry, {UC_ARM64_REG_X0: outgoing, UC_ARM64_REG_X1: incoming,
                                  UC_ARM64_REG_X2: tag})
        if (android.reg_read(UC_ARM64_REG_X0) != ratio or
                android.reg_read(UC_ARM64_REG_X1) != has_ratio | (compatible << 32)):
            raise AssertionError((outgoing, incoming, tag))
    print("PASS: 360 bar compatibility results match Tahoe bit for bit")


def verify_candidate_score(image, library):
    apple = machine()
    for page in (0x2721B2000, 0x27221E000):
        apple.mem_map(page, PAGE)
        apple.mem_write(page, image[page - BASE:page - BASE + PAGE])
    for address in (0x2721B2864, 0x2721B2898):
        apple.mem_write(address, struct.pack("<I", 0xD503201F))
    apple.mem_write(0x2721B28BC, struct.pack("<I", 0xD65F03C0))
    android = machine()
    calculate = load_symbol(android, library, "am_apple_candidate_score")
    random = Random(0x1B2864)
    for index in range(350):
        factors = [random.uniform(0.1, 2) for _ in range(index % 7)]
        if index % 3 == 0:
            factors.append(0.0)
        if index % 11 == 0:
            factors.append(-1.0)
        overlap = random.uniform(0, 20)
        weight = (1.0, 2.0, 10.0, 15.0)[index % 4]
        packed = struct.pack(f"<{len(factors)}d", *factors)
        if factors:
            apple.mem_write(ARRAY + 0x20, packed)
            android.mem_write(ARRAY, packed)
        apple.mem_write(ARRAY + 0x10, struct.pack("<Q", len(factors)))
        args = {UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_D0: bits(overlap),
                UC_ARM64_REG_D1: bits(weight)}
        execute(apple, 0x2721B2864, args)
        execute(android, calculate, {**args, UC_ARM64_REG_X1: len(factors)})
        if android.reg_read(UC_ARM64_REG_D0) != apple.reg_read(UC_ARM64_REG_D0):
            raise AssertionError((overlap, weight, factors))
    print("PASS: 350 candidate scores match Tahoe bit for bit")


def verify_style8_score(image, library):
    apple = machine()
    for page in (0x2721B2000, 0x2721B9000, 0x27221B000, 0x27221E000):
        apple.mem_map(page, PAGE)
        apple.mem_write(page, image[page - BASE:page - BASE + PAGE])
    for address in (0x2721B2864, 0x2721B2898):
        apple.mem_write(address, struct.pack("<I", 0xD503201F))
    for address in (0x2721B28BC, 0x2721B9868):
        apple.mem_write(address, struct.pack("<I", 0xD65F03C0))

    results = {}

    def supply_inputs(cpu, address, _size, _user):
        if address == 0x2721B9818:
            cpu.reg_write(UC_ARM64_REG_X0, ARRAY)
            cpu.reg_write(UC_ARM64_REG_PC, 0x2721B9850)
        elif address in results:
            first, second = results[address]
            cpu.reg_write(UC_ARM64_REG_X0, first)
            cpu.reg_write(UC_ARM64_REG_X1, second)
            cpu.reg_write(UC_ARM64_REG_PC, address + 4)

    apple.hook_add(UC_HOOK_CODE, supply_inputs, begin=0x2721B9790, end=0x2721B9818)
    android = machine()
    calculate = load_symbol(android, library, "am_apple_style8_score")
    random = Random(0x1B9790)
    for index in range(416):
        speed = index % 256
        if index >= 256:
            speed = (0, 251, 252, 253, 255)[(index - 256) // 32]
        vocals = index % 4
        has_bars = index // 4 % 2
        has_loudness = index // 8 % 2
        overlap = bits(random.uniform(0, 30))
        bars = bits(random.uniform(0.25, 3))
        loudness = bits(random.uniform(0.25, 3))
        results.update({
            0x2721B97A8: (speed, 0),
            0x2721B97D0: (vocals, 0),
            0x2721B97E8: (bars, 1 - has_bars),
            0x2721B9808: (loudness, 1 - has_loudness),
        })
        execute(apple, 0x2721B9790, {})
        execute(apple, 0x2721B2864, {UC_ARM64_REG_X0: ARRAY,
                                    UC_ARM64_REG_D0: overlap, UC_ARM64_REG_D1: bits(10.0)})
        execute(android, calculate, {
            UC_ARM64_REG_X0: speed, UC_ARM64_REG_X1: vocals,
            UC_ARM64_REG_X2: bars, UC_ARM64_REG_X3: has_bars,
            UC_ARM64_REG_X4: has_loudness, UC_ARM64_REG_D0: overlap,
            UC_ARM64_REG_D1: loudness,
        })
        if android.reg_read(UC_ARM64_REG_D0) != apple.reg_read(UC_ARM64_REG_D0):
            raise AssertionError((index, speed, vocals, has_bars, has_loudness))
    print("PASS: 416 style 8 scores match Tahoe with identical helper outputs")


def verify_end_downbeats(image, library):
    apple = machine()
    for page in (0x2721A1000, 0x2721B4000, 0x2721B5000, 0x2721B7000):
        apple.mem_map(page, PAGE)
        apple.mem_write(page, image[page - BASE:page - BASE + PAGE])
    for address in (0x2721B71CC, 0x2721B7298):
        apple.mem_write(address, struct.pack("<I", 0xD65F03C0))
    for address, result in ((0x2721A1A2C, 0), (0x2721A1A80, 1),
                            (0x2721B4DF0, 0), (0x2721B4DF8, 1),
                            (0x2721B504C, 0), (0x2721B5054, 1),
                            (0x2721B5228, 0), (0x2721B5354, 1)):
        apple.mem_write(address, struct.pack("<2I", 0x52800000 | result << 5, 0xD65F03C0))

    def accepted(address, registers):
        execute(apple, address, registers)
        return apple.reg_read(UC_ARM64_REG_X0)

    android_machines = (machine(), machine())
    entries = [load_symbol(cpu, library, f"am_apple_{direction}_end_downbeats")
               for cpu, direction in zip(android_machines, ("outgoing", "incoming"))]
    random = Random(0x2721B4C74)
    source, output, written = (ARRAY + offset for offset in (0x20, 0x500, 0x800))
    for index in range(80):
        phrase = index % 11
        minimum = index % 9
        limit = float(index % 17)
        points = [(bar * 4 + 2, float(bar), bar)
                  for bar in random.sample(range(18), index % 19)]
        for direction, (android, entry) in enumerate(zip(android_machines, entries)):
            if points:
                android.mem_write(source, b"".join(struct.pack("<qdq", *point) for point in points))
            android.mem_write(ARRAY, struct.pack("<q", phrase))
            phrase_matched = index % 7 and any(accepted(0x2721A1A24, {
                UC_ARM64_REG_X0: bar, UC_ARM64_REG_X24: phrase,
            }) for _, _, bar in points)
            expected = []
            for beat, seconds, bar in points:
                time = {UC_ARM64_REG_D0: bits(seconds), UC_ARM64_REG_D8: bits(limit)}
                if direction:
                    if accepted(0x2721B5044, time):
                        expected.append((beat, seconds, bar))
                elif phrase_matched and accepted(0x2721B71C4, {
                    UC_ARM64_REG_X0: phrase, UC_ARM64_REG_X23: bar,
                }) and accepted(0x2721B726C, {
                    UC_ARM64_REG_X24: bar, UC_ARM64_REG_X0: phrase, UC_ARM64_REG_X22: 4,
                }) and accepted(0x2721B4DE8, time):
                    expected.append((beat, seconds, bar))
            if direction and expected and not accepted(0x2721B5220, {
                UC_ARM64_REG_X0: expected[0][2], UC_ARM64_REG_X21: minimum,
            }):
                expected.pop(0)
            inputs = (source, len(points), minimum) if direction else (
                ARRAY if index % 7 else 0, source, len(points),
            )
            execute(android, entry, {
                UC_ARM64_REG_X0: inputs[0], UC_ARM64_REG_X1: inputs[1],
                UC_ARM64_REG_X2: inputs[2], UC_ARM64_REG_D0: bits(limit),
                UC_ARM64_REG_X3: output, UC_ARM64_REG_X4: 18, UC_ARM64_REG_X5: written,
            })
            actual_count, = struct.unpack("<Q", android.mem_read(written, 8))
            if (android.reg_read(UC_ARM64_REG_X0) != 1 or actual_count != len(expected)
                    or expected and bytes(android.mem_read(output, actual_count * 24)) != b"".join(
                        struct.pack("<qdq", *point) for point in expected
                    )):
                raise AssertionError((direction, index, expected, actual_count))
    print("PASS: 160 outgoing and incoming endpoint selections match Tahoe's predicates")


def verify_nominal_range(image, library):
    apple = machine()
    page = 0x2721A1000
    apple.mem_map(page, PAGE)
    apple.mem_write(page, image[page - BASE:page - BASE + PAGE])
    for address, instructions in (
        (0x2721A1898, (0xD65F03C0,)),
        (0x2721A18E8, (0x52800000, 0xD65F03C0)),
        (0x2721A190C, (0x52800020, 0xD65F03C0)),
    ):
        apple.mem_write(address, struct.pack(f"<{len(instructions)}I", *instructions))
    android = machine()
    entry = load_symbol(android, library, "am_apple_candidate_nominal_range")
    random = Random(0x2721A1838)
    for end in (0, 12, 72, 200):
        for lookback in (0, 4, 36, 72, 256):
            execute(apple, 0x2721A1890, {UC_ARM64_REG_X0: end, UC_ARM64_REG_X23: lookback})
            threshold = apple.reg_read(UC_ARM64_REG_X25)
            for ordinals in ([], [end], [max(0, end - lookback)],
                             list(range(0, 150, 3)), random.sample(range(200), 8)):
                points = [(ordinal * 4 + 2, ordinal * 2.0 + index * 0.001, ordinal)
                          for index, ordinal in enumerate(ordinals)]
                expected = endpoint = (end * 4 + 2, end * 2.0, end)
                for point in points:
                    execute(apple, 0x2721A18E0, {
                        UC_ARM64_REG_X0: point[2], UC_ARM64_REG_X25: threshold,
                    })
                    if apple.reg_read(UC_ARM64_REG_X0):
                        expected = point
                        break
                if points:
                    android.mem_write(ARRAY, b"".join(struct.pack("<qdq", *point) for point in points))
                endpoint_ptr = ARRAY + 0x900
                android.mem_write(endpoint_ptr, struct.pack("<qdq", *endpoint))
                output = ARRAY + 0xA00
                execute(android, entry, {
                    UC_ARM64_REG_X0: endpoint_ptr, UC_ARM64_REG_X1: lookback,
                    UC_ARM64_REG_X2: ARRAY, UC_ARM64_REG_X3: len(points), UC_ARM64_REG_X4: output,
                })
                if android.reg_read(UC_ARM64_REG_X0) != 1 or bytes(
                    android.mem_read(output, 48)
                ) != struct.pack("<qdqqdq", *expected, *endpoint):
                    raise AssertionError((end, lookback, points, expected))
    print("PASS: 100 nominal candidate ranges match Tahoe's threshold and selection branch")


def verify_candidate_stability(image, library):
    apple = machine()
    for page in (0x2721B7000, 0x27221E000):
        apple.mem_map(page, PAGE)
        apple.mem_write(page, image[page - BASE:page - BASE + PAGE])
    # Supply the Swift array of selected periods, retaining Tahoe's mean and loop.
    apple.mem_write(0x2721B77C0, struct.pack("<I", 0x14000026))
    for address, result in ((0x2721B7884, 0), (0x2721B7930, 1)):
        apple.mem_write(address, struct.pack("<2I", 0x52800000 | result << 5, 0xD65F03C0))
    apple.mem_write(0x2721B79EC, struct.pack("<I", 0xD65F03C0))
    apple.mem_map(0x2721B3000, PAGE)
    apple.mem_write(0x2721B3FC4, image[0x2721B3FC4 - BASE:0x2721B3FC8 - BASE])
    apple.mem_write(0x2721B3FC8, struct.pack("<I", 0xD65F03C0))
    android = machine()
    calculate = load_symbol(android, library, "am_apple_candidate_intervals_stable")
    for count in (1, 4, 17):
        for period in (0.25, 0.5, 0.75):
            end = period * count
            edges = [period + sign * 0.031 for sign in (-1, 1)]
            probes = [period, float("nan")] + [
                value for edge in edges for value in (nextafter(edge, 0), edge, nextafter(edge, inf))
            ]
            for probes_to_test in ([], *([value] for value in probes)):
                first = 12
                last = first + count
                beats = [(first - 1, -20.0)]
                if probes_to_test:
                    beats.extend(((first, 0.0), (last, probes_to_test[0])))
                beats.append((last + 1, 20.0))
                selected = []
                for ordinal, seconds in beats:
                    execute(apple, 0x2721B79E0, {
                        UC_ARM64_REG_X0: ordinal, UC_ARM64_REG_X23: first,
                        UC_ARM64_REG_X24: last,
                    })
                    if apple.reg_read(UC_ARM64_REG_X0):
                        selected.append(seconds)
                periods = []
                for start, finish in zip(selected, selected[1:]):
                    execute(apple, 0x2721B3FC4, {
                        UC_ARM64_REG_D8: bits(start), UC_ARM64_REG_D9: bits(finish),
                    })
                    periods.append(apple.reg_read(UC_ARM64_REG_D0))
                apple.mem_write(ARRAY + 0x10, struct.pack("<Q", len(periods)))
                if periods:
                    apple.mem_write(ARRAY + 0x20, struct.pack(f"<{len(periods)}Q", *periods))
                android.mem_write(ARRAY, b"".join(struct.pack("<qd", *beat) for beat in beats))
                execute(apple, 0x2721B77B4, {
                    UC_ARM64_REG_D8: bits(0), UC_ARM64_REG_D9: bits(end),
                    UC_ARM64_REG_X8: count, UC_ARM64_REG_X19: ARRAY,
                })
                execute(android, calculate, {
                    UC_ARM64_REG_D0: bits(0), UC_ARM64_REG_D1: bits(end),
                    UC_ARM64_REG_X0: first, UC_ARM64_REG_X1: last,
                    UC_ARM64_REG_X2: ARRAY, UC_ARM64_REG_X3: len(beats),
                })
                if android.reg_read(UC_ARM64_REG_X0) != apple.reg_read(UC_ARM64_REG_X0):
                    raise AssertionError((period, count, beats))
    print("PASS: 81 candidate period stability checks match Tahoe")


def verify_stable_suffix(image, library):
    apple = machine()
    for page in (0x27219E000, 0x2721B7000):
        apple.mem_map(page, PAGE)
        apple.mem_write(page, image[page - BASE:page - BASE + PAGE])
    apple.mem_write(0x27219E2B8, struct.pack("<I", 0xD65F03C0))
    for address, result in ((0x2721B74BC, 1), (0x2721B75A8, 0)):
        apple.mem_write(address, struct.pack("<2I", 0x52800000 | result << 5, 0xD65F03C0))
    android = machine()
    entry = load_symbol(android, library, "am_apple_candidate_stable_suffix")
    nominal = ((42, 5.0, 10), (74, 9.0, 18))
    android.mem_write(ARRAY, struct.pack("<qdqqdq", *nominal[0], *nominal[1]))

    def contains(first, last, ordinal):
        execute(apple, 0x27219E2AC, {
            UC_ARM64_REG_X23: first, UC_ARM64_REG_X24: last, UC_ARM64_REG_X1: ordinal,
        })
        return apple.reg_read(UC_ARM64_REG_X0)

    for first in (4, 10, 11, 17, 18, 19):
        for last in (17, 18, 19):
            if first > last:
                continue
            for seconds in (first * 0.5, 9.0, 9.5):
                for use_second in (False, True):
                    ranges = [(first, seconds, last)]
                    if use_second:
                        ranges.append((12, 6.0, 20))
                    start = None
                    for low, time, high in ranges:
                        if contains(low, high, nominal[1][2]):
                            start = (low * 4 + 2, time, low) if contains(10, 18, low) else nominal[0]
                            break
                    expected = False
                    if start is not None:
                        execute(apple, 0x2721B74B4, {
                            UC_ARM64_REG_D0: bits(9.0), UC_ARM64_REG_D8: bits(start[1]),
                        })
                        expected = start[2] < 18 and apple.reg_read(UC_ARM64_REG_X0) == 1
                    ranges_ptr, out_ptr = ARRAY + 0x100, ARRAY + 0x200
                    android.mem_write(ranges_ptr, b"".join(
                        struct.pack("<qdqq", low * 4 + 2, time, low, high)
                        for low, time, high in ranges
                    ))
                    execute(android, entry, {
                        UC_ARM64_REG_X0: ARRAY, UC_ARM64_REG_X1: ranges_ptr,
                        UC_ARM64_REG_X2: len(ranges), UC_ARM64_REG_X3: 0,
                        UC_ARM64_REG_X4: 0, UC_ARM64_REG_X5: out_ptr,
                    })
                    if android.reg_read(UC_ARM64_REG_X0) != expected or expected and bytes(
                        android.mem_read(out_ptr, 48)
                    ) != struct.pack("<qdqqdq", *start, *nominal[1]):
                        raise AssertionError((ranges, start, expected))
    print("PASS: 102 stable suffix selections match Tahoe's range and duration branches")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("planner", type=Path)
    parser.add_argument("library", type=Path)
    args = parser.parse_args()
    image = args.planner.read_bytes()
    verify(image, args.library)
    verify_nearest_multiplier(image, args.library)
    verify_candidate_bpm(image, args.library)
    verify_segment_bpm(image, args.library)
    verify_candidate_tempo_lookup(image, args.library)
    verify_scaled_boundary(image, args.library)
    verify_rate_ramp_window(image, args.library)
    verify_beat_matched_rates(image, args.library)
    verify_candidate_bars(image, args.library)
    verify_candidate_score(image, args.library)
    verify_style8_score(image, args.library)
    verify_end_downbeats(image, args.library)
    verify_nominal_range(image, args.library)
    verify_candidate_stability(image, args.library)
    verify_stable_suffix(image, args.library)
