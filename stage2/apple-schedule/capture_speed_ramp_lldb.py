"""Capture AVFCore's packed CMTimeMapping input from an authorized LLDB session."""

import json
from pathlib import Path
import shlex
import subprocess
import time

import lldb


BUILD = "25A354"
RECORD_SIZE = 96
STACK_SIZE = 0x760
# Unslid AVFCore addresses and instruction bytes from the Tahoe 25A354 image.
PROBES = {
    0x199DF5040: ("entry", "7f2303d5"),
    0x199DF508C: ("count", "e01700f9"),
    0x199DF56C0: ("append", "58630794"),
    0x199DF586C: ("done", "a88359f8"),
}
state = None


def register(frame, name):
    value = frame.FindRegister(name)
    if not value.IsValid():
        raise RuntimeError(f"Cannot find register {name}")
    number = value.GetValueAsUnsigned()
    if value.GetError().Fail():
        raise RuntimeError(f"Cannot read register {name}")
    return number


def read(process, address, size):
    error = lldb.SBError()
    content = process.ReadMemory(address, size, error)
    if error.Fail() or len(content) != size:
        raise RuntimeError(f"Cannot read {size} bytes at {address:#x}: {error}")
    return content


class Capture:
    def __init__(self, output):
        self.output = output
        self.items = {}
        self.calls = {}
        self.sequence = 0

    def on_hit(self, frame, address):
        event, _ = PROBES[address]
        thread = frame.GetThread()
        sp = register(frame, "sp")
        key = (thread.GetThreadID(), sp if event == "entry" else sp + STACK_SIZE)
        if event == "entry":
            item = register(frame, "x0")
            is_nil = register(frame, "x2") == 0
            self.sequence += 1
            self.calls[key] = {
                "sequence": self.sequence,
                "monotonic_ns": time.monotonic_ns(),
                "item": self.items.setdefault(item, len(self.items) + 1),
                "input_nil": is_nil,
                "expected_count": 0 if is_nil else None,
                "data": bytearray(),
            }
            return
        call = self.calls.get(key)
        if call is None:
            # The setter may already be on the stack when the debugger attaches.
            return
        if event == "count":
            call["expected_count"] = register(frame, "x0")
        elif event == "append":
            source = register(frame, "x2")
            length = register(frame, "x3")
            if length != RECORD_SIZE or source != sp + 0x2D0:
                raise RuntimeError("Unexpected AVFCore append arguments")
            if call["expected_count"] is None or len(call["data"]) // RECORD_SIZE >= call["expected_count"]:
                raise RuntimeError("AVFCore appended more mappings than its input count")
            call["data"].extend(read(thread.GetProcess(), source, length))
        else:
            self.calls.pop(key)
            data = call.pop("data")
            count = len(data) // RECORD_SIZE
            call.update(record_count=count, complete=count == call["expected_count"], bytes_hex=data.hex())
            with self.output.open("a", encoding="utf-8") as output:
                output.write(json.dumps(call) + "\n")


def on_breakpoint(frame, location, extra_args, internal_dict):
    try:
        state.on_hit(frame, location.GetAddress().GetFileAddress())
    except (KeyError, OSError, RuntimeError) as error:
        print(f"AutoMix capture stopped: {error}")
        return True
    return False


def start(debugger, command, result, internal_dict):
    global state
    target = debugger.GetSelectedTarget()
    process = target.GetProcess()
    breakpoints = []
    try:
        args = shlex.split(command)
        if len(args) != 1 or state is not None:
            raise ValueError("Usage in a new debugger session: automix-capture OUTPUT.jsonl")
        output = Path(args[0]).expanduser().resolve()
        if target.GetExecutable().GetFilename() != "Music" or process.GetState() != lldb.eStateStopped:
            raise ValueError("Attach to a stopped Music process before starting capture")
        if not target.GetTriple().startswith(("arm64-", "arm64e-")):
            raise ValueError("This capture requires an Apple silicon Music process")
        if subprocess.check_output(["/usr/bin/sw_vers", "-buildVersion"], text=True).strip() != BUILD:
            raise ValueError(f"This capture requires macOS build {BUILD}")
        modules = [module for module in target.modules if module.GetFileSpec().GetFilename() == "AVFCore"]
        if len(modules) != 1:
            raise ValueError("Expected one loaded AVFCore image")
        addresses = []
        for file_address, (_, expected) in PROBES.items():
            address = modules[0].ResolveFileAddress(file_address)
            load_address = address.GetLoadAddress(target)
            if load_address == lldb.LLDB_INVALID_ADDRESS or read(process, load_address, 4).hex() != expected:
                raise ValueError(f"AVFCore instructions do not match at {file_address:#x}")
            addresses.append(address)
        callback_args = lldb.SBStructuredData()
        error = callback_args.SetFromJSON("{}")
        if error.Fail():
            raise RuntimeError(str(error))
        for address in addresses:
            breakpoint = target.BreakpointCreateBySBAddress(address)
            breakpoints.append(breakpoint.GetID())
            if breakpoint.GetNumLocations() != 1:
                raise RuntimeError("An AVFCore capture breakpoint could not be resolved uniquely")
            error = breakpoint.SetScriptCallbackFunction(f"{__name__}.on_breakpoint", callback_args)
            if error.Fail():
                raise RuntimeError(str(error))
        with output.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps({"schema": 1, "build": BUILD, "record_size": RECORD_SIZE,
                                     "source": "AVPlayerItem.setSpeedRamp"}) + "\n")
        state = Capture(output)
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as error:
        for breakpoint_id in breakpoints:
            target.BreakpointDelete(breakpoint_id)
        result.SetError(str(error))
        return
    result.AppendMessage(f"Writing to {output}. Use continue to start playback capture.")


def __lldb_init_module(debugger, internal_dict):
    debugger.HandleCommand(f"command script add -f {__name__}.start automix-capture")
