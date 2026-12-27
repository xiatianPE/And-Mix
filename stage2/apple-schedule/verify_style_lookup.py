"""Execute the original Tahoe catalog lookup, including missing IDs."""
from pathlib import Path
from hashlib import sha256
import struct
import argparse
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X8,UC_ARM64_REG_PC
from verify_boundaries import machine,execute,PAGE,ARRAY,OUT
from build import IMAGE_HASH

def verify(path):
 image=path.read_bytes()
 if sha256(image).hexdigest()!=IMAGE_HASH: raise ValueError('Unexpected Tahoe planner')
 cpu=machine(); cpu.mem_map(0x27eced000,PAGE)
 start,end=0x27ecedad4,0x27ecedb88
 code=bytearray(image[start-0x27eca7000:end-0x27eca7000])
 for n in range(0,len(code),4):
  word,=struct.unpack_from('<I',code,n)
  if word==0xd503237f: struct.pack_into('<I',code,n,0xd503201f)
  elif word==0xd65f0fff: struct.pack_into('<I',code,n,0xd65f03c0)
 cpu.mem_write(start,bytes(code))
 # Retain has no effect on the returned values or synthetic array ownership.
 def retain(uc,pc,size,data): uc.reg_write(UC_ARM64_REG_PC,pc+4)
 for address in (0x27ecedb34,0x27ecedb3c):
  cpu.hook_add(UC_HOOK_CODE,retain,begin=address,end=address)
 rows=[]
 for i in range(50):
  style_id=(3,33,4,44)[i] if i<4 else 100+i
  rows.append(struct.pack('<QdddB7xQQ',style_id,float(i),float(i)+.5,float(i)+1.,i%2,
                          0x200000+i*0x100,0x300000+i*0x100))
 cpu.mem_write(ARRAY,bytes(16)+struct.pack('<QQ',len(rows),len(rows)*2)+b''.join(rows))
 for i,row in enumerate(rows):
  style_id,=struct.unpack_from('<Q',row)
  execute(cpu,start,{UC_ARM64_REG_X0:style_id,UC_ARM64_REG_X1:ARRAY,UC_ARM64_REG_X8:OUT})
  if bytes(cpu.mem_read(OUT,56))!=row: raise ValueError(f'Lookup altered style {style_id}')
 for missing in (0,1,2,8,9999):
  execute(cpu,start,{UC_ARM64_REG_X0:missing,UC_ARM64_REG_X1:ARRAY,UC_ARM64_REG_X8:OUT})
  if bytes(cpu.mem_read(OUT,56))!=bytes(56): raise ValueError(f'Missing ID {missing}')
 print('PASS: 50 original catalog lookups preserve all fields and lane references; 5 missing IDs return absent')
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__); p.add_argument('planner',type=Path)
 verify(p.parse_args().planner)
