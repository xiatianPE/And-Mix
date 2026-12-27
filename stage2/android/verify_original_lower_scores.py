"""Original lower-strategy base loads/common score arithmetic vs compiled Java.
The input time term is resolved; no claim of complete candidate/placement oracle.
"""
import json,struct,subprocess,sys,tempfile
from pathlib import Path
from random import Random
from contextlib import ExitStack
from mmap import mmap,ACCESS_READ
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'stage2/apple-schedule'))
from verify_boundaries import machine,execute,ARRAY,STOP
from automation_assembly import BASE
from inspect_swift import CacheReader
from build import IMAGE_HASH,sha256
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import *
image=(ROOT/'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes()
assert sha256(image).hexdigest()==IMAGE_HASH
decoder=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
for address,value in [(0x2721bdb70,2),(0x2721bee88,1)]:
 instructions=list(decoder.disasm(image[address-BASE:address-BASE+16],address))
 assert [(i.mnemonic,i.op_str) for i in instructions]==[
  ('adrp','x0, #0x28bf28000'),('ldr','x0, [x0, #0xf90]'),
  ('fmov',f'd1, #{value}.00000000'),('bl','#0x2721b2864')]
assert struct.unpack_from('<d',image,0x27221e188-BASE)[0]==.001
cache_path=ROOT.parent/'am_automix/stage2/build/macos-cache/25A354__MacBookPro17,1/System/Library/dyld/dyld_shared_cache_arm64e'
with ExitStack() as stack:
 cache=CacheReader([stack.enter_context(mmap(stack.enter_context(p.open('rb')).fileno(),0,access=ACCESS_READ)) for p in(cache_path,Path(str(cache_path)+'.01'))])
 raw=cache.unpack('<Q',0x28bf28f90)[0]
 empty=cache.shared_base+(raw&0xffffffff)
 assert cache.unpack('<Q',empty+16)[0]==0

cpu=machine();cpu.mem_map(0x2721b2000,4096);cpu.mem_map(0x27221e000,4096)
cpu.mem_write(0x2721b2000,image[0x2721b2000-BASE:0x2721b3000-BASE])
cpu.mem_write(0x27221e188,image[0x27221e188-BASE:0x27221e190-BASE])
def hook(uc,pc,size,user):
 if pc==0x2721b2898:uc.reg_write(UC_ARM64_REG_PC,pc+4) # Swift release only
 elif pc==0x2721b28b4:uc.reg_write(UC_ARM64_REG_PC,STOP)
cpu.hook_add(UC_HOOK_CODE,hook)
cpu.mem_write(ARRAY+16,bytes(8)) # actual empty factor count
bits=lambda v:struct.unpack('<Q',struct.pack('<d',v))[0]
rng=Random(0xbdb78);rows=[];expected=[]
values=[0.,-0.,float('inf'),float('-inf'),-2000.,-1000.,190.,-190.]
values += [rng.uniform(-10000,10000) for _ in range(1024)]
for algorithm,base in [(2,2.),(3,1.)]:
 for term in values:
  for late in [False,True]:
   execute(cpu,0x2721b2864,{UC_ARM64_REG_X0:ARRAY,UC_ARM64_REG_D0:bits(term if late else 0.),UC_ARM64_REG_D1:bits(base)})
   expected.append(f'{cpu.reg_read(UC_ARM64_REG_D0):016x}')
   rows.append(f'{algorithm},{bits(term):016x},{str(late).lower()}')
jdk=ROOT/'stage2/build/deps/zulu21.54.201-ca-jdk21.0.13.1-win_x64/bin'
harness="""package dev.amautomix.diagnostics;
import java.io.*;
public class LowerScoreOracleRunner {
 public static void main(String[] args)throws Exception {
  var input=new BufferedReader(new InputStreamReader(System.in));String line;
  while((line=input.readLine())!=null){var v=line.split(",");
   var algorithm=TahoePolicySelector.Algorithm.values()[Integer.parseInt(v[0])];
   double term=Double.longBitsToDouble(Long.parseUnsignedLong(v[1],16));
   double result=TahoeLowerPolicyScore.score(algorithm,term,Boolean.parseBoolean(v[2]));
   System.out.printf("%016x%n",Double.doubleToRawLongBits(result));
  }
 }
}"""
with tempfile.TemporaryDirectory(prefix='lower-score-',dir=ROOT/'stage2/build') as tmp:
 source=Path(tmp)/'LowerScoreOracleRunner.java';source.write_text(harness,encoding='utf-8')
 subprocess.run([str(jdk/'javac.exe'),'-d',tmp,str(source),str(ROOT/'stage2/android/src/TahoePolicySelector.java'),str(ROOT/'stage2/android/src/TahoeLowerPolicyScore.java')],check=True)
 result=subprocess.run([str(jdk/'java.exe'),'-cp',tmp,'dev.amautomix.diagnostics.LowerScoreOracleRunner'],input='\n'.join(rows)+'\n',capture_output=True,text=True,check=True)
 actual=result.stdout.splitlines();assert len(actual)==len(expected)
 for row,a,b in zip(rows,actual,expected):assert a==b,(row,a,b)
report={'plannerSha256':IMAGE_HASH,'cases':len(rows),'passed':True,'bases':{'deadAir':2,'fallback':1},
 'scope':'original base loads and common empty-factor reduction with resolved time term vs compiled Java',
 'notCovered':['full generation helpers','placement decoding','actual style pair extraction','eligibility']}
(ROOT/'stage2/evidence/all-styles-lower-score-oracle.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('PASS:',len(rows),'original lower-policy scores match Java bit for bit')
