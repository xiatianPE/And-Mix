"""Summarize sink formats and high-quality admission from an AutoMix log.

Usage:
    python stage2/android/summarize_audio_formats.py stage2/build/runtime-*.log
"""
import re
import sys
from pathlib import Path

LINE = re.compile(r'^(\d\d-\d\d \d\d:\d\d:\d\d\.\d+) I/AMAutoMixDiag\(\s*(\d+)\): tNs=(\d+) (.*)$')


def value(message, key, pattern=r'([^ ]+)'):
    match = re.search(r'(?:^| )' + re.escape(key) + '=' + pattern, message)
    return match.group(1) if match else None


def read_text(path):
    data = Path(path).read_bytes()
    if data.startswith(b'\xff\xfe') or data.startswith(b'\xfe\xff'):
        return data.decode('utf-16', errors='replace')
    return data.decode('utf-8', errors='replace')


def main(path):
    events = []
    songs = []
    requests = []
    for line in read_text(path).splitlines():
        match = LINE.match(line)
        if not match:
            continue
        clock, pid, ns, message = match.groups()
        if 'tahoe-sink-configure' in message:
            events.append((clock, 'configure',
                           f"object={value(message, 'object')} encoding={value(message, 'encoding')} "
                           f"hz={value(message, 'hz')} previous={value(message, 'previous')}"))
        elif 'tahoe-audio-quality' in message:
            events.append((clock, 'quality',
                           f"object={value(message, 'object')} encoding={value(message, 'encoding')} "
                           f"hz={value(message, 'hz')} quality={value(message, 'quality')} "
                           f"dsp={value(message, 'dsp')} reason={value(message, 'reason')}"))
        elif 'tahoe-debug-song' in message:
            songs.append((clock, f"{value(message, 'role')} item={value(message, 'item')} "
                                 f"store={value(message, 'storeId')} "
                                 f"title={value(message, 'title', r'\"([^\"]*)\"')}"))
        elif 'tahoe-placement-request' in message:
            requests.append((clock, f"request={value(message, 'request')} "
                                    f"{value(message, 'leadItem')}->{value(message, 'followItem')}"))
        elif 'tahoe-policy-executor' in message:
            events.append((clock, 'executor', f"request={value(message, 'request')} "
                                              f"algorithm={value(message, 'algorithm')} "
                                              f"executor={value(message, 'executor')}"))
    print(f'log={path}')
    print('\nsink formats / quality:')
    for clock, kind, detail in events:
        print(f'  {clock} {kind:<9} {detail}')
    print('\nsongs:')
    for clock, detail in songs:
        print(f'  {clock} {detail}')
    print('\nplacements:')
    for clock, detail in requests:
        print(f'  {clock} {detail}')
    return 0


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    raise SystemExit(main(sys.argv[1]))
