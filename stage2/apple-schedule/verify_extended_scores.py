"""Original 9/12 factor constructors vs compiled C, with identical helper outputs.
Does NOT validate upstream helper provenance or complete candidate selection.
"""
import struct
from random import Random
from pathlib import Path
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import *
from verify_boundaries import machine,load_symbol,execute,ARRAY,PAGE
from verify_tempo import bits
from automation_assembly import BASE
from build import IMAGE_HASH,sha256

root=Path(__file__).resolve().parents[1]
image=(root/"build/frameworks/_SonicKit_MusicKit_Packages").read_bytes()
assert sha256(image).hexdigest()==IMAGE_HASH
library=root/"build/apple-schedule/libam_apple_schedule.so"

def verify(style):
 apple=machine()
 for page in (0x2721b2000,0x2721b9000,0x27221b000,0x27221e000):
  apple.mem_map(page,PAGE);apple.mem_write(page,image[page-BASE:page-BASE+PAGE])
 for address in (0x2721b2864,0x2721b2898): apple.mem_write(address,struct.pack("<I",0xd503201f))
 for address in (0x2721b28bc,0x2721b99a8,0x2721b9ca4): apple.mem_write(address,struct.pack("<I",0xd65f03c0))
 supplied={}
 def hook(cpu,address,size,user):
  if address in supplied:
   a,b=supplied[address];cpu.reg_write(UC_ARM64_REG_X0,a);cpu.reg_write(UC_ARM64_REG_X1,b)
   cpu.reg_write(UC_ARM64_REG_PC,address+4)
  elif address in (0x2721b9954,0x2721b9c54):
   cpu.reg_write(UC_ARM64_REG_X0,ARRAY)
   cpu.reg_write(UC_ARM64_REG_PC,0x2721b9990 if style==9 else 0x2721b9c90)
  elif address==0x2721b9ba0: cpu.reg_write(UC_ARM64_REG_PC,address+4)
 apple.hook_add(UC_HOOK_CODE,hook)
 android=machine();entry=load_symbol(android,library,"am_apple_style%d_score"%style)
 random=Random(style)
 for index in range(2048):
  before=random.choice((0,1,251,252,253,255,0x1fb,0x1ff))
  after=random.choice((0,1,251,252,253,255,0x1fb,0x1ff))
  eligibility=index%4;crossing=index//4%4;vocals=index//16%4
  bars=random.choice((-1,0,7,8,16,32));bar_valid=int(bars>7)
  has_loudness=index//64%2
  loudness=bits(random.uniform(0.01,3));difference=bits(random.uniform(-20,40))
  supplied.clear()
  if style==9:
   supplied.update({0x2721b98ac:(before,0),0x2721b98d4:(max(bars,0),int(bars<0)),
     0x2721b98e0:(bar_valid,0),0x2721b9904:(crossing,0),0x2721b9924:(vocals,0),
     0x2721b9944:(loudness,1-has_loudness)})
   execute(apple,0x2721b9898,{UC_ARM64_REG_X28:eligibility})
   registers={UC_ARM64_REG_X0:before,UC_ARM64_REG_X1:eligibility,
     UC_ARM64_REG_X2:bars & ((1<<64)-1),UC_ARM64_REG_X3:crossing,
     UC_ARM64_REG_X4:vocals,UC_ARM64_REG_X5:has_loudness}
  else:
   supplied.update({0x2721b9bb8:(before,0),0x2721b9bd4:(after,0),
     0x2721b9bfc:(max(bars,0),int(bars<0)),0x2721b9c08:(bar_valid,0),
     0x2721b9c24:(vocals,0),0x2721b9c44:(loudness,1-has_loudness)})
   execute(apple,0x2721b9b90,{})
   registers={UC_ARM64_REG_X0:before,UC_ARM64_REG_X1:after,
     UC_ARM64_REG_X2:bars & ((1<<64)-1),UC_ARM64_REG_X3:vocals,UC_ARM64_REG_X4:has_loudness}
  execute(apple,0x2721b2864,{UC_ARM64_REG_X0:ARRAY,UC_ARM64_REG_D0:difference,
                           UC_ARM64_REG_D1:bits(15.0 if style==9 else 10.0)})
  registers.update({UC_ARM64_REG_D0:difference,UC_ARM64_REG_D1:loudness})
  execute(android,entry,registers)
  assert apple.reg_read(UC_ARM64_REG_D0)==android.reg_read(UC_ARM64_REG_D0),(style,index)
 print("PASS: 2048 style %d scores match original factor construction and reduction bit for bit (same helper outputs)"%style)

if __name__=="__main__":
 verify(9);verify(12)
