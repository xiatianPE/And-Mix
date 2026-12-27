"""Original crop arithmetic vs compiled Java prepared-pair component.
Executes original clamp, relationship scaling, and incoming cap/subtract blocks.
Original exact-search loops run with synthetic getter storage; complete helper calls remain outside scope.
"""
import json, struct, subprocess, sys, tempfile
from pathlib import Path
from random import Random
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'stage2/apple-schedule'))
from verify_boundaries import machine,execute,ARRAY,STOP
from automation_assembly import BASE
from build import IMAGE_HASH,sha256
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import *
image=(ROOT/'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes()
assert sha256(image).hexdigest()==IMAGE_HASH
cpu=machine();cpu.mem_map(0x2721b8000,0x3000)
cpu.mem_write(0x2721b8000,image[0x2721b8000-BASE:0x2721bb000-BASE])
stops={0x2721ba274,0x2721b9f20,0x2721b8bc0}
search_active=False
search_result=None
# Only storage copies/getters and ARC are substituted; equality, advance,
# count decrement and branch instructions execute unchanged.
search_getters={0x2721ba284:0x2721ba2c0,0x2721b8bd0:0x2721b8c0c}
search_cleanup={0x2721ba2cc,0x2721b8c18}
search_terminals={0x2721ba398:True,0x2721ba2dc:False,0x2721b8cdc:True,0x2721b8c28:False}
def hook(uc,pc,size,user):
 global search_result
 if search_active:
  if pc in search_getters:
   cursor=uc.reg_read(UC_ARM64_REG_X21)
   uc.reg_write(UC_ARM64_REG_X0,struct.unpack('<Q',uc.mem_read(cursor,8))[0])
   uc.reg_write(UC_ARM64_REG_PC,search_getters[pc])
  elif pc in search_cleanup:uc.reg_write(UC_ARM64_REG_PC,pc+4)
  elif pc in search_terminals:
   search_result=search_terminals[pc];uc.reg_write(UC_ARM64_REG_PC,STOP)
 elif pc in stops:uc.reg_write(UC_ARM64_REG_PC,STOP)
cpu.hook_add(UC_HOOK_CODE,hook)
def search(original_outgoing,ordinals,target):
 global search_active,search_result
 structure=ARRAY+0x2000;storage=ARRAY+0x3000
 cpu.mem_write(structure+(16 if original_outgoing else 8),struct.pack('<Q',storage))
 cpu.mem_write(storage+16,struct.pack('<Q',len(ordinals)))
 for i,ordinal in enumerate(ordinals):cpu.mem_write(storage+32+40*i,struct.pack('<Q',ordinal)+bytes(32))
 search_result=None;search_active=True
 try:
  execute(cpu,0x2721ba274 if original_outgoing else 0x2721b8bc0,
          {UC_ARM64_REG_X21:structure,UC_ARM64_REG_X24:target})
 finally:search_active=False
 assert search_result is not None
 return search_result
rng=Random(0xb9db4);rows=[];expected=[]
for _ in range(2048):
 # Mixed short grids; every eighth non-short event is a downbeat.
 start=rng.randrange(8);end=rng.randrange(start+1,32);length=rng.choice([0,4,8,16,32,100])
 stride=rng.choice([2,3,4]);relation=rng.randrange(3);incstart=rng.randrange(8);incend=rng.randrange(incstart+1,32)
 execute(cpu,0x2721ba180,{UC_ARM64_REG_X23:end,UC_ARM64_REG_X22:length,UC_ARM64_REG_X0:start})
 target=cpu.reg_read(UC_ARM64_REG_X24)
 if not search(True,list(range(0,65,8)),target):answer='nil'
 else:
  span=(end-target)*stride
  cpu.mem_write(ARRAY+0xa9,bytes([relation]))
  execute(cpu,0x2721b9e30,{UC_ARM64_REG_X23:ARRAY,UC_ARM64_REG_X20:span})
  requested=cpu.reg_read(UC_ARM64_REG_X20)
  # b8b80 cap; stop before getters and continue at their returned endpoint.
  # Execute csel and setup through b8b88, then separate subtract instruction.
  cpu.reg_write(UC_ARM64_REG_X20,(incend-incstart)*stride);cpu.reg_write(UC_ARM64_REG_X22,requested)
  cpu.emu_start(0x2721b8b80,0x2721b8b88,count=2)
  execute(cpu,0x2721b8bb8,{UC_ARM64_REG_X0:incend*stride+1})
  first=cpu.reg_read(UC_ARM64_REG_X24)
  answer=f'{target*stride+1},{first}' if search(False,[i*stride+1 for i in range(33)],first) else 'nil'
 rows.append(f'{start},{end},{length},{relation},{incstart},{incend},{stride}')
 expected.append(answer)
subprocess.run(['powershell','-NoProfile','-File',str(ROOT/'stage2/android/test-host.ps1')],check=True,stdout=subprocess.DEVNULL)
runs=ROOT/'stage2/build/test-runs'
classes=max((p for p in runs.iterdir() if (p/'dev/amautomix/diagnostics/TahoeDuration.class').exists()),key=lambda p:p.stat().st_mtime_ns)
jdk=ROOT/'stage2/build/deps/zulu21.54.201-ca-jdk21.0.13.1-win_x64/bin'
harness="""package dev.amautomix.diagnostics;
import java.io.*;import java.util.*;
public class PairPreparationOracleRunner {
 public static void main(String[] args)throws Exception {
  var input=new BufferedReader(new InputStreamReader(System.in));String line;
  while((line=input.readLine())!=null){
   var v=Arrays.stream(line.split(",")).mapToInt(Integer::parseInt).toArray();
   int stride=v[6];var events=new ArrayList<TahoeFlexEvent>();
   for(int i=0;i<130;i++)events.add(new TahoeFlexEvent(i*.125,(i-1)%stride!=0?0:((i/stride)%8==0?2:1),1));
   var out=new TahoeDuration.Candidate(v[0]*stride+1,(v[0]*stride+1)*.125,v[0],v[1]*stride+1,(v[1]*stride+1)*.125,v[1]);
   var in=new TahoeDuration.Candidate(v[4]*stride+1,(v[4]*stride+1)*.125,v[4],v[5]*stride+1,(v[5]*stride+1)*.125,v[5]);
   var pair=TahoeDuration.prepareBeatPairFromStructure(out,in,v[3],v[2],events,events);
   System.out.println(pair==null?"nil":pair.outgoing().firstBeat()+","+pair.incoming().firstBeat());
  }
 }
}"""
with tempfile.TemporaryDirectory(prefix='pair-preparation-',dir=ROOT/'stage2/build') as tmp:
 source=Path(tmp)/'PairPreparationOracleRunner.java';source.write_text(harness,encoding='utf-8')
 subprocess.run([str(jdk/'javac.exe'),'-cp',str(classes),'-d',tmp,str(source)],check=True)
 result=subprocess.run([str(jdk/'java.exe'),'-cp',str(classes)+';'+tmp,'dev.amautomix.diagnostics.PairPreparationOracleRunner'],input='\n'.join(rows)+'\n',capture_output=True,text=True,check=True)
 actual=result.stdout.splitlines()
 for row,a,b in zip(rows,actual,expected):assert a==b,(row,a,b)
 assert len(actual)==len(expected)
report={'plannerSha256':IMAGE_HASH,'cases':len(rows),'passed':True,
 'scope':'original clamp, scaling, incoming cap/subtract and exact-search loops with synthetic ordinal getters vs Java on mixed event grids',
 'notCovered':['Swift existential traversal/getter implementation','complete b9db4 helper','runtime provider']}
(ROOT/'stage2/evidence/all-styles-pair-preparation-oracle.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('PASS:',len(rows),'original crop arithmetic/search cases match Java prepared pairs')
