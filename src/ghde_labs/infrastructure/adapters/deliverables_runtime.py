"""Read-only snapshots via the already deployed, non-root workstation editor.

The caller has resolved and verified the owned local container/port. The
editor's descriptor-relative traversal rejects symlinks, hard links and
special files. Treat the returned archive as untrusted and validate again.
"""
import json
import re
import stat
import time
import unicodedata
from zipfile import ZipFile, BadZipFile

import httpx

from ...learning.artifacts import _portable_name
from ...learning.collectors import Capture
from ...learning.deliverables import MAX_BYTES, MAX_ENTRIES, MAX_TARGETS, path_reference
from ...validation import ValidationError


def unpack_editor_snapshot(archive, staging, expected_root, budget):
    """Stage only a single expected root; never extract arbitrary ZIP members."""
    _portable_name(expected_root)
    root=staging/expected_root
    seen=set()
    spellings={}
    root_kind=None
    try:
        with ZipFile(archive) as source:
            for entry in source.infolist():
                if entry.filename!=entry.orig_filename:raise ValidationError('Invalid archive member name')
                name=entry.filename.rstrip('/')
                parts=name.split('/')
                if parts[0]!=expected_root or len(parts)>64:
                    raise ValidationError('Unexpected deliverable archive root')
                for i,part in enumerate(parts):
                    _portable_name(part)
                    original='/'.join(parts[:i+1])
                    key=unicodedata.normalize('NFC',original).casefold()
                    if spellings.setdefault(key,original)!=original:
                        raise ValidationError('Ambiguous deliverable archive path')
                    if len(spellings)>MAX_ENTRIES+1:
                        raise ValidationError('Archive path entry limit exceeded')
                if key in seen:
                    raise ValidationError('Duplicate deliverable archive entry')
                seen.add(key)
                mode=stat.S_IFMT((entry.external_attr>>16)&0xffff)
                kind='directory' if entry.is_dir() else 'file'
                if mode not in (0,stat.S_IFDIR if entry.is_dir() else stat.S_IFREG):
                    raise ValidationError('Deliverable archive links and special files are forbidden')
                if len(parts)==1:
                    root_kind=kind
                budget['entries']+=1
                if budget['entries']>MAX_ENTRIES:
                    raise ValidationError('Deliverable entry limit exceeded')
                target=staging.joinpath(*parts)
                if entry.is_dir():
                    if entry.file_size!=0:raise ValidationError('Invalid directory entry')
                    target.mkdir(parents=True,exist_ok=True)
                    continue
                budget['bytes']+=entry.file_size
                if budget['bytes']>MAX_BYTES or entry.file_size<0:
                    raise ValidationError('Deliverable byte limit exceeded')
                target.parent.mkdir(parents=True,exist_ok=True)
                with source.open(entry) as src,target.open('xb') as dst:
                    remaining=entry.file_size
                    while remaining:
                        chunk=src.read(min(65536,remaining))
                        if not chunk:raise ValidationError('Truncated deliverable snapshot')
                        dst.write(chunk)
                        remaining-=len(chunk)
                    if src.read(1):raise ValidationError('Invalid deliverable snapshot size')
    except (BadZipFile,OSError,UnicodeError,RuntimeError,NotImplementedError) as exc:
        raise ValidationError('Invalid deliverable snapshot archive') from exc
    if not root_kind or not root.exists() or (root_kind=='directory')!=root.is_dir():
        raise ValidationError('Deliverable snapshot has no explicit expected root')
    return root


def _bounded_stream(response, maximum, deadline, sink):
    if response.headers.get('content-encoding','identity').lower()!='identity':
        raise ValidationError('Compressed transport not supported')
    size=0
    for chunk in response.iter_raw():
        size+=len(chunk)
        if size>maximum or time.monotonic()>deadline:
            raise ValidationError('Deliverable download byte/time limit exceeded')
        sink(chunk)
    return size


def capture_editor_deliverables(client_factory, port, targets, staging):
    """Only existing editor endpoints and server-validated relative paths."""
    if not isinstance(targets,list) or not 1<=len(targets)<=MAX_TARGETS:
        raise ValidationError('Invalid deliverable collection targets')
    files,records=[],[]
    budget={'bytes':0,'entries':0}
    wire_budget=MAX_BYTES+16*1024*1024
    deadline=time.monotonic()+120
    base=f'http://127.0.0.1:{port}'
    try:
        with client_factory(trust_env=False,follow_redirects=False,timeout=30) as client:
            for index,item in enumerate(targets):
                if not isinstance(item,dict) or set(item)!= {'path','required'} or type(item['required']) is not bool:
                    raise ValidationError('Invalid deliverable collection target')
                path=path_reference(item['path'])
                record={**item,'status':'collected'}
                with client.stream('POST',base+'/api/download-ticket',
                        json={'path':path,'archive':True},headers={
                        'X-GHDE-Editor':'workspace-v1','Accept-Encoding':'identity'}) as response:
                    if response.status_code==404:
                        if item['required']:raise ValidationError('Required deliverable missing: '+path)
                        records.append({**record,'status':'missing_optional'})
                        continue
                    if response.status_code!=200:
                        raise ValidationError(f'Deliverable unavailable ({response.status_code}): {path}')
                    raw=bytearray()
                    _bounded_stream(response,8192,deadline,raw.extend)
                value=json.loads(raw)
                ticket=value.get('url') if isinstance(value,dict) else None
                if not isinstance(ticket,str) or not re.fullmatch(r'/api/download\?ticket=[a-f0-9]{64}',ticket):
                    raise ValidationError('Invalid editor download ticket')
                stage=staging/str(index)
                stage.mkdir()
                archive=stage/'snapshot.zip'
                with client.stream('GET',base+ticket,headers={'Accept-Encoding':'identity'}) as response:
                    if response.status_code!=200:
                        raise ValidationError(f'Deliverable download failed ({response.status_code}): {path}')
                    with archive.open('xb') as out:
                        wire_budget-=_bounded_stream(response,wire_budget,deadline,out.write)
                extracted=stage/'data'
                extracted.mkdir()
                files.append(unpack_editor_snapshot(archive,extracted,path.split('/')[-1],budget))
                archive.unlink()
                records.append(record)
    except (httpx.HTTPError,ValueError,UnicodeError) as exc:
        if isinstance(exc,ValidationError):raise
        raise ValidationError('Could not retrieve deliverables from the owned workstation editor') from exc
    if not files:
        raise ValidationError('No deliverable files available; all optional targets are absent')
    return Capture(files,{'deliverables':records,'source_bytes':budget['bytes'],'entry_count':budget['entries']})
