"""Session-scoped activity descriptions, independent of evaluation revisions."""
import json

from ..learning.pedagogy import PedagogyCatalog, bounded
from ..learning.evaluation.models import digest, exact
from ..learning.evaluation.engine import EvaluationEngine, preview_evaluator
from ..learning.evaluation.registry import adapter
from ..learning.repository import now
from ..validation import ValidationError

SCHEMA = """CREATE TABLE IF NOT EXISTS pedagogy_revisions_v1 (
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE RESTRICT,
    revision INTEGER NOT NULL CHECK(revision > 0),
    manifest_sha256 TEXT NOT NULL,
    activities_json TEXT NOT NULL,
    is_custom INTEGER NOT NULL CHECK(is_custom IN (0,1)),
    created_at TEXT NOT NULL,
    PRIMARY KEY(session_id,revision))"""
MAX_REVISIONS = 200


class ActivityConflict(ValidationError):
    pass


class PedagogyService:
    def __init__(self, learning):
        self.evaluation = EvaluationEngine(learning)
        self.store = self.evaluation.store
        self.catalog = PedagogyCatalog(learning.catalog.root)

    def _view(self, db, sid, participant=False):
        db.execute(SCHEMA)
        row = self.store.session(db, sid)
        doc = self.catalog.get(row['lab_id'])
        base = {'session_id':sid, 'supported':False, 'activities':[], 'editable':False}
        if not doc:
            return base
        if row['lab_version'] != doc['lab_version']:
            return {**base, 'status':'version_mismatch'}
        lab, definitions = self.catalog.context(row['lab_id'])
        selection = self.evaluation._selection_view(db, row, definitions)
        # No implicit evaluator assignment, selection change, score or runtime action.
        saved = db.execute('SELECT * FROM pedagogy_revisions_v1 WHERE session_id=? ORDER BY revision DESC LIMIT 1',(sid,)).fetchone()
        rev = saved['revision'] if saved else 0
        default = doc['activities']
        custom = json.loads(saved['activities_json']) if saved and saved['is_custom'] else None
        same = custom is None or saved['manifest_sha256'] == doc['manifest_sha256']
        # Do not silently replace a customized programme after source changes.
        stale = custom is not None and not same
        activities = default if custom is None else custom
        status = 'catalogue_changed' if stale else 'ready'
        if stale:
            try:
                # An additive catalogue revision may extend an existing custom
                # programme without overwriting any saved activity or revision.
                # Removed IDs and invalid references still require explicit reset.
                existing={a['id'] for a in activities}
                declared={a['id'] for a in default}
                if existing<=declared:
                    activities=activities+[a for a in default if a['id'] not in existing]
                self.catalog.check_activities(activities, lab, definitions, [a['id'] for a in default])
            except ValidationError:
                status = 'reset_required'
        enabled = {x['id']:x for x in selection['evaluators'] if x['enabled'] and
                   (not preview_evaluator(x['evaluator']) or
                    (selection['mode']=='instructor_led' and getattr(adapter(x['evaluator']),'participant_visible',False)))}
        if participant:
            if status == 'reset_required':
                return {**base,'status':'unavailable'}
            # Only display references to assigned evaluation definitions.
            return {**base,'supported':True,'status':'ready','pedagogy_version':doc['pedagogy_version'],
                    'revision':rev,'activities':[
                        {**a,'evaluations':[{'id':eid,'title':enabled[eid]['title'],'evaluator':enabled[eid]['evaluator']}
                         for eid in a['evaluations'] if eid in enabled]}
                        for a in activities if a['enabled'] and
                        (not a.get('requires_assigned_evaluation') or any(eid in enabled for eid in a['evaluations']))]}
        token = digest({'session_id':sid,'revision':rev,'manifest_sha256':doc['manifest_sha256'],
                        'selection_context':selection['token']})
        return {**base,'supported':True,'status':status,'lab_id':row['lab_id'],
                'lab_version':row['lab_version'],'pedagogy_version':doc['pedagogy_version'],
                'manifest_sha256':doc['manifest_sha256'],'revision':rev,'source':'custom' if custom is not None else 'catalogue',
                'expected_token':token,'editable':selection['editable'],
                'activities':activities,'catalogue_activities':default,
                'evaluation_choices':selection['evaluators'],
                'application_choices':sorted({a.service for a in lab.access})}

    def deliverables_for_evaluation(self, db, sid, eid):
        """Resolve only effective, enabled activity references; no grading or file reads."""
        from ..learning.deliverables import targets_from_activities
        current=self._view(db,sid)
        if not current['supported'] or current['status']=='reset_required':
            raise ValidationError('Activity catalogue unavailable; review or restore Activities')
        targets=targets_from_activities(current['activities'],eid)
        return {'revision':current['revision'],'manifest_sha256':current['manifest_sha256'],
                'source':current['source'],'targets':targets}

    def view(self, sid, participant=False):
        with self.store.transaction() as db:
            return self._view(db,sid,participant)

    def configure(self, sid, data):
        exact(data,('expected_token','activities'))
        bounded(data)
        with self.store.transaction() as db:
            current = self._view(db,sid)
            if not current['supported'] or not current['editable']:
                raise ValidationError('Activity configuration is unavailable or locked')
            if data['expected_token'] != current['expected_token']:
                raise ActivityConflict('Activity configuration changed; refresh')
            activities = data['activities']
            if activities is not None:
                lab, defs = self.catalog.context(current['lab_id'])
                self.catalog.check_activities(activities,lab,defs,[a['id'] for a in current['catalogue_activities']])
            if current['revision'] >= MAX_REVISIONS:
                raise ValidationError('Activity revision limit reached')
            db.execute('INSERT INTO pedagogy_revisions_v1 VALUES (?,?,?,?,?,?)',
                       (sid,current['revision']+1,current['manifest_sha256'],
                        json.dumps(current['catalogue_activities'] if activities is None else activities,ensure_ascii=False),int(activities is not None),now()))
            return self._view(db,sid)

    def export_view(self, db, sid):
        current = self._view(db,sid)
        revisions = [{'revision':r['revision'],'manifest_sha256':r['manifest_sha256'],
                      'created_at':r['created_at'],'source':'custom' if r['is_custom'] else 'catalogue',
                      'activities':json.loads(r['activities_json'])}
                     for r in db.execute('SELECT * FROM pedagogy_revisions_v1 WHERE session_id=? ORDER BY revision',(sid,))]
        return {'effective':{k:v for k,v in current.items() if k not in
                ('expected_token','editable','catalogue_activities','application_choices')},
                'revisions':revisions}

    def history(self, sid):
        with self.store.transaction() as db:
            self.store.session(db,sid)
            db.execute(SCHEMA)
            return {'session_id':sid,'revisions':[{'revision':r['revision'],'manifest_sha256':r['manifest_sha256'],
                    'created_at':r['created_at'],'source':'custom' if r['is_custom'] else 'catalogue'}
                for r in db.execute('SELECT * FROM pedagogy_revisions_v1 WHERE session_id=? ORDER BY revision DESC',(sid,))]}
