"""Fail closed when a packaged native library no longer matches its build inputs."""
import argparse
import hashlib
import json
from pathlib import Path


def verify(manifest_path):
    manifest_path = Path(manifest_path)
    data = json.loads(manifest_path.read_text(encoding='utf-8'))
    if data.get('schema') != 1 or not data.get('inputs') or not data.get('outputs'):
        raise ValueError('Invalid native build manifest')
    # A newly added compilation/generation input must invalidate the manifest too.
    builders = [Path(name) for name in data['inputs'] if Path(name).name == 'build.py'
                and Path(name).parent.name == 'apple-schedule']
    if len(builders) != 1:
        raise ValueError('Missing native source directory identity')
    tracked = set(data['inputs'])
    current = {str(path.resolve()) for path in builders[0].parent.iterdir()
               if path.suffix in ('.c', '.h', '.S', '.py')}
    if not current.issubset(tracked):
        raise ValueError('New native source input; rebuild required')
    for name, expected in data['inputs'].items():
        path = Path(name)
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f'Native input changed; rebuild required: {path}')
    for name, expected in data['outputs'].items():
        if Path(name).name != name:
            raise ValueError('Invalid native output name')
        path = manifest_path.parent / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f'Native artifact changed: {path}')
    print('PASS: native build inputs and artifacts match')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    verify(parser.parse_args().manifest)
