"""Pedagogical scoring fixtures and gated integration, no real grading."""
import contextlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import yaml

from ghde_labs.application.coding_observations import CodingObservations
from ghde_labs.application.composite_grade import CompositeGradeEngine
from ghde_labs.application.composite_progress import CompositeProgressEngine
from ghde_labs.cli import main
from ghde_labs.learning import assignments, coding_observation as obs
from ghde_labs.learning.evaluation.engine import EvaluationEngine
from ghde_labs.learning.evaluation.evaluators.juice_shop_coding import (
    EVALUATION_ID, BLOCK_REASON, calculate_mark, calculate_observation_mark, validate_settings)
from ghde_labs.learning.evaluation.policy import check_policy
from ghde_labs.learning.evaluation.registry import adapter
from ghde_labs.models import SessionState
from ghde_labs.validation import ValidationError
import test_sprint052_collectors as fixture
import test_sprint054211_coding_discovery as discovery_fixture
from test_sprint054211_coding_discovery import challenge

JUICE = 'appsec-evaluation'
REPORT = 'appsec-report'
LAB = 'GHDE-APPSEC-001'


def settings(*items, weights=(40,60)):
    return {'challenges': [{'id':cid,'find_it_difficulty':find,'fix_it_difficulty':fix} for cid,find,fix in items],
            'scoring': {'method':'weighted_stages','weights':dict(zip(('find_it','fix_it'),weights))},
            'passing_threshold':70}


def pair(find,fix):
    return {'find_it':find,'fix_it':fix}


class MarkingTests(unittest.TestCase):
    def test_default_difficulties_and_sparse_overrides(self):
        config=settings()
        config['challenges']=[{'id':'a'}, {'id':'b','fix_it_difficulty':6}]
        normalized=validate_settings(config)
        self.assertEqual(normalized['default_difficulties'],{'find_it':3,'fix_it':4})
        self.assertEqual(normalized['challenges'],config['challenges'])
        states={'a':pair('solved','solved'),'b':pair('unsolved','blocked')}
        self.assertEqual(calculate_mark(config,states).score_percent,44)
        config['default_difficulties']={'find_it':5,'fix_it':6}
        self.assertEqual(calculate_mark(config,states).score_percent,50)
        config['default_difficulties']['find_it']=True
        with self.assertRaises(ValidationError):validate_settings(config)

    def test_independent_difficulties_and_exact_stage_weights(self):
        config=settings(('a',1,6),('b',3,2))
        # Find: 4/4 => 40, Fix: 6/8 => 45. A different difficulty
        # in each step does not distort the global 40/60 weighting.
        score=calculate_mark(config,{'a':pair('solved','solved'),'b':pair('solved','unsolved')})
        self.assertEqual(score.status,'complete')
        self.assertEqual(score.score_percent,85)
        self.assertEqual(score.max_points,100)
        self.assertTrue(score.passed)
        self.assertEqual([c['difficulty'] for c in score.criteria],[1,6,3,2])
        self.assertAlmostEqual(sum(c['max_points'] for c in score.criteria),100)
        self.assertAlmostEqual(sum(c['earned_points'] for c in score.criteria),85)
        self.assertEqual(calculate_mark(settings(('a',6,1)),{'a':pair('solved','unsolved')}).score_percent,40)
        self.assertEqual(calculate_mark(settings(('a',6,1),weights=(30,70)),{'a':pair('solved','unsolved')}).score_percent,30)

    def test_blocked_and_disabled_denominators(self):
        config=settings(('a',1,6),('b',3,2),('c',6,6))
        score=calculate_mark(config,{'a':pair('solved','solved'),'b':pair('unsolved','blocked'),
                                     'c':pair('disabled','disabled')})
        self.assertEqual(score.score_percent,55) # 40*1/4 + 60*6/8
        self.assertEqual([c['max_points'] for c in score.criteria[-2:]],[None,None])
        self.assertTrue(all(c['excluded'] for c in score.criteria[-2:]))
        self.assertEqual(score.criteria[3]['earned_points'],0)
        self.assertEqual(score.criteria[3]['max_points'],15)
        zero=calculate_mark(settings(('a',1,1)),{'a':pair('unsolved','blocked')})
        self.assertEqual(zero.score_percent,0)
        self.assertFalse(zero.passed)

    def test_missing_unknown_all_disabled_and_none(self):
        config=settings(('a',1,6),('b',3,2))
        for state in ('missing','unknown'):
            result=calculate_mark(config,{'a':pair('solved','solved'),'b':pair(state,state)})
            self.assertEqual(result.status,'incomplete')
            self.assertIsNone(result.score_percent)
        all_disabled=calculate_mark(config,dict.fromkeys(('a','b'),pair('disabled','disabled')))
        self.assertEqual(all_disabled.status,'incomplete')
        self.assertIsNone(all_disabled.score_percent)
        self.assertEqual(calculate_mark(settings(),{}).status,'not_assigned')

    def test_reject_invalid_config_and_scope(self):
        for value in (0,7,True,2.5,'3'):
            with self.subTest(value=value),self.assertRaises(ValidationError):
                validate_settings(settings(('a',value,2)))
        for weights in ((0,100),(40,59),(True,99),(40.0,60)):
            with self.subTest(weights=weights),self.assertRaises(ValidationError):
                validate_settings(settings(('a',1,2),weights=weights))
        for config in (settings(('a',2,3),('a',4,5)), settings(('../x',1,2))):
            with self.assertRaises(ValidationError):validate_settings(config)
        for states in ({}, {'a':pair('unsolved','solved')}, {'a':pair('disabled','solved')},
                       {'a':pair('solved','blocked')}, {'a':pair('unknown','invalid')},
                       {'a':pair('solved','solved'),'b':pair('solved','solved')}):
            with self.subTest(states=states),self.assertRaises(ValidationError):
                calculate_mark(settings(('a',1,2)),states)


class CodingEvaluatorTests(unittest.TestCase):
    setUp = fixture.CollectorTests.setUp
    configure_metadata = discovery_fixture.DiscoveryTests.configure_metadata

    def setup_evaluation(self):
        self.configure_metadata()
        self.evaluation=EvaluationEngine(self.engine,lambda:self.collector)

    def configure(self,sid,config):
        rule=self.evaluation.session_rule(sid,EVALUATION_ID)
        return self.evaluation.configure_session(sid,{'expected_token':rule['token'],'settings':config},EVALUATION_ID)

    def enable(self,sid):
        selection=self.evaluation.session_selection(sid)
        ids=[c['id'] for c in selection['evaluators'] if c['enabled']]+[EVALUATION_ID]
        return self.evaluation.configure_selection(sid,{'expected_token':selection['token'],'evaluation_ids':ids})

    def test_optional_versioned_isolated_settings(self):
        self.setup_evaluation()
        sid=self.a.id
        original=self.evaluation.session_rule(sid,JUICE)
        rule=self.evaluation.session_rule(sid,EVALUATION_ID)
        self.assertEqual(rule['configuration']['challenges'],[])
        self.assertEqual(rule['configuration']['scoring']['weights'],{'find_it':40,'fix_it':60})
        self.assertFalse(next(x for x in self.evaluation.session_selection(sid)['evaluators'] if x['id']==EVALUATION_ID)['enabled'])
        new=self.configure(sid,settings(('a',2,5)))
        self.assertEqual(new['session_revision'],1)
        self.assertEqual(self.evaluation.session_rule(self.b.id,EVALUATION_ID)['configuration']['challenges'],[])
        with self.assertRaises(ValidationError):
            self.evaluation.configure_session(sid,{'expected_token':rule['token'],'settings':settings(('a',3,5))},EVALUATION_ID)
        self.enable(sid)
        self.assertEqual(self.evaluation.session_rule(sid,JUICE)['context_token'],original['context_token'])
        workspace=self.evaluation.participant_workspace(sid,EVALUATION_ID)
        self.assertEqual(workspace['content']['items'][0]['fix_it_difficulty'],5)
        self.assertFalse(workspace['actions']['can_evaluate'])
        self.assertTrue(workspace['actions']['can_collect'])
        self.assertEqual(workspace['actions']['evaluation_error'],BLOCK_REASON)
        self.assertNotIn(EVALUATION_ID,self.evaluation.participant_data_contracts(sid))
        self.assertNotIn(EVALUATION_ID,[r['evaluation_id'] for r in self.evaluation.participant({'session_id':sid})['assigned_evaluators']])
        with self.assertRaises(ValidationError):
            check_policy({'mode':'automatic','partial_publication':'automatic','final_validation':'automatic',
                          'final_publication':'trainer'},'juice_shop_coding')
        # Removing content is supported and does not replace the other evaluator.
        self.configure(sid,settings())
        self.assertFalse(self.evaluation.participant_workspace(sid,EVALUATION_ID)['actions']['can_collect'])

    def test_collect_only_assigned_and_reject_cross_scope_and_stale_rule(self):
        self.setup_evaluation()
        sid=self.a.id
        config=settings(('a',2,6),('b',4,1))
        self.configure(sid,config);self.enable(sid)
        self.documents['/api/Challenges']={'status':'success','data':[
            challenge('a',codingChallengeStatus=2,solved=True),
            challenge('b',codingChallengeStatus=0),challenge('unassigned',codingChallengeStatus=2)]}
        # Existing diagnostics and this assigned evaluator use distinct histories.
        diagnostic=CodingObservations(self.engine,self.collector).collect([sid])['sessions'][0]
        view=self.evaluation.participant_workspace(sid,EVALUATION_ID)
        fmt,payload=self.evaluation.collect_data(sid,EVALUATION_ID,{'collection_token':view['actions']['collection_token']})
        self.assertEqual(fmt,'json')
        self.assertEqual(payload['data']['selection'],['a','b'])
        self.assertEqual([r['id'] for r in payload['data']['items']],['a','b'])
        self.assertFalse(payload['data']['assessment_available'])
        # Pure unit-level calculation on fixtures demonstrates the bridge only.
        synthetic=calculate_observation_mark(config,payload['data'])
        self.assertAlmostEqual(synthetic.score_percent,64.76)
        bad=json.loads(json.dumps(payload['data']));bad['summary']['find_it']['solved']=0
        with self.assertRaises(ValidationError):calculate_observation_mark(config,bad)
        stored=self.evaluation.last_observation(sid,EVALUATION_ID)['observation']
        self.assertTrue(stored['current'])
        self.assertNotEqual(stored['attempt_id'],diagnostic['attempt_id'])
        service=CodingObservations(self.engine)
        self.assertEqual(service.show(sid)['attempt_id'],diagnostic['attempt_id'])
        self.assertEqual(service.show_evaluation(self.b.id,EVALUATION_ID)['status'],'not_collected')
        with self.assertRaises(ValidationError):service.show(self.a.id,stored['attempt_id'])
        with self.assertRaises(ValidationError):service.show_evaluation(self.b.id,EVALUATION_ID,stored['attempt_id'])
        with self.assertRaises(ValidationError):service.show_evaluation(sid,'another-evaluation',stored['attempt_id'])
        self.configure(sid,settings(('a',6,6)))
        self.assertFalse(self.evaluation.last_observation(sid,EVALUATION_ID)['observation']['current'])
        with self.assertRaises(ValidationError):
            self.evaluation.collect_data(sid,EVALUATION_ID,{'collection_token':view['actions']['collection_token']})
        self.assertEqual(self.evaluation.history(sid)['results'],[])

    def test_multiple_evaluator_histories_and_last_failure(self):
        self.setup_evaluation();sid=self.a.id
        path=self.root/'labs'/LAB/'evaluation.yaml'
        doc=yaml.safe_load(path.read_text(encoding='utf-8'))
        extra=dict(doc['evaluations'][-1]);extra.update(id='coding-secondary',title='Second Coding Preview')
        doc['evaluations'].append(extra);path.write_text(yaml.safe_dump(doc),encoding='utf-8')
        self.configure(sid,settings(('a',2,4)))
        other=self.evaluation.session_rule(sid,'coding-secondary')
        self.evaluation.configure_session(sid,{'expected_token':other['token'],'settings':settings(('b',1,6))},'coding-secondary')
        selection=self.evaluation.session_selection(sid)
        self.evaluation.configure_selection(sid,{'expected_token':selection['token'],
                                    'evaluation_ids':[JUICE,EVALUATION_ID,'coding-secondary']})
        def collect(eid):
            view=self.evaluation.participant_workspace(sid,eid)
            return self.evaluation.collect_data(sid,eid,{'collection_token':view['actions']['collection_token']})
        collect(EVALUATION_ID);collect('coding-secondary')
        a=self.evaluation.last_observation(sid,EVALUATION_ID)['observation']
        b=self.evaluation.last_observation(sid,'coding-secondary')['observation']
        self.assertEqual(a['selection'],['a']);self.assertEqual(b['selection'],['b'])
        self.assertNotEqual(a['attempt_id'],b['attempt_id'])
        self.status=503
        with self.assertRaises(ValidationError):collect(EVALUATION_ID)
        self.assertEqual(self.evaluation.last_observation(sid,EVALUATION_ID)['observation']['status'],'failed')
        self.assertEqual(self.evaluation.last_observation(sid,'coding-secondary')['observation']['attempt_id'],b['attempt_id'])
        self.assertEqual(CodingObservations(self.engine).show_evaluation(sid,EVALUATION_ID,a['attempt_id'])['status'],'collected')

    def test_real_assessment_and_commercial_mode_locked(self):
        self.setup_evaluation();sid=self.a.id
        self.configure(sid,settings(('a',1,2)));self.enable(sid)
        context=self.evaluation.session_rule(sid,EVALUATION_ID)['context_token']
        with self.assertRaisesRegex(ValidationError,'Score Board'):
            self.evaluation.check_targets({'group_id':self.a.group_id,'lab_id':LAB,'evaluation_id':EVALUATION_ID,
                                'targets':[{'session_id':sid,'context_token':context}]})
        with self.assertRaisesRegex(ValidationError,'Score Board'):
            self.evaluation._evaluate_one(sid,context,EVALUATION_ID)
        self.assertIsNone(adapter('juice_shop_coding').evaluate({}, {}, {'assessment_available':True}).score_percent)
        self.assertEqual(self.requests,[])
        self.assertEqual(self.evaluation.history(sid)['results'],[])
        # A session may move to autonomous after preview activation while NEW;
        # then it cannot configure, select, collect or score the preview.
        self.repo.update_session(sid,SessionState.NEW,{})
        with self.evaluation.store.transaction() as db:
            row=self.evaluation.store.session(db,sid)
            old=assignments.current(db,row)
            config=old['configuration']
            config['juice-shop']={'mode':'selected','keys':['a']}
            assignments.change(db,row,{'mode':'autonomous','configuration':config,'account':old['account']})
        self.assertFalse(self.evaluation.session_rule(sid,EVALUATION_ID)['editable'])
        with self.assertRaises(ValidationError):
            selection=self.evaluation.session_selection(sid)
            self.evaluation.configure_selection(sid,{'expected_token':selection['token'],'evaluation_ids':[JUICE,EVALUATION_ID]})
        self.assertFalse(self.evaluation.participant_workspace(sid,EVALUATION_ID)['actions']['can_collect'])

    def test_preserve_preexisting_composite_weight_revisions(self):
        self.setup_evaluation();sid=self.a.id
        path=self.root/'labs'/LAB/'evaluation.yaml'
        original=path.read_text(encoding='utf-8')
        doc=yaml.safe_load(original)
        doc['evaluations']=[e for e in doc['evaluations'] if e['id']!=EVALUATION_ID]
        path.write_text(yaml.safe_dump(doc),encoding='utf-8')
        selection=self.evaluation.session_selection(sid)
        self.evaluation.configure_selection(sid,{'expected_token':selection['token'],'evaluation_ids':[JUICE,REPORT]})
        grade=CompositeGradeEngine(self.engine,self.evaluation)
        progress=CompositeProgressEngine(self.engine)
        old=[]
        for service in (grade,progress):
            before=service.configuration(sid)
            old.append(service.configure(sid,{'expected_token':before['token'],'weights':{JUICE:3,REPORT:7}}))
        before_token=self.evaluation.session_selection(sid)['token']
        path.write_text(original,encoding='utf-8')
        self.assertEqual(self.evaluation.session_selection(sid)['token'],before_token)
        self.assertEqual([s.configuration(sid) for s in (grade,progress)],old)
        self.enable(sid)
        self.assertEqual([s.configuration(sid) for s in (grade,progress)],old)

    def test_cli_trainer_configuration_and_collection(self):
        self.setup_evaluation();sid=self.a.id
        args=['--root',str(self.root),'learning']
        def run(*cmd):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(args+list(cmd)),0)
            return json.loads(out.getvalue())
        with patch('ghde_labs.wiring.build_collection_engine',return_value=self.collector):
            rule=run('coding-rule',sid)
            config=self.root/'coding-settings.json'
            config.write_text(json.dumps({'expected_token':rule['rule']['token'],'settings':settings(('a',2,4))}))
            run('coding-configure',sid,'--file',str(config))
            run('coding-enable',sid,'--expected-token',rule['selection']['token'])
            collected=run('coding-evaluation-collect',sid)
            self.assertEqual(collected['data']['selection'],['a'])
            self.assertEqual(run('coding-evaluation-show',sid)['observation']['status'],'collected')
            current=run('coding-rule',sid)
            disabled=run('coding-disable',sid,'--expected-token',current['selection']['token'])
            self.assertEqual([c['id'] for c in disabled['evaluators'] if c['enabled']],[JUICE])


if __name__=='__main__':
    unittest.main()
