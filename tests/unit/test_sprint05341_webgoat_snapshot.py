"""Server-side WebGoat checkpoint and artifact collapse regression tests."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ghde_labs.learning.webgoat_snapshot import normalize_checkpoint
from ghde_labs.validation import ValidationError
from ghde_labs.models import SessionState
from ghde_labs.docker_backend import project_name
from ghde_labs.learning.progress import transport_spec
import test_sprint052_collectors as previous

DDL = """
CREATE SCHEMA CONTAINER AUTHORIZATION DBA
CREATE MEMORY TABLE CONTAINER.USER_TRACKER(ID BIGINT NOT NULL PRIMARY KEY,USERNAME VARCHAR(255))
CREATE MEMORY TABLE CONTAINER.LESSON_TRACKER(ID BIGINT PRIMARY KEY,LESSON_NAME VARCHAR(255),NUMBER_OF_ATTEMPTS INTEGER)
CREATE MEMORY TABLE CONTAINER.ASSIGNMENT(ID BIGINT PRIMARY KEY,NAME VARCHAR(255),PATH VARCHAR(255))
CREATE MEMORY TABLE CONTAINER.USER_TRACKER_LESSON_TRACKERS(USER_TRACKER_ID BIGINT,LESSON_TRACKERS_ID BIGINT)
CREATE MEMORY TABLE CONTAINER.LESSON_TRACKER_ALL_ASSIGNMENTS(LESSON_TRACKER_ID BIGINT,ALL_ASSIGNMENTS_ID BIGINT)
CREATE MEMORY TABLE CONTAINER.LESSON_TRACKER_SOLVED_ASSIGNMENTS(LESSON_TRACKER_ID BIGINT,SOLVED_ASSIGNMENTS_ID BIGINT)
CREATE MEMORY TABLE CONTAINER.WEB_GOAT_USER(USERNAME VARCHAR(255),PASSWORD VARCHAR(255),ROLE VARCHAR(255))
SET SCHEMA CONTAINER
"""
DATA = """
INSERT INTO WEB_GOAT_USER VALUES('Alice','DO-NOT-EXPORT-HASH','USER')
INSERT INTO USER_TRACKER VALUES(1,'Alice')
INSERT INTO USER_TRACKER VALUES(2,'Bob')
INSERT INTO USER_TRACKER VALUES(3,'NoProgress')
INSERT INTO LESSON_TRACKER VALUES(5,'HttpBasics',3)
INSERT INTO LESSON_TRACKER VALUES(6,'HttpBasics',5)
INSERT INTO LESSON_TRACKER VALUES(7,'CIA',0)
INSERT INTO ASSIGNMENT VALUES(11,'Assignment 1','some/path')
INSERT INTO ASSIGNMENT VALUES(12,'Assignment 2','other/path')
INSERT INTO USER_TRACKER_LESSON_TRACKERS VALUES(1,5)
INSERT INTO USER_TRACKER_LESSON_TRACKERS VALUES(2,6)
INSERT INTO USER_TRACKER_LESSON_TRACKERS VALUES(1,7)
INSERT INTO LESSON_TRACKER_ALL_ASSIGNMENTS VALUES(5,11)
INSERT INTO LESSON_TRACKER_ALL_ASSIGNMENTS VALUES(5,12)
INSERT INTO LESSON_TRACKER_ALL_ASSIGNMENTS VALUES(6,11)
INSERT INTO LESSON_TRACKER_ALL_ASSIGNMENTS VALUES(6,12)
INSERT INTO LESSON_TRACKER_SOLVED_ASSIGNMENTS VALUES(5,11)
INSERT INTO LESSON_TRACKER_SOLVED_ASSIGNMENTS VALUES(6,11)
INSERT INTO LESSON_TRACKER_SOLVED_ASSIGNMENTS VALUES(6,12)
"""

def sample():
    with tempfile.TemporaryDirectory() as temp:
        script=Path(temp)/'webgoat.script'; script.write_text(DDL+DATA,encoding='utf-8')
        properties=Path(temp)/'webgoat.properties';properties.write_text('modified=no\n')
        return normalize_checkpoint(script,properties)

class ParserTests(unittest.TestCase):
    def observation(self,script=DDL+DATA,properties='modified=no\n'):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'webgoat.script';path.write_text(script,encoding='utf-8')
            prop=Path(temp)/'webgoat.properties';prop.write_text(properties)
            return normalize_checkpoint(path,prop)
    def test_tracker_only_separate_accounts(self):
        doc=self.observation()
        s=doc['summary']
        self.assertEqual((s['solved'],s['unsolved'],s['unknown'],s['account_count']),(1,1,1,3))
        self.assertEqual((s['solved_assignments'],s['total_assignments']),(3,4))
        self.assertIsNone(s['catalogue_count']);self.assertEqual(s['mode'],'observed')
        self.assertEqual([r['state'] for r in doc['challenges'] if r['key']=='HttpBasics'],['unsolved','solved'])
        self.assertNotIn('DO-NOT-EXPORT-HASH',json.dumps(doc))
        self.assertNotIn('some/path',json.dumps(doc))
    def test_empty_clean_database_is_explicit(self):
        doc=self.observation(DDL)
        self.assertEqual(doc['summary']['account_count'],0)
        self.assertEqual(doc['summary']['available_count'],0)
        self.assertIsNone(doc['summary']['catalogue_count'])
    def test_unclean_and_binary_checkpoints_rejected(self):
        for props in ('modified=yes\n','modified=no\nhsqldb.script_format=1\n',''):
            with self.subTest(props=props),self.assertRaises(ValidationError):
                self.observation(properties=props)
    def test_unknown_schema_cached_and_orphan_rejected(self):
        variants=(DDL.replace('USER_TRACKER(ID','USER_TRACKER(OTHER_ID')+DATA,
                  DDL.replace('MEMORY TABLE CONTAINER.LESSON_TRACKER(','CACHED TABLE CONTAINER.LESSON_TRACKER(')+DATA,
                  DDL+DATA+'\nINSERT INTO LESSON_TRACKER_SOLVED_ASSIGNMENTS VALUES(7,11)\n',
                  DDL+DATA+'\nINSERT INTO USER_TRACKER_LESSON_TRACKERS VALUES(2,5)\n')
        for script in variants:
            with self.subTest(script=script[-80:]),self.assertRaises(ValidationError):
                self.observation(script)
    def test_sql_strings_are_data_not_executed(self):
        doc=self.observation((DDL+DATA).replace("'Alice'","'O''Neil'").replace("'HttpBasics'","'Lesson, test'"))
        self.assertEqual(doc['accounts'][2]['username'],"O'Neil")
        self.assertIn('Lesson, test',[r['name'] for r in doc['challenges']])

class RuntimeTests(unittest.TestCase):
    def setUp(self):
        previous.CollectorTests.setUp(self)
        self.repo.update_session(self.a.id,SessionState.STOPPED,{'project':project_name(self.a),'config_sha256':'hash'})
        self.docker.state='exited'
        definition=self.engine.definition(self.a.lab_id)
        self.spec={'id':'webgoat-progress','type':'progress','provider':'webgoat','service':'webgoat','port':8080,'observation_scope':'session'}
        ex={'id':'APPSEC-WEBGOAT-ASSIGNED','title':'Legacy WebGoat','collectors':[self.spec]}
        self.attempt=self.engine.repository.create_attempt(self.a.id,definition,ex)['id']

    def test_retired_exercises_not_available_for_new_attempts(self):
        ids={e['id'] for e in self.engine.definition(self.a.lab_id)['exercises']}
        self.assertIn('APPSEC-JUICE-ASSIGNED',ids)
        for exercise in ('APPSEC-WEBGOAT-ASSIGNED','APPSEC-WEBGOAT-CATALOGUE'):
            self.assertNotIn(exercise,ids)
            with self.assertRaises(ValidationError):
                self.engine.start_attempt(self.a.id,exercise)

    def test_old_attempt_and_runtime_cannot_capture(self):
        with patch.object(self.runtime,'capture') as capture:
            with self.assertRaisesRegex(ValidationError,'disabled'):
                self.collector.collect(self.attempt)
            with self.assertRaisesRegex(ValidationError,'disabled'):
                self.collector.collect(self.attempt,'webgoat-progress')
            capture.assert_not_called()
        self.assertEqual(self.engine.detail(self.attempt)['events'],[])
        with tempfile.TemporaryDirectory() as temp, patch.object(self.runtime,'backend_factory') as backend:
            with self.assertRaisesRegex(ValidationError,'disabled'):
                self.runtime.capture(self.a,transport_spec(self.spec),Path(temp))
            backend.assert_not_called()

    def test_legacy_observation_remains_accessible(self):
        doc=sample()
        path=self.root/'webgoat-progress.json'
        path.write_text(json.dumps(doc),encoding='utf-8')
        source='runtime_collector:webgoat-progress'
        artifact=self.engine.add_artifact(self.attempt,path,'webgoat-progress',provenance=source)
        self.engine.record_event(self.attempt,'collection.result',{'type':'progress','status':'collected','artifact_ids':[artifact['id']],'metadata':{'provider':'webgoat','progress':doc['summary']}},source=source)
        from ghde_labs.application.progress_management import progress_detail
        stored=progress_detail(self.engine,self.a.id,self.attempt)
        self.assertEqual(stored['summary']['solved_assignments'],3)
        self.assertNotIn('DO-NOT-EXPORT-HASH',json.dumps(stored))
        with self.assertRaises(ValidationError):
            self.collector.collect(self.attempt)
        self.assertEqual(progress_detail(self.engine,self.a.id,self.attempt),stored)
