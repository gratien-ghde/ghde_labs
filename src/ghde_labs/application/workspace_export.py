"""Flatten immutable, verified directory artifacts into an offline workspace ZIP.

Files are streamed directly from a verified ZIP; untrusted archives are never
extracted onto the host. A workspace and its resources must come from the same
completed attempt; a partial or failed latest capture cannot look successful.
"""
import json
import stat
import unicodedata
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED, BadZipFile

from ..learning.artifacts import _portable_name
from ..learning.workspace import ROOTS, latest_attempt
from ..validation import ValidationError

MAX_EXPORT_BYTES = 512 * 1024 * 1024
MAX_EXPORT_ENTRIES = 100000


def _resolve_snapshot(learning, session_id):
    attempt = latest_attempt(learning.list_attempts(session_id))
    if not attempt:
        raise ValidationError('Collect workspace first (including resources)')
    detail = learning.detail(attempt['id'])
    # These are fresh, one-shot attempts in the dashboard. Never combine data
    # from different collection batches if the CLI has subsequently re-run one.
    batches = {}
    for event in detail['events']:
        if event['event_type'] != 'collection.result':
            continue
        result = event['payload']
        if result.get('collector_id') not in ROOTS:
            continue
        batches.setdefault(result['collection_id'], {})[result['collector_id']] = result
    if not batches:
        errors = [e['payload'].get('error') for e in detail['events']
                  if e['event_type'] == 'collection.failure']
        raise ValidationError('Latest workspace capture failed: '+str(errors[-1]) if errors else
                              'Latest workspace capture is incomplete; collect again')
    batch = next(reversed(batches.values()))
    by_id = {a['id']: a for a in detail['artifacts']}
    selected = {}
    for root in ROOTS:
        result = batch.get(root, {})
        ids = result.get('artifact_ids', [])
        if result.get('status') != 'collected' or len(ids) != 1 or ids[0] not in by_id:
            raise ValidationError(f'Latest workspace capture is incomplete ({root}); '+str(result.get('error') or 'collect again'))
        a = by_id[ids[0]]
        if a['kind'] != 'directory' or a['name'] != root or a['source'] != 'runtime_collector:'+root:
            raise ValidationError('Workspace snapshot contains an unexpected artifact')
        selected[root] = a
    return attempt, selected, batch


def latest_snapshot(learning, session_id):
    attempt, selected, _ = _resolve_snapshot(learning, session_id)
    return attempt, selected


def _inventory(blob, artifact):
    """Use a hash-verified immutable ZIP, not the live container or the host tree."""
    try:
        with ZipFile(blob) as z:
            entries = z.infolist()
            if len(entries) != artifact['entry_count']:
                raise ValidationError('Workspace entry count differs from stored metadata')
            files = [e for e in entries if not e.is_dir()]
            size = sum(e.file_size for e in files)
            if size != artifact['source_bytes']:
                raise ValidationError('Workspace byte count differs from stored metadata')
            return {'file_count':len(files), 'directory_count':len(entries)-len(files),
                    'source_bytes':size, 'files':sorted(e.filename for e in files)[:100]}
    except BadZipFile as exc:
        raise ValidationError('Invalid workspace snapshot ZIP') from exc


def workspace_preview(learning, session_id):
    """Show the newest capture only, and distinguish empty, failed and ready."""
    attempt = latest_attempt(learning.list_attempts(session_id))
    if not attempt:
        return {'status':'not_collected','roots':{}}
    result = {'status':'failed','attempt_id':attempt['id'],
              'snapshot_number':attempt['number'],'created_at':attempt['created_at'],'roots':{}}
    try:
        attempt, artifacts, batch = _resolve_snapshot(learning, session_id)
        with TemporaryDirectory(prefix='ghde-workspace-preview-') as tmp:
            payload = Path(tmp)/'verified-artifact'
            for root, a in artifacts.items():
                learning.export_artifact(a['id'],payload)
                meta = batch[root].get('metadata',{})
                result['roots'][root] = {**_inventory(payload,a),
                    'artifact_id':a['id'], 'path':ROOTS[root],
                    'container_id':meta.get('container_id'), 'captured_at':a['created_at']}
                payload.unlink()
        result['status'] = 'ready' if result['roots']['workspace']['file_count'] else 'empty'
    except (ValidationError, OSError) as exc:
        result['error'] = str(exc)[:1000]
    return result


def _copy_archive(blob, archive, prefix, artifact, budget):
    # All emitted members are regular files or directories with portable names.
    # Check casefold collisions at every level and reject ambiguous paths.
    seen, spellings = set(), {}
    count = total = file_count = 0
    archive.writestr(prefix+'/', b'')
    budget['entries'] += 1
    if budget['entries'] > MAX_EXPORT_ENTRIES:
        raise ValidationError('Workspace export entry limit exceeded')
    try:
        with ZipFile(blob) as source:
            for entry in source.infolist():
                count += 1
                budget['entries'] += 1
                if count > artifact['entry_count'] or budget['entries'] > MAX_EXPORT_ENTRIES:
                    raise ValidationError('Workspace export entry limit exceeded')
                name = entry.filename.rstrip('/')
                parts = name.split('/')
                if not parts or len(parts) > 65:
                    raise ValidationError('Invalid workspace ZIP path')
                for i, part in enumerate(parts):
                    _portable_name(part)
                    original = '/'.join(parts[:i+1])
                    key = unicodedata.normalize('NFC', original).casefold()
                    if spellings.setdefault(key, original) != original:
                        raise ValidationError('Case/Unicode-colliding workspace ZIP paths')
                if key in seen:
                    raise ValidationError('Duplicate workspace ZIP entry')
                seen.add(key)
                mode = (entry.external_attr >> 16) & 0xFFFF
                if stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR):
                    raise ValidationError('Workspace ZIP contains an unsupported file type')
                target = prefix+'/'+name
                if entry.is_dir():
                    if entry.file_size != 0:
                        raise ValidationError('Invalid workspace ZIP directory')
                    archive.writestr(target+'/', b'')
                    continue
                file_count += 1
                total += entry.file_size
                budget['bytes'] += entry.file_size
                if total > artifact['source_bytes'] or budget['bytes'] > MAX_EXPORT_BYTES:
                    raise ValidationError('Workspace export byte limit exceeded')
                with source.open(entry) as src, archive.open(target, 'w') as dst:
                    written = 0
                    while chunk := src.read(1024*1024):
                        written += len(chunk)
                        if written > entry.file_size:
                            raise ValidationError('Workspace ZIP size mismatch')
                        dst.write(chunk)
                    if written != entry.file_size:
                        raise ValidationError('Workspace ZIP size mismatch')
        if count != artifact['entry_count'] or total != artifact['source_bytes']:
            raise ValidationError('Workspace snapshot metadata does not match stored ZIP')
    except (BadZipFile, RuntimeError, NotImplementedError) as exc:
        raise ValidationError('Invalid workspace snapshot ZIP') from exc
    return {'file_count':file_count, 'directory_count':count-file_count}


def export_workspaces(learning, targets, group_id, lab_id):
    if not targets:
        raise ValidationError('Select at least one participant')
    snapshots, total, count = [], 0, 0
    for target in targets:
        try:
            attempt, artifacts = latest_snapshot(learning, target['id'])
        except ValidationError as exc:
            raise ValidationError(f"{target['participant_id']}: {exc}") from exc
        for a in artifacts.values():
            total += a['source_bytes']
            count += a['entry_count'] + 1
            if total > MAX_EXPORT_BYTES or count > MAX_EXPORT_ENTRIES:
                raise ValidationError('Workspace export exceeds 512 MiB or 100000 entries; select fewer participants')
        snapshots.append((target, attempt, artifacts))
    names = {}
    for target, _, _ in snapshots:
        normalized = unicodedata.normalize('NFC', target['participant_id']).casefold()
        names[normalized] = names.get(normalized, 0) + 1
    temp = TemporaryDirectory(prefix='ghde-workspace-export-')
    try:
        path = Path(temp.name)/'workspace-export.zip'
        payload = Path(temp.name)/'verified-artifact'
        manifest = {'schema_version': 1, 'kind':'workspace-snapshot-export',
                    'group_id':group_id, 'lab_id':lab_id, 'participants':[]}
        budget = {'bytes':0,'entries':0}
        with ZipFile(path,'w',compression=ZIP_DEFLATED,compresslevel=3) as archive:
            for target, attempt, artifacts in snapshots:
                folder = ''
                if len(snapshots)>1:
                    base = 'participant-'+target['participant_id']
                    if names[unicodedata.normalize('NFC',target['participant_id']).casefold()] > 1:
                        base += '-'+target['id']
                    folder = _portable_name(base)+'/'
                record = {'participant_id':target['participant_id'],'session_id':target['id'],
                          'attempt_id':attempt['id'],'collected_at':attempt['created_at'],'folder':folder,
                          'artifacts':[]}
                for root, a in artifacts.items():
                    prefix = folder+root
                    learning.export_artifact(a['id'],payload)
                    inventory = _copy_archive(payload,archive,prefix,a,budget)
                    payload.unlink()
                    record['artifacts'].append({**a,**inventory,'archive_root':prefix+'/'})
                manifest['participants'].append(record)
            archive.writestr('manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2))
        filename = 'ghde-workspaces.zip' if len(snapshots)>1 else 'workspace-'+_portable_name(snapshots[0][0]['participant_id'])+'.zip'
        return temp,path,filename
    except BaseException:
        temp.cleanup()
        raise
