"""Resolved finite song-time validation in original outgoing after placement.
Does not cover optional duration resolution or candidate-window qualification.
"""
import json,struct,subprocess,sys,tempfile
from pathlib import Path
from random import Random
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'stage2/apple-schedule'))
from verify_boundaries import machine,execute,STOP
from automation_assembly import BASE
from build import IMAGE_HASH,sha256
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import *
image=(ROOT/'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes()
assert sha256(image).hexdigest()==IMAGE_HASH
cpu=machine()
for page in [0x2721dd000,0x2721ae000]:
 cpu.mem_map(page,4096);cpu.mem_write(page,image[page-BASE:page-BASE+4096])
outcome=None
def hook(uc,pc,size,user):
 global outcome
 if pc in [0x2721dd720,0x2721dd6b8,0x2721dd73c,0x2721dd740,0x2721ae524,0x2721ae460,0x2721ae6a4,0x2721ae5c4,0x2721aec4c,0x2721aea20]:
  outcome=pc in [0x2721dd720,0x2721ae524,0x2721ae6a4,0x2721aec4c];uc.reg_write(UC_ARM64_REG_PC,STOP)
cpu.hook_add(UC_HOOK_CODE,hook)
def bits(value):return struct.unpack('<Q',struct.pack('<d',value))[0]
cases=[]
for duration in [-1,0,1,1000000,60000000,2**63-1]:
 for time in [-1,0,1,max(-2**63,duration-1),duration,min(2**63-1,duration+1)]:cases.append((time,duration))
r=Random(0xafd)
cases += [(r.randrange(-1000000,300000000),r.randrange(-1000000,300000000)) for _ in range(1024)]
expected=[]
for time,duration in cases:
 outcome=None;execute(cpu,0x2721dd6a0,{UC_ARM64_REG_D0:bits(duration/1000000.0),UC_ARM64_REG_X8:bits(time/1000000.0)})
 assert outcome is not None;expected.append(str(outcome).lower())
rows=[f'{t},{d}' for t,d in cases]
windowCases=[]
for time in [0,1,40000000,60000000]:
 for start in [time-1,time,time+1]:
  for end in [time-1,time,time+1]:windowCases.append((time,60000000,start/1000000.0,end/1000000.0))
windowCases += [(40000000,60000000,r.uniform(0,60),r.uniform(0,60)) for _ in range(1024)]
for time,duration,start,end in windowCases:
 results=[]
 for entry,value in [(0x2721ae458,start),(0x2721ae5bc,end)]:
  outcome=None;execute(cpu,entry,{UC_ARM64_REG_D8:bits(value),UC_ARM64_REG_D0:bits(time/1000000.0)})
  assert outcome is not None;results.append(outcome)
 rows.append(f'{time},{duration},{start},{end}');expected.append(str(all(results)).lower())
incomingCases=[]
for duration in [0,1,20000000,60000000]:
 for end in [duration-1,duration,duration+1]:incomingCases.append((duration,end/1000000.0))
incomingCases += [(60000000,r.uniform(0,100)) for _ in range(1024)]
for duration,end in incomingCases:
 outcome=None;execute(cpu,0x2721aea18,{UC_ARM64_REG_D9:bits(duration/1000000.0),UC_ARM64_REG_D8:bits(end)})
 assert outcome is not None
 rows.append(f'0,{duration},{end}');expected.append(str(outcome).lower())
harness="""package dev.amautomix.diagnostics;
import java.io.*;
public class AfterRequestOracleRunner {
 public static void main(String[] args)throws Exception{var r=new BufferedReader(new InputStreamReader(System.in));String l;
  while((l=r.readLine())!=null){var v=l.split(",");var q=TahoePolicyRequest.naturalFullComplexity(Long.parseLong(v[0]),Long.parseLong(v[1]),Long.parseLong(v[1]));
   System.out.println(v.length==2?q.validAfterRequest():v.length==3?q.incomingInSong(Double.parseDouble(v[2]))==TahoePolicySelector.Admission.ELIGIBLE:q.outgoingAfter(Double.parseDouble(v[2]),Double.parseDouble(v[3]))==TahoePolicySelector.Admission.ELIGIBLE);}}
}"""
jdk=ROOT/'stage2/build/deps/zulu21.54.201-ca-jdk21.0.13.1-win_x64/bin'
with tempfile.TemporaryDirectory(prefix='after-request-',dir=ROOT/'stage2/build') as tmp:
 source=Path(tmp)/'AfterRequestOracleRunner.java';source.write_text(harness,encoding='utf-8')
 subprocess.run([str(jdk/'javac.exe'),'-d',tmp,str(source),str(ROOT/'stage2/android/src/TahoePolicySelector.java'),str(ROOT/'stage2/android/src/TahoePolicyRequest.java')],check=True)
 result=subprocess.run([str(jdk/'java.exe'),'-cp',tmp,'dev.amautomix.diagnostics.AfterRequestOracleRunner'],input='\n'.join(rows)+'\n',capture_output=True,text=True,check=True)
 assert result.stdout.splitlines()==expected
report={'plannerSha256':IMAGE_HASH,'cases':len(rows),'requestCases':len(cases),'windowCases':len(windowCases),'incomingCases':len(incomingCases),'passed':True,
 'scope':'original finite resolved dd6a0 request guards and ae458/ae5bc outgoing lower-bound and aea18 incoming upper-bound branches vs Java',
 'notCovered':['optional duration resolution','current-time Android association','whole allowed-window conversion','nonfinite candidate bounds','full placement conversion']}
(ROOT/'stage2/evidence/all-styles-after-request-oracle.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('PASS:',len(cases),'original after-request guards and',len(windowCases),'outgoing lower-bound cases and',len(incomingCases),'incoming upper-bound cases match Java')
