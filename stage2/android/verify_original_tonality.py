"""Execute original complete tonality relationship and compare compiled Java.
Does not establish Android field encoding or full Style9 candidate selection.
"""
import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from random import Random
from contextlib import ExitStack
from mmap import mmap,ACCESS_READ

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'stage2/apple-schedule'))
from verify_boundaries import machine,execute
from inspect_swift import CacheReader
from automation_assembly import BASE
from build import IMAGE_HASH,sha256
from unicorn.arm64_const import UC_ARM64_REG_X0,UC_ARM64_REG_X1

image=(ROOT/'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes()
assert sha256(image).hexdigest()==IMAGE_HASH
cpu=machine()
cpu.mem_map(0x2721a3000,4096)
cpu.mem_write(0x2721a3000,image[0x2721a3000-BASE:0x2721a4000-BASE])
cpu.mem_write(0x2721a3c50,struct.pack('<I',0xd503201f))
cpu.mem_write(0x2721a3d30,struct.pack('<I',0xd65f03c0))
cpu.mem_map(0x29a900000,4096)
path=ROOT.parent/'am_automix/stage2/build/macos-cache/25A354__MacBookPro17,1/System/Library/dyld/dyld_shared_cache_arm64e'
with ExitStack() as stack:
    maps=[stack.enter_context(mmap(stack.enter_context(q.open('rb')).fileno(),0,access=ACCESS_READ))
          for q in (path,Path(str(path)+'.01'))]
    cache=CacheReader(maps)
    tables=[]
    for address in (0x29a900060,0x29a900098):
        data=bytes(cache.unpack('<24B',address))
        cpu.mem_write(address,data)
        tables.append(list(data[::2]))
assert tables==[[4,11,6,1,8,3,10,5,0,7,2,9],[1,8,3,10,5,0,7,2,9,4,11,6]]
tones=[mode*256+note for mode in range(4) for note in range(16)]
cases=[(a,b) for a in tones for b in tones]
random=Random(0x17e6)
cases += [(random.randrange(65536),random.randrange(65536)) for _ in range(2048)]
expected=[]
for a,b in cases:
    execute(cpu,0x2721a3c50,{UC_ARM64_REG_X0:a,UC_ARM64_REG_X1:b})
    expected.append(cpu.reg_read(UC_ARM64_REG_X0))
jdk=ROOT/'stage2/build/deps/zulu21.54.201-ca-jdk21.0.13.1-win_x64/bin'
harness='''package dev.amautomix.diagnostics;
import java.io.*;
public class TonalityOracleRunner {
 public static void main(String[] args)throws Exception {
  var input=new BufferedReader(new InputStreamReader(System.in));String line;
  while((line=input.readLine())!=null){var cells=line.split(",");
   System.out.println(TahoeTonality.relationship(Integer.parseInt(cells[0]),Integer.parseInt(cells[1])));}
 }
}'''
with tempfile.TemporaryDirectory(prefix='tonality-',dir=ROOT/'stage2/build') as tmp:
    runner=Path(tmp)/'TonalityOracleRunner.java';runner.write_text(harness,encoding='utf-8')
    subprocess.run([str(jdk/'javac.exe'),'-d',tmp,str(runner),
        str(ROOT/'stage2/android/src/TahoeTonality.java')],check=True)
    result=subprocess.run([str(jdk/'java.exe'),'-cp',tmp,'dev.amautomix.diagnostics.TonalityOracleRunner'],
        input=''.join(f'{a},{b}\n' for a,b in cases),capture_output=True,text=True,check=True)
    actual=list(map(int,result.stdout.splitlines()))
    assert len(actual)==len(expected)
    assert actual==expected,next((i,cases[i],a,b) for i,(a,b) in enumerate(zip(actual,expected)) if a!=b)
report={'plannerSha256':IMAGE_HASH,'cases':len(cases),'passed':True,'circleTables':tables,
        'scope':'complete original a3c50 relationship including original a3d68 and cache tables',
        'notCovered':['Android tonality encoding','structured-song optional wrapper','full Style9 decision']}
(ROOT/'stage2/evidence/all-styles-tonality-oracle.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('PASS:',len(cases),'complete original tonality relationships match Java')
