"""A scoped, ungraded workstation deliverable capture, independent of scoring."""
import unicodedata

from ..validation import ValidationError
from .artifacts import _portable_name
from .pedagogy import portable_reference
from .evaluation.models import digest

MAX_TARGETS = 30
MAX_BYTES = 100 * 1024 * 1024
MAX_ENTRIES = 10000
EXERCISE_ID = 'GHDE-SYSTEM-EVALUATION-DELIVERABLES'
VERSION = 'evaluation-deliverables-v1'


def path_reference(path):
    path = portable_reference(path)
    if not path.startswith('livrable/'):
        raise ValidationError('Only paths below workspace/livrable are collectable')
    for part in path.split('/'):
        _portable_name(part)
    return path


def targets_from_activities(activities, evaluation_id):
    """An enabled activity links its expected deliverables to its evaluations."""
    selected,spellings = {},{}
    for activity in activities:
        if not activity['enabled'] or evaluation_id not in activity['evaluations']:
            continue
        for item in activity['deliverables']:
            path = path_reference(item['path'])
            parts=path.split('/')
            for i in range(1,len(parts)+1):
                original='/'.join(parts[:i])
                key=unicodedata.normalize('NFC',original).casefold()
                if spellings.setdefault(key,original)!=original:
                    raise ValidationError('Ambiguous deliverable path spelling')
            if key in selected:
                existing = selected[key]
                if existing['path'] != path:
                    raise ValidationError('Ambiguous deliverable path spelling')
                existing['required'] |= item['required']
            else:
                selected[key] = {'path':path,'required':item['required']}
            if len(selected) > MAX_TARGETS:
                raise ValidationError('At most 30 distinct deliverables per evaluation')
    keys = sorted(selected)
    for key in keys:
        parts=key.split('/')
        if any('/'.join(parts[:i]) in selected for i in range(1,len(parts))):
            raise ValidationError('Overlapping deliverable paths; choose the folder or its children')
    return [selected[k] for k in keys]


def definition(session, evaluation_id, plan):
    # The generated manifest is internal only and contains no arbitrary runtime
    # service, command, host path or URL.
    if not plan['targets']:
        raise ValidationError('No linked deliverables configured for this evaluation')
    spec = {'id':'evaluation-deliverables','type':'deliverables','service':'workstation',
            'targets':plan['targets']}
    exercise = {'id':EXERCISE_ID,'title':'Evaluation deliverables — '+evaluation_id,
                'description':'Ungraded selected deliverables','evaluation_id':evaluation_id,
                'activity_revision':plan['revision'],'activity_manifest_sha256':plan['manifest_sha256'],
                'collectors':[spec]}
    manifest = {'lab_id':session.lab_id,'lab_version':session.lab_version,
                'learning_version':VERSION,'exercises':[exercise]}
    return {**manifest,'manifest_sha256':digest(manifest)}

def captured_records(targets, result):
    """Validate the ordered captured target/artefact mapping, for export and reads."""
    entries=result.get('metadata',{}).get('deliverables')
    if not isinstance(entries,list) or len(entries)!=len(targets):
        raise ValidationError('Collection response differs from declared deliverables')
    records=[]
    ids=list(result.get('artifact_ids',[]));offset=0
    for item,target in zip(entries,targets):
        if not isinstance(item,dict) or {k:item.get(k) for k in ('path','required')}!=target:
            raise ValidationError('Collection response differs from declared deliverables')
        status=item.get('status')
        if status=='collected' and offset<len(ids):
            records.append({**target,'status':status,'artifact_id':ids[offset]});offset+=1
        elif status=='missing_optional' and not target['required']:
            records.append({**target,'status':status,'artifact_id':None})
        else:raise ValidationError('Invalid deliverable collection status')
    if offset!=len(ids) or not offset or len(set(ids))!=len(ids):
        raise ValidationError('Invalid deliverable artifact list')
    return records
