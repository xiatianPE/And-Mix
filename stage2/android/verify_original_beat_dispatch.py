"""Original recipe dispatch and nil output vs Java. No score helpers replaced.
Supported branches stop at their factor/transform entry; unsupported executes
the actual default branch with ARC bypass and a replacement memset.
"""
import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from random import Random

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'stage2/apple-schedule'))
from verify_boundaries import machine,execute,ARRAY,OUT,STOP
from automation_assembly import BASE
from build import IMAGE_HASH,sha256
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import *

image=(ROOT/'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes()
assert sha256(image).hexdigest()==IMAGE_HASH
cpu=machine();cpu.mem_map(0x2721b9000,4096)
cpu.mem_write(0x2721b9000,image[0x2721b9000-BASE:0x2721ba000-BASE])
entries={0x2721b9790:8,0x2721b9898:9,0x2721b9a74:12}
branch=[]
def hook(uc,pc,size,user):
    if pc in entries:
        branch.append(entries[pc]);uc.reg_write(UC_ARM64_REG_PC,STOP)
    elif pc==0x2721b9b50: # destroy temporary pair, no effect on output
        uc.reg_write(UC_ARM64_REG_PC,pc+4)
    elif pc==0x2721b9b5c:
        target=uc.reg_read(UC_ARM64_REG_X0);size=uc.reg_read(UC_ARM64_REG_X1)
        assert target==OUT and size==256
        uc.mem_write(target,bytes(size))
        uc.reg_write(UC_ARM64_REG_PC,STOP)
cpu.hook_add(UC_HOOK_CODE,hook)
random=Random(0xb9774)
cases=list(range(256))+[0x100000008,0x100000009,0x10000000c]
cases += [random.randrange(1<<63) for _ in range(1024)]
expected=[]
for style in cases:
    branch.clear();cpu.mem_write(ARRAY,struct.pack('<Q',style));cpu.mem_write(OUT,b'\xa5'*256)
    execute(cpu,0x2721b9774,{UC_ARM64_REG_X19:ARRAY,UC_ARM64_REG_X22:OUT})
    if branch: assert branch==[style]
    else: assert bytes(cpu.mem_read(OUT,256))==bytes(256)
    expected.append(int(bool(branch)))
jdk=ROOT/'stage2/build/deps/zulu21.54.201-ca-jdk21.0.13.1-win_x64/bin'
harness='''package dev.amautomix.diagnostics;
import java.io.*;
public class BeatDispatchOracleRunner {
 public static void main(String[] args)throws Exception {
  var input=new BufferedReader(new InputStreamReader(System.in));String line;
  while((line=input.readLine())!=null)
   System.out.println(TahoeBeatRecipeSupport.generates(Long.parseLong(line))?1:0);
 }
}'''
with tempfile.TemporaryDirectory(prefix='beat-dispatch-',dir=ROOT/'stage2/build') as tmp:
    source=Path(tmp)/'BeatDispatchOracleRunner.java';source.write_text(harness,encoding='utf-8')
    subprocess.run([str(jdk/'javac.exe'),'-d',tmp,str(source),
        str(ROOT/'stage2/android/src/TahoeBeatRecipeSupport.java')],check=True)
    result=subprocess.run([str(jdk/'java.exe'),'-cp',tmp,'dev.amautomix.diagnostics.BeatDispatchOracleRunner'],
        input=''.join(f'{style}\n' for style in cases),capture_output=True,text=True,check=True)
    assert list(map(int,result.stdout.splitlines()))==expected
report={'plannerSha256':IMAGE_HASH,'cases':len(cases),'passed':True,'supported':[8,9,12],
        'defaultCatalogNil':[3,6],'scope':'b9774 dispatch through original nil-output branch',
        'notCovered':['full candidate construction','score factors','alternative planner versions']}
(ROOT/'stage2/evidence/all-styles-beat-dispatch-oracle.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('PASS:',len(cases),'original recipe dispatches and nil outputs match Java; Beat3/6 return nil')
