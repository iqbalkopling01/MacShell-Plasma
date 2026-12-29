#!/usr/bin/env python3
"""Create a reviewed source export; never publishes or copies Git history."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

ROOT_FILES = {
    'LICENSE', 'THIRD_PARTY_NOTICES.md', 'PUBLIC_EXPORT.md', 'PORT-VERSION',
    'README.md', 'CHANGELOG.md', '.gitignore',
    'AUTHORS.md', 'CONTRIBUTING.md', 'SECURITY.md', 'INSTALLATION.md', 'UNINSTALL.md', 'TROUBLESHOOTING.md', 'ROADMAP.md',
    'ARCHITECTURE.md', 'COMPATIBILITY.md', 'RELEASE_CHECKLIST.md',
    'FEATURE_MATRIX.md', 'ARCHITECTURE_DECISION.md', 'VALIDATION.md',
    'BENCHMARK.md', 'GLASS_RENDERING.md', 'APPEARANCE_INTEGRATION.md',
    'SESSION_ISOLATION.md', 'APPMENU_INTEGRATION.md', 'DOLPHIN_PROFILE.md', 'CSD_INTEGRATION.md',
    'LOCKSCREEN.md', 'LOGIN_MANAGER.md',
    'install.sh', 'install-plasma.sh', 'renderer-disable.sh', 'renderer-rollback.sh',
}
SOURCE_DIRS = {'MacShell', 'backend', 'kwin', 'integrations', 'packaging',
               'scripts', 'themes', 'newthemes', 'licenses', '.github'}
SUFFIXES = {'.py', '.qml', '.js', '.cjs', '.mjs', '.sh', '.cpp', '.h', '.c',
            '.json', '.md', '.txt', '.svg', '.otf', '.wav', '.png', '.jpg',
            '.frag', '.vert', '.qsb', '.css', '.theme', '.desktop', '.conf',
            '.in', '.yml', '.yaml', '.adw-gtk3', '.po', '.pot', '.cmake', '.kcfg',
            '.ui', '.qrc', '.glsl', '.nix', '.license', '.hpp', '.xml'}
SPECIAL = {'LICENSE', 'COPYING', 'THIRD_PARTY_NOTICES', 'CMakeLists.txt',
           'VERSION', 'qmldir', 'macshell-plasma-bridge', 'plasma-service'}
DENIED_PARTS = {'.git', '__pycache__', 'build', 'evidence', 'node_modules', 'artifacts'}
DENIED_FILES = {
    'macshell-update', 'macshell.lua', 'liquidglass-fixed.frag.qsb', 'BUILD_EVIDENCE.json',
    'apple-logo-black.svg', 'apple-logo-white.svg',
    'idle-music-note.png', 'music-app.svg', 'music-note.svg',
    '0-ss.jpg', 'vsoultann.png', 'macshell-logo.png',
}
# Filename-only reports: never echo matching credential text.
SECRET = re.compile(rb'BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY|gh[pousr]_[A-Za-z0-9]{30,}|sk-[A-Za-z0-9]{32,}')
LOCAL_HOME = re.compile(rb'/home/(?!user/|example/|test/|USER/)[A-Za-z0-9_.-]+/')


def selected(source: Path) -> list[Path]:
    result = []
    for path in sorted(source.rglob('*')):
        relative = path.relative_to(source)
        if any(part in DENIED_PARTS for part in relative.parts):
            continue
        if path.is_symlink():
            if relative.parts[0] in SOURCE_DIRS or str(relative) in ROOT_FILES or relative.parts[:2] == ('effects', 'macshell-refraction'):
                raise RuntimeError(f'Symlinks require explicit review: {relative}')
            continue
        if not path.is_file() or path.name in DENIED_FILES:
            continue
        allowed_root = len(relative.parts) == 1 and path.name in ROOT_FILES
        allowed_tree = relative.parts[0] in SOURCE_DIRS and (path.suffix in SUFFIXES or path.name in SPECIAL or path.name.startswith(('plasma-', 'LICENSE.', 'COPYING.')))
        # Only synthetic, independently reviewed reports can live here. Raw
        # validation/ and experiment evidence are never automatically included.
        allowed_effect = relative.parts[:2] == ('effects', 'macshell-refraction') and len(relative.parts) == 3 and path.name in {'CMakeLists.txt', 'refraction.cpp', 'metadata.json', 'LICENSE', 'README.md', 'BUILD.json', 'VALIDATION.json'}
        allowed_report = (relative.parts[:2] == ('docs', 'public-validation') and path.suffix in {'.md', '.json'}) or relative.parts == ('docs', 'ROADMAP-0.3.0.md')
        if allowed_root or allowed_tree or allowed_effect or allowed_report:
            result.append(relative)
    return result


def scan(source: Path, files: list[Path]) -> dict[str, list[str]]:
    issues = {'credentialCandidates': [], 'localHomePaths': [], 'unpairedShaders': []}
    for relative in files:
        data = (source / relative).read_bytes()
        if SECRET.search(data):
            issues['credentialCandidates'].append(str(relative))
        if LOCAL_HOME.search(data):
            issues['localHomePaths'].append(str(relative))
        if relative.suffix == '.qsb' and relative.with_suffix('') not in files:
            issues['unpairedShaders'].append(str(relative))
    return issues


def export(source: Path, destination: Path, *, dry_run: bool = False) -> dict:
    source, destination = source.resolve(), destination.absolute()
    if destination == source or source in destination.parents:
        raise RuntimeError('Export must be outside the source checkout.')
    if destination.exists() or destination.is_symlink():
        raise RuntimeError('Destination must not exist; exports never overwrite earlier copies.')
    files = selected(source)
    required = {'LICENSE', 'MacShell/shell.qml', 'packaging/install.py',
                'THIRD_PARTY_NOTICES.md', 'MacShell/assets/fonts/OFL.txt'}
    missing = sorted(required - {str(p) for p in files})
    issues = scan(source, files)
    result = {'fileCount': len(files), 'files': [str(p) for p in files],
              'missingRequired': missing, 'reviewIssues': issues,
              'excluded': ['Git history', 'raw validation', 'private recovery/device docs',
                           'compiled native plugins', 'build trees',
                           'unmatched liquidglass-fixed.frag.qsb'],
              'scope': 'source export only; no publication or runtime validation claim'}
    if dry_run:
        return result
    if missing or any(issues.values()):
        raise RuntimeError('Export review failed; run --dry-run for filenames only.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix='.macshell-public-stage-', dir=destination.parent))
    try:
        hashes = {}
        for relative in files:
            target = stage / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / relative, target)
            hashes[str(relative)] = hashlib.sha256(target.read_bytes()).hexdigest()
        # Rescan copied bytes, guarding a source edit during staging.
        if any(scan(stage, files).values()):
            raise RuntimeError('Staged export changed during review.')
        (stage / 'EXPORT-MANIFEST.json').write_text(json.dumps({
            'schema': 1, 'scope': result['scope'], 'sha256': hashes,
            'nativePluginBinariesIncluded': False,
        }, indent=2) + '\n')
        if destination.exists():
            raise RuntimeError('Destination appeared during export.')
        stage.rename(destination)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    try:
        print(json.dumps(export(args.source, args.output, dry_run=args.dry_run), indent=2))
    except (RuntimeError, OSError) as error:
        parser.exit(1, str(error) + '\n')

if __name__ == '__main__':
    main()
