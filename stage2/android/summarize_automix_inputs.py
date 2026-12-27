"""Summarize AutoMix debug logs into pair inputs and a natural-language plan.

Usage:
    python stage2/android/summarize_automix_inputs.py stage2/build/runtime-*.log [--all]

Without --all the script prints only pairs that carry the .30+ input record.
The script only reads the module's own tagged log lines. It does not contact the
device or claim that the described plan was accepted by the audio output.
"""
import re
import sys
from collections import OrderedDict
from pathlib import Path

LINE = re.compile(r'^\d\d-\d\d \d\d:\d\d:\d\d\.\d+ I/AMAutoMixDiag\(\s*(\d+)\): tNs=(\d+) (.*)$')

INPUT_KEYS = (
    ('leadBpm', float), ('followBpm', float),
    ('leadSegments', int), ('followSegments', int),
    ('leadTimeSig', int), ('followTimeSig', int),
    ('leadVocals', int), ('followVocals', int),
    ('leadTonality', int), ('followTonality', int),
    ('leadMelodicness', float), ('followMelodicness', float),
    ('leadAcousticness', float), ('followAcousticness', float),
    ('leadDanceability', float), ('followDanceability', float),
    ('leadCatalogMs', int), ('followCatalogMs', int),
)


def value(message, key, pattern=r'([^ ]+)'):
    match = re.search(r'(?:^| )' + re.escape(key) + '=' + pattern, message)
    return match.group(1) if match else None


def text_field(message, key, stop):
    """Read a field whose value may contain spaces, up to the next known key."""
    match = re.search(re.escape(key) + r'=(.*?) (?=' + stop + r'=)', message)
    if match is None:
        match = re.search(re.escape(key) + r'=(.*)$', message)
    return match.group(1).strip() if match else None


def number(message, key):
    raw = value(message, key)
    if raw is None or raw in ('-', 'null', 'unavailable'):
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def pair_of(message):
    lead = value(message, 'leadItem')
    follow = value(message, 'followItem')
    if lead is None or follow is None:
        return None
    return lead, follow


def read_text(path):
    data = Path(path).read_bytes()
    if data.startswith(b'\xff\xfe') or data.startswith(b'\xfe\xff'):
        return data.decode('utf-16', errors='replace')
    return data.decode('utf-8', errors='replace')


def parse_inputs(entry, message):
    for key, kind in INPUT_KEYS:
        raw = value(message, key)
        if raw is None or raw in ('null', 'unavailable', '-'):
            continue
        try:
            entry[key] = kind(raw)
        except ValueError:
            entry[key] = raw
    entry['leadGenre'] = text_field(message, 'leadGenre', 'followGenre|leadCatalogMs')
    entry['followGenre'] = text_field(message, 'followGenre', 'leadCatalogMs')


def main(path):
    records = []
    for line in read_text(path).splitlines():
        match = LINE.match(line)
        if match:
            records.append(match.groups())

    songs = {}
    inputs = OrderedDict()
    for pid, ns, message in records:
        if 'tahoe-debug-song' not in message:
            continue
        role = value(message, 'role')
        item = value(message, 'item')
        if not role or not item:
            continue
        songs[(pid, item, role)] = {
            'title': value(message, 'title', r'"([^"]*)"'),
            'artist': value(message, 'artist', r'"([^"]*)"'),
            'album': value(message, 'album', r'"([^"]*)"'),
            'durationMs': number(message, 'durationMs'),
            'storeId': value(message, 'storeId'),
        }
    for pid, ns, message in records:
        if 'tahoe-debug-input' not in message:
            continue
        request = value(message, 'request')
        pair = pair_of(message)
        if request is None or pair is None or request == '-':
            continue
        key = (pid, request)
        entry = inputs.setdefault(key, {
            'pid': pid, 'request': request,
            'leadItem': pair[0], 'followItem': pair[1], 'lines': [],
        })
        entry['lines'].append(message)
        parse_inputs(entry, message)

    pair_index = {}
    for key, entry in inputs.items():
        pair_index.setdefault((entry['pid'], entry['leadItem'], entry['followItem']), key)
    for pid, ns, message in records:
        if 'tahoe-debug-input' in message or 'tahoe-debug-song' in message:
            continue
        request = value(message, 'request')
        entry = inputs.get((pid, request)) if request else None
        if entry is None:
            pair = pair_of(message)
            if pair is None:
                continue
            known = pair_index.get((pid, pair[0], pair[1]))
            if known is not None:
                inputs[known]['lines'].append(message)
                continue
            key = ('pair', pid, pair[0], pair[1])
            entry = inputs.setdefault(key, {
                'pid': pid, 'request': value(message, 'request'),
                'leadItem': pair[0], 'followItem': pair[1], 'lines': [],
            })
        entry['lines'].append(message)

    if not inputs:
        print(f'No AutoMix pair logs found in {path}')
        return 1
    include_legacy = '--all' in sys.argv
    pids = sorted({entry['pid'] for entry in inputs.values()})
    print(f'log={path} pid={",".join(pids)} pairs={len(inputs)}')
    for entry in inputs.values():
        if not include_legacy and 'leadBpm' not in entry:
            continue
        pid = entry['pid']
        lead, follow = entry['leadItem'], entry['followItem']
        lead_song = songs.get((pid, lead, 'lead')) or songs.get((lead, 'lead')) or {}
        follow_song = songs.get((pid, follow, 'follow')) or songs.get((follow, 'follow')) or {}
        selected = executor = snapshot = smart = beat = dead_air = provider = None
        live_gate = None
        publication_lines = []
        for message in entry['lines']:
            if 'tahoe-smart-provider' in message:
                provider = message
            if 'tahoe-smart-live-gate' in message:
                live_gate = message
            if 'tahoe-policy-publication' in message:
                publication_lines.append(message)
                if 'state=PUBLISH' in message:
                    selected = message
            if 'tahoe-policy-executor' in message:
                executor = message
            if 'tahoe-policy-snapshot' in message:
                snapshot = message
            if 'tahoe-smart-styling' in message:
                smart = message
            if 'tahoe-beat-selection' in message:
                beat = message
            if 'tahoe-dead-air' in message and 'status=regions' in message:
                dead_air = message
        lead_name = lead_song.get('title') or '?'
        follow_name = follow_song.get('title') or '?'
        print('\n' + '=' * 72)
        print(f'request={entry["request"]} {lead_name} ({lead_song.get("artist", "?")})  ->  '
              f'{follow_name} ({follow_song.get("artist", "?")})')
        print(f'items {lead}->{follow}  catalogMs={entry.get("leadCatalogMs")}->{entry.get("followCatalogMs")}')
        print(f'BPM {entry.get("leadBpm")}->{entry.get("followBpm")}  '
              f'timeSig {entry.get("leadTimeSig")}->{entry.get("followTimeSig")}  '
              f'vocalIntervals {entry.get("leadVocals")}->{entry.get("followVocals")}')
        print(f'tonality {entry.get("leadTonality")}->{entry.get("followTonality")}  '
              f'melodicness {entry.get("leadMelodicness")}->{entry.get("followMelodicness")}  '
              f'acousticness {entry.get("leadAcousticness")}->{entry.get("followAcousticness")}  '
              f'danceability {entry.get("leadDanceability")}->{entry.get("followDanceability")}')
        print(f'genre lead={entry.get("leadGenre")} follow={entry.get("followGenre")}')
        if selected:
            print('SELECTED:', value(selected, 'algorithm'), 'style',
                  value(selected, 'style'), 'score', value(selected, 'score'))
        if executor:
            print('EXECUTOR:', value(executor, 'executor'))
        if snapshot:
            print('STATE:', value(snapshot, 'status'), 'waiting', value(snapshot, 'waitingAlgorithm'),
                  'admission', value(snapshot, 'admission'),
                  'genre', value(snapshot, 'genre'),
                  'beatPreference', value(snapshot, 'beatPreference'))
        if smart:
            print('SMART regions:', value(smart, 'regions'))
            print('SMART scores:', text_field(smart, 'scores', 'positiveScoreStyle'))
        if beat:
            print('BEAT:', value(beat, 'status'), 'style', value(beat, 'style'),
                  'proposalReady', value(beat, 'proposalReady'))
        if dead_air:
            print('DEAD AIR:', 'lead', value(dead_air, 'leadStartSeconds'),
                  '..', value(dead_air, 'leadEndSeconds'),
                  'follow', value(dead_air, 'followStartSeconds'),
                  '..', value(dead_air, 'followEndSeconds'))
        if provider:
            print('SMART provider:', 'complete=' + str(value(provider, 'complete')),
                  'reason=' + str(value(provider, 'reason')),
                  'outgoingTrend=' + str(value(provider, 'outgoingTrend')),
                  'incomingTrend=' + str(value(provider, 'incomingTrend')))
        if live_gate:
            print('SMART live gate:', 'sink=' + str(value(live_gate, 'sink')),
                  'songBeforeStart=' + str(value(live_gate, 'songBeforeStart')),
                  'prepared=' + str(value(live_gate, 'prepared')),
                  'bufferedEnough=' + str(value(live_gate, 'bufferedEnough')),
                  'sharedGate=' + str(value(live_gate, 'sharedGate')),
                  'activeSmart=' + str(value(live_gate, 'activeSmart')),
                  'pcm16=' + str(value(live_gate, 'pcm16')))
        print('\nNatural-language expectation:')
        if selected:
            algorithm = value(selected, 'algorithm')
            if algorithm == 'DEAD_AIR':
                if dead_air:
                    print(f'- DeadAir: lead fades out around {value(dead_air, "leadStartSeconds")}s and ends at '
                          f'{value(dead_air, "leadEndSeconds")}s; follow enters at its '
                          f'{value(dead_air, "followStartSeconds")}s and overlaps to '
                          f'{value(dead_air, "followEndSeconds")}s; expected no tempo change.')
                else:
                    print('- DeadAir selected, but no region line was attributed to this request.')
            elif algorithm == 'SMART':
                print('- Smart: overlap according to Smart regions above; Smart 3/4 are dry, 33/44 include reverb; '
                      'check the logged regions and scores.')
            elif algorithm == 'BEAT_MATCHED':
                print(f'- Beat-matched style {value(selected, "style")}: expect tempo ramp/beat-aligned cut as in '
                      'the beat plan log; listen for speed change and tail continuity.')
            else:
                print('- Fallback: last-two-seconds outgoing / first-two-seconds incoming overlap.')
        else:
            print('- No SELECTED plan in this pair. If STATE is PENDING, at least one AutoMix input or gate was '
                  'still unknown when the log ended; do not treat this as a normal fallback decision.')
    return 0


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    raise SystemExit(main(sys.argv[1]))
