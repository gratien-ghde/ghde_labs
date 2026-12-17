"""Assignment restore, archive-only deletion, and pre-provision image catalogue."""
import io
import json
import tarfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from ghde_labs.infrastructure.adapters.learning_runtime import DockerCollectorRuntime
from ghde_labs.learning.appsec import LAB, AppsecStore
from ghde_labs.learning.collectors import Capture
from ghde_labs.models import SessionState
from ghde_labs.validation import CatalogManager, ValidationError
import test_sprint0522_learning_dashboard as fixture

BASE='/api/v1/groups/group1'
REFRESH='/juice-catalogue/refresh'
IMAGE='sha256:'+'1'*64
CID='a'*64
METADATA=b"""
- key: firstChallenge
  name: First challenge
  category: Test
  difficulty: 1
  description: never persist these details
- key: secondChallenge
  name: Second challenge
  category: Test
  difficulty: 3
  disabledEnv: [Docker]
"""

class AssignmentCatalogueTests(unittest.TestCase):
    setUp=fixture.LearningDashboardTests.setUp
    post=fixture.LearningDashboardTests.post
    collect=fixture.LearningDashboardTests.collect
    finish=fixture.LearningDashboardTests.finish
    selection=fixture.LearningDashboardTests.selection

    def delete(self,path,action):
        return self.client.delete(path,headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':action})

    def test_archive_participant_keeps_artifacts_and_denies_restore(self):
        sid=self.s['p1'];self.collect('p1')
        self.assertEqual(self.delete(BASE+'/participants/p1','participant-remove').status_code,409)
        self.learning.sessions.update_session(sid,SessionState.DESTROYED,{})
        self.assertEqual(self.delete(BASE+'/participants/p1','participant-remove').status_code,200)
        self.assertNotIn('p1',[p['id'] for p in self.client.get(BASE).json()['participants']])
        archive=self.client.get(BASE+'?include_archived=true').json()
        self.assertIn(sid,[s['id'] for p in archive['participants'] for s in p['withdrawn_labs']])
        self.assertEqual(len(self.learning.repository.session_artifacts(sid)),1)
        restore=self.client.post(BASE+'/assignments/'+sid+'/restore',json={'confirm_session_id':sid},headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':'lab-restore'})
        self.assertEqual(restore.status_code,404)
        self.assertTrue(self.learning.sessions.is_withdrawn(sid))

    def test_archive_group_atomic_and_visible_in_learning(self):
        self.assertEqual(self.delete(BASE,'group-delete').status_code,409)
        self.assertFalse(self.learning.sessions.is_withdrawn(self.s['p3']))
        for p in ('p1','p2'):
            self.learning.sessions.update_session(self.s[p],SessionState.DESTROYED,{})
        self.assertEqual(self.delete(BASE,'group-delete').status_code,200)
        self.assertEqual(self.client.get(BASE).status_code,404)
        self.assertNotIn('group1',[g['id'] for g in self.client.get('/api/v1/groups').json()['groups']])
        row=next(g for g in self.client.get('/api/v1/groups?include_archived=true').json()['groups'] if g['id']=='group1')
        self.assertTrue(row['archived'])
        for p in ('p1','p2','p3'):self.assertTrue(self.learning.sessions.is_withdrawn(self.s[p]))
        self.assertFalse(self.learning.sessions.is_withdrawn(self.s['other']))

    def test_image_metadata_does_not_start_runtime(self):
        for sid in self.s.values():self.learning.sessions.update_session(sid,SessionState.DESTROYED,{})
        commands=[]
        def runner(args,cwd,timeout):
            commands.append(args)
            if args[1:3]==['context','inspect']:return '"unix:///var/run/docker.sock"'
            if args[1:3]==['image','inspect']:return IMAGE
            if args[1]=='create':return CID
            if args[1]=='rm':return ''
            self.fail(str(args))
        def command(args,cwd,stdout,stderr,**kw):
            commands.append(args)
            with tarfile.open(stdout,'w') as archive:
                item=tarfile.TarInfo('challenges.yml');item.size=len(METADATA)
                archive.addfile(item,io.BytesIO(METADATA))
            return 0
        backend=Mock();backend.runner=runner
        runtime=DockerCollectorRuntime(self.learning.sessions,CatalogManager(self.root).list(),backend_factory=lambda lab:backend,command=command)
        self.collection.runtime=runtime
        response=self.post(REFRESH,'learning-juice-catalogue',{})
        self.assertEqual(response.status_code,200,response.text)
        info=response.json()
        self.assertEqual(info['source'],'local_image_catalogue')
        self.assertEqual(info['image_id'],IMAGE)
        self.assertEqual([x['key'] for x in info['items']],['firstChallenge','secondChallenge'])
        self.assertEqual(info['items'][1]['availability'],'disabled')
        self.assertNotIn('description',info['items'][0])
        self.assertEqual([x[1] for x in commands],['context','image','create','cp','rm'])
        self.assertIn('--pull=never',commands[2]);self.assertIn('--network=none',commands[2])
        self.assertEqual(AppsecStore(self.learning.sessions).catalogue()['juice-shop'],info)
        self.assertFalse(self.learning.list_attempts(self.s['p1']))

    def test_runtime_fallback_and_guard(self):
        def capture(session,spec,staging):
            self.assertEqual(spec['path'],'/api/Challenges')
            path=staging/'response.json'
            path.write_text(json.dumps({'status':'success','data':[{'key':'testChallenge','name':'Test','category':'Test','difficulty':1,'solved':True}]}))
            return Capture([path],{})
        self.runtime.capture=capture
        response=self.post(REFRESH,'learning-juice-catalogue',{})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['source'],'runtime_catalogue')
        self.assertNotIn('state',response.json()['items'][0])
        self.assertEqual(self.post(REFRESH,'learning-juice-catalogue',{'url':'http://example.test/'}).status_code,422)
        self.assertEqual(self.post(REFRESH,'learning-juice-catalogue',{},origin='http://elsewhere.test').status_code,403)
        self.assertFalse(self.learning.list_attempts(self.s['p1']))

    def test_refresh_failure_preserves_cached_items(self):
        store=AppsecStore(self.learning.sessions)
        store.remember_catalogue({'provider':'juice-shop','summary':{'mode':'catalogue'},'challenges':[{'key':'savedChallenge','name':'Saved'}]})
        for sid in self.s.values():self.learning.sessions.update_session(sid,SessionState.DESTROYED,{})
        self.assertEqual(self.post(REFRESH,'learning-juice-catalogue',{}).status_code,422)
        self.assertEqual(store.catalogue()['juice-shop']['items'][0]['key'],'savedChallenge')
