"""Export AutoMix song/pair inputs from module logs into a durable JSON catalog.

Usage:
    python stage2/android/export_automix_inputs.py stage2/build/runtime-*.log

Reads `tahoe-debug-song` and `tahoe-debug-input` lines, resolves display names
from stage2/evidence/song-names.json (keyed by storeId) and merges into
stage2/evidence/all-styles-song-input-catalog.json. The catalog records observed
inputs only; it does not claim that a transition was executed or sounded correct.
"""
import json
import re
import sys
from pathlib import Path

LINE = re.compile(r'^\d\d-\d\d \d\d:\d\d:\d\d\.\d+ I/AMAutoMixDiag\(\s*(\d+)\): tNs=(\d+) (.*)$')
ROOT = Path(__file__).resolve().parents[2]
NAMES = ROOT / 'stage2' / 'evidence' / 'song-names.json'
CATALOG = ROOT / 'stage2' / 'evidence' / 'all-styles-song-input-catalog.json'

SCALARS = (
    'leadBpm', 'followBpm', 'leadSegments', 'followSegments', 'leadTimeSig',
    'followTimeSig', 'leadVocals', 'followVocals', 'leadTonality',
    'followTonality', 'leadMelodicness', 'followMelodicness',
    'leadAcousticness', 'followAcousticness', 'leadDanceability',
    'followDanceability', 'leadCatalogMs', 'followCatalogMs',
)


def value(message, key, pattern=r'([^ ]+)'):
    match = re.search(r'(?:^| )' + re.escape(key) + '=' + pattern, message)
    return match.group(1) if match else None


def text_field(message, key, stop):
    match = re.search(re.escape(key) + r'=(.*?) (?=' + stop + r'=)', message)
    if match is None:
        match = re.search(re.escape(key) + r'=(.*)$', message)
    return match.group(1).strip() if match else None


def read_text(path):
    data = Path(path).read_bytes()
    if data.startswith(b'\xff\xfe') or data.startswith(b'\xfe\xff'):
        return data.decode('utf-16', errors='replace')
    return data.decode('utf-8', errors='replace')


def as_number(raw):
    try:
        number = float(raw)
    except (TypeError, ValueError):
        return raw
    return int(number) if number.is_integer() else number


def main(paths):
    names = json.loads(NAMES.read_text(encoding='utf-8')) if NAMES.exists() else {}
    catalog = json.loads(CATALOG.read_text(encoding='utf-8')) if CATALOG.exists() else {
        'songs': {}, 'pairs': {},
    }
    for path in paths:
        pending_song = {}
        records = []
        index = {}
        item_store = {}
        for line in read_text(path).splitlines():
            match = LINE.match(line)
            if not match:
                continue
            pid, message = match.group(1), match.group(3)
            records.append((pid, message))
            if 'tahoe-debug-song' in message:
                role = value(message, 'role')
                item = value(message, 'item')
                store = value(message, 'storeId')
                if not role or not item:
                    continue
                song = {
                    'item': item,
                    'role': role,
                    'storeId': store,
                    'logTitle': (value(message, 'title', r'"([^"]*)"') or '').split(' artist=')[0],
                    'logArtist': value(message, 'artist', r'"([^"]*)"'),
                    'logAlbum': (value(message, 'album', r'"([^"]*)"') or '').split(' durationMs=')[0],
                    'durationMs': as_number(value(message, 'durationMs')),
                }
                resolved = names.get(store)
                if resolved:
                    song.update({k: v for k, v in resolved.items() if v})
                catalog['songs'][store or item] = song
                catalog.setdefault('items', {})[item] = store
                item_store[(pid, item)] = store
                pending_song[role] = item
                continue
            if 'tahoe-debug-input' not in message:
                continue
            lead = value(message, 'leadItem')
            follow = value(message, 'followItem')
            if not lead or not follow:
                continue
            pair = {
                'request': value(message, 'request'),
                'leadItem': lead,
                'followItem': follow,
                'sourceLog': Path(path).name,
            }
            for key in SCALARS:
                raw = value(message, key)
                if raw is not None and raw not in ('null', 'unavailable', '-'):
                    pair[key] = as_number(raw)
            pair['leadGenre'] = text_field(message, 'leadGenre', 'followGenre|leadCatalogMs')
            pair['followGenre'] = text_field(message, 'followGenre', 'leadCatalogMs')
            pair['leadStoreId'] = item_store.get((pid, lead))
            pair['followStoreId'] = item_store.get((pid, follow))
            if pair['leadStoreId'] and pair['followStoreId']:
                key = f"{pair['leadStoreId']}->{pair['followStoreId']}"
            else:
                key = f'{pid}:{lead}->{follow}'
            previous = catalog['pairs'].get(key)
            if previous is None or pair.get('leadBpm') is not None:
                catalog['pairs'][key] = pair
            for suffix, store in (('lead', pair['leadStoreId']), ('follow', pair['followStoreId'])):
                song = catalog['songs'].get(str(store)) if store else None
                if song is None:
                    continue
                song.update({
                    'bpm': pair.get(suffix + 'Bpm'),
                    'acousticness': pair.get(suffix + 'Acousticness'),
                    'danceability': pair.get(suffix + 'Danceability'),
                    'genre': pair.get(suffix + 'Genre'),
                    'timeSignature': pair.get(suffix + 'TimeSig'),
                })
            index[(pid, pair['request'])] = key
            index[(pid, lead, follow)] = key
        for pid, message in records:
            request = value(message, 'request')
            if request:
                key = index.get((pid, request))
            else:
                key = index.get((pid, value(message, 'leadItem'), value(message, 'followItem')))
            if key is None or key not in catalog['pairs']:
                continue
            pair = catalog['pairs'][key]
            if 'tahoe-policy-publication' in message:
                pair['policyState'] = value(message, 'state')
                if pair['policyState'] == 'PUBLISH':
                    pair['selectedAlgorithm'] = value(message, 'algorithm')
                    pair['selectedStyle'] = as_number(value(message, 'style'))
                    pair['selectedScore'] = as_number(value(message, 'score'))
            elif 'tahoe-policy-executor' in message:
                pair['executor'] = value(message, 'executor')
            elif 'tahoe-beat-selection' in message:
                pair['beatSelection'] = value(message, 'status')
                pair['beatStyle'] = as_number(value(message, 'style'))
                pair['beatProposalReady'] = value(message, 'proposalReady')
            elif 'tahoe-beat-recipe-ranking' in message:
                score = as_number(value(message, 'score'))
                if isinstance(score, (int, float)) and score > pair.get('beatBestScore', -1):
                    pair['beatBestStyle'] = as_number(value(message, 'style'))
                    pair['beatBestScore'] = score
            elif 'tahoe-policy-snapshot' in message and 'inputAlgorithm=LATE_INPUT' not in message:
                pair['snapshotStatus'] = value(message, 'status')
                pair['waitingAlgorithm'] = value(message, 'waitingAlgorithm')
                pair['admission'] = value(message, 'admission')
                pair['beatPreference'] = value(message, 'beatPreference')
                pair['genre'] = value(message, 'genre')
    CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'wrote {CATALOG} songs={len(catalog["songs"])} pairs={len(catalog["pairs"])}')
    for key, pair in catalog['pairs'].items():
        lead = catalog['songs'].get(str(pair.get('leadStoreId')), {})
        lead_name = lead.get('title') or pair['leadItem']
        follow = catalog['songs'].get(str(pair.get('followStoreId')), {})
        follow_name = follow.get('title') or pair['followItem']
        print(f'{key}: {lead_name} -> {follow_name} '
              f'bpm={pair.get("leadBpm")}->{pair.get("followBpm")} '
              f'sig={pair.get("leadTimeSig")}->{pair.get("followTimeSig")} '
              f'voc={pair.get("leadVocals")}->{pair.get("followVocals")} '
              f'genre={pair.get("leadGenre")} / {pair.get("followGenre")}')
        if pair.get('selectedAlgorithm'):
            print(f'   selected={pair.get("selectedAlgorithm")} style={pair.get("selectedStyle")} '
                  f'score={pair.get("selectedScore")} executor={pair.get("executor")}')
        if pair.get('beatBestScore', 0) and pair.get('beatBestScore', 0) > 0:
            print(f'   beat-best style={pair.get("beatBestStyle")} score={pair.get("beatBestScore")} '
                  f'selection={pair.get("beatSelection")} style={pair.get("beatStyle")} '
                  f'ready={pair.get("beatProposalReady")}')
    return 0


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    raise SystemExit(main(sys.argv[1:]))
