"""Instructor-led review requests. Submission is not grading or publication."""
import json
from uuid import uuid4

from ..learning.evaluation.engine import EvaluationEngine, publication_kind
from ..learning.evaluation.models import exact, identifier
from ..learning.manifest import canonical_json
from ..learning.repository import now
from ..validation import ValidationError

OPEN = ('pending', 'reviewing')
LIMIT = 200
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS evaluation_requests_v1 (
        id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE RESTRICT,
        evaluation_id TEXT NOT NULL, context_token TEXT NOT NULL, title TEXT NOT NULL,
        criteria_json TEXT NOT NULL, comment TEXT NOT NULL,
        baseline_number INTEGER NOT NULL, created_at TEXT NOT NULL,
        artifact_id TEXT REFERENCES learning_artifacts(id) ON DELETE RESTRICT,
        status TEXT NOT NULL CHECK(status IN ('pending','reviewing','completed','cancelled')),
        updated_at TEXT NOT NULL, reviewed_at TEXT, result_id TEXT REFERENCES evaluation_results_v1(id),
        resolution TEXT NOT NULL DEFAULT '', closed_by TEXT
    )""",
    """CREATE UNIQUE INDEX IF NOT EXISTS evaluation_requests_open_v1
        ON evaluation_requests_v1(session_id,evaluation_id) WHERE status IN ('pending','reviewing')""",
)


def init(db):
    for sql in SCHEMA:
        db.execute(sql)


def decode(row):
    result = dict(row)
    result['criteria'] = json.loads(result.pop('criteria_json'))
    return result


def history(db, sid):
    init(db)
    return [decode(r) for r in db.execute(
        'SELECT * FROM evaluation_requests_v1 WHERE session_id=? ORDER BY created_at DESC,id', (sid,))]


class EvaluationRequests:
    def __init__(self, learning, collection_factory=None, evaluation=None):
        self.learning = learning
        self.evaluation = evaluation or EvaluationEngine(learning)
        self.store = self.evaluation.store
        self.collection_factory = collection_factory

    def _init(self):
        # Create the learning tables before using evidence foreign keys.
        with self.learning.repository.connect():
            pass

    def _context(self, db, row, eid):
        m = self.evaluation._manifest(row['lab_id'], eid)
        ctx, _, error = self.evaluation._context(db, row, m)
        cfg = ctx['rule']['configuration']
        if error or cfg['evaluator'] != 'manual_rubric' or ctx['plan']['mode'] != 'instructor_led':
            raise ValidationError(error or 'Review requests require an assigned instructor-led manual evaluator')
        if row['state'] not in ('RUNNING', 'STOPPED', 'NEW'):
            raise ValidationError('Review requests are unavailable for this session state')
        return ctx, cfg

    def _candidate(self, db, row, req):
        """A new, current, published result grading every requested criterion."""
        try:
            ctx, _ = self._context(db, row, req['evaluation_id'])
        except (ValueError, OSError):
            return None, False
        if ctx['token'] != req['context_token']:
            return None, False
        result = self.store.published(db, row['id'], req['evaluation_id'])
        if (result and result['number'] > req['baseline_number']
                and result['context']['token'] == ctx['token']
                and not db.execute('SELECT 1 FROM evaluation_archive_origin_v1 WHERE result_id=?',(result['id'],)).fetchone()
                and {c['id'] for c in req['criteria']} <=
                    {c['id'] for c in result['result']['criteria'] if c['state'] == 'assessed'}):
            return result, True
        return None, True

    def _project(self, db, row, req, participant=False):
        result = dict(req)
        candidate, current = self._candidate(db, row, req) if req['status'] in OPEN else (None, True)
        result['current'] = current
        result['can_complete'] = candidate is not None
        result['published_version'] = candidate['number'] if candidate else None
        if req['result_id']:
            linked = self.store.detail(db, row['id'], req['result_id'])
            result['published_version'] = linked['number']
            result['publication_kind'] = publication_kind(linked)
        result['has_snapshot'] = bool(req['artifact_id'])
        if participant:
            # No trainer drafts, database evidence identifiers or internal rule snapshots.
            for key in ('baseline_number','context_token','artifact_id','result_id','can_complete'):
                result.pop(key, None)
        return result

    def participant(self, sid, authorize):
        self._init()
        with self.store.transaction() as db:
            authorize(db)
            row = self.store.session(db, sid)
            requests = history(db, sid)
            manifests, _ = self.evaluation.catalog.definitions(row['lab_id'])
            choices = []
            for m in manifests:
                if m['evaluation']['evaluator'] != 'manual_rubric':
                    continue
                try:
                    ctx,cfg = self._context(db,row,m['evaluation']['id'])
                except (ValueError,OSError):
                    continue
                published = self.store.published(db,sid,cfg['id'])
                current = published and published['context']['token'] == ctx['token']
                final = current and publication_kind(published) == 'final'
                criteria = {c['id']:c for c in published['result']['criteria']} if current else {}
                active = next((r for r in requests if r['evaluation_id']==cfg['id'] and r['status'] in OPEN),None)
                choices.append({'id':cfg['id'],'title':cfg['title'],'context_token':ctx['token'],
                    'criteria':[{**c,'assessed':criteria.get(c['id'],{}).get('state')=='assessed'}
                                for c in cfg['criteria']],
                    'can_request':not final and not active and len(requests)<LIMIT,
                    'reason':'final' if final else 'open' if active else 'limit' if len(requests)>=LIMIT else None})
            return {'session_id':sid,'evaluators':choices,'requests':[self._project(db,row,r,True) for r in requests],
                    'snapshot_available':row['state']=='RUNNING' and self.collection_factory is not None}

    def _validate(self, db, sid, data):
        row = self.store.session(db,sid)
        ctx,cfg = self._context(db,row,data['evaluation_id'])
        if ctx['token'] != data['context_token']:
            raise ValidationError('Rubric changed; refresh the evaluation requests')
        choices = {c['id']:c for c in cfg['criteria']}
        if not set(data['criterion_ids']) <= choices.keys():
            raise ValidationError('Unknown or unassigned criterion')
        published = self.store.published(db,sid,cfg['id'])
        if published and published['context']['token']==ctx['token'] and publication_kind(published)=='final':
            raise ValidationError('Evaluation is closed; ask the trainer to reopen it')
        if db.execute("SELECT 1 FROM evaluation_requests_v1 WHERE session_id=? AND evaluation_id=? AND status IN ('pending','reviewing')",(sid,cfg['id'])).fetchone():
            raise ValidationError('A request is already open for this evaluator')
        if db.execute('SELECT COUNT(*) FROM evaluation_requests_v1 WHERE session_id=?',(sid,)).fetchone()[0]>=LIMIT:
            raise ValidationError('Request history limit reached; contact the trainer')
        if data['snapshot'] and (row['state']!='RUNNING' or self.collection_factory is None):
            raise ValidationError('A workspace submission requires a running session')
        latest = self.store.latest(db,sid,cfg['id'])
        return cfg,[choices[c] for c in data['criterion_ids']],latest['number'] if latest else 0

    def submit(self, sid, data, authorize):
        exact(data,('evaluation_id','context_token','criterion_ids','comment','snapshot'))
        identifier(data['evaluation_id'])
        ids=data['criterion_ids']
        if (not isinstance(ids,list) or not 1<=len(ids)<=50 or any(not isinstance(i,str) for i in ids)
                or len(set(ids))!=len(ids)):
            raise ValidationError('Select one or more distinct criteria')
        if not isinstance(data['comment'],str) or len(data['comment'])>2000 or type(data['snapshot']) is not bool:
            raise ValidationError('Invalid comment or submission option')
        self._init()
        with self.learning.sessions.operation_lock():
            with self.store.transaction() as db:
                init(db)
                authorize(db)
                self._validate(db,sid,data)
            artifact=None
            if data['snapshot']:
                # Only the existing fixed workspace/resources contract, no supplied paths or commands.
                attempt=self.learning.start_workspace_snapshot(sid)
                capture=self.collection_factory().collect_locked(attempt['id'])
                workspace=next((x for x in capture['results'] if x['collector_id']=='workspace'),{})
                if capture['status']!='collected' or len(workspace.get('artifact_ids',[]))!=1:
                    raise ValidationError('Workspace capture failed; request not sent. Retry or send without a snapshot.')
                artifact=workspace['artifact_ids'][0]
            with self.store.transaction() as db:
                init(db)
                authorize(db)
                cfg,criteria,baseline=self._validate(db,sid,data)
                rid=str(uuid4());stamp=now()
                db.execute("""INSERT INTO evaluation_requests_v1
                    (id,session_id,evaluation_id,context_token,title,criteria_json,comment,baseline_number,
                    created_at,artifact_id,status,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,'pending',?)""",
                    (rid,sid,cfg['id'],data['context_token'],cfg['title'],canonical_json(criteria),
                     data['comment'].strip(),baseline,stamp,artifact,stamp))
                req=decode(db.execute('SELECT * FROM evaluation_requests_v1 WHERE id=?',(rid,)).fetchone())
                return self._project(db,self.store.session(db,sid),req,True)

    def queue(self, *, session_id=None, summary=False):
        self._init()
        with self.store.transaction() as db:
            init(db)
            pending=db.execute("SELECT COUNT(*) FROM evaluation_requests_v1 WHERE status IN ('pending','reviewing')").fetchone()[0]
            if summary:
                return {'pending':pending}
            filters='WHERE q.session_id=?' if session_id is not None else ''
            rows=db.execute("""SELECT q.*,s.group_id,s.lab_id,p.display_name,s.participant_id
                FROM evaluation_requests_v1 q JOIN sessions s ON s.id=q.session_id
                JOIN participants p ON p.id=s.participant_id """+filters+
                """ ORDER BY CASE WHEN q.status IN ('pending','reviewing') THEN 0 ELSE 1 END,
                CASE WHEN q.status IN ('pending','reviewing') THEN q.created_at END,
                q.created_at DESC LIMIT ?""",((session_id,LIMIT) if session_id is not None else (100,)))
            items=[self._project(db,self.store.session(db,r['session_id']),decode(r)) for r in rows]
            return {'pending':pending,'requests':items}

    def transition(self,sid,rid,action,data,authorize=None):
        exact(data,('reason',) if action=='cancel' else ())
        reason=data.get('reason','')
        if not isinstance(reason,str) or len(reason)>2000 or (action=='cancel' and not reason.strip()):
            raise ValidationError('A cancellation reason is required (max 2000 characters)')
        if authorize is not None and action!='cancel':
            raise ValidationError('Participant may only cancel their own pending request')
        self._init()
        with self.store.transaction() as db:
            init(db)
            if authorize is not None:authorize(db)
            raw=db.execute('SELECT * FROM evaluation_requests_v1 WHERE id=? AND session_id=?',(rid,sid)).fetchone()
            if raw is None:raise ValidationError('Unknown review request')
            req=decode(raw);row=self.store.session(db,sid)
            if req['status'] not in OPEN:raise ValidationError('Request has already been closed')
            result_id=None;actor=None;reviewed=req['reviewed_at']
            if action=='review':
                _,current=self._candidate(db,row,req)
                if not current:raise ValidationError('Rubric or assignment changed; cancel this request')
                status='reviewing';reviewed=reviewed or now()
            elif action=='complete':
                candidate,_=self._candidate(db,row,req)
                if candidate is None:
                    raise ValidationError('Publish a new result assessing every requested criterion first')
                status='completed';result_id=candidate['id'];actor='trainer';reviewed=reviewed or now()
            elif action=='cancel':
                if authorize is not None and req['status']!='pending':
                    raise ValidationError('The trainer is already reviewing this request; contact them')
                status='cancelled';actor='participant' if authorize is not None else 'trainer'
            else:raise ValidationError('Unknown request action')
            db.execute("""UPDATE evaluation_requests_v1 SET status=?,updated_at=?,reviewed_at=?,
                result_id=?,resolution=?,closed_by=? WHERE id=?""",
                (status,now(),reviewed,result_id,reason.strip(),actor,rid))
            saved=decode(db.execute('SELECT * FROM evaluation_requests_v1 WHERE id=?',(rid,)).fetchone())
            return self._project(db,row,saved,authorize is not None)
