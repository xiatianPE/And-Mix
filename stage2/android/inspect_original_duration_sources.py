"""Pin original planning-duration sources and preservation, not whole resolution.
No Android mapping or decoder equivalence is asserted.
"""
import json,sys
from pathlib import Path
from mmap import mmap,ACCESS_READ
from contextlib import ExitStack
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'stage2/apple-schedule'))
from inspect_swift import CacheReader
from automation_assembly import BASE
from build import IMAGE_HASH,sha256
image=(ROOT/'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes();assert sha256(image).hexdigest()==IMAGE_HASH
path=ROOT.parent/'am_automix/stage2/build/macos-cache/25A354__MacBookPro17,1/System/Library/dyld/dyld_shared_cache_arm64e'
with ExitStack() as stack:
 maps=[stack.enter_context(mmap(stack.enter_context(q.open('rb')).fileno(),0,access=ACCESS_READ)) for q in [path,Path(str(path)+'.01')]]
 cache=CacheReader(maps)
 # Song.Analysis.musicKit's indirect symbolic reference resolves its actual payload type.
 symbolic=cache.relative_target(0x27221a744+4);assert cache.unpack('<B',symbolic)[0]==2
 indirect=cache.relative_target(symbolic+1);raw=cache.unpack('<Q',indirect)[0]
 nominal=cache.shared_base+(raw&0xffffffff)
 assert nominal==0x272229ab0 and cache.context_name(nominal).endswith('.Song.MusicKitAnalysis')
 fields=cache.relative_target(nominal+16);assert fields==0x27221a7bc
 _,_,_,stride,n=cache.unpack('<iiHHI',fields)
 names=[cache.text(cache.relative_target(fields+16+i*stride+8)) for i in range(n)]
 assert names==['genres','duration','audioAnalysis','flexAnalysis','spatialTimingInformation']
 genres=cache.relative_target(fields+16+4);duration=cache.relative_target(fields+16+stride+4)
 assert bytes(cache.unpack('<3B',genres))==b'Say' # Swift Array: one word.
 assert bytes(cache.unpack('<5B',duration))==b'SdSg\0' # Optional<Double>.
 # The source fallback is the Song.duration Optional<Double> at the second field.
 song=0x27221a870;_,_,_,step,count=cache.unpack('<iiHHI',song)
 songNames=[cache.text(cache.relative_target(song+16+i*step+8)) for i in range(count)]
 assert songNames==['id','duration','analysis','context']
 songDuration=cache.relative_target(song+16+step+4)
 assert bytes(cache.unpack('<5B',songDuration))==b'SdSg\0'
decoder=Cs(CS_ARCH_ARM64,CS_MODE_ARM);decoder.detail=True
checks=[
 (0x2721af44c,'ldr','x23, [x22, #0x10]'),(0x2721af450,'ldrb','w24, [x22, #0x18]'),
 (0x2721af4ac,'mov','x26, x23'),(0x2721af4b0,'tbz','w24, #0, #0x2721af624'),
 (0x2721af5f8,'ldr','x26, [x25, #8]'),(0x2721af5fc,'ldrb','w27, [x25, #0x10]'),
 (0x2721af61c,'cmp','w27, #1'),(0x2721af620,'b.eq','#0x2721af4b4'),
 (0x2721af624,'fmov','d0, x26'),(0x2721af680,'fmov','d1, d0'),
 (0x2721aee14,'fmov','d8, d0'),(0x2721af060,'fmov','d0, d8'),(0x2721af070,'bl','#0x2721af6cc'),
 (0x2721af6fc,'fmov','d9, d0'),(0x2721af8f0,'fmov','d0, d9'),(0x2721af900,'bl','#0x2721a51c4'),
 (0x2721a5208,'fmov','d8, d0'),(0x2721a53a8,'fmov','d0, d8'),(0x2721a53b8,'bl','#0x2721a5bdc'),
 (0x2721a5c18,'fmov','d8, d0'),(0x2721a617c,'fmov','d0, d8'),(0x2721a53bc,'fmov','d9, d0')]
for address,mnemonic,operand in checks:
 i=next(decoder.disasm(image[address-BASE:address-BASE+4],address));assert (i.mnemonic,i.op_str)==(mnemonic,operand)
# Until return-value copy, d8 is only written by its input capture. Calls must
# obey the arm64 Swift ABI's preserved low64 bits of v8; no local replacement.
writes=[]
for i in decoder.disasm(image[0x2721a5c04-BASE:0x2721a617c-BASE],0x2721a5c04):
 _,written=i.regs_access()
 if any(i.reg_name(reg) in ['d8','s8','h8','b8','q8','v8'] for reg in written):writes.append(i.address)
assert writes==[0x2721a5c18]
report={'plannerSha256':IMAGE_HASH,'passed':True,'musicKitAnalysisNominal':hex(nominal),'fields':names,
 'musicKitDurationStorage':{'valueOffset':8,'optionalTagOffset':16},
 'songDurationStorage':{'valueOffset':16,'optionalTagOffset':24},
 'durationMapLocalPlanningRegisterWrites':[hex(a) for a in writes],
 'scope':'reflected duration payloads, branch/load/call provenance and local planning-duration preservation',
 'notCovered':['whole optional decoder and error paths','spatial-duration adjustment','Android source equivalence','MusicKitAnalysis producer','whole qualification']}
(ROOT/'stage2/evidence/all-styles-duration-source-provenance.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('PASS: MusicKit analysis duration / Song duration sources and planning-value preservation pinned')
