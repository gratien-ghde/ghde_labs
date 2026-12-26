"""Per-evaluator progress and weighted completion, independent of scores.

Trusted stored observations or an existing authorised participant refresh only.
No grading, publication, new runtime operations or client-supplied observations.
"""
from decimal import Decimal, ROUND_HALF_UP
from ..learning.evaluation.engine import EvaluationEngine, measurement_selection
from ..learning.evaluation.models import digest, exact
from ..learning.manifest import canonical_json
from ..learning.repository import now
from ..validation import ValidationError
from .participant_progress import participant_progress
from .composite_weights import resolve_weights
from ..learning.evaluation.registry import adapter
import json

SCHEMA = """CREATE TABLE IF NOT EXISTS progression_weight_revisions_v1 (
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE RESTRICT,
    revision INTEGER NOT NULL CHECK(revision>0), selection_token TEXT NOT NULL,
    weights_json TEXT, created_at TEXT NOT NULL,
    PRIMARY KEY(session_id,revision))"""


def percent(n,d):
    if not d:return None
    return float((Decimal(n)*100/Decimal(d)).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP))


def measured(completed,total,status='ready',**extra):
    return {'completed':completed,'total':total,'percent':percent(completed,total) if total else None,
            'status':status,**extra}


def unknown(status='unavailable',**extra):
    return {'completed':None,'total':None,'percent':None,'status':status,**extra}


def manual_progress(ctx,record):
    criteria=ctx['rule']['configuration']['criteria']
    if not criteria:return unknown('not_applicable',unit='criteria',observed_at=None)
    if not record:
        return measured(0,len(criteria),'not_started',unit='criteria',observed_at=None)
    if record['context']['token']!=ctx['token']:
        return measured(0,len(criteria),'definition_changed',unit='criteria',observed_at=None)
    expected={c['id'] for c in criteria}
    actual=record['result']['criteria']
    if {c['id'] for c in actual}!=expected or len(actual)!=len(expected):
        return unknown('unavailable',unit='criteria',observed_at=None)
    completed=sum(c.get('state')=='assessed' and c.get('earned_points') is not None for c in actual)
    return measured(completed,len(criteria),unit='criteria',observed_at=record['created_at'])


def juice_progress(observation):
    if not observation or observation.get('status')!='collected':
        return unknown((observation or {}).get('status','unavailable'),unit='challenges',observed_at=None)
    s=observation.get('summary',{})
    total=s.get('available_count');solved=s.get('solved')
    if type(total) is not int or type(solved) is not int or not 0<=solved<=total:
        return unknown('unavailable',unit='challenges',observed_at=None)
    status='partial' if s.get('missing',0) or s.get('unknown',0) else 'ready'
    extra={'unit':'challenges','observed_at':observation.get('observed_at'),
           'source':observation.get('source','stored'),
           'excluded':{k:s.get(k,0) for k in ('disabled','missing','unknown')}}
    if not total:return unknown('not_applicable' if not (s.get('missing') or s.get('unknown')) else 'unavailable',**extra)
    return measured(solved,total,status,**extra)


# Only registered pedagogical progress strategies participate. Future adapters
# supply counts, not evaluation scores or arbitrary commands.
STRATEGIES={'manual_rubric':manual_progress,'juice_shop':juice_progress}


def aggregate(components):
    total=sum(c['weight'] for c in components)
    weighted=[c for c in components if c['weight']>0]
    if not weighted:return {'percent':None,'status':'not_assigned','complete':False}
    if any(c['percent'] is None for c in weighted):
        return {'percent':None,'status':'incomplete','complete':False}
    value=sum(Decimal(c['completed'])*100*Decimal(c['weight'])/Decimal(c['total']) for c in weighted)/Decimal(total)
    partial=any(c['status']=='partial' for c in weighted)
    return {'percent':float(value.quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)),
            'status':'partial' if partial else 'ready',
            'complete':not partial and all(c['completed']==c['total'] for c in weighted)}


def evaluator_group_progress(participants, titles=None):
    """Summarize each assigned evaluation instance, never mix unlike units.

    Counts are from current individual projections, independent of grading or
    composite weights. Unknown measurements do not become zero. A known manual
    rubric not yet assessed contributes its expected criteria and zero assessed.
    Withdrawn sessions remain in the individual/history response, not here.
    """
    titles=titles or {}
    active=[r for r in participants if not r.get('withdrawn')]
    grouped={}
    for row in active:
        for c in row['components']:
            key=c['id']
            grouped.setdefault(key,{'evaluation_id':key,'title':titles.get(key,c['title']),
                                    'evaluator':c['evaluator'],'by_session':{}})['by_session'][row['session_id']]=c
    result=[]
    for value in grouped.values():
        by_session=value.pop('by_session')
        rows=[]
        for row in active:
            c=by_session.get(row['session_id'])
            identity={k:row[k] for k in ('session_id','participant_id','display_name')}
            rows.append({**identity,'assigned':c is not None,
                         **({k:c.get(k) for k in ('title','completed','total','percent','status','unit',
                               'observed_at','excluded','rule_revision','assignment_revision')} | ({'stage_counts':c['stage_counts'],'mapping_reviewed':c['mapping_reviewed']} if 'stage_counts' in c else {})
                            if c is not None else {'status':'not_assigned','completed':None,'total':None,
                                                   'percent':None,'unit':None,'observed_at':None})})
        assigned=list(by_session.values())
        units={c.get('unit') for c in assigned if c.get('unit')}
        measured_rows=[c for c in assigned if c.get('unit') and
                       type(c.get('completed')) is int and type(c.get('total')) is int and
                       0<=c['completed']<=c['total'] and c['total']>0 and c.get('percent') is not None]
        comparable=len(units)==1 and bool(measured_rows)
        completed=sum(c['completed'] for c in measured_rows) if comparable else None
        total=sum(c['total'] for c in measured_rows) if comparable else None
        statuses={}
        excluded={}
        for c in assigned:
            status=c['status'];statuses[status]=statuses.get(status,0)+1
            for k,n in (c.get('excluded') or {}).items():
                if type(n) is int and n>=0:excluded[k]=excluded.get(k,0)+n
        stage_counts={}
        for c in measured_rows:
            for stage,counts in c.get('stage_counts',{}).items():
                bucket=stage_counts.setdefault(stage,{})
                for state,n in counts.items():
                    bucket[state]=bucket.get(state,0)+n
        result.append({**value,'unit':next(iter(units)) if len(units)==1 else None,
                       'aggregate':{'completed':completed,'total':total,
                           'percent':percent(completed,total) if comparable else None,
                           'assigned_participants':len(assigned),
                           'measured_participants':len(measured_rows) if comparable else 0,
                           'observed_participants':sum(bool(c.get('observed_at')) for c in assigned),
                           'complete_participants':sum(c['status']=='ready' and c.get('total') is not None
                               and c['total']>0 and c['completed']==c['total'] for c in assigned),
                           'status_counts':statuses,'excluded':excluded,**({'stage_counts':stage_counts,'mapping_reviewed':all(c.get('mapping_reviewed') for c in measured_rows)} if stage_counts else {})},
                       'participants':rows})
    # Respect declared order where available, then stable identifier order.
    order={eid:i for i,eid in enumerate(titles)}
    return sorted(result,key=lambda item:(order.get(item['evaluation_id'],len(order)),item['evaluation_id']))


class CompositeProgressEngine:
    def __init__(self,learning):
        self.learning=learning
        self.evaluation=EvaluationEngine(learning)
        self.store=self.evaluation.store

    def _configuration(self,db,row,manifests):
        db.execute(SCHEMA)
        full_selection=self.evaluation._selection_view(db,row,manifests)
        selection=measurement_selection(full_selection,purpose='progress')
        active=[c for c in selection['evaluators'] if c['enabled']]
        saved=db.execute('SELECT * FROM progression_weight_revisions_v1 WHERE session_id=? ORDER BY revision DESC LIMIT 1',(row['id'],)).fetchone()
        revision=saved['revision'] if saved else 0
        custom=json.loads(saved['weights_json']) if saved and saved['weights_json'] else None
        weights,source=resolve_weights(full_selection,selection,custom,saved['selection_token'] if saved else None)
        total=sum(weights.values())
        choices=[{**{k:c[k] for k in ('id','title','evaluator')},'weight':weights[c['id']],
                  'weight_percent':percent(weights[c['id']],total)} for c in active]
        return {'session_id':row['id'],'editable':selection['editable'],
                'token':digest({'selection':selection['token'],'revision':revision}),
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
            if not old['editable']:raise ValidationError('Progression weights are locked or withdrawn')
            if data['expected_token']!=old['token']:raise ValidationError('Progression configuration changed; refresh')
            weights=data['weights']
            if weights is not None:
                exact(weights,{c['id'] for c in old['evaluators']})
                if not weights or any(type(v) is not int or not 0<=v<=1000 for v in weights.values()) or not any(weights.values()):
                    raise ValidationError('Use integer weights 0–1000, with at least one positive weight')
            db.execute('INSERT INTO progression_weight_revisions_v1 VALUES (?,?,?,?,?)',
                       (sid,old['revision']+1,old['selection_token'],None if weights is None else canonical_json(weights),now()))
            return self._configuration(db,row,manifests)

    def _snapshot(self,sid):
        with self.store.transaction() as db:
            row=self.store.session(db,sid)
            manifests,_=self.evaluation.catalog.definitions(row['lab_id'])
            config=self._configuration(db,row,manifests)
            by_id={m['evaluation']['id']:m for m in manifests}
            states=[]
            for c in config['evaluators']:
                eid=c['id'];kind=c['evaluator']
                try:
                    ctx,_,error=self.evaluation._context(db,row,by_id[eid])
                    if error and error!='Withdrawn assignments are read-only.':raise ValidationError(error)
                    c={**c,'rule_revision':{'lab':ctx['rule']['lab_revision'],
                                             'participant':ctx['rule']['session_revision']},
                         'assignment_revision':ctx['plan'].get('assignment_revision')}
                    if kind=='manual_rubric':
                        progress=STRATEGIES[kind](ctx,self.store.latest(db,sid,eid))
                    else:progress=None if kind=='juice_shop' or getattr(adapter(kind),'supplemental_progress',None) else unknown('not_supported')
                    states.append((c,ctx['token'],progress))
                except (ValueError,OSError,KeyError,TypeError):
                    states.append((c,None,unknown('unavailable')))
            return row,config,states

    def view(self,sid,observer=None,*,include_observation=False):
        # The first snapshot selects whether a trusted automatic observation is
        # needed. Never hold the SQLite write transaction over its read.
        row,config,states=self._snapshot(sid)
        automatic={c['id']:token for c,token,p in states if c['evaluator']=='juice_shop' and token and p is None}
        observation=None
        if automatic:
            observer=observer or (lambda r:participant_progress(self.learning,r))
            observation=observer({**row,'session_id':sid,'display_name':row['participant_id']})
        # Stored adapter observations are read outside the SQLite transaction.
        # Pin their evaluator context; reject data if assignment/rules change.
        needs_stored=any(token and p is None and c['evaluator']!='juice_shop' for c,token,p in states)
        supplemental=self.evaluation.supplemental_progress(sid,include_context=True) if needs_stored else []
        by_id={p['id']:p for p in supplemental}
        if automatic or needs_stored:
            row,config,states=self._snapshot(sid)
        components=[]
        for c,token,p in states:
            if p is None:
                if c['evaluator']=='juice_shop':
                    p=STRATEGIES['juice_shop'](observation) if automatic.get(c['id'])==token and token else unknown('definition_changed',unit='challenges')
                else:
                    candidate=by_id.get(c['id'])
                    p=({k:v for k,v in candidate.items() if k not in
                        ('id','title','evaluator','weight','weight_percent','independent','context_token')}
                       if candidate and token and candidate['context_token']==token
                       else unknown('definition_changed' if candidate else 'unavailable',unit='stages'))
            components.append({**c,**p})
        result={'session_id':sid,'supported':bool(components),'weights_source':config['source'],
                'components':components,'editable':config['editable'],'global':aggregate(components),'calculated_at':now()}
        # Raw legacy challenge view remains scoped and optional, never part of
        # archived/administrative composite or of a manual grading response.
        if include_observation and observation and any(c['evaluator']=='juice_shop' and automatic.get(c['id'])==token and token for c,token,p in states):
            result['observation']=observation
        return result
