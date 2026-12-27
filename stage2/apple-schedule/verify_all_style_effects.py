"""Check actual compiled ARM64 effect tables against pinned original JSON."""
import json,struct
from pathlib import Path
from elftools.elf.elffile import ELFFile
from fallback_style import read_styles,RESOURCE
from build import REFERENCE_ROOT
from verify_boundaries import machine,load_symbol,execute,ARRAY,ELF_BASE
from unicorn.arm64_const import UC_ARM64_REG_X0,UC_ARM64_REG_X1

root=Path(__file__).resolve().parents[1]
styles=read_styles(REFERENCE_ROOT/RESOURCE)
cpu=machine();entry=load_symbol(cpu,root/"build/apple-schedule/libam_apple_schedule.so","am_apple_beat_effects")
with (root/"build/apple-schedule/libam_apple_schedule.so").open("rb") as file:
    elf=ELFFile(file)
    relocations=elf.get_section_by_name(".rela.dyn")
    for relocation in relocations.iter_relocations():
        if relocation["r_info_type"]==1027:
            cpu.mem_write(ELF_BASE+relocation["r_offset"],struct.pack("<Q",ELF_BASE+relocation["r_addend"]))
curves={"linear":0,"ease-out-2":1,"ease-in-4":2,"ease-out-0.5":3,"ease-in-0.5":4}
kinds={"GAIN":0,"AULowpass":1,"AUHipass":2}
report=[]
for style in (3,6,8,9,12):
    execute(cpu,entry,{UC_ARM64_REG_X0:style,UC_ARM64_REG_X1:ARRAY})
    count=struct.unpack("<Q",cpu.mem_read(ARRAY,8))[0]
    pointer=cpu.reg_read(UC_ARM64_REG_X0)
    expected=[]
    for lane,role in enumerate(("outgoing","incoming")):
        for effect in styles[style]["instructions"][role]:
            if effect["name"]=="TimeStretching":continue
            a=effect["automations"][0];place=effect["placement"]
            points=[]
            for key in ("startTime","endTime"):
                v=a[key]["default"];first,last=place["start"],place["end"]
                r=v["relative"]
                points.extend([first["relative"]+(last["relative"]-first["relative"])*r,
                    first.get("offsetInSeconds",0)+(last.get("offsetInSeconds",0)-first.get("offsetInSeconds",0))*r+v.get("offsetInSeconds",0)])
            expected.append((lane,kinds[effect["name"]],curves[a["interpolation"]],*points,a["startValue"]["default"],a["endValue"]["default"]))
    assert count==len(expected),(style,count,len(expected))
    for i,row in enumerate(expected):
        actual=struct.unpack("<III4x6d",cpu.mem_read(pointer+64*i,64))
        assert actual==row,(style,i,actual,row)
    report.append({"style":style,"effects":count})
execute(cpu,entry,{UC_ARM64_REG_X0:999,UC_ARM64_REG_X1:ARRAY})
assert struct.unpack("<Q",cpu.mem_read(ARRAY,8))[0]==2**64-1
print(json.dumps({"compiledArm64TablesMatchOriginalResource":True,"styles":report,"unknownStyleRejected":True}))
