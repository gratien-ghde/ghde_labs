"""Reporting over immutable progress snapshots. No Docker on reads."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ..learning.progress import MAX_BYTES
from ..learning.appsec import AppsecStore, ASSIGNED, effective_exercise
from ..validation import ValidationError

MAX_REPORT_BYTES = 32 * 1024 * 1024


def progress_view(learning, group_id, lab_id, exercise_id, rows, *, definition=None, configs=None, session_id=None):
    definition = definition if definition is not None else learning.definition(lab_id)
    exercise = next((e for e in definition['exercises'] if e['id'] == exercise_id), None)
    if not exercise:
        raise ValidationError('Unknown exercise')
    spec = next((c for c in exercise.get('collectors', []) if c['type'] == 'progress'), None)
    if not spec:
        raise ValidationError('Selected exercise has no progress provider')
    latest = learning.repository.latest_progress(group_id, lab_id, exercise_id, spec['id'], session_id=session_id)
    snapshots = []
    if configs is None:configs=AppsecStore(learning.sessions).get_many(rows) if lab_id=='GHDE-APPSEC-001' else {}
    for row in rows:
        rec = latest.get(row['id'])
        config=configs.get(row['id'])
        effective=effective_exercise(exercise,config) if config else exercise
        selection=effective.get('assignment_selection')
        report = {'session_id': row['id'], 'participant_id': row['participant_id'],
                  'display_name': row['display_name'], 'session_state': row['state'],
                  'status': 'not_collected', 'attempt_id': None, 'observed_at': None,
                  'summary': None}
        if selection:report['selection']=selection
        if config:report['assignment_context']=config['assignment_context']
        if row.get('withdrawn'):report['withdrawn']=True
        if selection and selection['mode']=='none':
            report['status']='not_assigned'
        elif rec:
            report.update({'attempt_id': rec['attempt_id'], 'number': rec['number'],
                           'observed_at': rec['observed_at'], 'attempt_created_at': rec['created_at']})
            if rec['manifest_sha256'] != definition['manifest_sha256'] or rec['exercise_definition']!=effective:
                report['status'] = 'definition_changed'
            elif rec['payload'] is None:
                report['status'] = 'not_recorded'
            else:
                result = rec['payload']
                metadata = result.get('metadata') or {}
                if (result.get('status') == 'collected' and result.get('type') == 'progress'
                        and metadata.get('provider') == spec['provider'] and metadata.get('progress')
                        and len(result.get('artifact_ids', [])) == 1):
                    try:
                        learning.repository.get_artifact(result['artifact_ids'][0])
                    except ValidationError:
                        report.update({'status':'failed','error':'Stored progress artifact was removed; collect again'})
                    else:
                        report.update({'status': 'collected', 'summary': metadata['progress'],
                                       'artifact_id': result['artifact_ids'][0],
                                       'container_id': metadata.get('container_id')})
                else:
                    report.update({'status': 'failed', 'error': result.get('error', 'Progress result unavailable')})
        snapshots.append(report)
    return {'schema_version': 1, 'provider': spec['provider'], 'group_id': group_id,
            'lab_id': lab_id, 'exercise_id': exercise_id, 'exercise_title': exercise['title'],
            'manifest_sha256': definition['manifest_sha256'], 'collector_id': spec['id'],
            'selection_mode': 'assigned' if exercise_id in ASSIGNED else 'selected' if 'challenges' in spec else 'catalogue',
            'challenge_keys': spec.get('challenges'), 'trust': 'unverified_runtime', 'participants': snapshots}



def pedagogical_view(learning, group_id, lab_id, rows):
    """Combine the assigned exercises, never combine different providers into a grade.

    Reports use the same assignment snapshot. Archived rows are retained for
    individual history but excluded from the current group aggregate.
    """
    from ..learning.appsec import LAB
    if lab_id!=LAB:raise ValidationError('No pedagogical progress adapter for this lab')
    definition=learning.definition(lab_id)
    configs=AppsecStore(learning.sessions).get_many(rows)
    providers={}
    for exercise_id,provider in ASSIGNED.items():
        view=progress_view(learning,group_id,lab_id,exercise_id,rows,definition=definition,configs=configs)
        if view['provider']!=provider:raise ValidationError('Assigned progress provider mismatch')
        active=[r for r in view['participants'] if not r.get('withdrawn')]
        statuses={}
        for row in active:statuses[row['status']]=statuses.get(row['status'],0)+1
        collected=[r['summary'] for r in active if r['status']=='collected']
        fields=['solved','available_count','requested_count','missing','disabled','unknown']
        aggregate={key:sum(s.get(key,0) for s in collected) for key in fields}
        view['aggregate']={**aggregate,'active_participants':len(active),
                           'assigned_participants':len(active)-statuses.get('not_assigned',0),
                           'observed_participants':len(collected),'status_counts':statuses}
        providers[provider]=view
    return {'group_id':group_id,'lab_id':lab_id,'manifest_sha256':definition['manifest_sha256'],
            'trust':'unverified_runtime','providers':providers}

def progress_detail(learning, session_id, attempt_id):
    attempt = learning.detail(attempt_id)
    if attempt['session_id'] != session_id:
        raise ValidationError('Attempt does not belong to this session')
    spec = next((c for c in attempt['exercise_definition'].get('collectors', []) if c['type'] == 'progress'), None)
    if not spec:
        raise ValidationError('Attempt has no progress collector')
    source = 'runtime_collector:'+spec['id']
    events = [e for e in attempt['events'] if e['source'] == source and e['event_type'] == 'collection.result']
    if not events:
        raise ValidationError('No progress collection recorded for this attempt')
    event = events[-1]
    result = event['payload']
    if result.get('status') != 'collected' or result.get('type') != 'progress' or len(result.get('artifact_ids', [])) != 1:
        raise ValidationError('Latest progress collection failed or is incomplete')
    aid = result['artifact_ids'][0]
    artifact = next((a for a in attempt['artifacts'] if a['id']==aid and a['source']==source and
                     a['kind']=='file' and a['name']==spec['provider']+'-progress.json'), None)
    if not artifact or artifact['size_bytes'] > MAX_BYTES:
        raise ValidationError('Progress evidence missing or invalid')
    with TemporaryDirectory(prefix='ghde-progress-read-') as temp:
        path = Path(temp)/'progress.json'
        # Existing artifact store verifies the immutable hash on export.
        learning.export_artifact(aid, path)
        try:
            document = json.loads(path.read_bytes())
        except (ValueError, UnicodeError) as exc:
            raise ValidationError('Stored progress evidence is unreadable') from exc
    if (not isinstance(document, dict) or document.get('schema_version') != 1
            or document.get('provider') != spec['provider']
            or document.get('summary') != result.get('metadata', {}).get('progress')):
        raise ValidationError('Stored progress does not match the recorded observation')
    return {**document, 'session_id': session_id, 'attempt_id': attempt_id,
            'exercise_id': attempt['exercise_id'], 'manifest_sha256': attempt['manifest_sha256'],
            'observed_at': event['created_at'], 'artifact_id': aid, 'sha256': artifact['sha256'],
            'container_id': result.get('metadata', {}).get('container_id'),
            'webgoat_user':result.get('metadata',{}).get('webgoat_user')}


def export_progress(learning, view):
    """JSON with exact selected scope, including failures/no observations."""
    temp = TemporaryDirectory(prefix='ghde-progress-report-')
    try:
        path = Path(temp.name)/'report.json'
        report = {**view, 'participants': []}
        size = 0
        for row in view['participants']:
            item = dict(row)
            if row['status'] == 'collected':
                detail = progress_detail(learning, row['session_id'], row['attempt_id'])
                if detail['artifact_id'] != row['artifact_id']:
                    raise ValidationError('Progress changed during export; refresh and retry')
                item['observation'] = detail
            size += len(json.dumps(item, ensure_ascii=False).encode('utf-8'))
            if size > MAX_REPORT_BYTES:
                raise ValidationError('Progress export exceeds 32 MiB; select fewer participants')
            report['participants'].append(item)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        if path.stat().st_size > MAX_REPORT_BYTES:
            raise ValidationError('Progress export exceeds 32 MiB; select fewer participants')
        return temp, path, 'ghde-progress.json'
    except BaseException:
        temp.cleanup()
        raise
