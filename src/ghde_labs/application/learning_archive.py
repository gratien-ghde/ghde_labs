"""Portable, private learning archive. Restore only to exact existing session identities.

Archives are trusted trainer backups, not an authenticated exchange format.
No archive member is extracted by its supplied filename, and nothing is executed.
"""
import hashlib
import json
import os
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4
from zipfile import ZipFile, ZIP_STORED, BadZipFile

from ..learning.artifacts import _portable_name, _open_file, CHUNK
from ..learning.evaluation.repository import SCHEMA as EVALUATION_SCHEMA
from ..learning.evaluation.evaluators.manual import ManualRubricEvaluator, inputs_from_result, referenced_ids, provisional_score
from ..learning.evaluation.models import exact, EvaluationResult
from ..learning.evaluation.engine import supports_complete_interim, provisional, publication_kind, assessment_block
from ..learning.evaluation.registry import EVALUATORS
from ..learning.manifest import canonical_json
from .composite_grade import CompositeGradeEngine, SCHEMA as GRADE_SCHEMA, validate_weights
from ..learning.repository import now
from ..learning.models import StoredArtifact
from ..validation import ValidationError

MAX_BYTES = 512 * 1024 * 1024
MAX_MANIFEST = 32 * 1024 * 1024
MAX_WIRE = MAX_BYTES + MAX_MANIFEST + 1024 * 1024
MAX_ROWS = 100000
MAX_ARTIFACTS = 10000
IDENTITY = ('id', 'group_id', 'participant_id', 'lab_id', 'lab_version')
TABLES = {
    'learning_attempts': ('id',),
    'learning_events': ('id',),
    'learning_artifacts': ('id',),
    'learning_assessments': ('id',),
    'evaluation_results_v1': ('id',),
    'evaluation_transitions_v1': ('result_id', 'state'),
}
V1_TABLES=frozenset(TABLES)
TABLES['grade_weight_revisions_v1']=('session_id','revision')
V2_TABLES=frozenset(TABLES)
TABLES['evaluation_interim_publications_v1']=('result_id',)


def _uuid(value):
    try:
        if str(UUID(value)) == value:
            return value
    except (ValueError, TypeError, AttributeError):
        pass
    raise ValidationError('Invalid UUID in learning archive')


def _blob_name(aid):
    return 'blobs/' + _uuid(aid) + '.blob'


def _init(db):
    for sql in EVALUATION_SCHEMA:
        db.execute(sql)
    db.execute(GRADE_SCHEMA)


def _identity(db, sid):
    row = db.execute('SELECT '+','.join(IDENTITY)+' FROM sessions WHERE id=?', (sid,)).fetchone()
    if row is None:
        raise ValidationError('Archive requires an existing matching session: '+sid)
    return dict(row)


def _rows(db, table, column, values):
    if not values:
        return []
    # Use small batches for older SQLite parameter limits.
    rows = []
    for i in range(0,len(values),200):
        batch=values[i:i+200]
        rows.extend(dict(r) for r in db.execute('SELECT * FROM '+table+' WHERE '+column+
                    ' IN ('+','.join('?' for _ in batch)+')', batch))
        if len(rows)>MAX_ROWS:
            raise ValidationError('Too many records; select fewer sessions')
    return rows


def _artifact(row):
    return StoredArtifact(**{k:row[k] for k in ('id','name','kind','media_type','sha256','size_bytes','source_bytes','entry_count')})


def export_archive(learning, targets):
    ids=[t['id'] for t in targets]
    temp=TemporaryDirectory(prefix='ghde-learning-archive-')
    path=Path(temp.name)/'archive.zip'
    try:
        with learning.repository.connect() as db, db:
            db.execute('BEGIN IMMEDIATE'); _init(db)
            sessions=[_identity(db,sid) for sid in ids]
            attempts=_rows(db,'learning_attempts','session_id',ids)
            aids=[a['id'] for a in attempts]
            results=_rows(db,'evaluation_results_v1','session_id',ids)
            tables={'learning_attempts':attempts,
                    **{name:_rows(db,name,'attempt_id',aids) for name in ('learning_events','learning_artifacts','learning_assessments')},
                    'evaluation_results_v1':results,
                    'evaluation_transitions_v1':_rows(db,'evaluation_transitions_v1','result_id',[r['id'] for r in results]),
                    'grade_weight_revisions_v1':_rows(db,'grade_weight_revisions_v1','session_id',ids),
                    'evaluation_interim_publications_v1':_rows(db,'evaluation_interim_publications_v1','result_id',[r['id'] for r in results])}
            artifacts=tables['learning_artifacts']
            if sum(len(r) for r in tables.values())>MAX_ROWS or len(artifacts)>MAX_ARTIFACTS or sum(a['size_bytes'] for a in artifacts)>MAX_BYTES:
                raise ValidationError('Archive exceeds limits (512 MiB of blobs); select fewer participants')
            version=3 if tables['evaluation_interim_publications_v1'] else 2 if tables['grade_weight_revisions_v1'] else 1
            if version<3:tables.pop('evaluation_interim_publications_v1')
            if version==1:tables.pop('grade_weight_revisions_v1')
            manifest={'kind':'ghde-learning-archive','schema_version':version,'exported_at':now(),'sessions':sessions,'tables':tables}
            raw=json.dumps(manifest,ensure_ascii=False,allow_nan=False).encode('utf-8')
            if len(raw)>MAX_MANIFEST:
                raise ValidationError('Archive metadata exceeds 32 MiB; select fewer participants')
            payload=Path(temp.name)/'verified'
            with ZipFile(path,'w',compression=ZIP_STORED) as z:
                z.writestr('manifest.json',raw)
                for a in artifacts:
                    try:
                        learning.artifacts.export(_artifact(a),payload)
                    except (ValueError,OSError) as exc:
                        raise ValidationError(
                            'Complete archive cannot verify artifact '+a['name']+' ('+a['id']+
                            '). Restore its original bytes or export evaluation history only. '
                            'No partial archive was produced.') from exc
                    z.write(payload,_blob_name(a['id']))
                    payload.unlink()
        return temp,path,'ghde-learning-archive.zip'
    except BaseException:
        temp.cleanup()
        raise


def evaluation_history_data(db, sessions):
    """All versions, including withdrawn evaluators, from a consistent DB view."""
    ids=[s['id'] for s in sessions]
    results=_rows(db,'evaluation_results_v1','session_id',ids)
    transitions=_rows(db,'evaluation_transitions_v1','result_id',[r['id'] for r in results])
    if len(results)+len(transitions)>MAX_ROWS:
        raise ValidationError('Too many evaluation records; select fewer participants')
    interim_ids={r['result_id'] for r in _rows(db,'evaluation_interim_publications_v1','result_id',[r['id'] for r in results])}
    by_result={}
    for t in transitions:
        by_result.setdefault(t['result_id'],[]).append(t)
    records=[]
    for row in sorted(results,key=lambda r:(r['session_id'],r['evaluation_id'],r['number'])):
        item=dict(row)
        for key in ('context','result','evidence'):
            raw=item.pop(key+'_json')
            item[key]=json.loads(raw) if raw is not None else None
        item['transitions']=sorted(by_result.get(row['id'],[]),key=lambda t: 0 if t['state']=='validated' else 1)
        item['state']=item['transitions'][-1]['state'] if item['transitions'] else 'draft'
        item['interim_publication']=row['id'] in interim_ids
        item['provisional']=provisional(item)
        item['publication_kind']=publication_kind(item)
        if item['provisional'] is not None:
            item['result']['passed']=None
            if item['state']=='published':
                item['result'].update(score_percent=None,earned_points=None,max_points=None)
        records.append(item)
    from .evaluation_requests import history as request_history
    requests=[r for sid in ids for r in request_history(db,sid)]
    return {'kind':'ghde-evaluation-history','schema_version':1,'exported_at':now(),
            'sessions':sessions,'evaluations':records,'evaluation_requests':requests}


def export_evaluation_history(learning, targets):
    """Self-contained evaluation metadata report, not a restorable archive."""
    temp=TemporaryDirectory(prefix='ghde-evaluation-history-')
    path=Path(temp.name)/'evaluations.json'
    try:
        with learning.repository.connect() as db, db:
            db.execute('BEGIN IMMEDIATE'); _init(db)
            history=evaluation_history_data(db,[_identity(db,t['id']) for t in targets])
            engine=CompositeGradeEngine(learning)
            history['composite_grades']=[engine.view_in_transaction(db,engine.store.session(db,t['id']),
                engine.evaluation.catalog.definitions(t['lab_id'])[0]) for t in targets]
            raw=json.dumps(history,ensure_ascii=False,allow_nan=False,indent=2).encode('utf-8')
            if len(raw)>MAX_MANIFEST:
                raise ValidationError('Evaluation history exceeds 32 MiB; select fewer participants')
            path.write_bytes(raw)
        return temp,path,'ghde-evaluation-history.json'
    except BaseException:
        temp.cleanup()
        raise


def _load(z):
    infos=z.infolist()
    if len(infos)>MAX_ARTIFACTS+1:
        raise ValidationError('Too many archive members')
    names=[i.filename for i in infos]
    if len(set(names))!=len(names) or 'manifest.json' not in names:
        raise ValidationError('Duplicate archive members or missing manifest')
    if z.getinfo('manifest.json').file_size>MAX_MANIFEST:
        raise ValidationError('Archive metadata too large')
    def unique(pairs):
        data={}
        for k,v in pairs:
            if k in data: raise ValidationError('Duplicate JSON key')
            data[k]=v
        return data
    def invalid_number(_):
        raise ValidationError('Invalid JSON number')
    m=json.loads(z.read('manifest.json'),object_pairs_hook=unique,parse_constant=invalid_number)
    if not isinstance(m,dict) or set(m)!= {'kind','schema_version','exported_at','sessions','tables'} or m['kind']!='ghde-learning-archive' or type(m['schema_version']) is not int or m['schema_version'] not in (1,2,3):
        raise ValidationError('Unsupported learning archive format')
    if not isinstance(m['sessions'],list) or not 1<=len(m['sessions'])<=100:
        raise ValidationError('Invalid archived session list')
    tables=m['tables']
    expected_tables=V1_TABLES if m['schema_version']==1 else V2_TABLES if m['schema_version']==2 else set(TABLES)
    if not isinstance(tables,dict) or set(tables)!=expected_tables or any(not isinstance(v,list) for v in tables.values()):
        raise ValidationError('Invalid archive tables')
    if m['schema_version']==1:tables['grade_weight_revisions_v1']=[]
    if m['schema_version']<3:tables['evaluation_interim_publications_v1']=[]
    if sum(len(v) for v in tables.values())>MAX_ROWS:
        raise ValidationError('Too many archive records')
    if any(not isinstance(r,dict) for v in tables.values() for r in v):
        raise ValidationError('Invalid archive row')
    artifacts=tables['learning_artifacts']
    expected={'manifest.json'}|{_blob_name(a.get('id')) for a in artifacts}
    if set(names)!=expected or len(expected)!=len(artifacts)+1:
        raise ValidationError('Archive blob list does not match manifest')
    total=0
    for a in artifacts:
        size=a.get('size_bytes')
        if type(size) is not int or size<0 or z.getinfo(_blob_name(a['id'])).file_size!=size:
            raise ValidationError('Invalid archive artifact size')
        total+=size
        if total>MAX_BYTES:
            raise ValidationError('Archive exceeds 512 MiB of blobs')
    return m


def _validate_rows(db,m):
    sessions={}
    for s in m['sessions']:
        if not isinstance(s,dict) or set(s)!=set(IDENTITY):
            raise ValidationError('Invalid archived session identity')
        sid=_uuid(s['id'])
        if sid in sessions or _identity(db,sid)!=s:
            raise ValidationError('Duplicate or mismatched archived session identity')
        sessions[sid]=s
    tables=m['tables']
    for table,rows in tables.items():
        columns={r['name']:r['type'] for r in db.execute('PRAGMA table_info('+table+')')}
        seen=set()
        for row in rows:
            if set(row)!=set(columns):
                raise ValidationError('Unexpected fields in '+table)
            for k,v in row.items():
                typ=columns[k]
                if v is not None and (typ=='TEXT' and not isinstance(v,str) or typ=='INTEGER' and type(v) is not int or typ=='REAL' and type(v) not in (int,float)):
                    raise ValidationError('Invalid archived field '+k)
                if v is not None and k in ('context_json','result_json','evidence_json','payload','exercise_definition'):
                    if not isinstance(json.loads(v),dict):
                        raise ValidationError('Invalid archived JSON field '+k)
            key=tuple(row[k] for k in TABLES[table])
            _uuid(key[0])
            if key in seen: raise ValidationError('Duplicate archive record')
            seen.add(key)
    for r in tables['grade_weight_revisions_v1']:
        token=r['selection_token']
        if r['session_id'] not in sessions or type(r['revision']) is not int or r['revision']<1 or not isinstance(token,str) or len(token)!=64 or any(c not in '0123456789abcdef' for c in token) or not isinstance(r['created_at'],str):
            raise ValidationError('Invalid archived grade weight revision')
        if r['weights_json'] is not None:
            weights=json.loads(r['weights_json'])
            if weights is None or canonical_json(weights)!=r['weights_json']:
                raise ValidationError('Invalid archived grade weights')
            validate_weights(weights)
    attempts={a['id']:a for a in tables['learning_attempts']}
    results={r['id']:r for r in tables['evaluation_results_v1']}
    for a in attempts.values():
        s=sessions.get(a['session_id'])
        if not s or (a['lab_id'],a['lab_version'])!=(s['lab_id'],s['lab_version']):
            raise ValidationError('Archive attempt outside session scope')
    for table in ('learning_events','learning_artifacts','learning_assessments'):
        if any(r['attempt_id'] not in attempts for r in tables[table]):
            raise ValidationError('Orphaned archive attempt record')
    artifacts={a['id']:a for a in tables['learning_artifacts']}
    for a in artifacts.values():
        _portable_name(a['name'])
        if len(a['sha256'])!=64 or any(c not in '0123456789abcdef' for c in a['sha256']):
            raise ValidationError('Invalid artifact checksum')
    for r in results.values():
        s=sessions.get(r['session_id'])
        if not s or r['lab_version']!=s['lab_version']:
            raise ValidationError('Archive result outside session scope')
        context=json.loads(r['context_json']); result=json.loads(r['result_json'])
        rule=context['rule']; cfg=rule['configuration']
        if (rule['lab_id'],rule['lab_version'],cfg['id'])!=(s['lab_id'],s['lab_version'],r['evaluation_id']):
            raise ValidationError('Evaluation context mismatch')
        if not isinstance(result['criteria'],list) or not all(k in result for k in ('status','score_percent','earned_points','max_points','passed','message')):
            raise ValidationError('Invalid archived evaluation result')
        if cfg.get('evaluator') in EVALUATORS and assessment_block(cfg,context.get('plan')):
            raise ValidationError('Archived result for evaluator whose assessment is disabled')
        if cfg.get('evaluator')=='manual_rubric':
            evaluator=ManualRubricEvaluator()
            validated=evaluator.validate(cfg)
            calculated=evaluator.evaluate(validated,context['plan'],inputs_from_result(result)).json()
            if calculated!=result or not r['evidence_json']:
                raise ValidationError('Invalid archived manual result')
            evidence=json.loads(r['evidence_json'])
            exact(evidence,('kind','artifacts'))
            if evidence['kind']!='manual_rubric' or not isinstance(evidence['artifacts'],list):
                raise ValidationError('Invalid manual evidence')
            expected=[]
            for aid in referenced_ids(result):
                a=artifacts.get(aid)
                if not a or attempts[a['attempt_id']]['session_id']!=s['id']:
                    raise ValidationError('Missing or mismatched archived manual evidence')
                expected.append({'artifact_id':aid,'attempt_id':a['attempt_id'],'name':a['name'],'sha256':a['sha256']})
            if evidence['artifacts']!=expected:
                raise ValidationError('Archived manual evidence mismatch')
        elif r['evidence_json']:
            e=json.loads(r['evidence_json']); a=artifacts.get(e['artifact_id'])
            if not a or a['attempt_id']!=e['attempt_id'] or attempts[a['attempt_id']]['session_id']!=s['id'] or a['sha256']!=e['sha256']:
                raise ValidationError('Missing or mismatched archived evaluation evidence')
    transitions=tables['evaluation_transitions_v1']
    keys={(t['result_id'],t['state']) for t in transitions}
    interim_ids={r['result_id'] for r in tables['evaluation_interim_publications_v1']}
    for rid in interim_ids:
        archived=results.get(rid)
        if not archived or (rid,'published') not in keys or (rid,'validated') in keys:
            raise ValidationError('Invalid archived complete interim publication')
        result=json.loads(archived['result_json'])
        cfg=json.loads(archived['context_json'])['rule']['configuration']
        if not supports_complete_interim(cfg) or result['status']!='complete' or not archived['evidence_json']:
            raise ValidationError('Invalid archived complete interim result')
        checked=EvaluationResult.complete(result['earned_points'],result['max_points'],cfg.get('passing_threshold'),result['criteria'],result['message']).json()
        if checked!=result:raise ValidationError('Invalid archived interim score')
        if db.execute("SELECT 1 FROM evaluation_transitions_v1 WHERE result_id=? AND state='validated'",(rid,)).fetchone():
            raise ValidationError('Archive conflicts with existing final validation')
    for t in transitions:
        if t['result_id'] not in results or t['state'] not in ('validated','published'):
            raise ValidationError('Invalid archive transition')
        archived=results[t['result_id']]
        result=json.loads(archived['result_json'])
        manual=json.loads(archived['context_json'])['rule']['configuration']['evaluator']=='manual_rubric'
        partial=manual and provisional_score(result) is not None
        if result['status']!='complete' and not (partial and (t['result_id'],'validated') in keys and (t['result_id'],'published') in keys):
            raise ValidationError('Inconsistent archived publication')
        if t['state']=='published' and t['result_id'] not in interim_ids and (t['result_id'],'validated') not in keys:
            raise ValidationError('Inconsistent archived publication')
        if t['state']=='published':
            existing=db.execute("SELECT 1 FROM evaluation_transitions_v1 WHERE result_id=? AND state='published'",(t['result_id'],)).fetchone()
            existing_interim=db.execute('SELECT 1 FROM evaluation_interim_publications_v1 WHERE result_id=?',(t['result_id'],)).fetchone()
            if existing and bool(existing_interim)!=(t['result_id'] in interim_ids):
                raise ValidationError('Archive conflicts with existing publication kind')
    return artifacts


def _restore_row(db,table,row):
    keys=TABLES[table]
    where=' AND '.join(k+'=?' for k in keys)
    existing=db.execute('SELECT * FROM '+table+' WHERE '+where,tuple(row[k] for k in keys)).fetchone()
    if existing is not None:
        if dict(existing)!=row:
            raise ValidationError('Archive conflicts with existing '+table+' record; nothing imported')
        return False
    # Field names are checked against the fixed table schema before this call.
    columns=list(row)
    db.execute('INSERT INTO '+table+' ('+','.join(columns)+') VALUES ('+','.join('?' for _ in columns)+')',tuple(row.values()))
    return True


def import_archive(learning,path,group_id,lab_id):
    created_blobs=[]
    try:
        with ZipFile(path) as z, learning.repository.connect() as db, db:
            db.execute('BEGIN IMMEDIATE'); _init(db)
            m=_load(z)
            artifacts=_validate_rows(db,m)
            if any((s['group_id'],s['lab_id'])!=(group_id,lab_id) for s in m['sessions']):
                raise ValidationError('Archive does not belong to selected group and lab')
            inserted={t:0 for t in TABLES}
            for table in TABLES:
                for row in m['tables'][table]:
                    new=_restore_row(db,table,row)
                    inserted[table]+=new
                    if new and table=='evaluation_results_v1':
                        db.execute('INSERT INTO evaluation_archive_origin_v1 VALUES (?,?)',(row['id'],now()))
            store=learning.artifacts
            store.root.mkdir(parents=True,exist_ok=True)
            with TemporaryDirectory(prefix='.archive-import-',dir=store.root) as tmp:
                for aid,a in artifacts.items():
                    blob=store._blob(aid); staged=Path(tmp)/aid
                    digest=hashlib.sha256(); size=0
                    with z.open(_blob_name(aid)) as source, staged.open('xb') as out:
                        while chunk:=source.read(CHUNK):
                            size+=len(chunk)
                            if size>a['size_bytes']: raise ValidationError('Artifact exceeds declared size')
                            digest.update(chunk);out.write(chunk)
                    if size!=a['size_bytes'] or digest.hexdigest()!=a['sha256']:
                        raise ValidationError('Archive artifact integrity check failed')
                    if blob.exists() or blob.is_symlink():
                        # Existing bytes must also match; never overwrite another blob.
                        existing_hash=hashlib.sha256(); existing_size=0
                        with _open_file(blob) as source:
                            while chunk:=source.read(CHUNK):
                                existing_size+=len(chunk)
                                if existing_size>a['size_bytes']:
                                    raise ValidationError('Existing artifact has conflicting content')
                                existing_hash.update(chunk)
                        if existing_size!=a['size_bytes'] or existing_hash.hexdigest()!=a['sha256']:
                            raise ValidationError('Existing artifact has conflicting content')
                    else:
                        os.replace(staged,blob);created_blobs.append(blob)
            # If a commit fails, restore the pre-import filesystem state below.
        return {'status':'imported','sessions':len(m['sessions']),'inserted':inserted}
    except BaseException as exc:
        for blob in created_blobs:
            blob.unlink(missing_ok=True)
        if isinstance(exc,(sqlite3.IntegrityError,BadZipFile,RuntimeError,KeyError,TypeError,AttributeError,OverflowError,RecursionError)):
            raise ValidationError('Invalid or conflicting learning archive: '+str(exc)[:200]) from exc
        raise


def delete_artifact(learning,session_id,artifact_id):
    _uuid(session_id); _uuid(artifact_id)
    store=learning.artifacts
    blob=store._blob(artifact_id)
    moved=None
    try:
        with learning.repository.connect() as db, db:
            db.execute('BEGIN IMMEDIATE'); _init(db)
            row=db.execute('SELECT f.* FROM learning_artifacts f JOIN learning_attempts a ON a.id=f.attempt_id WHERE f.id=? AND a.session_id=?',(artifact_id,session_id)).fetchone()
            if row is None: raise ValidationError('Artifact does not belong to this session')
            from .evaluation_requests import init as init_requests
            init_requests(db)
            if db.execute("SELECT 1 FROM evaluation_requests_v1 WHERE artifact_id=?",(artifact_id,)).fetchone():
                raise ValidationError("Artifact is pinned to a review request; preserve its evidence")
            for r in db.execute('SELECT evidence_json FROM evaluation_results_v1 WHERE session_id=? AND evidence_json IS NOT NULL',(session_id,)):
                evidence=json.loads(r['evidence_json'])
                if evidence.get('artifact_id')==artifact_id or any(
                        a.get('artifact_id')==artifact_id for a in evidence.get('artifacts',[])):
                    raise ValidationError('Artifact is pinned to an evaluation; preserve its evidence')
            db.execute('INSERT INTO learning_events VALUES (?,?,?,?,?,?)',
                       (str(uuid4()),row['attempt_id'],'artifact.deleted','trainer_dashboard',
                        json.dumps({'artifact_id':artifact_id,'name':row['name'],'sha256':row['sha256']}),now()))
            db.execute('DELETE FROM learning_artifacts WHERE id=?',(artifact_id,))
            if blob.exists():
                moved=blob.with_name('.deleted-'+str(uuid4()))
                os.replace(blob,moved)
    except BaseException:
        if moved is not None and moved.exists():os.replace(moved,blob)
        raise
    if moved is not None:moved.unlink(missing_ok=True)
    return {'status':'deleted','artifact_id':artifact_id}
