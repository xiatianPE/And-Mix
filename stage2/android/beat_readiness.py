"""List Beat readiness from the local song/input catalog.

Usage:
    python stage2/android/beat_readiness.py

Track gate (TahoeGenreRule): a non-root significant genre id in ALLOWED.
c8470 gate (TahoeMusicalInput): acousticness not in [0.85,1.0] and
danceability in [0.3,1.0]; absent values count as pass.
Tempo compatibility is shown as a hint only (1x / 2x / 0.5x within 3%); the
authoritative tag comes from the native relationship function on-device.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / 'stage2' / 'evidence' / 'all-styles-song-input-catalog.json'
RULE = ROOT / 'stage2' / 'android' / 'src' / 'TahoeGenreRule.java'


def rule_sets():
    text = RULE.read_text(encoding='utf-8')

    def ids(name):
        block = re.search(name + r' = Set\.of\((.*?)\);', text, re.S)
        return set(re.findall(r'"([^"]+)"', block.group(1))) if block else set()

    return ids('ALLOWED'), ids('DENIED')


def genre_info(text):
    if not text or text == 'unobserved':
        return None
    ids = re.search(r'ids=\[([^\]]*)\]', text)
    parents = re.search(r'parents=\[([^\]]*)\]', text)
    ordered = [v.strip() for v in ids.group(1).split(',') if v.strip()] if ids else []
    parent_by_child = {}
    if parents:
        for pair in parents.group(1).split(','):
            if ':' in pair:
                child, parent = pair.split(':', 1)
                parent_by_child[child.strip()] = parent.strip()
    roots = [g for g in ordered if g not in parent_by_child]
    root = roots[0] if len(roots) == 1 else None
    significant = [g for g in ordered if g != root] or ([root] if root else [])
    return {'root': root, 'main': next((g for g in ordered if g != root), root),
            'significant': significant}


def num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def acoustic_ok(value):
    value = num(value)
    return value is None or not (0.85 <= value <= 1.0)


def dance_ok(value):
    value = num(value)
    return value is None or 0.3 <= value <= 1.0


def tempo_hint(a, b):
    a, b = num(a), num(b)
    if not a or not b:
        return ''
    ratio = a / b
    for target, label in ((1.0, '1x'), (2.0, '2x'), (0.5, '0.5x')):
        if abs(ratio - target) <= target * 0.03:
            return label
    return ''


def main():
    catalog = json.loads(CATALOG.read_text(encoding='utf-8'))
    allowed, _denied = rule_sets()
    ready = []
    print('songs:')
    for store, song in catalog['songs'].items():
        genre = genre_info(song.get('genre'))
        if genre is None:
            continue
        beat_genre = bool(set(genre['significant']) & allowed)
        gates = acoustic_ok(song.get('acousticness')) and dance_ok(song.get('danceability'))
        mark = 'BEAT-READY' if beat_genre and gates else ''
        print(f"  {song.get('title') or store:<28} bpm={song.get('bpm')} "
              f"genre={song.get('genre')} ac={song.get('acousticness')} "
              f"da={song.get('danceability')} beatGenre={beat_genre} gates={gates} {mark}")
        if beat_genre and gates:
            ready.append((store, song))
    print('\nready tracks:', len(ready))
    print('\npairs with both tracks ready (tempo hint is not authoritative):')
    pairs = catalog['pairs']
    found = 0
    for key, pair in pairs.items():
        lead = catalog['songs'].get(str(pair.get('leadStoreId')), {})
        follow = catalog['songs'].get(str(pair.get('followStoreId')), {})
        lg = genre_info(pair.get('leadGenre'))
        fg = genre_info(pair.get('followGenre'))
        if not lg or not fg:
            continue
        lg_ok = bool(set(lg['significant']) & allowed)
        fg_ok = bool(set(fg['significant']) & allowed)
        if not (lg_ok and fg_ok):
            continue
        gates = all((acoustic_ok(pair.get(k + 'Acousticness'))
                     and dance_ok(pair.get(k + 'Danceability')))
                    for k in ('lead', 'follow'))
        hint = tempo_hint(pair.get('leadBpm'), pair.get('followBpm'))
        print(f"  {lead.get('title') or pair['leadItem']} -> {follow.get('title') or pair['followItem']} "
              f"bpm={pair.get('leadBpm')}->{pair.get('followBpm')} gates={gates} tempoHint={hint or '-'} "
              f"beatPreference={pair.get('beatPreference')} recipe={pair.get('beatBestScore')}")
        found += 1
    if not found:
        print('  none')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
