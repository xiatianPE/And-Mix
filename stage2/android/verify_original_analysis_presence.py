"""Original optional-presence branch oracle; resolved getters only.
Does not execute Swift getters, genre rules, or Beat-specific checks.
"""
import json, subprocess, sys, tempfile
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'stage2/apple-schedule'))
from verify_boundaries import machine, execute, STOP
from automation_assembly import BASE
from build import IMAGE_HASH, sha256
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import *
image=(ROOT/'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes()
assert sha256(image).hexdigest()==IMAGE_HASH
# algorithm, Java input index, optional-zero branch, present continuation, absent destination,
# witness slot load and its exact instruction. Concrete slot identities are separately
# verified by inspect_original_song_inputs.py.
gates=[
 (0,0,0x2721c79d4,0x2721c79d8,0x2721c7d80,0x2721c79b4,'x10, [x9, #0x58]!'),
 (0,1,0x2721c7a2c,0x2721c7a30,0x2721c7e60,0x2721c7a0c,'x10, [x9, #0x58]!'),
 (1,0,0x2721cad38,0x2721cad3c,0x2721cb048,0x2721cad1c,'x10, [x9, #0x58]!'),
 (1,1,0x2721cad78,0x2721cad7c,0x2721cb110,0x2721cad5c,'x10, [x9, #0x58]!'),
 (1,2,0x2721cadb0,0x2721cadb4,0x2721cb19c,0x2721cad9c,'x9, [x8, #0x68]!'),
 (1,3,0x2721cadd4,0x2721cadd8,0x2721cb264,0x2721cadc0,'x9, [x8, #0x68]!'),
 (2,2,0x2721ca060,0x2721ca064,0x2721ca2fc,0x2721ca04c,'x9, [x8, #0x68]!')]
cpu=machine();pages=set()
for _,_,entry,good,bad,slot,_ in gates:
 for pc in (entry,good,bad,slot):
  page=pc&~4095
  if page not in pages:
   cpu.mem_map(page,4096);cpu.mem_write(page,image[page-BASE:page-BASE+4096]);pages.add(page)
ends={good:True for _,_,_,good,_,_,_ in gates}
ends.update({bad:False for _,_,_,_,bad,_,_ in gates});outcome=None

def hook(uc,pc,size,user):
 global outcome
 if pc in ends: outcome=ends[pc];uc.reg_write(UC_ARM64_REG_PC,STOP)
cpu.hook_add(UC_HOOK_CODE,hook)
decoder=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
rows=[];expected=[]
for alg,index,entry,good,bad,slot,load in gates:
 ins=next(decoder.disasm(image[slot-BASE:slot-BASE+4],slot))
 assert (ins.mnemonic,ins.op_str)==('ldr',load)
 branch=next(decoder.disasm(image[entry-BASE:entry-BASE+4],entry))
 assert branch.mnemonic=='cbz' and branch.op_str.endswith(hex(bad))
 register=UC_ARM64_REG_X0 if branch.op_str.startswith('x0,') else UC_ARM64_REG_X8
 for pointer in range(256):
  outcome=None;execute(cpu,entry,{register:pointer});assert outcome is not None
  values=[1]*5;values[index]=int(pointer!=0)
  rows.append(','.join(map(str,[alg]+values)));expected.append(str(outcome).lower())
# Fallback between successful genre test and logging initialization has no analysis
# getters. Pin entire interval rather than inferring absence from selected matches.
segment=list(decoder.disasm(image[0x2721ca7d4-BASE:0x2721ca7e8-BASE],0x2721ca7d4))
assert [(i.mnemonic,i.op_str) for i in segment]==[
 ('adrp','x8, #0x2940a2000'),('ldr','x8, [x8, #0xee0]'),('cmn','x8, #1'),
 ('tbz','w20, #0, #0x2721ca9a0'),('b.ne','#0x2721cabc4')]
harness="""package dev.amautomix.diagnostics;
import java.io.*;
public class AnalysisPresenceOracleRunner {
 public static void main(String[] args)throws Exception {
  var input=new BufferedReader(new InputStreamReader(System.in));String line;
  while((line=input.readLine())!=null){var v=line.split(",");
   System.out.println(TahoePolicyQualification.analysisPrerequisites(
    TahoePolicySelector.Algorithm.values()[Integer.parseInt(v[0])],
    v[1].equals("1"),v[2].equals("1"),v[3].equals("1"),v[4].equals("1"),v[5].equals("1")));
  }
 }
}"""
jdk=ROOT/'stage2/build/deps/zulu21.54.201-ca-jdk21.0.13.1-win_x64/bin'
with tempfile.TemporaryDirectory(prefix='analysis-presence-',dir=ROOT/'stage2/build') as tmp:
 source=Path(tmp)/'AnalysisPresenceOracleRunner.java';source.write_text(harness,encoding='utf-8')
 subprocess.run([str(jdk/'javac.exe'),'-d',tmp,str(source),str(ROOT/'stage2/android/src/TahoePolicySelector.java'),str(ROOT/'stage2/android/src/TahoePolicyQualification.java')],check=True)
 result=subprocess.run([str(jdk/'java.exe'),'-cp',tmp,'dev.amautomix.diagnostics.AnalysisPresenceOracleRunner'],input='\n'.join(rows)+'\n',capture_output=True,text=True,check=True)
 assert result.stdout.splitlines()==expected
report={'plannerSha256':IMAGE_HASH,'cases':len(rows),'passed':True,
 'scope':'resolved optional presence branches against Java; fallback post-genre interval pinned',
 'notCovered':['Swift getters','Beat-specific structure and tempo checks','genre rules','Android absence semantics','whole eligibility functions'],
 'gates':[{'algorithm':alg,'inputIndex':index,'branch':hex(entry),'getterSlotLoad':hex(slot)} for alg,index,entry,_,_,slot,_ in gates]}
(ROOT/'stage2/evidence/all-styles-analysis-presence-oracle.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('PASS:',len(rows),'original optional-presence branch results match Java')
