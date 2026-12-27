"""Original fallback region guards/arithmetic/stores vs compiled Java.
Duration resolution and all Swift/logging operations are outside this oracle.
"""
import json,struct,subprocess,sys,tempfile
from pathlib import Path
from random import Random
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'stage2/apple-schedule'))
from verify_boundaries import machine,execute,STACK,STOP
from automation_assembly import BASE
from build import IMAGE_HASH,sha256
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import *
image=(ROOT/'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes()
assert sha256(image).hexdigest()==IMAGE_HASH
assert struct.unpack_from('<dd',image,0x27221e510-BASE)==(0.,2.)
cpu=machine();cpu.mem_map(0x2721be000,4096);cpu.mem_map(0x27221e000,4096)
cpu.mem_write(0x2721be000,image[0x2721be000-BASE:0x2721bf000-BASE])
cpu.mem_write(0x27221e510,image[0x27221e510-BASE:0x27221e520-BASE])
accepted=False
phase=0
def hook(uc,pc,size,user):
 global accepted
 if phase==0 and pc in [0x2721be824,0x2721be89c,0x2721be91c]:
  accepted=pc==0x2721be91c;uc.reg_write(UC_ARM64_REG_PC,STOP)
 elif phase==1 and pc==0x2721bee08:uc.reg_write(UC_ARM64_REG_PC,STOP)
cpu.hook_add(UC_HOOK_CODE,hook)
bits=lambda d:struct.unpack('<Q',struct.pack('<d',d))[0]
rng=Random(0xbe818)
edges=[-1.,-0.,0.,1.9999999999999998,2.,2.0000000000000004,10.,float('inf'),float('nan')]
cases=[(a,b) for a in edges for b in edges]
cases += [(rng.uniform(0,400),rng.uniform(0,400)) for _ in range(2048)]
rows=[];expected=[]
for lead,follow in cases:
 accepted=False;phase=0
 execute(cpu,0x2721be818,{UC_ARM64_REG_D8:bits(lead),UC_ARM64_REG_D9:bits(follow)})
 if not accepted:answer='nil'
 else:
  phase=1;execute(cpu,0x2721bedfc,{UC_ARM64_REG_X22:0x27221e000})
  values=struct.unpack('<4Q',cpu.mem_read(STACK+0x10000+0xd0,32))
  answer=','.join(f'{v:016x}' for v in values)
 rows.append(f'{bits(lead):016x},{bits(follow):016x}');expected.append(answer)
subprocess.run(['powershell','-NoProfile','-File',str(ROOT/'stage2/android/test-host.ps1')],check=True,stdout=subprocess.DEVNULL)
classes=max((p for p in (ROOT/'stage2/build/test-runs').iterdir() if (p/'dev/amautomix/diagnostics/TahoeDuration.class').exists()),key=lambda p:p.stat().st_mtime_ns)
jdk=ROOT/'stage2/build/deps/zulu21.54.201-ca-jdk21.0.13.1-win_x64/bin'
harness="""package dev.amautomix.diagnostics;
import java.io.*;
public class FallbackRegionOracleRunner {
 public static void main(String[] args)throws Exception {
  var input=new BufferedReader(new InputStreamReader(System.in));String line;
  while((line=input.readLine())!=null){var v=line.split(",");
   var result=TahoeDuration.fallbackRegions(Double.longBitsToDouble(Long.parseUnsignedLong(v[0],16)),Double.longBitsToDouble(Long.parseUnsignedLong(v[1],16)));
   if(result==null)System.out.println("nil");
   else System.out.printf("%016x,%016x,%016x,%016x%n",Double.doubleToRawLongBits(result.leadStart()),Double.doubleToRawLongBits(result.leadEnd()),Double.doubleToRawLongBits(result.followStart()),Double.doubleToRawLongBits(result.followEnd()));
  }
 }
}"""
with tempfile.TemporaryDirectory(prefix='fallback-region-',dir=ROOT/'stage2/build') as tmp:
 source=Path(tmp)/'FallbackRegionOracleRunner.java';source.write_text(harness,encoding='utf-8')
 subprocess.run([str(jdk/'javac.exe'),'-cp',str(classes),'-d',tmp,str(source)],check=True)
 result=subprocess.run([str(jdk/'java.exe'),'-cp',str(classes)+';'+tmp,'dev.amautomix.diagnostics.FallbackRegionOracleRunner'],input='\n'.join(rows)+'\n',capture_output=True,text=True,check=True)
 actual=result.stdout.splitlines();assert len(actual)==len(expected)
 for row,a,b in zip(rows,actual,expected):assert a==b,(row,a,b)
report={'plannerSha256':IMAGE_HASH,'cases':len(cases),'passed':True,
 'scope':'original duration guards, outgoing subtraction and both range stores vs compiled Java',
 'notCovered':['fallback duration input resolution','full generation helper','qualification','playback']}
(ROOT/'stage2/evidence/all-styles-fallback-region-oracle.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('PASS:',len(cases),'original fallback region cases match Java bit for bit')
