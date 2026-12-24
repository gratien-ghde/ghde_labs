"""Shared read-only envelope for a pinned evaluator observation.

Adapters select the exact stored attempt and decorate its evidence. There is no
live runtime access, new collection or scoring here. A failed latest attempt
is explicit, never replaced silently by an older success.
"""
from ...validation import ValidationError
from ..deliverables import EXERCISE_ID, VERSION, captured_records


def stored_capture(attempt, collector_id, kind, current):
    envelope={'kind':kind,'status':'not_collected','attempt_id':None,
              'observed_at':None,'current':None,'error':None,'data':None}
    if attempt is None:
        return envelope,None
    envelope.update(attempt_id=attempt['id'],current=bool(current),
                    status='not_recorded',observed_at=attempt['created_at'])
    source='runtime_collector:'+collector_id
    event=next((e for e in reversed(attempt['events']) if
                e['source']==source and e['event_type']=='collection.result'),None)
    if event is None:return envelope,None
    payload=event['payload']
    envelope.update(observed_at=event['created_at'])
    if payload.get('status')!='collected':
        envelope.update(status='failed',error=payload.get('error') or 'Latest collection failed')
        return envelope,None
    envelope['status']='collected'
    return envelope,payload


def challenge_observation(learning,row,config,plan):
    from ...application.progress_management import progress_detail
    attempt=learning.repository.latest_collection_attempt(row['id'],config['exercise_id'])
    current=attempt and plan and (attempt['manifest_sha256']==plan['manifest_sha256'] and
                                  attempt['exercise_definition']==plan['exercise_definition'])
    out,payload=stored_capture(attempt,config['collector_id'],'challenges',current)
    if payload is not None:
        try:
            data=progress_detail(learning,row['id'],attempt['id'])
            if data['provider']!='juice-shop':
                raise ValidationError('Unexpected stored observation provider')
            out.update(data=data,observed_at=data['observed_at'])
        except (ValueError,OSError) as exc:
            out.update(status='unavailable',error=str(exc))
    return out


def deliverable_observation(learning,row,config,plan):
    attempt=learning.repository.latest_collection_attempt(
        row['id'],EXERCISE_ID,evaluation_id=config['id'],learning_version=VERSION)
    exercise=attempt['exercise_definition'] if attempt else {}
    spec=next((c for c in exercise.get('collectors',[]) if
               c['id']=='evaluation-deliverables' and c['type']=='deliverables'),{})
    targets=spec.get('targets',[])
    current=attempt and plan and (exercise.get('activity_revision')==plan['revision'] and
        exercise.get('activity_manifest_sha256')==plan['manifest_sha256'] and targets==plan['targets'])
    out,payload=stored_capture(attempt,'evaluation-deliverables','deliverables',current)
    if not attempt:return out
    data={'activity_revision':exercise.get('activity_revision'),'deliverables':[
        {**target,'status':'not_verified','artifact_id':None} for target in targets]}
    out['data']=data
    if payload is None:return out
    try:
        if payload.get('type')!='deliverables':
            raise ValidationError('Unexpected stored deliverable evidence')
        records=captured_records(targets,payload)
        artifacts={a['id']:a for a in attempt['artifacts'] if
                   a['source']=='runtime_collector:evaluation-deliverables'}
        for record in records:
            aid=record['artifact_id']
            if aid is None:continue
            artifact=artifacts.get(aid)
            if artifact is None:
                record['status']='removed'
                out['status']='unavailable'
                out['error']='A collected artifact has been removed.'
            else:
                record['artifact']={key:artifact[key] for key in
                    ('name','kind','source_bytes','entry_count','sha256')}
        data['deliverables']=records
    except (ValueError,OSError) as exc:
        out.update(status='unavailable',error=str(exc))
    return out
