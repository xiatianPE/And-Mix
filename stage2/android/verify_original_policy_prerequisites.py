"""Original placement and max-complexity prerequisite branches vs Java.
No claim of complete qualification: genre, analysis and request adapters remain separate.
"""
import json,struct,subprocess,sys,tempfile
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'stage2/apple-schedule'))
from verify_boundaries import machine,execute,ARRAY,STOP
from automation_assembly import BASE
from build import IMAGE_HASH,sha256
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import *
image=(ROOT/'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes()
assert sha256(image).hexdigest()==IMAGE_HASH
cpu=machine()
for page in [0x2721c7000,0x2721c9000,0x2721ca000,0x2721af000]:
 cpu.mem_map(page,4096);cpu.mem_write(page,image[page-BASE:page-BASE+4096])
placement=[(0x2721c78e0,0x2721c78ec,0x2721c7b58),
 (0x2721cac60,0x2721cac6c,0x2721cae68),
 (0x2721c9f90,0x2721c9f9c,0x2721ca0f8),
 (0x2721ca720,0x2721ca72c,0x2721ca870)]
ends={good:True for _,good,_ in placement};ends.update({bad:False for _,_,bad in placement})
ends.update({0x2721afac8:True,0x2721af978:False});outcome=None
def hook(uc,pc,size,user):
 global outcome
 if pc in ends:outcome=ends[pc];uc.reg_write(UC_ARM64_REG_PC,STOP)
cpu.hook_add(UC_HOOK_CODE,hook)
# Pin per-strategy complexity initialization and the shared gate call.
decoder=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
for address,expected in [(0x2721c78f0,('mov','w8, #3')),(0x2721cac70,('mov','w8, #2')),
                         (0x2721c9fa0,('strb','w8, [sp, #0x50]')),
                         (0x2721ca730,('strb','wzr, [sp, #0x50]'))]:
 ins=next(decoder.disasm(image[address-BASE:address-BASE+4],address));assert (ins.mnemonic,ins.op_str)==expected
for address in [0x2721c7900,0x2721cac80,0x2721c9fac,0x2721ca73c]:
 ins=next(decoder.disasm(image[address-BASE:address-BASE+4],address));assert (ins.mnemonic,ins.op_str)==('bl','#0x2721af940')
rows=[];expected=[]
for algorithm,(entry,good,bad) in enumerate(placement):
 for tag in range(256):
  cpu.mem_write(ARRAY+0x50,bytes([tag]));outcome=None
  execute(cpu,entry,{UC_ARM64_REG_X0:ARRAY});assert outcome is not None
  rows.append(f'{algorithm},{tag},3');expected.append('ELIGIBLE' if outcome else 'INELIGIBLE')
 for maximum in range(256):
  cpu.mem_write(ARRAY+0x78,bytes([maximum]));outcome=None
  execute(cpu,0x2721af96c,{UC_ARM64_REG_X20:ARRAY,UC_ARM64_REG_X19:3-algorithm});assert outcome is not None
  rows.append(f'{algorithm},1,{maximum}');expected.append('ELIGIBLE' if outcome else 'INELIGIBLE')
jdk=ROOT/'stage2/build/deps/zulu21.54.201-ca-jdk21.0.13.1-win_x64/bin'
harness="""package dev.amautomix.diagnostics;
import java.io.*;
public class QualificationOracleRunner {
 public static void main(String[] args)throws Exception {
  var input=new BufferedReader(new InputStreamReader(System.in));String line;
  while((line=input.readLine())!=null){var v=line.split(",");
   System.out.println(TahoePolicyQualification.evaluate(TahoePolicySelector.Algorithm.values()[Integer.parseInt(v[0])],Integer.parseInt(v[1]),Integer.parseInt(v[2]),15,true));
  }
 }
}"""
with tempfile.TemporaryDirectory(prefix='qualification-',dir=ROOT/'stage2/build') as tmp:
 source=Path(tmp)/'QualificationOracleRunner.java';source.write_text(harness,encoding='utf-8')
 subprocess.run([str(jdk/'javac.exe'),'-d',tmp,str(source),str(ROOT/'stage2/android/src/TahoePolicySelector.java'),str(ROOT/'stage2/android/src/TahoePolicyQualification.java')],check=True)
 result=subprocess.run([str(jdk/'java.exe'),'-cp',tmp,'dev.amautomix.diagnostics.QualificationOracleRunner'],input='\n'.join(rows)+'\n',capture_output=True,text=True,check=True)
 assert result.stdout.splitlines()==expected
report={'plannerSha256':IMAGE_HASH,'cases':len(rows),'passed':True,
 'complexities':{'beat':3,'smart':2,'deadAir':1,'fallback':0},
 'scope':'all four original placement branches and shared unsigned maximum-complexity comparison vs Java',
 'notCovered':['genre qualification','analysis availability','duration-mask production','Android placement/max adapters','whole eligibility functions']}
(ROOT/'stage2/evidence/all-styles-qualification-prerequisite-oracle.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('PASS:',len(rows),'original policy prerequisite branch results match Java')
