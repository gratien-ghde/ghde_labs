"""Weighted lab grade: a projection of published, current evaluation results.

It never runs a collector, grades a draft, edits a rubric or changes progression.
Weights and their revisions are separate from completion weights.
"""
import json
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from ..learning.evaluation.engine import EvaluationEngine, provisional, measurement_selection
from ..learning.evaluation.models import digest, exact, identifier
from ..learning.manifest import canonical_json
from ..learning.repository import now
from ..validation import ValidationError

SCHEMA = """CREATE TABLE IF NOT EXISTS grade_weight_revisions_v1 (
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE RESTRICT,
    revision INTEGER NOT NULL CHECK(revision>0), selection_token TEXT NOT NULL,
    weights_json TEXT, created_at TEXT NOT NULL,
    PRIMARY KEY(session_id,revision))"""


def rounded(value):
    return float(value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def validate_weights(weights, ids=None):
    if weights is None:
        return
    if not isinstance(weights, dict) or not 1 <= len(weights) <= 20:
        raise ValidationError('Grade weights must cover 1–20 assigned evaluators')
    if ids is not None:
        exact(weights, ids)
    for eid in weights:
        identifier(eid)
    if any(type(v) is not int or not 0 <= v <= 1000 for v in weights.values()) or not any(weights.values()):
        raise ValidationError('Use integer grade weights 0–1000, with at least one positive weight')


def ratio(value):
    if not value:
        return None
    earned, maximum = value.get('earned_points'), value.get('max_points')
    if type(earned) not in (int,float) or type(maximum) not in (int,float):
        return None
    try:
        n, d = Decimal(str(earned)), Decimal(str(maximum))
        return n/d if n.is_finite() and d.is_finite() and d>0 and 0<=n<=d else None
    except (InvalidOperation, ArithmeticError):
        return None


def aggregate(components):
    """Missing publications contribute no earned weight, but are never zero scores.

    The denominator always includes every positive weight. No score until at
    least one weighted publication exists; only all-final inputs yield a final
    score. Round once, from raw point fractions, not rounded component scores.
    """
    required = [c for c in components if c['weight']>0]
    usable = [(c,ratio(c)) for c in required if c['status'] in ('partial','final')]
    usable = [(c,r) for c,r in usable if r is not None]
    final_count = sum(c['status']=='final' for c,_ in usable)
    out = {'score_percent':None,'provisional_score_percent':None,
           'required_count':len(required),'published_count':len(usable),'final_count':final_count}
    if not required:
        return {**out,'status':'not_assigned'}
    if not usable:
        return {**out,'status':'pending'}
    score = rounded(sum(r*Decimal(c['weight'])*100 for c,r in usable)/Decimal(sum(c['weight'] for c in required)))
    if final_count==len(required):
        return {**out,'status':'final','score_percent':score}
    return {**out,'status':'partial','provisional_score_percent':score}


class CompositeGradeEngine:
    def __init__(self, learning, evaluation=None):
        self.learning=learning
        self.evaluation=evaluation or EvaluationEngine(learning)
        self.store=self.evaluation.store

    def _configuration(self, db, row, manifests):
        db.execute(SCHEMA)
        selection=measurement_selection(self.evaluation._selection_view(db,row,manifests))
        active=[c for c in selection['evaluators'] if c['enabled']]
        ids={c['id'] for c in active}
        saved=db.execute('SELECT * FROM grade_weight_revisions_v1 WHERE session_id=? ORDER BY revision DESC LIMIT 1',(row['id'],)).fetchone()
        revision=saved['revision'] if saved else 0
        custom=json.loads(saved['weights_json']) if saved and saved['weights_json'] is not None else None
        validate_weights(custom)
        valid=custom is not None and saved['selection_token']==selection['token'] and set(custom)==ids
        weights=custom if valid else {eid:1 for eid in ids}
        source='custom' if valid else 'selection_changed' if custom is not None else 'equal'
        total=sum(weights.values())
        choices=[{**{k:c[k] for k in ('id','title','evaluator')},'weight':weights[c['id']],
                  'weight_percent':rounded(Decimal(weights[c['id']])*100/Decimal(total))} for c in active]
        return {'session_id':row['id'],'editable':bool(active) and selection['editable'],
                'token':digest({'selection':selection['token'],'revision':revision,'purpose':'grade'}),
                'selection_token':selection['token'],'revision':revision,'source':source,'evaluators':choices}

    def configuration(self,sid):
        with self.store.transaction() as db:
            row=self.store.session(db,sid)
            manifests,_=self.evaluation.catalog.definitions(row['lab_id'])
            return self._configuration(db,row,manifests)

    def configure(self,sid,data):
        exact(data,('expected_token','weights'))
        with self.learning.sessions.operation_lock(),self.store.transaction() as db:
            row=self.store.session(db,sid)
            manifests,_=self.evaluation.catalog.definitions(row['lab_id'])
            old=self._configuration(db,row,manifests)
            if not old['editable']:
                raise ValidationError('Grade weights are locked, withdrawn or no evaluators are assigned')
            if data['expected_token']!=old['token']:
                raise ValidationError('Grade weight configuration changed; refresh')
            weights=data['weights']
            validate_weights(weights,{c['id'] for c in old['evaluators']})
            db.execute('INSERT INTO grade_weight_revisions_v1 VALUES (?,?,?,?,?)',
                       (sid,old['revision']+1,old['selection_token'],None if weights is None else canonical_json(weights),now()))
            return self._configuration(db,row,manifests)

    def view_in_transaction(self,db,row,manifests,*,participant=False):
        config=self._configuration(db,row,manifests)
        by_id={m['evaluation']['id']:m for m in manifests}
        components=[]
        for c in config['evaluators']:
            component={**c,'status':'pending','score_percent':None,'earned_points':None,
                       'max_points':None,'version':None,'published_at':None,'result_id':None}
            try:
                ctx,_,error=self.evaluation._context(db,row,by_id[c['id']])
                if error and error!='Withdrawn assignments are read-only.':
                    component['status']='unavailable'
                else:
                    record=self.store.published(db,row['id'],c['id'])
                    if record:
                        if record['context']['token']!=ctx['token']:
                            component['status']='definition_changed'
                        else:
                            result=record['result']
                            partial=provisional(record)
                            value=partial if partial is not None else result if result['status']=='complete' else None
                            fraction=ratio(value)
                            if fraction is None:
                                component['status']='unavailable'
                            else:
                                component.update(status='partial' if partial is not None else 'final',
                                                 score_percent=rounded(fraction*100),
                                                 earned_points=value['earned_points'],max_points=value['max_points'],
                                                 version=record['number'],published_at=record['published_at'],result_id=record['id'])
            except (ValueError,OSError,KeyError,TypeError):
                component['status']='unavailable'
            components.append(component)
        global_grade=aggregate(components)
        result={'session_id':row['id'],'supported':bool(components),'weights_source':config['source'],
                'weights_revision':config['revision'],'components':components,'global':global_grade,'calculated_at':now()}
        if participant:
            # Expose only own published scores; never DB result IDs, context,
            # tokens, raw evidence, draft contents or mutation controls.
            result['components']=[{k:v for k,v in c.items() if k!='result_id'} for c in components]
        else:
            result.update(editable=config['editable'],configuration_token=config['token'],
                          calculation_token=digest({'configuration':config['token'],'components':components,'global':global_grade}))
        return result

    def view(self,sid):
        with self.store.transaction() as db:
            row=self.store.session(db,sid)
            manifests,_=self.evaluation.catalog.definitions(row['lab_id'])
            return self.view_in_transaction(db,row,manifests)
