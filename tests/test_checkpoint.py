import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

SKILL = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('checkpoint', SKILL / 'scripts' / 'checkpoint.py')
cp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cp)


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        test_root = Path(__file__).resolve().parent
        self.tmp = tempfile.TemporaryDirectory(dir=test_root)
        assert Path(self.tmp.name).resolve().is_relative_to(test_root)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / 'source.txt'
        self.source.write_text('first\nsecond\nthird\n', encoding='utf-8')
        self.result = self.root / 'result.txt'
        self.result.write_text('Observed result, evidence, uncertainty, next step.\n', encoding='utf-8')
        self.plan = self.root / 'plan.json'
        self.plan.write_text(json.dumps({'objective': 'Verify resumable work',
            'sources': [str(self.source.resolve())],
            'units': [{'id': str(i), 'task': 'Read source', 'acceptance': 'Evidence recorded'} for i in range(2)]}), encoding='utf-8')
        self.state = self.root / 'state'
        self.call('init', plan=str(self.plan))

    def call(self, command, **values):
        defaults = dict(command=command, state_dir=str(self.state), plan=None, unit=None,
                        result=None, read=[], value=None)
        defaults.update(values)
        return cp.run(SimpleNamespace(**defaults))

    def commit(self, unit='0', **values):
        return self.call('commit', unit=unit, result=str(values.get('result', self.result)),
                         read=[str(self.source) + values.get('range', ':1:2')])

    def test_resume_and_complete(self):
        self.assertEqual(self.call('status')['next_unit']['id'], '0')
        self.assertEqual(self.commit()['next_unit']['id'], '1')
        second = self.root / 'second-result.txt'
        second.write_text('Second observed result', encoding='utf-8')
        self.assertEqual(self.commit('1', result=second)['status'], 'completed')
        self.assertIsNone(self.call('verify')['next_unit'])

    def test_idempotent_commit_preserves_bytes(self):
        self.commit()
        before = (self.state / 'checkpoint.json').read_bytes()
        self.assertTrue(self.commit()['idempotent'])
        self.assertEqual(before, (self.state / 'checkpoint.json').read_bytes())

    def test_reinitialization_rejected(self):
        with self.assertRaisesRegex(ValueError, 'already exists'):
            self.call('init', plan=str(self.plan))

    def test_out_of_order_rejected(self):
        with self.assertRaisesRegex(ValueError, 'first pending'):
            self.commit('1')
        self.assertEqual(self.call('status')['done'], 0)

    def test_empty_result_rejected(self):
        self.result.write_text('', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'nonempty'):
            self.commit()

    def test_pause_and_resume(self):
        self.call('set-status', value='paused')
        with self.assertRaisesRegex(ValueError, 'not active'):
            self.commit()
        self.call('set-status', value='active')
        self.assertEqual(self.commit()['done'], 1)

    def test_source_drift_rejected(self):
        self.source.write_text('changed', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.commit()

    def test_result_drift_detected(self):
        self.commit()
        self.result.write_text('changed', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.call('verify')

    def test_invalid_range_rejected(self):
        for bounds in [':0:2', ':1:4', ':3:1']:
            with self.assertRaisesRegex(ValueError, 'Invalid read range'):
                self.commit(range=bounds)

    def test_lock_rejects_competing_writer(self):
        lock = self.state / '.checkpoint.lock'
        lock.write_text('another writer', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'locked'):
            self.commit()
        self.assertTrue(lock.exists())

    def test_failed_replace_preserves_checkpoint(self):
        before = (self.state / 'checkpoint.json').read_bytes()
        original = cp.os.replace
        def fail(*args):
            raise OSError('simulated replacement failure')
        cp.os.replace = fail
        try:
            with self.assertRaisesRegex(OSError, 'simulated'):
                self.commit()
        finally:
            cp.os.replace = original
        self.assertEqual(before, (self.state / 'checkpoint.json').read_bytes())
        self.assertFalse((self.state / '.checkpoint.lock').exists())
        self.assertFalse(list(self.state.glob('.checkpoint-*.tmp')))

    def test_status_does_not_rewrite_state(self):
        before = (self.state / 'checkpoint.json').read_bytes()
        self.call('status')
        self.assertEqual(before, (self.state / 'checkpoint.json').read_bytes())

    def test_no_silent_revision_of_done_unit(self):
        self.commit()
        other = self.root / 'other.txt'
        other.write_text('alternative result', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'differs'):
            self.commit(result=other)


if __name__ == '__main__':
    unittest.main(verbosity=2)
