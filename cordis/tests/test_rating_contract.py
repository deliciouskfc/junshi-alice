"""Untrusted AI reply handling, tested with fictitious data and no model calls."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1] / 'she-love-me'))
from rating_contract import parse_model, ReplyError, response_schema, evidence


class ReplyTests(unittest.TestCase):
    def test_exact_reference_membership(self):
        ids = {1: 'one', 4: 'four'}
        self.assertEqual(evidence({'refs': ['4', 4, 1]}, ids, 'p', '观察'), ['four', 'one'])
        for value in [True, False, None, {}, [], 1.0, '1.0', '1e0', '1-4', '+1', '04', '0', -1, 5, 2]:
            with self.subTest(value=value), self.assertRaises(ReplyError):
                evidence({'refs': [1, value]}, ids, 'p', '观察')

    def test_missing_evidence_never_supports_a_finding(self):
        for refs in [[], [1]*25, '1', None]:
            with self.subTest(refs=refs), self.assertRaises(ReplyError):
                evidence({'refs': refs}, {1: 'ok'}, 'p', '观察')
        self.assertEqual(evidence({}, {}, 'p', '观察', optional=True), [])

    def test_fences_and_commas_preserve_text(self):
        expected = {'text': '示例，",] ,} \\ 一个括号 }', 'refs': [1, '4']}
        body = json.dumps(expected, ensure_ascii=False)
        self.assertEqual(parse_model('\ufeff\n'+'~~~json\n'+body[:-2]+',],}\n~~~'), expected)
        self.assertEqual(parse_model('~~~json\n'+body+'\n~~~'), expected)
        self.assertEqual(parse_model(json.dumps(body)), expected)

    def test_ambiguous_or_incomplete_json_stays_invalid(self):
        for raw in ('', '无', '{"z":', '{"s":null,"s":4}', '[{}]', '{} {}', '{"a":[,]}',
                    '{"x":Infinity}', '{"x":NaN}', '{"x":1e500}', '{"x":"\\ud800"}', 'x'*500001):
            with self.subTest(raw=raw[:75]), self.assertRaises(ReplyError):
                parse_model(raw)

    def test_error_path_but_no_model_output_or_chat_text(self):
        with self.assertRaises(ReplyError) as exc:
            evidence({'refs':['secret-placeholder']}, {1:'abc'}, 'findings[0]', '第 1 条发现')
        self.assertEqual(exc.exception.path, 'findings[0].refs')
        self.assertNotIn('secret-placeholder', str(exc.exception))
        self.assertIn('第 1 条发现', str(exc.exception))
        self.assertNotIn('abc', str(exc.exception))

    def test_single_machine_readable_reference_enum(self):
        schema = response_schema(range(1, 641))
        self.assertEqual(schema['$defs']['number']['enum'], list(range(1, 641)))
        self.assertEqual(response_schema([3,1])['$defs']['number']['enum'], [1,3])
        def check(x):
            if not isinstance(x,dict):
                return
            if x.get('type')=='object':
                self.assertEqual(set(x['properties']), set(x['required']))
                self.assertFalse(x['additionalProperties'])
            for v in x.values():
                check(v)
        check(schema)
        for bad in [[], [True], [0], range(1,642)]:
            with self.assertRaises(ValueError):
                response_schema(bad)


class ReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root=HERE.parents[2]/'work'
        root.mkdir(exist_ok=True,parents=True)
        cls.temp=tempfile.TemporaryDirectory(dir=root,prefix='contract-check-')
        cls.sandbox=Path(cls.temp.name)
        cls.old_temp=tempfile.tempdir
        cls.env=patch.dict(os.environ,SLM_WORK=str(cls.sandbox/'tmp'),SLM_DATA=str(cls.sandbox/'data'))
        cls.env.start()
        import agent_bridge as agent
        cls.agent=agent
        assert agent.app.DATA.parent==cls.sandbox

    @classmethod
    def tearDownClass(cls):
        tempfile.tempdir=cls.old_temp
        cls.env.stop()
        cls.temp.cleanup()

    def setUp(self):
        self.packet = {'stats':{'balance_calibration':{'symmetry_score':56},'risk_screen':{},
                                'linguistic':{'positive_emotion_count':{'me':2},'negative_emotion_count':{'them':1}}},
                       'sample':[[1,'t','我','周六去公园吗'],[4,'t','对方','好']]}
        self.ids = {1:'first',4:'fourth'}
        self.meta = {'digest':'abcdef'}
        note = {'text':'一次约定', 'refs':[1,4]}
        self.answer = dict(stage='观察', trend='观察', verdict='观察', findings=[dict(title='观察',**note)],
                           portraits=dict(me=note,them=note), balance=note, language=note, gottman=note,
                           signals=dict(passion=[],intimacy=[],commitment=[dict(why='示例',refs=['4'])]),
                           warnings=[],strategy=dict(stop='少催',start='问问',example='周六去吗',boundary='留空间'),
                           closing='再会')

    def test_no_score_from_missing_or_duplicated_evidence(self):
        self.answer['signals']['commitment'].append(dict(why='同一条',refs=[4]))
        result=self.agent.validated(self.answer,self.packet,self.ids,self.meta,'offline')
        self.assertEqual(result['sternberg']['commitment'],15)
        self.assertIsNone(result['sternberg']['intimacy'])
        self.assertEqual(result['emotional_asymmetry']['symmetry_score'],56)
        self.assertEqual(result['key_findings'][0]['evidence_message_ids'],['first','fourth'])

    def test_only_repair_known_reply_errors_and_never_switch_agent(self):
        invalid=copy.deepcopy(self.answer)
        invalid['findings'][0]['refs']=[1,'untrusted']
        replies=[json.dumps(r) for r in [invalid,self.answer]]
        with patch.object(self.agent,'agent_cli',side_effect=replies) as call, patch.object(self.agent,'finish') as finish:
            self.agent.complete('id','rid','codex',self.packet,self.ids,self.meta)
            self.assertEqual([c.args[0] for c in call.call_args_list],['codex','codex'])
            repair=call.call_args_list[1].args[1]
            self.assertIn('findings[0].refs',repair)
            self.assertNotIn('untrusted',repair)
            self.assertEqual(call.call_args_list[0].args[4]['$defs']['number']['enum'],[1,4])
            finish.assert_called_once()

    def test_manual_retry_costs_at_most_one_call(self):
        with patch.object(self.agent,'agent_cli',return_value='{}') as call, patch.object(self.agent,'finish') as finish:
            with self.assertRaisesRegex(ValueError,'三角评分'):
                self.agent.complete('id','rid','codex',self.packet,self.ids,self.meta,retry=False)
            call.assert_called_once()
            finish.assert_not_called()

    def test_invalid_scope_rejected_before_sample_or_provider(self):
        app=self.agent.app
        spec = dict(id='c'*20,rid='8'*16,digest='original',since='2026-03-01',until='2026-03-02')
        root=app.folder(spec['id'])
        rd=app.reportdir(root,spec['rid'])
        rd.mkdir(parents=True)
        def put(path,value):
            path.write_text(json.dumps(value),encoding='utf8')
        put(root/'summary.json',{'digest':'original'})
        put(rd/'summary.json',dict(id=spec['id'],rid=spec['rid'],agent=False,digest='subset',parentDigest='original',
                                   start=spec['since'],end=spec['until'],total=2))
        st={'messages_digest':'subset'}
        put(rd/'stats.json',st)
        put(rd/'manifest.json',dict(stats_sha256=app.digest(st),scope=[spec['since'],spec['until']],digest='subset'))
        self.assertEqual(app.saved_statistics(spec)['total'],2)
        for other in [dict(digest='edited'), dict(since='2026-01-01'),dict(until='2026-10-02')]:
            with self.assertRaises(ValueError):
                app.saved_statistics({**spec,**other})
        put(rd/'stats.json',{**st,'changed':True})
        with self.assertRaisesRegex(ValueError,'校验'):
            app.saved_statistics(spec)


if __name__=='__main__':
    unittest.main()
