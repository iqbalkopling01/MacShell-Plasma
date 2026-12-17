#!/usr/bin/env python3
"""Build the selected effect in a caller-owned directory; never install/load it."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def build(source_root: Path, output: Path) -> dict:
    source = source_root.resolve() / 'effects/macshell-refraction'
    required = ('CMakeLists.txt', 'refraction.cpp', 'metadata.json', 'LICENSE')
    if not all((source / name).is_file() for name in required):
        raise RuntimeError('Selected effect source is incomplete; historical experiments are not a build fallback.')
    output = output.absolute()
    if output == source or source in output.parents:
        raise RuntimeError('Choose an out-of-source build directory.')
    subprocess.run(['cmake', '-S', str(source), '-B', str(output), '-DCMAKE_BUILD_TYPE=Release'], check=True)
    subprocess.run(['cmake', '--build', str(output), '--target', 'macshell_refraction', '--parallel', '2'], check=True)
    plugin = output / 'plugins/kwin/effects/plugins/macshell_refraction.so'
    result = {'schema': 1, 'component': 'macshell-refraction', 'installed': False, 'loaded': False,
              'pluginSha256': hashlib.sha256(plugin.read_bytes()).hexdigest(),
              'sourceSha256': {name: hashlib.sha256((source / name).read_bytes()).hexdigest() for name in required}}
    (output / 'renderer-build.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=Path(__file__).resolve().parents[1])
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    try:
        print(json.dumps(build(args.source, args.output), indent=2))
    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
        p.exit(1, str(error) + '\n')

if __name__ == '__main__':
    main()
