"""Desktop conversion can start immediately or reuse an explicit inspection."""
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import Api
from convert_models import IDENTITY, P, Writer
from converter import convert_file
from inspect_nif import Nif


class DirectWorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / 'meshes' / 'architecture'
        self.source.mkdir(parents=True)
        self.output = Path(temp.name) / 'mod'
        self.api = Api()
        self.calls = []
        self.api._call = self.convert_in_process

    def add_mesh(self, name, version=155):
        path = self.source / name
        writer = Writer(bs=version)
        writer.add('NiNode', writer.av('Root', IDENTITY) + P('I', 0))
        writer.save(path)
        return path

    def convert_in_process(self, source, target, collision, dry):
        self.calls.append((source.name, dry))
        try:
            data = convert_file(source, target, collision=collision, dry_run=dry, _staged=True)
        except ValueError as exc:
            return {'ok': False, 'error': str(exc)}
        return {'ok': True, 'data': data}

    def run_task(self, kind, collision=False):
        self.assertEqual(self.api.start(kind, collision, False), {'ok': True})
        deadline = time.monotonic() + 15
        while self.api.busy and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertFalse(self.api.busy)

    def test_single_file_converts_directly_and_keeps_relative_path(self):
        selected = self.add_mesh('panel.nif')
        self.add_mesh('other.nif')
        original = selected.read_bytes()
        self.assertEqual(self.api.configure(selected, self.output), {'ok': True})
        self.run_task('convert')
        self.assertEqual(self.calls, [('panel.nif', False)])
        self.assertEqual(self.api.state['rows'][0]['status'], '完成')
        target = self.output / 'meshes/architecture/panel.nif'
        self.assertEqual(list(self.output.rglob('*.nif')), [target])
        self.assertEqual(Nif(target).bs, 130)
        self.assertEqual(selected.read_bytes(), original)
        self.assertFalse((self.output / 'reports').exists())

    def test_direct_batch_and_optional_inspection_produce_same_nif(self):
        self.add_mesh('panel.nif')
        self.add_mesh('other-game.nif', version=130)
        self.assertEqual(self.api.configure(self.source, self.output), {'ok': True})
        self.run_task('convert')
        self.assertTrue(all(not dry for _, dry in self.calls))
        self.assertEqual(self.api.state['completed'], 2)
        other = self.output.with_name('from-inspection')
        self.assertEqual(self.api.configure(self.source, other), {'ok': True})
        self.calls.clear()
        self.run_task('scan')
        self.assertEqual(self.api.state['phase'], 'ready')
        self.assertTrue(all(dry for _, dry in self.calls))
        self.assertFalse(other.exists())
        self.calls.clear()
        self.run_task('convert')
        self.assertEqual(self.calls, [('panel.nif', False)])
        rel = 'meshes/architecture/panel.nif'
        self.assertEqual((self.output / rel).read_bytes(), (other / rel).read_bytes())
        self.assertEqual(len(list(self.output.rglob('*.nif'))), 1)
        self.assertEqual(len(list(other.rglob('*.nif'))), 1)

    def test_changed_options_rebuild_the_queue(self):
        src = self.add_mesh('panel.nif', version=130)
        self.assertEqual(self.api.configure(src, self.output), {'ok': True})
        self.run_task('scan')
        self.assertFalse(self.api.state['rows'][0]['supported'])
        self.add_mesh('panel.nif', version=155)
        self.run_task('convert', collision=True)
        self.assertEqual(self.api.state['rows'][0]['status'], '完成')
