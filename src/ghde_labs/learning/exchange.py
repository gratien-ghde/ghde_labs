"""Trainer-to-participant document delivery. Pure selection and audit use case."""
import hashlib
import json
import unicodedata
from pathlib import Path
from uuid import uuid4

from ..models import SessionState
from ..validation import ValidationError, unique_pairs
from .artifacts import _portable_name

TARGET_PATH = '/home/student/workspace/exchange'
MAX_FILES = 20
MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_TOTAL_BYTES = 100 * 1024 * 1024
MAX_HEADER = 64 * 1024
MAX_WIRE_BYTES = 4 + MAX_HEADER + MAX_TOTAL_BYTES
MEDIA_TYPE = 'application/vnd.ghde.documents'


def prepare_upload(wire: Path, stage: Path):
    """Read length-prefixed UTF-8 metadata and consecutive raw file bytes.

    Metadata is bounded separately; contents are staged under server-controlled
    numeric names rather than interpreting uploaded filenames as host paths.
    """
    with wire.open('rb') as stream:
        raw = stream.read(4)
        if len(raw) != 4:
            raise ValidationError('Missing document upload header')
        length = int.from_bytes(raw, 'big')
        if not 1 <= length <= MAX_HEADER:
            raise ValidationError('Invalid document upload header size')
        raw_header = stream.read(length)
        if len(raw_header) != length:
            raise ValidationError('Document upload metadata is truncated')
        try:
            header = json.loads(raw_header.decode('utf-8'), object_pairs_hook=unique_pairs)
        except (ValueError, RecursionError) as exc:
            raise ValidationError('Invalid document upload metadata') from exc
        if not isinstance(header, dict) or set(header) != {'group_id','lab_id','session_ids','confirmed','files'}:
            raise ValidationError('Invalid document selection metadata')
        if header['confirmed'] is not True:
            raise ValidationError('Explicit document delivery confirmation required')
        entries = header.pop('files')
        if not isinstance(entries, list) or not 1 <= len(entries) <= MAX_FILES:
            raise ValidationError('Select between 1 and 20 documents')
        names, total, files = set(), 0, []
        for i, entry in enumerate(entries):
            if not isinstance(entry, dict) or set(entry) != {'name','size_bytes'}:
                raise ValidationError('Invalid document descriptor')
            name, size = entry['name'], entry['size_bytes']
            if not isinstance(name, str):
                raise ValidationError('Document filename must be a string')
            _portable_name(name)
            folded = unicodedata.normalize('NFC', name).casefold()
            if folded in names:
                raise ValidationError('Duplicate or case/Unicode-colliding document name')
            names.add(folded)
            if type(size) is not int or not 0 <= size <= MAX_FILE_BYTES:
                raise ValidationError('Each document must be at most 50 MiB')
            total += size
            if total > MAX_TOTAL_BYTES:
                raise ValidationError('Document batch exceeds 100 MiB')
            digest = hashlib.sha256()
            path = stage / f'payload-{i:02d}'
            remaining = size
            with path.open('xb') as out:
                while remaining:
                    data = stream.read(min(remaining, 1024*1024))
                    if not data:
                        raise ValidationError('Document upload is truncated')
                    digest.update(data)
                    out.write(data)
                    remaining -= len(data)
            files.append({'name':name,'size_bytes':size,'sha256':digest.hexdigest(),'path':str(path)})
        if stream.read(1):
            raise ValidationError('Unexpected trailing document upload bytes')
    return header, files


class DocumentDeliveryEngine:
    def __init__(self, sessions, repository, runtime):
        self.sessions, self.repository, self.runtime = sessions, repository, runtime

    def send(self, data, files, log):
        batch = str(uuid4())
        target_path = TARGET_PATH
        manifest = [{k: f[k] for k in ('name','size_bytes','sha256')} for f in files]
        results = []
        with self.sessions.operation_lock():
            scope = {s.id:s for s in self.sessions.list_sessions()
                     if s.group_id == data['group_id'] and s.lab_id == data['lab_id']}
            ids = data['session_ids']
            if not ids or not set(ids).issubset(scope):
                raise ValidationError('Document recipients changed or are outside the selected group/lab')
            for sid in ids:
                session = scope[sid]
                record = self.repository.record_document_delivery(
                    sid, batch, target_path, 'trainer_dashboard', manifest)
                status, error = 'failed', None
                if session.backend != 'docker' or session.state != SessionState.RUNNING:
                    error = 'Document delivery requires a RUNNING Docker session; start it and resend.'
                else:
                    try:
                        self.runtime.deliver_documents(session, files, batch)
                        status = 'delivered'
                    except (ValueError, OSError) as exc:
                        error = str(exc)[:900] + ' — Delivery not confirmed; some files may be present.'
                finished = self.repository.complete_document_delivery(record['id'], status, error)
                results.append({**finished,'files':[{**f,'status':status} for f in manifest]})
                log(f"{session.participant_id}: {status}")
        ok = sum(r['status']=='delivered' for r in results)
        return {'batch_id':batch,'target_path':target_path,'targets':results,
                'status':'delivered' if ok==len(results) else ('partial' if ok else 'failed')}
