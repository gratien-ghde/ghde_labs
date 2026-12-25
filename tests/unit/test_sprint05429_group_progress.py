"""Read-only group progression by evaluator instance, not by grade or type."""
import unittest
from unittest.mock import patch
from ghde_labs.application.composite_progress import evaluator_group_progress, measured, unknown
import test_sprint05357_composite_progress as fixture

def component(eid, n=None, d=None, *, kind='manual_rubric', unit='criteria', status='ready', **extra):
    fields = {'id':eid,'title':eid,'evaluator':kind,'weight':0,'unit':unit,**extra}
    return {**fields,**(unknown(status) if n is None else measured(n,d,status))}

def participant(name, *components, withdrawn=False):
    return {'session_id':'s-'+name,'participant_id':name,'display_name':name,
            'withdrawn':withdrawn,'components':list(components)}

class ProjectionTests(unittest.TestCase):
    def test_independent_instances_and_unknown_coverage(self):
        rows = [
            participant('A',component('r',1,4,observed_at='time'),
                        component('r2',2,2),component('j',2,3,kind='juice_shop',unit='challenges',
                        status='partial',excluded={'missing':1,'disabled':2})),
            participant('B',component('r',0,2,status='not_started'),
                        component('j',kind='juice_shop',unit='challenges',status='unavailable')),
            participant('C'),
            participant('D',component('r',4,4),withdrawn=True),
        ]
        views=evaluator_group_progress(rows,{'r':'Reporting','r2':'Other reporting','j':'Juice Shop'})
        self.assertEqual([v['evaluation_id'] for v in views],['r','r2','j'])
        reporting,other,juice=views
        self.assertEqual(reporting['title'],'Reporting')
        self.assertEqual(reporting['aggregate']['percent'],16.67)
        self.assertEqual(reporting['aggregate']['observed_participants'],1)
        self.assertEqual(reporting['aggregate']['measured_participants'],2)
        self.assertEqual(reporting['aggregate']['complete_participants'],0)
        self.assertEqual(other['aggregate']['percent'],100)
        self.assertEqual(other['aggregate']['complete_participants'],1)
        self.assertEqual(juice['aggregate']['percent'],66.67)
        self.assertEqual(juice['aggregate']['measured_participants'],1)
        self.assertEqual(juice['aggregate']['assigned_participants'],2)
        self.assertEqual(juice['aggregate']['excluded'],{'missing':1,'disabled':2})
        self.assertEqual(juice['aggregate']['complete_participants'],0)
        self.assertEqual(juice['participants'][1]['status'],'unavailable')
        self.assertIsNone(juice['participants'][1]['percent'])
        self.assertFalse(juice['participants'][2]['assigned'])
        self.assertEqual([p['participant_id'] for p in juice['participants']],['A','B','C'])

    def test_no_data_and_incomparable_units(self):
        self.assertEqual(evaluator_group_progress([]),[])
        self.assertEqual(evaluator_group_progress([participant('Z',component('r',1,2),withdrawn=True)]),[])
        view=evaluator_group_progress([participant('A',component('r',status='unavailable'))])[0]
        self.assertIsNone(view['aggregate']['percent'])
        self.assertEqual(view['aggregate']['measured_participants'],0)
        mixed=evaluator_group_progress([participant('A',component('r',1,2)),
                                        participant('B',component('r',1,2,unit='other'))])[0]
        self.assertIsNone(mixed['aggregate']['percent'])
        self.assertIsNone(mixed['unit'])

class GroupEndpointTests(unittest.TestCase):
    setUp=fixture.CompositeTests.setUp
    finish=fixture.CompositeTests.finish
    selection=fixture.CompositeTests.selection
    configure=fixture.CompositeTests.configure
    choose=fixture.CompositeTests.choose
    run_eval=fixture.CompositeTests.run_eval
    post_eval=fixture.CompositeTests.post_eval
    transition=fixture.CompositeTests.transition
    publish=fixture.CompositeTests.publish
    scope=fixture.CompositeTests.scope
    capture=fixture.CompositeTests.capture
    result=fixture.CompositeTests.result
    grade=fixture.CompositeTests.grade
    group_post=fixture.CompositeTests.group_post
    set_profile=fixture.CompositeTests.set_profile
    engine=fixture.CompositeTests.engine
    prepare=fixture.CompositeTests.prepare
    post=fixture.CompositeTests.post
    composite=fixture.CompositeTests.composite

    def test_group_reporting_and_juice_without_live_collection(self):
        sid=self.prepare()
        self.choose('p2',fixture.REPORT)
        self.choose('p3',fixture.JUICE)
        config=self.composite.configuration(sid)
        self.composite.configure(sid,{'expected_token':config['token'],
                                     'weights':{fixture.JUICE:100,fixture.REPORT:0}})
        path=fixture.BASE+'/groups/group1/labs/'+fixture.LAB+'/composite-progress'
        with patch.object(self.runtime,'capture',side_effect=AssertionError('read only')) as capture:
            response=self.client.get(path)
        self.assertEqual(response.status_code,200,response.text)
        capture.assert_not_called()
        data=response.json()
        views={v['evaluation_id']:v for v in data['evaluators']}
        report=views[fixture.REPORT]
        self.assertEqual(report['aggregate']['completed'],1)
        self.assertEqual(report['aggregate']['total'],8)
        self.assertEqual(report['aggregate']['percent'],12.5)
        self.assertEqual(report['aggregate']['assigned_participants'],2)
        self.assertEqual(report['aggregate']['observed_participants'],1)
        rows={r['participant_id']:r for r in report['participants']}
        self.assertEqual(rows['p1']['percent'],25)
        self.assertEqual(rows['p2']['percent'],0)
        self.assertFalse(rows['p3']['assigned'])
        self.assertEqual(views[fixture.JUICE]['aggregate']['percent'],50)
        self.assertIsNotNone(next(r for r in views[fixture.JUICE]['participants'] if r['session_id']==sid)['assignment_revision'])
        self.assertNotIn('earned_points',response.text)
        self.assertNotIn('Manual feedback',response.text)
        self.assertEqual(self.composite.view(sid)['global']['percent'],50)
