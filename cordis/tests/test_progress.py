"""Deterministic progress tests. No archive, external service, or WeChat needed."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'she-love-me'))
from progress import Jobs, Timeline
from wechat_local import page_count


class ProgressTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.work = Path(scratch.name)
        self.t = 0.0

    def task(self, method='local', sync=False, attach=False):
        return Timeline(self.work, 'a' * 32, sync, method, attach, clock=lambda: self.t)

    def test_page_overlap_and_stall(self):
        self.assertEqual([page_count(n) for n in (0, 1, 5000, 5001, 9984, 9985, 60646)],
                         [0, 1, 1, 2, 2, 3, 13])
        run = self.task(sync=True)
        run.mark('pages', expected=60646)
        self.t += 3
        run.mark('pages', read=5000, batches=1)
        a = run.status()
        self.t += 14
        b = run.status()
        self.assertTrue(b['slow'])
        self.assertEqual((a['read'], a['percent']), (b['read'], b['percent']))
        for n in range(2, 14):
            self.t += 3
            run.mark('pages', read=min(60646, n*4984 + 16), batches=n)
            snap = run.status()
            self.assertFalse(snap['slow'])
            self.assertGreaterEqual(snap['percent'], b['percent'])
            self.assertLess(snap['percent'], 100)
            b = snap
        self.assertLess(b['seconds'], a['seconds'])

    def test_timing_by_method_and_bounded_history(self):
        for _ in range(9):
            run = self.task('codex')
            run.mark('model', samples=41)
            self.t += 40
            run.mark('review')
            run.terminal(True, {})
        history = json.loads(run.timings.read_text('utf-8'))
        self.assertEqual(history, {'codex': [.625]*7})
        self.assertEqual(self.task('codex').estimate('model'), 40)
        self.assertEqual(self.task('agy').estimate('model'), 200)

    def test_overrun_retry_and_report_publication(self):
        run = self.task('codex')
        run.mark('model')
        self.t += 65
        waited = run.status()
        self.assertTrue(waited['slow'])
        run.mark('model', restart=True, retry=True)
        again = run.status()
        self.assertFalse(again['slow'])
        self.assertTrue(again['retry'])
        self.assertGreaterEqual(again['percent'], waited['percent'])
        run.mark('publish')
        self.t += 30
        self.assertLess(run.status()['percent'], 100)
        run.terminal(True, {'rid': 'sample'})
        done = run.status()
        self.assertEqual((done['state'], done['percent'], done['seconds']), ('done', 100, 0))
        self.assertEqual(done['report']['rid'], 'sample')

    def test_slow_model_adjusts_only_with_history(self):
        run = self.task('codex')
        run.learned['codex'] = [.5, 1., 1.5]
        run.mark('model')
        self.t = 69
        self.assertFalse(run.status()['slow'])
        self.assertGreaterEqual(run.status()['seconds'], 27)
        self.t = 97
        self.assertTrue(run.status()['slow'])

    def test_pending_agent_timeout_preserves_fallback(self):
        run = self.task('current')
        run.state = 'waiting'
        run.mark('model')
        run.fallback = {'rid': 'stats'}
        jobs = Jobs(self.work)
        jobs.current = run
        self.t = 7201
        state = jobs.status(run.ticket, lambda _: {'ok': True, 'ready': False})
        self.assertEqual(state['state'], 'failed')
        self.assertLess(state['percent'], 100)
        self.assertEqual(state['report']['rid'], 'stats')
        self.assertFalse(run.timings.exists())
        jobs.pulse(lambda _: self.fail('Do not poll a failed model'))
        hint = json.loads(jobs.hint.read_text('utf8'))
        self.assertEqual(set(hint), {'state','phase','percent','seconds','slow','updated'})
        self.assertEqual(hint['state'], 'failed')
        jobs.clear()
        self.assertFalse(jobs.hint.exists())

    def test_optional_history_and_skipped_phases(self):
        (self.work / 'analysis-timing-v1.json').write_text('{', encoding='utf8')
        self.assertEqual(self.task().status()['steps'], ['本机统计','生成报告'])
        self.assertEqual(self.task(attach=True).status()['steps'], ['生成报告'])
        self.assertEqual(self.task('agy', sync=True).status()['steps'],
                         ['读取微信','本机统计','AI 评分','生成报告'])


if __name__ == '__main__':
    unittest.main()
