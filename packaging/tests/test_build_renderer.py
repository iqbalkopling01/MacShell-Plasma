import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import build_renderer

class BuildTests(unittest.TestCase):
    def test_selected_source_only_no_install_or_load(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);src=root/'source/effects/macshell-refraction';src.mkdir(parents=True)
            for name in ('CMakeLists.txt','refraction.cpp','metadata.json','LICENSE'):(src/name).write_text('fixture')
            out=root/'build'
            def run(command,**kwargs):
                if '--build' in command:
                    plugin=out/'plugins/kwin/effects/plugins/macshell_refraction.so';plugin.parent.mkdir(parents=True);plugin.write_bytes(b'fixture')
            with patch.object(build_renderer.subprocess,'run',side_effect=run) as call:
                result=build_renderer.build(root/'source',out)
            self.assertEqual(call.call_count,2)
            self.assertEqual(call.call_args_list[1].args[0][-2:],['--parallel','2'])
            self.assertFalse(result['installed']);self.assertFalse(result['loaded'])
            self.assertTrue((out/'renderer-build.json').is_file())
    def test_historical_source_is_not_a_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'experiments/kwin-refraction').mkdir(parents=True)
            with patch.object(build_renderer.subprocess,'run') as call:
                with self.assertRaises(RuntimeError):build_renderer.build(root,root/'build')
            call.assert_not_called()

if __name__=='__main__':unittest.main()
