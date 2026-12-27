"""Pin the original GenreTree input shape and hierarchy validation diagnostics.

This does not execute a7510, decode a real genres payload, or prove any Android
response contains the hierarchy. It only proves that the original input is a
forest of Genre{id,subgenres} and that the builder validates root/orphan/main.
"""
import json, sys
from pathlib import Path
from mmap import mmap, ACCESS_READ
from contextlib import ExitStack
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'stage2/apple-schedule'))
from inspect_swift import CacheReader
from build import IMAGE_HASH, sha256
image = (ROOT/'stage2/build/frameworks/_SonicKit_MusicKit_Packages').read_bytes()
assert sha256(image).hexdigest() == IMAGE_HASH
cache_path = ROOT.parent/'am_automix/stage2/build/macos-cache/25A354__MacBookPro17,1/System/Library/dyld/dyld_shared_cache_arm64e'
with ExitStack() as stack:
    caches = [stack.enter_context(mmap(stack.enter_context(p.open('rb')).fileno(), 0, access=ACCESS_READ))
              for p in (cache_path, Path(str(cache_path)+'.01'))]
    cache = CacheReader(caches)
    # TransitionPlanner.Genre: exactly id, subgenres.
    genre_fields = 0x272219054
    _, _, _, stride, count = cache.unpack('<iiHHI', genre_fields)
    names = [cache.text(cache.relative_target(genre_fields+16+stride*i+8)) for i in range(count)]
    assert names == ['id', 'subgenres'], names
    # MusicKitAnalysis.genres is an Array field; its mangled element type is indirect.
    analysis_fields = 0x27221a7bc
    _, _, _, astride, acount = cache.unpack('<iiHHI', analysis_fields)
    arecords = []
    for index in range(acount):
        record = analysis_fields+16+astride*index
        arecords.append(cache.text(cache.relative_target(record+8)))
    assert arecords == ['genres', 'duration', 'audioAnalysis', 'flexAnalysis',
                        'spatialTimingInformation'], arecords
    genres_record = analysis_fields+16
    type_target = genres_record+4+cache.unpack('<i', genres_record+4)[0]
    cache_bytes, offset = cache.locate(type_target, 8)
    mangled_prefix = bytes(cache_bytes[offset:offset+3])
    assert mangled_prefix == b'Say', mangled_prefix  # Array<...>
    # Builder diagnostics present in the pinned planner image.
    required = [
        b'Genre hierarchy contains more than one root genre.',
        b'Genre hierarchy contains orphaned subgenres.',
        b'Main genre not identified.',
    ]
    positions = {}
    for text in required:
        position = image.find(text)
        assert position >= 0, text
        positions[text.decode()] = hex(position+0x272193000)
report = {
    'plannerSha256': IMAGE_HASH,
    'passed': True,
    'genreFields': names,
    'musicKitAnalysisFields': arecords,
    'genresFieldTypePrefix': mangled_prefix.decode(),
    'diagnostics': positions,
    'scope': 'reflected field names, Array field type prefix and pinned diagnostic strings',
    'notCovered': ['a7510 execution', 'real genres payload schema', 'Android response hierarchy',
                   'main/descendant/significant construction', 'genre-filter admission'],
}
(ROOT/'stage2/evidence/all-styles-genre-tree-input.json').write_text(
    json.dumps(report, indent=2)+'\n', encoding='utf-8')
print('PASS: Genre{id,subgenres}, MusicKitAnalysis.genres Array and hierarchy diagnostics pinned')
