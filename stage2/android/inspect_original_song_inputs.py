"""Resolve original structured-song witness getters to reflected stored fields.

Uses the pinned image and its 25A354 cache. No guessed property ordering: getter
metadata offsets are checked against the nominal field-offset-vector index.
"""
import json
import struct
import sys
from pathlib import Path
from mmap import mmap, ACCESS_READ
from contextlib import ExitStack
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'stage2/apple-schedule'))
from inspect_swift import CacheReader
from build import IMAGE_HASH, sha256
from automation_assembly import BASE

image = (ROOT/'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes()
assert sha256(image).hexdigest() == IMAGE_HASH
cache_path = ROOT.parent/'am_automix/stage2/build/macos-cache/25A354__MacBookPro17,1/System/Library/dyld/dyld_shared_cache_arm64e'
with ExitStack() as stack:
    caches = [stack.enter_context(mmap(stack.enter_context(path.open('rb')).fileno(),0,access=ACCESS_READ))
              for path in (cache_path,Path(str(cache_path)+'.01'))]
    cache = CacheReader(caches)
    fieldmd = 0x2722199f4
    nominal = cache.relative_target(cache.relative_target(fieldmd)+1)
    assert cache.context_name(nominal).endswith('.MusicKitStructuredSong')
    flags,parent,name,access,fields,count,vector = cache.unpack('<7I',nominal)
    _,_,_,stride,nfields = cache.unpack('<iiHHI',fieldmd)
    assert nfields==count==17
    field_names = [cache.text(cache.relative_target(fieldmd+16+stride*i+8)) for i in range(count)]
    enum_fields = {}
    for address,kind,label,expected_names in [
        (0x272219800,2,'tonalityMode',['major','minor','neutral']),
        (0x272219834,2,'tonalityTonic',['aFlat','a','bFlat','b','c','dFlat','d','eFlat','e','f','gFlat','g']),
        (0x2722197a4,0,'tonalityMap',['start','main','end']),
        (0x272219264,0,'melodicnessMap',['start','main','end'])]:
        _,_,actual_kind,step,n = cache.unpack('<iiHHI',address)
        names=[cache.text(cache.relative_target(address+16+step*i+8)) for i in range(n)]
        assert actual_kind==kind and names==expected_names
        enum_fields[label]=names
    # SongStructure's fixed metadata accessor returns29a902408. Verify
    # the actual offset vector, rather than assuming reflected fields are packed.
    structure_fieldmd = 0x272219728
    structure_nominal = cache.relative_target(cache.relative_target(structure_fieldmd)+1)
    assert cache.context_name(structure_nominal).endswith('.SongStructure')
    _,_,_,_,_,structure_count,structure_vector = cache.unpack('<7I',structure_nominal)
    assert structure_count == 9 and structure_vector == 2
    structure_accessor = cache.relative_target(structure_nominal+12)
    assert structure_accessor == 0x2721a385c
    accessor_code = list(Cs(CS_ARCH_ARM64,CS_MODE_ARM).disasm(
        image[structure_accessor-BASE:structure_accessor-BASE+16],structure_accessor))
    assert [(i.mnemonic,i.op_str) for i in accessor_code] == [
        ('adrp','x0, #0x29a902000'),('add','x0, x0, #0x408'),('mov','x1, #0'),('ret','')]
    _,_,_,structure_stride,_ = cache.unpack('<iiHHI',structure_fieldmd)
    structure_names = [cache.text(cache.relative_target(structure_fieldmd+16+structure_stride*i+8))
                       for i in range(structure_count)]
    structure_offsets = cache.unpack('<9I',0x29a902408+structure_vector*8)
    assert structure_names == ['events','beatEvents','downbeatEvents','segmentBoundaryEvents',
        'sectionBoundaryEvents','bars','segments','sections','beatStabilityMap']
    assert structure_offsets == (0,8,16,24,32,40,48,56,64)
    enum_fields['songStructureOffsets'] = dict(zip(structure_names,structure_offsets))
    # Direct conformance descriptor discovered through __swift5_proto.
    conformance = 0x27221da80
    assert cache.relative_target(conformance+4)==nominal
    assert cache.unpack('<I',conformance+12)[0]>>3&7==0
    witness = cache.relative_target(conformance+8)
    expected = {0x18:'minimumOutgoingStartSongTime',0x20:'minimumOutgoingEndSongTime',
                0x28:'maximumIncomingEndSongTime',0x48:'genreTree',0x58:'structure',0x60:'vocalActivityMap',0x68:'loudnessMap',
                0x70:'tonality',0x78:'acousticness',0x80:'danceability',0x88:'melodicness'}
    decoder = Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    rows=[]
    for slot,field in expected.items():
        raw = cache.unpack('<Q',witness+slot)[0]
        assert raw>>63==1
        target = cache.shared_base+(raw&0xffffffff)
        instructions = list(decoder.disasm(image[target-BASE:target-BASE+32],target))
        load = next(i for i in instructions if i.mnemonic=='ldrsw' and '[x0,' in i.op_str)
        offset = int(load.op_str.split('#')[1].split(']')[0],0)
        index = (offset-vector*8)//4
        assert offset==vector*8+index*4 and field_names[index]==field
        rows.append({'slot':hex(slot),'getter':hex(target),'metadataOffset':hex(offset),
                     'fieldIndex':index,'field':field})
report={'plannerSha256':IMAGE_HASH,'nominal':hex(nominal),'conformance':hex(conformance),
        'witness':hex(witness),'fieldOffsetVectorWords':vector,'getters':rows,'reflectedFields':enum_fields}
output=ROOT/'stage2/evidence/all-styles-song-input-witness.json'
output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
for row in rows: print(row)
print('PASS: eleven concrete getters match original reflected stored fields')
