"""Versioned session workflow policy, not an evaluation or runtime operation."""
import json
from ..learning.evaluation.engine import EvaluationEngine
from ..learning.evaluation.models import digest, exact, identifier
from ..learning.evaluation.policy import PolicyCatalog, DEFAULT, check_policy, supports_automatic
from ..learning.repository import now
from ..validation import ValidationError

SCHEMA = """CREATE TABLE IF NOT EXISTS evaluation_workflow_policy_revisions_v1 (
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE RESTRICT,
    evaluation_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision>0),
    manifest_sha256 TEXT NOT NULL,
    evaluator_kind TEXT NOT NULL,
    policy_json TEXT NOT NULL,
    is_custom INTEGER NOT NULL CHECK(is_custom IN (0,1)),
    created_at TEXT NOT NULL,
    PRIMARY KEY(session_id,evaluation_id,revision))"""
MAX_REVISIONS=200


class PolicyConflict(ValidationError):
    pass


class EvaluationPolicyService:
    def __init__(self,learning):
        self.evaluation=EvaluationEngine(learning)
        self.store=self.evaluation.store
        self.catalog=PolicyCatalog(learning.catalog.root)

    def _view(self,db,sid,eid):
        identifier(eid)
        db.execute(SCHEMA)
        row=self.store.session(db,sid)
        definitions,_=self.evaluation.catalog.definitions(row['lab_id'])
        manifest=next((m for m in definitions if m['evaluation']['id']==eid),None)
        if manifest is None:
            raise ValidationError('Unknown evaluation ID for this lab')
        kind=manifest['evaluation']['evaluator']
        selection=self.evaluation._selection_view(db,row,definitions)
        assigned=next(c for c in selection['evaluators'] if c['id']==eid)
        defaults=self.catalog.load(row['lab_id'],manifest['lab_version'],definitions)
        default=defaults['policies'][eid]
        saved=db.execute('SELECT * FROM evaluation_workflow_policy_revisions_v1 WHERE session_id=? AND evaluation_id=? ORDER BY revision DESC LIMIT 1',(sid,eid)).fetchone()
        revision=saved['revision'] if saved else 0
        custom=bool(saved and saved['is_custom'])
        configured=json.loads(saved['policy_json']) if custom else default
        status='ready'
        if custom:
            if saved['evaluator_kind']!=kind:
                status='reset_required'
            else:
                try:check_policy(configured,kind)
                except ValidationError:status='reset_required'
            if status=='ready' and saved['manifest_sha256']!=defaults['manifest_sha256']:
                status='catalogue_changed'
        same_version=row['lab_version']==manifest['lab_version']
        if not same_version:status='version_mismatch'
        editable=bool(selection['editable'] and assigned['enabled'] and same_version)
        token=digest({'session_id':sid,'evaluation_id':eid,'revision':revision,
                      'manifest_sha256':defaults['manifest_sha256'],
                      'evaluator_kind':kind,'selection_token':selection['token'],
                      'session_lab_version':row['lab_version']})
        return {'session_id':sid,'evaluation_id':eid,'title':assigned['title'],'lab_id':row['lab_id'],
                'lab_version':row['lab_version'],'evaluator_kind':kind,
                'supports_automatic':supports_automatic(kind),'assigned':assigned['enabled'],
                'editable':editable,'revision':revision,'source':'participant' if custom else defaults['source'],
                'policy_version':defaults['policy_version'],'manifest_sha256':defaults['manifest_sha256'],
                'configured_policy':configured,'catalogue_policy':default,'status':status,'expected_token':token,
                # Deliberately separate planned policy from the live permissions.
                'active_workflow':dict(DEFAULT),'self_service_enabled':False}

    def view(self,sid,eid):
        with self.store.transaction() as db:return self._view(db,sid,eid)

    def configure(self,sid,eid,data):
        exact(data,('expected_token','policy'))
        with self.store.transaction() as db:
            old=self._view(db,sid,eid)
            if not old['editable']:
                raise ValidationError('Workflow policy configuration is locked or evaluator is not assigned')
            if data['expected_token']!=old['expected_token']:
                raise PolicyConflict('Workflow policy changed; refresh before saving')
            custom=data['policy'] is not None
            policy=check_policy(data['policy'],old['evaluator_kind']) if custom else old['catalogue_policy']
            if old['revision']>=MAX_REVISIONS:
                raise ValidationError('Workflow policy revision limit reached')
            db.execute('INSERT INTO evaluation_workflow_policy_revisions_v1 VALUES (?,?,?,?,?,?,?,?)',
                       (sid,eid,old['revision']+1,old['manifest_sha256'],old['evaluator_kind'],
                        json.dumps(policy,sort_keys=True),int(custom),now()))
            return self._view(db,sid,eid)

    def _history(self,db,sid,eid=None):
        db.execute(SCHEMA)
        query='SELECT * FROM evaluation_workflow_policy_revisions_v1 WHERE session_id=?'
        args=(sid,)
        if eid is not None:
            query+=' AND evaluation_id=?';args+=(eid,)
        return [{'evaluation_id':r['evaluation_id'],'revision':r['revision'],
                 'manifest_sha256':r['manifest_sha256'],'evaluator_kind':r['evaluator_kind'],
                 'policy':json.loads(r['policy_json']),'source':'participant' if r['is_custom'] else 'catalogue',
                 'created_at':r['created_at']} for r in db.execute(query+' ORDER BY evaluation_id,revision DESC',args)]

    def history(self,sid,eid):
        with self.store.transaction() as db:
            # Resolve only known session/evaluator pairs.
            self._view(db,sid,eid)
            return {'session_id':sid,'evaluation_id':eid,'revisions':self._history(db,sid,eid)}

    def export_view(self,db,sid):
        row=self.store.session(db,sid)
        definitions,_=self.evaluation.catalog.definitions(row['lab_id'])
        configured=[]
        for m in definitions:
            try:
                view=self._view(db,sid,m['evaluation']['id'])
                configured.append({k:v for k,v in view.items() if k not in ('expected_token','editable')})
            except (ValidationError,OSError):
                # A malformed workflow file must not block historical grade export.
                configured.append({'evaluation_id':m['evaluation']['id'],'status':'unavailable',
                                   'active_workflow':dict(DEFAULT),'self_service_enabled':False})
        return {'schema_version':1,'session_id':sid,'policies':configured,'revisions':self._history(db,sid)}
