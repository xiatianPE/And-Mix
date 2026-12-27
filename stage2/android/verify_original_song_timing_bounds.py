"""Original finite resolved-duration scalar bounds and field stores.
Logging branches bypassed; duration-map/analysis resolution is not executed.
"""
import json,struct,subprocess,sys,tempfile
from pathlib import Path
from random import Random
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'stage2/apple-schedule'))
from verify_boundaries import machine,execute,ARRAY,OUT,STOP
from automation_assembly import BASE
from build import IMAGE_HASH,sha256
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import *
image=(ROOT/'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes();assert sha256(image).hexdigest()==IMAGE_HASH
cpu=machine()
for page in [0x2721a5000,0x2721a6000]:
 cpu.mem_map(page,4096);cpu.mem_write(page,image[page-BASE:page-BASE+4096])
# Pages include preferred-duration function and cap arithmetic.
redirect={0x2721a62c4:0x2721a6340,0x2721a6344:0x2721a63b8,
 0x2721a6428:0x2721a649c,0x2721a64a0:0x2721a6518}
stops={0x2721a63bc,0x2721a651c,0x2721a6680,0x2721a688c,0x2721a545c}
def hook(uc,pc,size,user):
 if pc in redirect:uc.reg_write(UC_ARM64_REG_PC,redirect[pc])
 elif pc in stops:uc.reg_write(UC_ARM64_REG_PC,STOP)
cpu.hook_add(UC_HOOK_CODE,hook)
def bits(v):return struct.unpack('<Q',struct.pack('<d',v))[0]
cpu.mem_write(ARRAY+0x1c,struct.pack('<3i',0,8,16))
r=Random(0x5164)
cases=[0.0,0.1,1.999999,2.0,2.000001,59.999999,60.0,60.000001,120.0,190.313,185.5,1e308]
cases += [r.random()*10000 for _ in range(1024)]
expected=[]
for duration in cases:
 execute(cpu,0x2721a62b4,{UC_ARM64_REG_D8:bits(duration)})
 preferred=cpu.reg_read(UC_ARM64_REG_D8)
 execute(cpu,0x2721a6670,{UC_ARM64_REG_D9:bits(duration)})
 endCap=cpu.reg_read(UC_ARM64_REG_D8)
 execute(cpu,0x2721a687c,{UC_ARM64_REG_D2:preferred})
 incomingCap=cpu.reg_read(UC_ARM64_REG_D8)
 # Real stores use three verified MusicKitStructuredSong offset-vector entries.
 execute(cpu,0x2721a543c,{UC_ARM64_REG_D9:bits(duration),UC_ARM64_REG_D11:preferred,
  UC_ARM64_REG_D12:endCap,UC_ARM64_REG_D13:incomingCap,UC_ARM64_REG_X26:ARRAY,UC_ARM64_REG_X21:OUT})
 values=struct.unpack('<3Q',cpu.mem_read(OUT,24));expected.append(','.join(f'{v:016x}' for v in values))
harness="""package dev.amautomix.diagnostics;
import java.io.*;
public class SongTimingBoundsOracleRunner {
 public static void main(String[] args)throws Exception{var r=new BufferedReader(new InputStreamReader(System.in));String l;
  while((l=r.readLine())!=null){var b=TahoeSongTimingBounds.fromPlanningDuration(Double.parseDouble(l));
   System.out.printf("%016x,%016x,%016x%n",Double.doubleToRawLongBits(b.minimumOutgoingStart()),Double.doubleToRawLongBits(b.minimumOutgoingEnd()),Double.doubleToRawLongBits(b.maximumIncomingEnd()));}}
}"""
jdk=ROOT/'stage2/build/deps/zulu21.54.201-ca-jdk21.0.13.1-win_x64/bin'
with tempfile.TemporaryDirectory(prefix='song-bounds-',dir=ROOT/'stage2/build') as tmp:
 source=Path(tmp)/'SongTimingBoundsOracleRunner.java';source.write_text(harness,encoding='utf-8')
 subprocess.run([str(jdk/'javac.exe'),'-d',tmp,str(source),str(ROOT/'stage2/android/src/TahoeSongTimingBounds.java')],check=True)
 result=subprocess.run([str(jdk/'java.exe'),'-cp',tmp,'dev.amautomix.diagnostics.SongTimingBoundsOracleRunner'],input=''.join(f'{d}\n' for d in cases),capture_output=True,text=True,check=True)
 assert result.stdout.splitlines()==expected
report={'plannerSha256':IMAGE_HASH,'cases':len(cases),'passed':True,
 'scope':'preferred/cap arithmetic and actual three field stores vs Java for finite nonnegative resolved planning durations',
 'notCovered':['logging','duration-map resolution','nonfinite duration','Android planning-duration equivalence','full qualification']}
(ROOT/'stage2/evidence/all-styles-song-timing-bounds-oracle.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('PASS:',len(cases),'original song timing bounds match Java raw bits')
