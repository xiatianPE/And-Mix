"""Default Beat genre list provenance and original mode0 differential oracle.
Swift set conversion/hash implementation is represented by resolved Python sets.
"""
import json,struct,subprocess,sys,tempfile
from pathlib import Path
from mmap import mmap,ACCESS_READ
from contextlib import ExitStack
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'stage2/apple-schedule'))
from verify_boundaries import machine,execute,ARRAY,STOP
from inspect_swift import CacheReader
from automation_assembly import BASE
from build import IMAGE_HASH,sha256
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import *
image=(ROOT/'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes()
assert sha256(image).hexdigest()==IMAGE_HASH
cachepath=ROOT.parent/'am_automix/stage2/build/macos-cache/25A354__MacBookPro17,1/System/Library/dyld/dyld_shared_cache_arm64e'
with ExitStack() as stack:
 maps=[stack.enter_context(mmap(stack.enter_context(q.open('rb')).fileno(),0,access=ACCESS_READ)) for q in [cachepath,Path(str(cachepath)+'.01')]]
 cache=CacheReader(maps)
 assert cache.unpack('<Q',0x29a900178+16)[0]==2
 filters=[]
 for offset in [32,56]:
  a,b,tag=cache.unpack('<3Q',0x29a900178+offset)
  filters.append((cache.shared_base+(a&0xfffffffff),cache.shared_base+(b&0xfffffffff) if b else 0,tag))
 assert filters==[(0x29a8ff6c8,0x29a8ffa08,2),(0x29a8ff6c8,0,0)]
 assert cache.unpack('<Q',0x29a8ff6c8+16)[0]==50
 assert cache.unpack('<Q',0x29a8ffa08+16)[0]==95
# Pin default Beat constructor's list reference and ordered all-pass loop.
decoder=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
def check(address,mnemonic,operand):
 i=next(decoder.disasm(image[address-BASE:address-BASE+4],address))
 assert (i.mnemonic,i.op_str)==(mnemonic,operand)
for row in [(0x2721c92e8,'adrp','x8, #0x29a900000'),(0x2721c92ec,'add','x8, x8, #0x178'),
 (0x2721c92f0,'str','x8, [x19, #8]'),(0x2721c41d8,'ldr','x27, [x3, #0x10]'),
 (0x2721c4210,'bl','#0x2721997b0'),(0x2721c4218,'cmp','w8, #2'),
 (0x2721c421c,'b.eq','#0x2721c4240'),(0x2721c4230,'add','x28, x28, #0x18'),
 (0x2721c4234,'sub','x27, x27, #1'),(0x2721c4238,'cbnz','x27, #0x2721c41e4'),
 (0x2721c430c,'cmp','x27, #0'),(0x2721c4310,'cset','w0, eq')]:check(*row)
# The three lower algorithms build the same mode2 default filter, then
# test the same predicate result2. Their failure diagnostics use different callbacks.
for setup,call,compare,branch in [
 (0x2721c439c,0x2721c43c8,0x2721c43d0,0x2721c43d4),
 (0x2721c45cc,0x2721c45f8,0x2721c4600,0x2721c4604),
 (0x2721c47fc,0x2721c4828,0x2721c4830,0x2721c4834)]:
 check(setup,'adrp','x8, #0x29a8ff000');check(setup+4,'add','x8, x8, #0x6c8')
 check(setup+8,'adrp','x9, #0x29a8ff000');check(setup+12,'add','x9, x9, #0xa08')
 check(setup+16,'bl','#0x2721c9d5c');check(call,'bl','#0x2721997b0');check(compare,'cmp','w8, #2')
 ins=next(decoder.disasm(image[branch-BASE:branch-BASE+4],branch));assert ins.mnemonic=='b.eq'
check(0x2721c9d60,'mov','w8, #2');check(0x2721c9d64,'strb','w8, [x0, #0x30]')
cpu=machine();page=0x272199000;cpu.mem_map(page,4096);cpu.mem_write(page,image[page-BASE:page-BASE+4096])
cpu.mem_write(0x272199a98,struct.pack('<I',0xd503201f))
cpu.mem_write(0x272199b74,struct.pack('<I',0xd65f03c0))
noop={0x272199ad4,0x272199ad8,0x272199ae4,0x272199ae8,0x272199afc,0x272199b00,
 0x272199b04,0x272199b08,0x272199b24,0x272199b28,0x272199b34,0x272199b38,
 0x272199b4c,0x272199b50,0x272199b54,0x272199b58}
sets={}
def hook(uc,pc,size,user):
 if pc in noop:uc.reg_write(UC_ARM64_REG_PC,pc+4)
 elif pc in [0x272199af4,0x272199b44]:
  a=sets[uc.reg_read(UC_ARM64_REG_X0)];b=sets[uc.reg_read(UC_ARM64_REG_X1)]
  uc.reg_write(UC_ARM64_REG_X0,int(a.isdisjoint(b)));uc.reg_write(UC_ARM64_REG_PC,pc+4)
cpu.hook_add(UC_HOOK_CODE,hook)
# Actual IDs include allowed, denied-only, neither, and multiple allowed members.
ids=['4','3','999999','14'];rows=[];expected=[]
for a in range(-1,16):
 for b in range(-1,16):
  sets.clear();allowed=ARRAY+0x800;sets[allowed]={'4','14'}
  cpu.mem_write(allowed+16,struct.pack('<Q',2))
  for address,mask,arr in [(ARRAY,a,ARRAY+0x400),(ARRAY+0x100,b,ARRAY+0x600)]:
   values={v for i,v in enumerate(ids) if mask>=0 and mask&(1<<i)}
   sets[arr]=values;cpu.mem_write(arr+16,struct.pack('<Q',len(values)))
   cpu.mem_write(address,bytes(64));cpu.mem_write(address+8,struct.pack('<Q',0 if mask<0 else 1))
   cpu.mem_write(address+0x38,struct.pack('<Q',arr))
  execute(cpu,0x272199a98,{UC_ARM64_REG_X0:ARRAY,UC_ARM64_REG_X1:ARRAY+0x100,UC_ARM64_REG_X2:allowed})
  expected.append(str(cpu.reg_read(UC_ARM64_REG_X0)!=2).lower());rows.append(f'{a},{b}')
harness="""package dev.amautomix.diagnostics;
import java.io.*;import java.util.*;
public class BeatGenreOracleRunner {
 static TahoeGenreRule.GenreTree tree(int mask){if(mask<0)return null;
  var set=new HashSet<String>();var ids=new String[]{"4","3","999999","14"};
  for(int i=0;i<ids.length;i++)if((mask&(1<<i))!=0)set.add(ids[i]);
  return new TahoeGenreRule.GenreTree(null,Set.of(),set);}
 public static void main(String[] args)throws Exception{var r=new BufferedReader(new InputStreamReader(System.in));String l;
  while((l=r.readLine())!=null){var v=l.split(",");System.out.println(TahoeGenreRule.allowsBeatAdditional(tree(Integer.parseInt(v[0])),tree(Integer.parseInt(v[1]))));}}
}"""
jdk=ROOT/'stage2/build/deps/zulu21.54.201-ca-jdk21.0.13.1-win_x64/bin'
with tempfile.TemporaryDirectory(prefix='beat-genre-',dir=ROOT/'stage2/build') as tmp:
 source=Path(tmp)/'BeatGenreOracleRunner.java';source.write_text(harness,encoding='utf-8')
 subprocess.run([str(jdk/'javac.exe'),'-d',tmp,str(source),str(ROOT/'stage2/android/src/TahoePolicySelector.java'),str(ROOT/'stage2/android/src/TahoeGenreRule.java')],check=True)
 result=subprocess.run([str(jdk/'java.exe'),'-cp',tmp,'dev.amautomix.diagnostics.BeatGenreOracleRunner'],input='\n'.join(rows)+'\n',capture_output=True,text=True,check=True)
 assert result.stdout.splitlines()==expected
report={'plannerSha256':IMAGE_HASH,'cases':len(rows),'passed':True,'defaultBeatFilters':filters,
 'scope':'default Beat list and ordered all-pass loop pinned; original mode0 control flow with resolved sets compared to Java',
 'notCovered':['Swift hashing/set conversion','mode2 predicate differential','other policy callback semantics','Android genre tree source','whole qualification']}
(ROOT/'stage2/evidence/all-styles-beat-genre-oracle.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('PASS:',len(rows),'original Beat additional genre results match Java; default ordered filters verified')
