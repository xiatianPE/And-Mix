"""Compare the complete Tahoe synchronized query with the compiled port."""
import argparse
from pathlib import Path
from hashlib import sha256
from random import Random
import struct
from unicorn.arm64_const import UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2,UC_ARM64_REG_X3,UC_ARM64_REG_X20,UC_ARM64_REG_X8,UC_ARM64_REG_D0
from elftools.elf.elffile import ELFFile
from build import IMAGE_HASH
from verify_clock import original,add_math,bits,APPLE_LOG,APPLE_EXP
from verify_boundaries import machine,execute,load_symbol,ARRAY,OUT,PAGE,ELF_BASE,pod


def compare(planner,library):
 image=planner.read_bytes()
 if sha256(image).hexdigest()!=IMAGE_HASH: raise ValueError('Unexpected planner')
 apple=original(image)
 apple.mem_map(0x27ecf3000,PAGE)
 for start,end in ((0x27ecf303c,0x27ecf30e8),(0x27ecf3960,0x27ecf39d8)):
  code=bytearray(image[start-0x27eca7000:end-0x27eca7000])
  for offset in range(0,len(code),4):
   word,=struct.unpack_from('<I',code,offset)
   if word in (0xd503237f,0xd50323ff): struct.pack_into('<I',code,offset,0xd503201f)
   elif word==0xd65f0fff: struct.pack_into('<I',code,offset,0xd65f03c0)
  apple.mem_write(start,bytes(code))
 port=machine()
 entry=load_symbol(port,library,'am_apple_map_synchronized_point')
 with library.open('rb') as f:
  elf=ELFFile(f)
  rel=elf.get_section_by_name('.rela.plt')
  syms=elf.get_section(rel['sh_link'])
  for r in rel.iter_relocations():
   sym=syms.get_symbol(r['r_info_sym'])
   if sym['st_shndx']!='SHN_UNDEF':
    port.mem_write(ELF_BASE+r['r_offset'],struct.pack('<Q',ELF_BASE+sym['st_value']))
 add_math(port)
 math_ptr=ARRAY+0x600
 port.mem_write(math_ptr,struct.pack('<QQ',APPLE_LOG,APPLE_EXP))
 rng=Random(354)
 for index in range(400):
  query=rng.uniform(-5,25)
  origins=[(rng.uniform(0,200),rng.uniform(-5,200),rng.uniform(0,10)) for _ in range(2)]
  if index==0: origins=[(184.69,184.69,0.),(0.,0.,0.)]; query=5.
  packed=bytearray(0x79)
  ramp_ptrs=[]
  for lane,origin in enumerate(origins):
   absent=(index+lane)%3==0 or index==0
   ramp=(rng.uniform(.7,1.3),rng.uniform(.7,1.3),origin[0],origin[0]+rng.uniform(.1,10))
   packed[lane*64:lane*64+24]=pod(origin)
   packed[lane*64+24:lane*64+56]=pod(ramp)
   packed[lane*64+56]=0xfc if absent else 0x80
   port.mem_write(ARRAY+lane*64,pod(origin)+bytes(40))
   ptr=ARRAY+0x200+lane*64
   port.mem_write(ptr,pod(ramp)+bytes(8))
   ramp_ptrs.append(0 if absent else ptr)
  apple.mem_write(ARRAY,bytes(packed))
  apple.mem_write(ARRAY+0x400,pod([query]))
  port.mem_write(ARRAY+0x500,struct.pack('<QQ',*ramp_ptrs))
  execute(apple,0x27ecf3960,{UC_ARM64_REG_X0:ARRAY+0x400,UC_ARM64_REG_X20:ARRAY,UC_ARM64_REG_X8:OUT})
  execute(port,entry,{UC_ARM64_REG_X0:ARRAY,UC_ARM64_REG_X1:ARRAY+0x500,
    UC_ARM64_REG_X2:math_ptr,UC_ARM64_REG_D0:bits(query),UC_ARM64_REG_X3:OUT})
  expected=bytes(apple.mem_read(OUT,40))
  actual=bytes(port.mem_read(OUT,40))
  if port.reg_read(UC_ARM64_REG_X0)!=0 or actual!=expected:
   raise ValueError((index,struct.unpack('<5d',expected),struct.unpack('<5d',actual)))
 print('PASS: 400 complete synchronized queries match original five doubles bit for bit')

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('planner',type=Path); p.add_argument('library',type=Path)
 a=p.parse_args(); compare(a.planner,a.library)
