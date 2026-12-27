"""Replay current ARM64 candidate adapter locally; this is not the complete original selector."""
import argparse,json,os,struct,sys
from pathlib import Path
from hashlib import sha256
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"stage2/apple-schedule"))
from verify_boundaries import machine,load_symbol,execute,ELF_BASE,STACK
from elftools.elf.elffile import ELFFile
from unicorn.arm64_const import UC_ARM64_REG_X22,UC_ARM64_REG_X24,UC_ARM64_REG_PC
from automation_assembly import BASE
from build import IMAGE_HASH
from unicorn.arm64_const import UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2,UC_ARM64_REG_X3,UC_ARM64_REG_X4,UC_ARM64_REG_X5,UC_ARM64_REG_X6,UC_ARM64_REG_X7,UC_ARM64_REG_D0
REGS=[UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2,UC_ARM64_REG_X3,UC_ARM64_REG_X4,UC_ARM64_REG_X5,UC_ARM64_REG_X6,UC_ARM64_REG_X7]

def run(data):
 library=ROOT/"stage2/build/apple-schedule/libam_apple_schedule.so"
 manifest=json.loads((library.parent/"native-build.json").read_text())
 # Refuse unverified changes to any recorded native build input.
 for path,digest in manifest["inputs"].items():
  if sha256(Path(path).read_bytes()).hexdigest()!=digest:raise ValueError("Native input mismatch: "+path)
 cpu=machine();load_symbol(cpu,library,"am_apple_build_candidate_ranges")
 with library.open("rb") as stream:
  symbols={symbol.name:ELF_BASE+symbol["st_value"] for symbol in ELFFile(stream).get_section_by_name(".dynsym").iter_symbols()}
 def call(name,args,seconds=None):
  registers=dict(zip(REGS,args))
  for index,value in enumerate(args[8:]):cpu.mem_write(STACK+0x10000+index*8,struct.pack("<Q",value))
  if seconds is not None:registers[UC_ARM64_REG_D0]=struct.unpack("<Q",struct.pack("<d",seconds))[0]
  execute(cpu,symbols[name],registers)
  return cpu.reg_read(UC_ARM64_REG_X0)
 original=Path(os.environ.get("AM_PLANNER_IMAGE",
  ROOT/"stage2/build/frameworks/_SonicKit_MusicKit_Packages")).read_bytes()
 if sha256(original).hexdigest()!=IMAGE_HASH:raise ValueError("Original image digest mismatch")
 oracle=machine();entry,stop=0x2721b726c,0x2721b7298
 oracle.mem_map(entry & -4096,4096)
 oracle.mem_write(entry,original[entry-BASE:stop-BASE])
 def original_grid(phrase,index):
  # Enter after the two original witness getters; execute the original subtraction/remainder predicate.
  oracle.reg_write(UC_ARM64_REG_X24,index);oracle.reg_write(UC_ARM64_REG_X0,phrase)
  oracle.reg_write(UC_ARM64_REG_X22,4)
  try:
   oracle.emu_start(entry,stop,count=100)
  except Exception:
   return None
  if oracle.reg_read(UC_ARM64_REG_PC)!=stop:return None
  return bool(oracle.reg_read(UC_ARM64_REG_X0))
 results={}
 for lane in ("lead","follow"):
  events=data[lane]["events"];segments=data[lane]["segments"]
  if len(events)>2000 or len(segments)>200:raise ValueError("Bounded replay inputs exceeded")
  nonshort={};n=-1;down=[]
  for ordinal,(time,scale,amplitude) in enumerate(events):
   if scale==0:continue
   n+=1;nonshort[ordinal]=n
   if scale>=2:down.append((ordinal,time,n,scale==3))
  sections=[d for d in down if d[3]]
  phrase=None;previous=None;boundary=sections[0] if sections else None
  for beat in sections:
   if previous and (beat[2]-previous[2])%4==0:boundary=previous;break
   previous=beat
  if boundary:phrase=next((d[2] for d in down if d[2]==boundary[2]%4),None)
  stable=[]
  for first,last,bpm in segments:
   if first not in nonshort or last not in nonshort:raise ValueError("Stable range endpoint missing")
   stable.append((first,events[first][0],nonshort[first],nonshort[last]))
  grid,sectionptr,stableptr,beatptr,ends,out,countptr=0x100000,0x102000,0x104000,0x106000,0x10e000,0x110000,0x120000
  for address,rows,fmt in [(grid,down,"<qdq"),(sectionptr,sections,"<qdq"),(stableptr,stable,"<qdqq")]:
   cpu.mem_write(address,b"".join(struct.pack(fmt,*row[:3] if fmt=="<qdq" else row) for row in rows))
  cpu.mem_write(beatptr,b"".join(struct.pack("<qd",i,e[0]) for i,e in enumerate(events)))
  duration=data[lane+"CatalogMs"]/1000;preferred=min(duration,2) if duration<60 else (duration-30)*0.5
  limit=duration-preferred if lane=="lead" else min(preferred,60)
  capacity=len(down) if lane=="lead" else len(sections)
  cpu.mem_write(countptr,bytes(8))
  if lane=="lead":
   cpu.mem_write(countptr+8,struct.pack("<q",phrase if phrase is not None else -1))
   ok=call("am_apple_outgoing_end_downbeats",[countptr+8 if phrase is not None else 0,grid,len(down),ends,capacity,countptr],limit)
  else:ok=call("am_apple_incoming_end_downbeats",[sectionptr,len(sections),16,ends,capacity,countptr],limit)
  if not ok:raise ValueError("Endpoint adapter failed")
  selected=struct.unpack("<Q",cpu.mem_read(countptr,8))[0]
  ok=call("am_apple_build_candidate_ranges",[ends,selected,16,grid,len(down),stableptr,len(stable),beatptr,len(events),out,capacity,countptr])
  if not ok:raise ValueError("Candidate adapter failed")
  count=struct.unpack("<Q",cpu.mem_read(countptr,8))[0]
  candidates=[struct.unpack("<qdqqdq",cpu.mem_read(out+i*48,48)) for i in range(count)]
  grid_checks=[]
  if lane=="lead" and phrase is not None:
   grid_checks=[dict(event=d[0],seconds=d[1],bar=d[2],originalModuloPredicate=original_grid(phrase,d[2])) for d in down if d[1]>=limit]
  results[lane]=dict(firstPhraseBar=phrase,timeLimit=limit,selectedEndpoints=selected,stableRanges=len(stable),candidates=candidates,
                     originalGridPredicateGivenMappedIndices=grid_checks)
 return dict(scope="current ARM64 C candidate adapter with exported Android input mapping; full original selector NOT executed",nativeSha256=sha256(library.read_bytes()).hexdigest(),lanes=results)

if __name__=="__main__":
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("snapshot",type=Path);args=parser.parse_args()
 print(json.dumps(run(json.loads(args.snapshot.read_text(encoding="utf-8"))),indent=2))
