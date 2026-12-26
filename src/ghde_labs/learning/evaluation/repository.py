"""Additive, independent SQLite records. Calculation payloads are insert-only."""
import json
from contextlib import contextmanager
from uuid import uuid4

from ..manifest import canonical_json
from ..repository import now
from ...validation import ValidationError

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS evaluation_rule_revisions_v1 (
        scope TEXT NOT NULL CHECK(scope IN ('lab','session')), target TEXT NOT NULL,
        lab_id TEXT NOT NULL, lab_version TEXT NOT NULL, evaluation_id TEXT NOT NULL,
        revision INTEGER NOT NULL CHECK(revision>0), settings_json TEXT,
        manifest_sha256 TEXT NOT NULL, created_at TEXT NOT NULL,
        PRIMARY KEY(scope,target,lab_id,lab_version,evaluation_id,revision))""",
    """CREATE TABLE IF NOT EXISTS evaluation_results_v1 (
        id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE RESTRICT,
        evaluation_id TEXT NOT NULL, lab_version TEXT NOT NULL,
        number INTEGER NOT NULL CHECK(number>0), context_json TEXT NOT NULL,
        result_json TEXT NOT NULL, evidence_json TEXT, created_at TEXT NOT NULL,
        UNIQUE(session_id,evaluation_id,number))""",
    """CREATE TABLE IF NOT EXISTS evaluation_transitions_v1 (
        result_id TEXT NOT NULL REFERENCES evaluation_results_v1(id) ON DELETE RESTRICT,
        state TEXT NOT NULL CHECK(state IN ('validated','published')),
        created_at TEXT NOT NULL, actor TEXT NOT NULL, feedback TEXT NOT NULL,
        PRIMARY KEY(result_id,state))""",
    """CREATE TABLE IF NOT EXISTS evaluation_interim_publications_v1 (
        result_id TEXT PRIMARY KEY REFERENCES evaluation_results_v1(id) ON DELETE RESTRICT)""",
    """CREATE TABLE IF NOT EXISTS evaluation_archive_origin_v1 (
        result_id TEXT PRIMARY KEY REFERENCES evaluation_results_v1(id) ON DELETE RESTRICT,
        imported_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS evaluation_selection_revisions_v1 (
        session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE RESTRICT,
        evaluation_id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=0),
        enabled INTEGER NOT NULL CHECK(enabled IN (0,1)), created_at TEXT NOT NULL,
        PRIMARY KEY(session_id,evaluation_id,revision))""",
    """CREATE INDEX IF NOT EXISTS evaluation_results_session_v1
        ON evaluation_results_v1(session_id,evaluation_id,number)""",
)

SELECT = """SELECT r.*,
    (SELECT created_at FROM evaluation_transitions_v1 WHERE result_id=r.id AND state='validated') AS validated_at,
    (SELECT created_at FROM evaluation_transitions_v1 WHERE result_id=r.id AND state='published') AS published_at,
    COALESCE((SELECT feedback FROM evaluation_transitions_v1 WHERE result_id=r.id AND state='validated'),
              (SELECT feedback FROM evaluation_transitions_v1 WHERE result_id=r.id AND state='published')) AS feedback,
    EXISTS(SELECT 1 FROM evaluation_interim_publications_v1 WHERE result_id=r.id) AS interim_publication
    FROM evaluation_results_v1 r"""


class SQLiteEvaluationStore:
    def __init__(self,sessions):
        self.sessions=sessions

    @contextmanager
    def transaction(self):
        with self.sessions.connect() as db,db:
            db.execute('BEGIN IMMEDIATE')
            for sql in SCHEMA:db.execute(sql)
            yield db

    @staticmethod
    def session(db,sid):
        row=db.execute('SELECT * FROM sessions WHERE id=?',(sid,)).fetchone()
        if row is None:raise ValidationError('Unknown evaluation session')
        return dict(row)

    @staticmethod
    def withdrawn(db,sid):
        return bool(db.execute('SELECT 1 FROM withdrawn_lab_assignments WHERE session_id=?',(sid,)).fetchone())

    @staticmethod
    def rule(db,scope,target,manifest):
        row=db.execute("""SELECT * FROM evaluation_rule_revisions_v1 WHERE scope=? AND target=?
            AND lab_id=? AND lab_version=? AND evaluation_id=? ORDER BY revision DESC LIMIT 1""",
            (scope,target,manifest['lab_id'],manifest['lab_version'],manifest['evaluation']['id'])).fetchone()
        if row is None:return {'revision':0,'settings':None,'manifest_sha256':None}
        return {'revision':row['revision'],'settings':json.loads(row['settings_json']) if row['settings_json'] else None,
                'manifest_sha256':row['manifest_sha256'],'created_at':row['created_at']}

    def append_rule(self,db,scope,target,manifest,settings):
        old=self.rule(db,scope,target,manifest)
        revision=old['revision']+1
        db.execute('INSERT INTO evaluation_rule_revisions_v1 VALUES (?,?,?,?,?,?,?,?,?)',
            (scope,target,manifest['lab_id'],manifest['lab_version'],manifest['evaluation']['id'],revision,
             None if settings is None else canonical_json(settings),manifest['manifest_sha256'],now()))

    @staticmethod
    def selections(db,sid):
        rows=db.execute("""SELECT a.* FROM evaluation_selection_revisions_v1 a
            WHERE session_id=? AND revision=(SELECT MAX(b.revision) FROM evaluation_selection_revisions_v1 b
            WHERE b.session_id=a.session_id AND b.evaluation_id=a.evaluation_id)""",(sid,))
        return {r['evaluation_id']:{'enabled':bool(r['enabled']),'revision':r['revision']} for r in rows}

    @staticmethod
    def append_selection(db,sid,eid,revision,enabled):
        db.execute('INSERT INTO evaluation_selection_revisions_v1 VALUES (?,?,?,?,?)',
                   (sid,eid,revision,int(enabled),now()))

    @staticmethod
    def decode(row):
        if row is None:return None
        r=dict(row)
        for key in ('context','result','evidence'):
            data=r.pop(key+'_json')
            r[key]=json.loads(data) if data is not None else None
        r['state']='published' if r['published_at'] else 'validated' if r['validated_at'] else 'draft'
        r['feedback']=r['feedback'] or ''
        r['interim_publication']=bool(r['interim_publication'])
        return r

    def append_result(self,db,sid,context,result,evidence):
        config=context['rule']['configuration']
        eid=config['id']
        n=db.execute('SELECT COALESCE(MAX(number),0)+1 FROM evaluation_results_v1 WHERE session_id=? AND evaluation_id=?',
                     (sid,eid)).fetchone()[0]
        rid=str(uuid4())
        db.execute('INSERT INTO evaluation_results_v1 VALUES (?,?,?,?,?,?,?,?,?)',
            (rid,sid,eid,context['rule']['lab_version'],n,canonical_json(context),canonical_json(result),
             None if evidence is None else canonical_json(evidence),now()))
        return self.detail(db,sid,rid)

    def detail(self,db,sid,rid):
        record=self.decode(db.execute(SELECT+' WHERE r.session_id=? AND r.id=?',(sid,rid)).fetchone())
        if record is None:raise ValidationError('Unknown result for this session')
        return record

    def latest(self,db,sid,eid):
        return self.decode(db.execute(SELECT+' WHERE r.session_id=? AND r.evaluation_id=? ORDER BY number DESC LIMIT 1',
                                      (sid,eid)).fetchone())

    def published(self,db,sid,eid=None):
        # The latest published version remains visible when subsequent drafts fail.
        condition='' if eid is None else ' AND r.evaluation_id=?'
        args=(sid,) if eid is None else (sid,eid)
        return self.decode(db.execute(SELECT+""" WHERE r.session_id=? AND EXISTS(
            SELECT 1 FROM evaluation_transitions_v1 t WHERE t.result_id=r.id AND t.state='published')"""+condition+
            ' ORDER BY published_at DESC,r.number DESC,r.id DESC LIMIT 1',args).fetchone())

    def published_all(self,db,sid):
        rows=db.execute("""SELECT DISTINCT r.evaluation_id FROM evaluation_results_v1 r
            JOIN evaluation_transitions_v1 t ON t.result_id=r.id AND t.state='published'
            WHERE r.session_id=? ORDER BY r.evaluation_id""",(sid,))
        return [self.published(db,sid,r[0]) for r in rows]

    def published_history(self,db,sid,limit=51,offset=0):
        return [self.decode(r) for r in db.execute(SELECT+""" WHERE r.session_id=? AND EXISTS(
            SELECT 1 FROM evaluation_transitions_v1 t WHERE t.result_id=r.id AND t.state='published')
            ORDER BY published_at DESC,r.number DESC,r.id DESC LIMIT ? OFFSET ?""",(sid,limit,offset))]

    def history(self,db,sid,limit=50,offset=0):
        return [self.decode(r) for r in db.execute(SELECT+' WHERE r.session_id=? ORDER BY created_at DESC,number DESC LIMIT ? OFFSET ?',
                                                 (sid,limit,offset))]

    @staticmethod
    def transition(db,rid,state,feedback=''):
        db.execute('INSERT INTO evaluation_transitions_v1 VALUES (?,?,?,?,?)',(rid,state,now(),'trainer_dashboard',feedback))

    @staticmethod
    def latest_evidence(db,sid,config):
        from ..coding_observation import EVALUATION_EXERCISE_ID, EVALUATION_VERSION
        if config['exercise_id']==EVALUATION_EXERCISE_ID:
            row=db.execute('''SELECT id FROM learning_attempts WHERE session_id=? AND exercise_id=?
                AND learning_version=? AND json_extract(exercise_definition,'$.evaluation_id')=?
                ORDER BY number DESC LIMIT 1''',(sid,config['exercise_id'],EVALUATION_VERSION,config['id'])).fetchone()
        else:
            row=db.execute('''SELECT id FROM learning_attempts WHERE session_id=? AND exercise_id=?
                              ORDER BY number DESC LIMIT 1''',(sid,config['exercise_id'])).fetchone()
        if row is None:return None
        event=db.execute('''SELECT payload,created_at FROM learning_events WHERE attempt_id=? AND
            event_type='collection.result' AND source=? ORDER BY created_at DESC,id DESC LIMIT 1''',
            (row['id'],'runtime_collector:'+config['collector_id'])).fetchone()
        if event is None:return None
        payload=json.loads(event['payload']);ids=payload.get('artifact_ids',[])
        if payload.get('status')!='collected' or len(ids)!=1:return None
        artifact=db.execute('SELECT sha256 FROM learning_artifacts WHERE id=? AND attempt_id=?',(ids[0],row['id'])).fetchone()
        if not artifact:return None
        return {'attempt_id':row['id'],'artifact_id':ids[0],'sha256':artifact['sha256'],'observed_at':event['created_at']}
