"""Pin shared structured timing dispatch and equal8/9/12 rate declarations.
Static provenance check; not a whole scheduling execution oracle.
"""
import json,sys,struct
from pathlib import Path
from contextlib import ExitStack
from mmap import mmap,ACCESS_READ
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'stage2/apple-schedule'))
from inspect_swift import CacheReader
from build import IMAGE_HASH,sha256
from automation_assembly import BASE
from fallback_style import read_styles,RESOURCE,STYLE_HASH
image=(ROOT/'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes()
assert sha256(image).hexdigest()==IMAGE_HASH
cache_path=ROOT.parent/'am_automix/stage2/build/macos-cache/25A354__MacBookPro17,1/System/Library/dyld/dyld_shared_cache_arm64e'
with ExitStack() as stack:
 cache=CacheReader([stack.enter_context(mmap(stack.enter_context(p.open('rb')).fileno(),0,access=ACCESS_READ)) for p in(cache_path,Path(str(cache_path)+'.01'))])
 expected={8:0x2721949bc,16:0x2721949c0,24:0x2721949bc,32:0x2721949c0,
 40:0x2721949c4,48:0x272194e4c,56:0x272194e50,64:0x2721949c4,
 72:0x2721949c8,80:0x272194e54,88:0x272194e58,96:0x2721949f8}
 for slot,target in expected.items():
  raw=cache.unpack('<Q',0x29a900630+slot)[0]
  assert raw>>63 and cache.shared_base+(raw&0xffffffff)==target
 nominal=cache.relative_target(0x27221bb10+4)
 assert cache.context_name(nominal).endswith('.StructuredScheduleCalculator')
decoder=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
def instructions(start,end):return list(decoder.disasm(image[start-BASE:end-BASE],start))
selection=instructions(0x27219568c,0x272195708)
assert (selection[0].mnemonic,selection[0].op_str)==('ldrb','w8, [sp, #0xaa]')
assert (selection[1].mnemonic,selection[1].op_str)==('tbz','w8, #0, #0x2721956c8')
# Structured arm chooses metadata618 and witness630; no style-ID branch.
arm=instructions(0x2721956c8,0x272195708)
assert [i.op_str for i in arm if i.mnemonic=='add' and i.op_str.startswith(('x8,','x9,'))]==['x8, x8, #0x630','x9, x9, #0x618']
assert not any(i.mnemonic.startswith(('b.','cb','tb')) for i in arm)
resource=ROOT/'stage2/build/macos-resources'/RESOURCE
styles=read_styles(resource)
rates={style:{lane:[effect for effect in effects if effect['name']=='TimeStretching']
 for lane,effects in styles[style]['instructions'].items()} for style in (8,9,12)}
assert rates[8]==rates[9]==rates[12]
assert all(styles[style]['offset']=={'relative':0} for style in(8,9,12))
assert [styles[style]['duration'] for style in(8,9,12)]==[8,8,16]
report={'plannerSha256':IMAGE_HASH,'styleResourceSha256':STYLE_HASH,'passed':True,
 'structuredWitness':'0x29a900630','nominal':hex(nominal),
 'styles':[8,9,12],'identicalRateDeclarations':rates[8],
 'scope':'static shared timing dispatch, actual witness targets and identical rate/offset declarations',
 'notCovered':['complete schedule execution','previous state integration','unified policy selection']}
(ROOT/'stage2/evidence/all-styles-beat-timing-family.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('PASS: shared structured timing dispatch,12 witness slots and equal8/9/12 rate/offset declarations')
