"""Compare Java raw-sequence helper with original ARM64 zip/reduction blocks.

Swift allocation/ARC and slice construction are replaced by fixed storage.
Candidate filtering, tempo alignment, enum provenance and eligibility are NOT tested.
"""
import json
from pathlib import Path
from random import Random
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'stage2/apple-schedule'))
from verify_boundaries import machine, execute, ARRAY, OUT, STOP, PAGE, STACK
from automation_assembly import BASE
from build import IMAGE_HASH, sha256
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import *

image = (ROOT / 'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes()
assert sha256(image).hexdigest() == IMAGE_HASH
cpu = machine()
page = 0x2721a4000
cpu.mem_map(page, PAGE)
cpu.mem_write(page, image[page-BASE:page-BASE+PAGE])
cpu.mem_map(0x2721b9000, PAGE)
cpu.mem_write(0x2721b9000, image[0x2721b9000-BASE:0x2721ba000-BASE])
projected = []

def hook(uc, pc, size, user):
    if pc == 0x2721a4340:
        uc.reg_write(UC_ARM64_REG_X22,OUT)
        uc.reg_write(UC_ARM64_REG_PC,0x2721a4348)
    elif pc == 0x2721a4358:
        uc.reg_write(UC_ARM64_REG_X19,OUT)
        uc.reg_write(UC_ARM64_REG_PC,0x2721a4360)
    elif pc == 0x2721a437c:  # capture original inclusive-filter result, replace storage
        projected.append(uc.reg_read(UC_ARM64_REG_X27))
        uc.reg_write(UC_ARM64_REG_PC,0x2721a43cc)
    elif pc == 0x2721a4400:
        uc.mem_write(OUT+16,struct.pack('<Q',len(projected)))
        uc.mem_write(OUT+32,bytes(projected) or b'\0')
        uc.reg_write(UC_ARM64_REG_X0,OUT)
        uc.reg_write(UC_ARM64_REG_X30,STOP)
        uc.reg_write(UC_ARM64_REG_PC,0x2721a45dc)
    elif pc == 0x2721b957c:  # scalar predicate established; skip epilogue
        uc.reg_write(UC_ARM64_REG_PC, STOP)
    elif pc == 0x2721a476c:  # fixed unique output buffer; skip ARC
        uc.reg_write(UC_ARM64_REG_PC, 0x2721a477c)
    elif pc == 0x2721a47f4:  # skip ARC cleanup, retain reduction
        uc.reg_write(UC_ARM64_REG_PC, 0x2721a4810)
    elif pc == 0x2721a4814:
        uc.reg_write(UC_ARM64_REG_X30, pc+4)
        uc.reg_write(UC_ARM64_REG_PC, 0x2721a45dc)
    elif pc == 0x2721a482c:  # boolean established; skip ARC/epilogue
        uc.reg_write(UC_ARM64_REG_X0, uc.reg_read(UC_ARM64_REG_X21))
        uc.reg_write(UC_ARM64_REG_PC, STOP)
cpu.hook_add(UC_HOOK_CODE, hook)

def original(a, b):
    left, right = ARRAY+32, ARRAY+0x2000+32
    cpu.mem_write(left, bytes(a) or b'\0')
    cpu.mem_write(right, bytes(b) or b'\0')
    cpu.mem_write(OUT+16, struct.pack('<QQ', 0, 512))
    registers = {UC_ARM64_REG_X21:left, UC_ARM64_REG_X23:right,
        UC_ARM64_REG_X22:0, UC_ARM64_REG_X24:0, UC_ARM64_REG_X19:0,
        UC_ARM64_REG_X26:0, UC_ARM64_REG_X27:min(len(a),len(b)),
        UC_ARM64_REG_X28:min(len(a),len(b)), UC_ARM64_REG_X9:0,
        UC_ARM64_REG_X8:0, UC_ARM64_REG_X25:OUT}
    execute(cpu, 0x2721a471c, registers)
    return cpu.reg_read(UC_ARM64_REG_X0)

random = Random(9)
cases = [([],[]), ([5],[2]), ([0,3],[4,2]), ([255],[254])]
cases += [([a],[b]) for a in range(256) for b in range(256)]
cases += [(random.choices(range(6),k=random.randrange(65)),
           random.choices(range(6),k=random.randrange(65))) for _ in range(4096)]
expected = [original(a,b) for a,b in cases]
scalars = [0.0,0.25,1.0,float('nan'),float('inf'),-float('inf'),
           0.24999999999999997,1.0000000000000002]
scalars += [random.uniform(-2,3) for _ in range(1024)]
scalar_expected = []
for value in scalars:
    cpu.mem_write(STACK+0x10000+0x18,struct.pack('<d',value))
    execute(cpu,0x2721b9560,{})
    scalar_expected.append(cpu.reg_read(UC_ARM64_REG_X0))
range_cases = [(0,1,[(1,2,3)]),(2,2,[(1,2,3),(2,3,1)]),(0,1,[])]
for _ in range(1024):
    a=random.uniform(-1,4);b=a+random.uniform(0,4)
    regions=[]
    for _ in range(random.randrange(20)):
        c=random.uniform(-1,4);d=c+random.uniform(0,4)
        regions.append((c,d,random.randrange(6)))
    range_cases.append((a,b,regions))
range_expected=[]
for a,b,regions in range_cases:
    projected.clear()
    cpu.mem_write(ARRAY+0x3000,struct.pack('<dd',a,b))
    cpu.mem_write(ARRAY+0x4010,struct.pack('<Q',len(regions)))
    cpu.mem_write(ARRAY+0x4020,b''.join(struct.pack('<ddBB6x',c,d,0,s) for c,d,s in regions) or b'\0')
    execute(cpu,0x2721a4314,{UC_ARM64_REG_X0:ARRAY+0x3000,UC_ARM64_REG_X1:ARRAY+0x4000})
    range_expected.append(cpu.reg_read(UC_ARM64_REG_X0))
jdk = ROOT / 'stage2/build/deps/zulu21.54.201-ca-jdk21.0.13.1-win_x64/bin'
harness = '''package dev.amautomix.diagnostics;
import java.io.*;
public class ClassificationOracleRunner {
 static double number(String s){return Double.longBitsToDouble(Long.parseUnsignedLong(s,16));}
 static byte[] parse(String s) {
  if(s.equals("-"))return new byte[0];
  String[] cells=s.split(","); byte[] result=new byte[cells.length];
  for(int i=0;i<cells.length;i++)result[i]=(byte)Integer.parseInt(cells[i]);
  return result;
 }
 public static void main(String[] args)throws Exception {
  var input=new BufferedReader(new InputStreamReader(System.in));String line;
  while((line=input.readLine())!=null){var sides=line.split("\\t");
   if(sides[0].equals("R")) {
    var regions=new java.util.ArrayList<TahoeClassificationOverlap.VocalRegion>();
    for(int i=3;i<sides.length;i++) {var r=sides[i].split(",");
     regions.add(new TahoeClassificationOverlap.VocalRegion(number(r[0]),number(r[1]),Integer.parseInt(r[2])));}
    System.out.println(TahoeClassificationOverlap.activity(number(sides[1]),number(sides[2]),regions));continue;
   }
   if(sides[0].equals("S")) {
    double value=Double.longBitsToDouble(Long.parseUnsignedLong(sides[1],16));
    System.out.println(TahoeClassificationOverlap.styleNineEligibility(3,value,null)?1:0);continue;
   }
   System.out.println(TahoeClassificationOverlap.test(parse(sides[0]),parse(sides[1]))?1:0);}
 }
}'''
with tempfile.TemporaryDirectory(prefix='classification-',dir=ROOT/'stage2/build') as tmp:
    runner = Path(tmp)/'ClassificationOracleRunner.java'
    runner.write_text(harness, encoding='utf-8')
    subprocess.run([str(jdk/'javac.exe'),'-d',tmp,str(runner),
        str(ROOT/'stage2/android/src/TahoeClassificationOverlap.java')],check=True)
    def cells(values): return ','.join(map(str,values)) or '-'
    payload = ''.join(cells(a)+'\t'+cells(b)+'\n' for a,b in cases)
    payload += ''.join('S\t'+struct.pack('>d',v).hex()+'\n' for v in scalars)
    def number(value): return struct.pack('>d',value).hex()
    payload += ''.join('R\t'+number(a)+'\t'+number(b)+''.join('\t'+number(c)+','+number(d)+','+str(s)
        for c,d,s in regions)+'\n' for a,b,regions in range_cases)
    run = subprocess.run([str(jdk/'java.exe'),'-cp',tmp,
        'dev.amautomix.diagnostics.ClassificationOracleRunner'],input=payload,
        capture_output=True,text=True,check=True)
    actual = list(map(int,run.stdout.splitlines()))
    expected += scalar_expected
    expected += range_expected
    assert len(actual)==len(expected)
    assert actual == expected, next((i,x,y) for i,(x,y) in enumerate(zip(actual,expected)) if x!=y)
report = {'plannerSha256':IMAGE_HASH,'cases':len(cases),'scalarCases':len(scalars),
    'rangeCases':len(range_cases),'passed':True,
    'scope':'original classification zip/min/max blocks vs Java; prealigned raw sequences only',
    'notCovered':['classification source','candidate filtering','tempo alignment','style9 eligibility']}
destination = ROOT/'stage2/evidence/all-styles-classification-oracle.json'
destination.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('PASS:',len(cases),'original ARM64 classification comparisons match Java')
print('PASS:',len(scalars),'original ARM64 eligibility scalar predicates match Java')
print('PASS:',len(range_cases),'original ARM64 vocal range projections match Java')
