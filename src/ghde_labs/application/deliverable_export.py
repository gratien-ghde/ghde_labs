"""Package the captured, hash-verified evaluation deliverables without grading."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from ..learning.deliverables import MAX_BYTES, MAX_ENTRIES, path_reference
from ..learning.evaluation.models import identifier
from ..validation import ValidationError
from .workspace_export import _copy_archive


def export_deliverables(learning, payload):
    data=payload['data']
    detail=learning.detail(data['attempt_id'])
    if (detail['session_id']!=payload['session_id'] or
            detail['exercise_definition'].get('evaluation_id')!=payload['evaluation_id']):
        raise ValidationError('Deliverable attempt scope mismatch')
    artifacts={a['id']:a for a in detail['artifacts']}
    selected=[]
    total=entries=0
    for record in data['deliverables']:
        path=path_reference(record['path'])
        if record['status']=='missing_optional' and not record['required'] and record['artifact_id'] is None:
            continue
        a=artifacts.get(record['artifact_id'])
        if (record['status']!='collected' or a is None or a['source']!='runtime_collector:evaluation-deliverables'
                or a['name']!=path.split('/')[-1]):
            raise ValidationError('Invalid deliverable artifact scope')
        total+=a['source_bytes']
        entries+=a['entry_count']+int(a['kind']=='directory')
        if total>MAX_BYTES or entries>MAX_ENTRIES:
            raise ValidationError('Deliverable archive limit exceeded')
        selected.append((path,a))
    if not selected:raise ValidationError('No collected deliverables to download')
    temp=TemporaryDirectory(prefix='ghde-evaluation-deliverables-')
    try:
        stage=Path(temp.name)
        result=stage/'deliverables.zip'
        verified=stage/'verified'
        budget={'bytes':0,'entries':0}
        with ZipFile(result,'w',ZIP_DEFLATED,compresslevel=3) as out:
            out.writestr('manifest.json',json.dumps(payload,ensure_ascii=False,indent=2))
            for path,a in selected:
                learning.export_artifact(a['id'],verified)
                if a['kind']=='directory':
                    _copy_archive(verified,out,path,a,budget)
                else:
                    out.write(verified,path)
                verified.unlink()
        filename='evaluation-'+identifier(payload['evaluation_id'])+'-'+identifier(payload['session_id'])+'.zip'
        return temp,result,filename
    except BaseException:
        temp.cleanup()
        raise
