"""APPSEC curriculum assignment and authenticated WebGoat progress."""
import json
import unittest
from unittest.mock import patch
import httpx
import test_sprint0522_learning_dashboard as fixture

from ghde_labs.learning.appsec import AppsecStore, default_profile, LAB
from ghde_labs.learning.webgoat import menu_catalogue, normalize_webgoat, collect_webgoat
from ghde_labs.learning.collectors import Capture
from ghde_labs.validation import ValidationError

JUICE='APPSEC-JUICE-ASSIGNED'
GOAT='APPSEC-WEBGOAT-ASSIGNED'
CAT='APPSEC-WEBGOAT-CATALOGUE'
MENU=[{'name':'General','children':[{'name':'HTTP Basics','link':'#lesson/HttpBasics.lesson'},
    {'name':'CIA','link':'CIA.lesson'}]}]
OVERVIEWS={'HttpBasics':[{'assignment':{'id':1,'name':'first'},'solved':True},
                        {'assignment':{'id':2,'name':'second'},'solved':False}],
           'CIA':[]}
WG={'provider':'webgoat','id':'webgoat-progress','service':'webgoat','port':8080,'webgoat_user':'p1'}

def selected(key):
    return {'mode':'selected','keys':[key]}

def response(req,status,content,ctype='application/json',headers=None):
    raw=content if isinstance(content,bytes) else json.dumps(content).encode()
    return httpx.Response(status,stream=httpx.ByteStream(raw),headers={'Content-Type':ctype,**(headers or {})},request=req)

class WebGoatProviderTests(unittest.TestCase):
    def test_menu_and_per_lesson_states(self):
        self.assertEqual(set(menu_catalogue(MENU)),{'HttpBasics','CIA'})
        obs=normalize_webgoat(MENU,OVERVIEWS,{**WG,'challenges':['HttpBasics','CIA','Missing']})
        self.assertEqual([x['state'] for x in obs['challenges']],['unsolved','unknown','missing'])
        self.assertEqual(obs['summary']['solved_assignments'],1)
        self.assertEqual(obs['summary']['total_assignments'],2)
        self.assertNotIn('first',json.dumps(obs))
        with self.assertRaises(ValidationError):normalize_webgoat(MENU,{'HttpBasics':[{'solved':1}]},WG)
        with self.assertRaises(ValidationError):menu_catalogue({'name':'No lesson links'})

    def test_authentication_fixed_paths_and_no_redirects(self):
        paths=[]
        def handle(req):
            self.assertEqual(req.url.host,'127.0.0.1')
            paths.append(req.url.path)
            if req.url.path=='/WebGoat/login' and req.method=='GET':
                return response(req,200,b'<form method="post" action="/WebGoat/login"><input name="_csrf" value="token"></form>','text/html',{'Set-Cookie':'JSESSIONID=abc; Path=/WebGoat'})
            if req.url.path=='/WebGoat/login' and req.method=='POST':
                self.assertIn(b'_csrf=token',req.content)
                self.assertIn(b'username=p1',req.content)
                return response(req,302,b'',headers={'Location':'/WebGoat/welcome.mvc'})
            if req.url.path.endswith('lessonmenu.mvc'):return response(req,200,MENU)
            if req.url.path.endswith('HttpBasics.lesson'):return response(req,200,OVERVIEWS['HttpBasics'])
            self.fail('unexpected request '+req.url.path)
        with httpx.Client(transport=httpx.MockTransport(handle),trust_env=False,follow_redirects=False) as client:
            result=collect_webgoat(client,'http://127.0.0.1:12345',{**WG,'challenges':['HttpBasics']},'lab-secret')
        self.assertEqual(result['summary']['solved_assignments'],1)
        self.assertNotIn('lab-secret',json.dumps(result))
        self.assertEqual(paths,['/WebGoat/login','/WebGoat/login','/WebGoat/service/lessonmenu.mvc','/WebGoat/service/lessonoverview.mvc/HttpBasics.lesson'])

    def test_authentication_failure_never_exports_response(self):
        def handle(req):
            if req.url.path.endswith('/login') and req.method=='GET':return response(req,200,b'<form method="post"></form>','text/html')
            if req.url.path.endswith('/login'):return response(req,302,b'',headers={'Location':'http://evil.test'})
            return response(req,302,b'secret',headers={'Location':'http://evil.test'})
        with httpx.Client(transport=httpx.MockTransport(handle),trust_env=False,follow_redirects=False) as client:
            with self.assertRaisesRegex(ValidationError,'authentication'):collect_webgoat(client,'http://127.0.0.1:12345',WG,'lab-secret')


class AppsecScopeTests(unittest.TestCase):
    setUp=fixture.LearningDashboardTests.setUp
    finish=fixture.LearningDashboardTests.finish
    selection=fixture.LearningDashboardTests.selection
    post=fixture.LearningDashboardTests.post

    def group_post(self,path,action,data):
        return self.client.post('/api/v1/groups/'+path,json=data,headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':action})

    def set_profile(self,pid,value,user=None):
        r=self.group_post('group1/participants/'+pid+'/appsec','appsec-session',{'profile':value,'webgoat_user':user or pid})
        self.assertEqual(r.status_code,200,r.text)

    def test_group_preset_applies_only_at_creation_and_override(self):
        profile=default_profile()
        profile['juice-shop']=selected('privacyPolicyChallenge')
        profile['webgoat']=selected('HttpBasics')
        self.assertEqual(self.group_post('group1/appsec/preset','appsec-preset',{'profile':profile}).status_code,200)
        for pid in ('p4','p5'):
            r=self.group_post('group1/participants','participant-add',{'id':pid,'display_name':pid,'labs':[]})
            self.assertEqual(r.status_code,201,r.text)
        override=default_profile();override['webgoat']={'mode':'none','keys':[]}
        r=self.group_post('group1/participants/p4/labs','participant-assign',{'labs':[LAB],'appsec':{'profile':override,'webgoat_user':'custom'}})
        self.assertEqual(r.status_code,200,r.text)
        r=self.group_post('group1/appsec/assign','appsec-assign-group',{'confirmed':True})
        self.assertEqual(r.json()['created'],1)
        people={p['id']:p for p in self.client.get('/api/v1/groups/group1').json()['participants']}
        self.assertEqual(people['p1']['sessions'][0]['appsec']['profile'],default_profile())
        self.assertEqual(people['p4']['sessions'][0]['appsec'],{'profile':override,'webgoat_user':'custom'})
        self.assertEqual(people['p5']['sessions'][0]['appsec']['profile'],profile)
        self.assertEqual(people['p5']['sessions'][0]['state'],'NEW')
        self.assertEqual(self.group_post('group1/appsec/assign','appsec-assign-group',{'confirmed':True}).json()['created'],0)
        self.assertEqual(self.group_post('group1/appsec/preset','appsec-preset',{'profile':{'juice-shop':{}}}).status_code,422)

    def capture(self,session,spec,staging,**kw):
        file=staging/'response.json'
        if spec['type']=='webgoat':
            self.assertEqual(kw['webgoat_password'],'lab-only-secret')
            self.assertEqual(spec['webgoat_user'],session.participant_id)
            file.write_text(json.dumps(normalize_webgoat(MENU,OVERVIEWS,spec)),encoding='utf-8')
            return Capture([file],{'container_id':session.id,'webgoat_user':spec['webgoat_user']})
        file.write_text(json.dumps({'status':'success','data':[{'key':k,'name':k,'category':'Example','difficulty':1,'solved':i==0} for i,k in enumerate(['first','second'])]}),encoding='utf-8')
        return Capture([file],{'container_id':session.id})

    def collect(self,exercise,*names,passwords=None):
        data={**self.selection(*names),'exercise_id':exercise,'manifest_sha256':self.digest}
        if passwords is not None:data['webgoat_passwords']=passwords
        with patch.object(self.runtime,'capture',side_effect=self.capture):
            r=self.post('/collect','learning-collect',data)
            self.assertEqual(r.status_code,202,r.text)
            result=self.finish(r.json()['id'])
            self.assertNotIn('lab-only-secret',json.dumps(result))
            return result

    def view(self,exercise):
        r=self.client.get(self.scope_path+'/progress/'+exercise)
        self.assertEqual(r.status_code,200,r.text)
        return {p['participant_id']:p for p in r.json()['participants']}

    def test_catalogue_and_per_participant_scope(self):
        a=default_profile();a['juice-shop']=selected('first');a['webgoat']=selected('HttpBasics')
        b=default_profile();b['juice-shop']=selected('second');b['webgoat']=selected('CIA')
        self.set_profile('p1',a);self.set_profile('p2',b)
        self.collect('APPSEC-JUICE-CATALOGUE','p1')
        catalogue=self.client.get('/api/v1/groups/appsec/catalogue').json()
        self.assertEqual(catalogue['juice-shop']['source'],'runtime_catalogue')
        self.assertEqual({i['key'] for i in catalogue['juice-shop']['items']},{'first','second'})
        self.collect(JUICE,'p1','p2')
        result=self.view(JUICE)
        self.assertEqual(result['p1']['summary']['solved'],1)
        self.assertEqual(result['p2']['summary']['solved'],0)
        self.assertEqual(result['p1']['selection'],a['juice-shop'])
        passwords={self.s[p]:'lab-only-secret' for p in ('p1','p2')}
        self.collect(CAT,'p1',passwords={self.s['p1']:'lab-only-secret'})
        self.collect(GOAT,'p1','p2',passwords=passwords)
        rows=self.view(GOAT);self.assertEqual(rows['p1']['summary']['solved_assignments'],1)
        self.assertEqual(rows['p2']['summary']['unknown'],1)
        attempt=rows['p1']['attempt_id']
        detail=self.client.get(f'{fixture.BASE}/sessions/{self.s["p1"]}/attempts/{attempt}/progress')
        self.assertEqual(detail.status_code,200,detail.text);self.assertEqual(detail.json()['provider'],'webgoat')
        self.assertNotIn('lab-only-secret',str(self.learning.detail(attempt)))
        self.assertEqual(self.client.get('/api/v1/groups/appsec/catalogue').json()['webgoat']['source'],'runtime_catalogue')
        a['webgoat']=selected('CIA');self.set_profile('p1',a)
        self.assertEqual(self.view(GOAT)['p1']['status'],'definition_changed')
        self.assertEqual(self.client.get(f'{fixture.BASE}/sessions/{self.s["p1"]}/attempts/{attempt}/progress').status_code,200)

    def test_wrong_credential_scope_and_none(self):
        a=default_profile();a['webgoat']={'mode':'none','keys':[]};self.set_profile('p1',a)
        self.assertEqual(self.view(GOAT)['p1']['status'],'not_assigned')
        data={**self.selection('p1'),'exercise_id':GOAT,'manifest_sha256':self.digest,'webgoat_passwords':{self.s['p2']:'secret'}}
        self.assertEqual(self.post('/collect','learning-collect',data).status_code,422)
        self.assertEqual(self.post('/collect','learning-collect',{**data,'exercise_id':JUICE,'webgoat_passwords':{self.s['p1']:'secret'}}).status_code,422)

class RuntimeWebGoatTests(unittest.TestCase):
    def setUp(self):
        import test_sprint052_collectors as previous
        previous.CollectorTests.setUp(self)
        from ghde_labs.docker_backend import project_name
        cid=self.a.id.replace('-','')+'c'*32
        self.docker.sessions[(project_name(self.a),'webgoat')]=cid
        original=self.docker.runner
        def runner(args,cwd,**kw):
            out=original(args,cwd,**kw)
            if args[:3]==['docker','container','inspect']:
                info=json.loads(out)
                if info[0]['Config']['Labels']['com.docker.compose.service']=='webgoat':
                    info[0]['NetworkSettings']['Ports']['8080/tcp']=[{'HostIp':self.docker.bind,'HostPort':'45679'}]
                return json.dumps(info)
            return out
        self.docker.runner=runner

    def test_only_owned_loopback_instance_can_receive_credentials(self):
        a=self.engine.start_attempt(self.a.id,CAT)['id']
        with patch('ghde_labs.learning.webgoat.collect_webgoat',return_value=normalize_webgoat(MENU,OVERVIEWS,WG)) as client:
            self.docker.wrong_owner=True
            self.assertEqual(self.collector.collect(a,webgoat_password='lab-only-secret')['status'],'failed')
            self.docker.wrong_owner=False;self.docker.bind='0.0.0.0'
            self.assertEqual(self.collector.collect(a,webgoat_password='lab-only-secret')['status'],'failed')
            client.assert_not_called()
            self.docker.bind='127.0.0.1'
            result=self.collector.collect(a,webgoat_password='lab-only-secret')
            self.assertEqual(result['status'],'collected')
            self.assertEqual(client.call_args.args[1],'http://127.0.0.1:45679')
            self.assertNotIn('lab-only-secret',json.dumps(result))
