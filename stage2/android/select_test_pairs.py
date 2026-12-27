"""Rank catalog pairs for the next real-machine algorithm test.

Usage:
    python stage2/android/select_test_pairs.py [stage2/evidence/all-styles-song-input-catalog.json]

Reads only the local catalog. Genre eligibility mirrors TahoeGenreRule's
ALLOWED/DENIED tables (parsed from the Java source) without the descendant set,
so the Smart result is conservative and the Beat result is exact for the
significant-id test. Output is a planning hint, not a claim that Apple will
select that algorithm.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CATALOG = ROOT / 'stage2' / 'evidence' / 'all-styles-song-input-catalog.json'
RULE = ROOT / 'stage2' / 'android' / 'src' / 'TahoeGenreRule.java'


def rule_sets():
    text = RULE.read_text(encoding='utf-8')

    def ids(name):
        block = re.search(name + r' = Set\.of\((.*?)\);', text, re.S)
        return set(re.findall(r'"([^"]+)"', block.group(1))) if block else set()

    return ids('ALLOWED'), ids('DENIED')


def parse_genre(text):
    if not text or text == 'unobserved':
        return None
    ids = re.search(r'ids=\[([^\]]*)\]', text)
    parents = re.search(r'parents=\[([^\]]*)\]', text)
    if not ids:
        return None
    ordered = [value.strip() for value in ids.group(1).split(',') if value.strip()]
    parent_by_child = {}
    if parents:
        for pair in parents.group(1).split(','):
            if ':' in pair:
                child, parent = pair.split(':', 1)
                parent_by_child[child.strip()] = parent.strip()
    children = set(parent_by_child)
    roots = [genre for genre in ordered if genre not in children]
    root = roots[0] if len(roots) == 1 else None
    significant = [genre for genre in ordered if genre != root] or ([root] if root else [])
    main = next((genre for genre in ordered if genre != root), root)
    return {'root': root, 'main': main, 'significant': significant}


def mode2_allows(genre, allowed, denied):
    significant = set(genre['significant'])
    if not significant & denied:
        return True
    if not significant & allowed:
        return False
    # Descendants are not stored in the catalog; fall back to the main id.
    return genre['main'] in allowed


def name_of(song, pair, role):
    return song.get('title') or pair.get(f'{role}Item')


def main(path):
    catalog = json.loads(Path(path).read_text(encoding='utf-8'))
    allowed, denied = rule_sets()
    rows = []
    for key, pair in catalog['pairs'].items():
        lead = catalog['songs'].get(str(pair.get('leadStoreId')), {})
        follow = catalog['songs'].get(str(pair.get('followStoreId')), {})
        lead_genre = parse_genre(pair.get('leadGenre'))
        follow_genre = parse_genre(pair.get('followGenre'))
        if not lead_genre or not follow_genre:
            beat_genre = smart_genre = None
        else:
            beat_genre = bool(set(lead_genre['significant']) & allowed) \
                and bool(set(follow_genre['significant']) & allowed)
            smart_genre = mode2_allows(lead_genre, allowed, denied) \
                and mode2_allows(follow_genre, allowed, denied)
        rows.append({
            'pair': key,
            'name': f'{name_of(lead, pair, "lead")} -> {name_of(follow, pair, "follow")}',
            'bpm': f'{pair.get("leadBpm")}->{pair.get("followBpm")}',
            'beatGenre': beat_genre,
            'smartGenre': smart_genre,
            'selected': pair.get('selectedAlgorithm'),
            'executor': pair.get('executor'),
        })
    print(f'catalog={path} pairs={len(rows)} allowed={len(allowed)} denied={len(denied)}')

    print('\nPotential Beat pairs (both sides have an allowed non-root significant id):')
    beat = [row for row in rows if row['beatGenre']]
    for row in beat:
        print(f"  {row['pair']} {row['name']} bpm={row['bpm']}")
    if not beat:
        print('  none yet')

    print('\nPotential Smart pairs not yet selected (mode-2 genre, conservative):')
    smart = [row for row in rows if row['smartGenre'] and row['selected'] != 'SMART']
    for row in smart:
        print(f"  {row['pair']} {row['name']} bpm={row['bpm']}")
    if not smart:
        print('  none yet')

    print('\nAlready observed decisions:')
    for row in rows:
        if row['selected']:
            print(f"  {row['pair']} {row['selected']} executor={row['executor']} :: {row['name']}")
    return 0


if __name__ == '__main__':
    target = sys.argv[1] if len(sys.argv) > 1 else str(DEFAULT_CATALOG)
    raise SystemExit(main(target))
