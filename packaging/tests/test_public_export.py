"""Public exports use small synthetic fixtures; no real private data is read."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import public_export


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / 'source'
        for name in ['LICENSE', 'THIRD_PARTY_NOTICES.md', 'MacShell/shell.qml',
                     'MacShell/assets/fonts/OFL.txt', 'packaging/install.py']:
            self.put(name, 'synthetic fixture')
        self.output = self.root / 'export'

    def tearDown(self):
        self.temp.cleanup()

    def put(self, name, value):
        p = self.source / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(value)

    def test_allowlist_excludes_private_and_binary_trees(self):
        for name in ['validation/private.json', '.git/config',
                     'DEVICE-PROFILE.md', 'artifacts/plugin.so',
                     'effects/build/private.cpp', 'MacShell/liquidglass-fixed.frag.qsb']:
            self.put(name, 'excluded fixture')
        self.put('effects/macshell-refraction/LICENSE', 'component license')
        self.put('effects/macshell-refraction/BUILD.json', '{}')
        self.put('effects/macshell-refraction/VALIDATION.json', '{}')
        self.put('effects/macshell-refraction/private-report.json', '{}')
        self.put('docs/public-validation/summary.json', '{}')
        public_export.export(self.source, self.output)
        self.assertFalse((self.output / 'validation').exists())
        self.assertFalse((self.output / '.git').exists())
        self.assertFalse((self.output / 'effects/build').exists())
        self.assertTrue((self.output / 'effects/macshell-refraction/LICENSE').is_file())
        self.assertTrue((self.output / 'effects/macshell-refraction/BUILD.json').is_file())
        self.assertTrue((self.output / 'effects/macshell-refraction/VALIDATION.json').is_file())
        self.assertFalse((self.output / 'effects/macshell-refraction/private-report.json').exists())
        self.assertTrue((self.output / 'docs/public-validation/summary.json').is_file())
        manifest = json.loads((self.output / 'EXPORT-MANIFEST.json').read_text())
        self.assertIn('MacShell/shell.qml', manifest['sha256'])

    def test_dry_run_and_existing_destination_are_non_destructive(self):
        public_export.export(self.source, self.output, dry_run=True)
        self.assertFalse(self.output.exists())
        self.output.mkdir()
        marker = self.output / 'keep';marker.write_text('preserved')
        with self.assertRaises(RuntimeError):
            public_export.export(self.source, self.output)
        self.assertEqual(marker.read_text(), 'preserved')

    def test_local_path_and_secret_report_filenames_only(self):
        self.put('README.md', '/home/' + 'private-owner' + '/Desktop')
        self.put('packaging/sample.py', 'ghp_' + 'A' * 35)
        result = public_export.export(self.source, self.output, dry_run=True)
        self.assertEqual(result['reviewIssues']['localHomePaths'], ['README.md'])
        self.assertEqual(result['reviewIssues']['credentialCandidates'], ['packaging/sample.py'])
        self.assertNotIn('private-owner', json.dumps(result))
        with self.assertRaises(RuntimeError):
            public_export.export(self.source, self.output)
        self.assertFalse(self.output.exists())

    def test_missing_notices_and_unpaired_shader_block_export(self):
        (self.source / 'MacShell/assets/fonts/OFL.txt').unlink()
        self.put('MacShell/unknown.frag.qsb', 'synthetic shader')
        result = public_export.export(self.source, self.output, dry_run=True)
        self.assertIn('MacShell/assets/fonts/OFL.txt', result['missingRequired'])
        self.assertEqual(result['reviewIssues']['unpairedShaders'], ['MacShell/unknown.frag.qsb'])
        with self.assertRaises(RuntimeError):
            public_export.export(self.source, self.output)

    def test_proprietary_and_unverified_assets_are_excluded(self):
        for name in [
            'MacShell/apple-logo-black.svg', 'MacShell/apple-logo-white.svg',
            'MacShell/assets/idle-music-note.png', 'MacShell/assets/music-app.svg',
            'MacShell/assets/music-note.svg', 'MacShell/assets/credits/0-ss.jpg',
            'MacShell/assets/credits/vsoultann.png', 'MacShell/assets/macshell-logo.png',
        ]:
            self.put(name, 'excluded asset fixture')
        self.put('MacShell/macshell-mark-white.svg', '<svg/>')
        result = public_export.export(self.source, self.output, dry_run=True)
        for denied in [
            'MacShell/apple-logo-black.svg', 'MacShell/apple-logo-white.svg',
            'MacShell/assets/idle-music-note.png', 'MacShell/assets/music-app.svg',
            'MacShell/assets/music-note.svg', 'MacShell/assets/credits/0-ss.jpg',
            'MacShell/assets/credits/vsoultann.png', 'MacShell/assets/macshell-logo.png',
        ]:
            self.assertNotIn(denied, result['files'])
        self.assertIn('MacShell/macshell-mark-white.svg', result['files'])

    def test_export_inside_source_or_source_symlink_is_refused(self):
        with self.assertRaises(RuntimeError):
            public_export.export(self.source, self.source / 'export')
        (self.source / 'MacShell/link.qml').symlink_to('/nonexistent-external-file')
        with self.assertRaises(RuntimeError):
            public_export.export(self.source, self.output)

if __name__ == '__main__':
    unittest.main()
