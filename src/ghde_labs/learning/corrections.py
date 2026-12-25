"""Trainer-controlled publication of reference corrections into participant labs.

Reference files may be supplied from the legacy lab directory or a private
server-managed upload. Both sources use the same audited release operation.
"""
from __future__ import annotations

import hashlib
import os
import stat
import unicodedata
from pathlib import Path
from uuid import uuid4

from ..models import SessionState
from ..validation import ValidationError
from .artifacts import _portable_name

TARGET_PATH = '/opt/correction'
MAX_FILES = 200
MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_TOTAL_BYTES = 100 * 1024 * 1024


def _hash_regular_file(path: Path) -> tuple[str, int]:
    """Hash a regular file without following symlinks or Windows reparse points."""
    try:
        before = path.lstat()
        if (stat.S_ISLNK(before.st_mode)
                or getattr(before, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)
                or not stat.S_ISREG(before.st_mode)):
            raise ValidationError('Correction entries must be regular files; links and special files are refused')
        fd = os.open(path, os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
        digest, size = hashlib.sha256(), 0
        with os.fdopen(fd, 'rb') as stream:
            opened = os.fstat(stream.fileno())
            if not stat.S_ISREG(opened.st_mode) or (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino):
                raise ValidationError('Correction file changed while opening')
            while chunk := stream.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_FILE_BYTES:
                    raise ValidationError('A correction file exceeds the 50 MiB limit')
                digest.update(chunk)
        after = path.lstat()
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
                after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
            raise ValidationError('Correction file changed while being inspected')
        return digest.hexdigest(), size
    except ValidationError:
        raise
    except OSError as exc:
        raise ValidationError('Cannot safely read correction file') from exc


class CorrectionReleaseEngine:
    def __init__(self, root: Path, sessions, catalog: dict, repository, runtime):
        self.root = Path(root).resolve()
        self.sessions, self.catalog = sessions, catalog
        self.repository, self.runtime = repository, runtime

    def _correction_root(self, lab_id: str, *, allow_missing=False) -> Path | None:
        lab = self.catalog.get(lab_id)
        if lab is None:
            raise ValidationError(f'Unknown lab: {lab_id}')
        lab_root = (self.root / 'labs' / lab_id).resolve()
        source = self.root / 'labs' / lab_id / 'correction'
        try:
            root_info = source.lstat()
            if (stat.S_ISLNK(root_info.st_mode)
                    or getattr(root_info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)):
                raise ValidationError('Correction directory cannot be a symbolic link or reparse point')
            resolved = source.resolve(strict=True)
        except FileNotFoundError as exc:
            if allow_missing:
                return None
            raise ValidationError(f'Correction directory missing for {lab_id}: create labs/{lab_id}/correction') from exc
        except OSError as exc:
            raise ValidationError(f'Correction directory missing for {lab_id}: create labs/{lab_id}/correction') from exc
        if not resolved.is_relative_to(lab_root) or not resolved.is_dir():
            raise ValidationError('Correction directory must be a real directory inside its lab')
        return resolved

    def list_corrections(self, lab_id: str) -> dict:
        root = self._correction_root(lab_id, allow_missing=True)
        if root is None:
            return {'lab_id': lab_id, 'source': f'labs/{lab_id}/correction', 'target': TARGET_PATH,
                    'files': [], 'file_count': 0, 'total_bytes': 0}
        files, total = [], 0
        seen = set()
        try:
            entries = sorted(os.scandir(root), key=lambda entry: entry.name.casefold())
            for entry in entries:
                if entry.name == '.gitkeep':
                    continue
                name = _portable_name(entry.name)
                folded = unicodedata.normalize('NFC', name).casefold()
                if folded in seen:
                    raise ValidationError('Case/Unicode-colliding correction filenames')
                seen.add(folded)
                path = Path(entry.path)
                if entry.is_dir(follow_symlinks=False):
                    raise ValidationError('Correction directory is flat: nested directories are not supported')
                if entry.is_symlink():
                    raise ValidationError('Correction symbolic links are not allowed')
                digest, size = _hash_regular_file(path)
                total += size
                if total > MAX_TOTAL_BYTES:
                    raise ValidationError('Correction files exceed the 100 MiB total limit')
                files.append({'name': name, 'size_bytes': size, 'sha256': digest})
                if len(files) > MAX_FILES:
                    raise ValidationError('Correction directory exceeds the 200-file limit')
        except OSError as exc:
            raise ValidationError('Cannot enumerate correction directory') from exc
        return {'lab_id': lab_id, 'source': f'labs/{lab_id}/correction', 'target': TARGET_PATH,
                'files': files, 'file_count': len(files), 'total_bytes': total}

    def release(self, *, session_id=None, group_id=None, lab_id=None, files=None, released_by='trainer_local',
                target_session_ids=None, expected_hashes=None, _upload=None):
        if (session_id is None) == (group_id is None):
            raise ValidationError('Select exactly one target: --session-id or --group-id')
        if group_id is not None and not lab_id:
            raise ValidationError('Group correction release requires --lab-id')
        if target_session_ids is not None:
            if (group_id is None or not isinstance(target_session_ids, (list, tuple))
                    or not target_session_ids or len(target_session_ids) > 100
                    or any(not isinstance(sid, str) for sid in target_session_ids)
                    or len(set(target_session_ids)) != len(target_session_ids)):
                raise ValidationError('Invalid explicit correction target set')
        if not isinstance(released_by, str) or not released_by.strip() or len(released_by.strip()) > 160:
            raise ValidationError('released_by must contain 1–160 characters')
        released_by = released_by.strip()

        if session_id is not None:
            targets = [self.sessions.get_session(session_id)]
            if lab_id is not None and targets[0].lab_id != lab_id:
                raise ValidationError('Session does not belong to the requested lab')
            lab_id = targets[0].lab_id
        else:
            targets = [s for s in self.sessions.list_sessions() if s.group_id == group_id and s.lab_id == lab_id]
            if not targets:
                raise ValidationError(f'No sessions found for group {group_id} and lab {lab_id}')

        upload_root = None
        if _upload is not None:
            # The HTTP upload reader stages only regular files with server-generated
            # names. Never accept source paths supplied by the browser.
            upload_root, selected = _upload
            upload_root = Path(upload_root).resolve(strict=True)
            if not 1 <= len(selected) <= 20:
                raise ValidationError('Select between 1 and 20 documents')
            total = 0
            seen = set()
            for index, item in enumerate(selected):
                name = _portable_name(item['name'])
                folded = unicodedata.normalize('NFC', name).casefold()
                path = Path(item['path'])
                if folded in seen or path.parent.resolve(strict=True) != upload_root or path.name != f'payload-{index:02d}':
                    raise ValidationError('Invalid staged correction source')
                seen.add(folded)
                digest, size = _hash_regular_file(path)
                if digest != item['sha256'] or size != item['size_bytes']:
                    raise ValidationError('Correction upload changed before publication')
                total += size
            if total > MAX_TOTAL_BYTES:
                raise ValidationError('Correction files exceed the 100 MiB total limit')
        else:
            available = self.list_corrections(lab_id)['files']
            by_name = {item['name']: item for item in available}
            if files is None:
                selected_names = [item['name'] for item in available]
            else:
                if not isinstance(files, (list, tuple)) or not files:
                    raise ValidationError('Select at least one correction file')
                if any(not isinstance(name, str) for name in files):
                    raise ValidationError('Correction filenames must be strings')
                if len(set(files)) != len(files):
                    raise ValidationError('Duplicate correction filename selected')
                selected_names = list(files)
                unknown = [name for name in selected_names if name not in by_name]
                if unknown:
                    raise ValidationError(f'Unknown correction file(s): {", ".join(map(str, unknown))}')
            if expected_hashes is not None:
                if (not isinstance(expected_hashes, dict)
                        or expected_hashes != {name: by_name[name]['sha256'] for name in selected_names}):
                    raise ValidationError('Correction files changed; refresh and confirm again')
            if not selected_names:
                raise ValidationError(f'No correction files are available for {lab_id}')
            selected = []
            source_root = self._correction_root(lab_id)
            for name in selected_names:
                _portable_name(name)
                item = by_name[name]
                selected.append({**item, 'path': str(source_root / name)})

        batch_id = str(uuid4())
        target_results = []
        with self.sessions.operation_lock():
            # Refresh the target identities and states after acquiring the same
            # lock used by lifecycle operations; never publish to a stale session state.
            if session_id is not None:
                targets = [self.sessions.get_session(session_id)]
            else:
                targets = [s for s in self.sessions.list_sessions()
                           if s.group_id == group_id and s.lab_id == lab_id]
                if not targets:
                    raise ValidationError(f'No sessions found for group {group_id} and lab {lab_id}')
            if target_session_ids is not None:
                by_id = {session.id: session for session in targets}
                if not set(target_session_ids).issubset(by_id):
                    raise ValidationError('Correction targets changed or belong to another group/lab')
                targets = [by_id[sid] for sid in target_session_ids]
            for session in targets:
                planned = [
                    {'name': item['name'], 'size_bytes': item['size_bytes'],
                     'sha256': item['sha256'], 'status': 'pending'}
                    for item in selected
                ]
                pending = self.repository.record_correction_release(
                    session.id, batch_id, TARGET_PATH, released_by, 'pending', planned, None)
                error = None
                if session.backend != 'docker':
                    status, published = 'failed', []
                    error = 'Correction release adapter is available only for Docker sessions'
                elif session.state not in (SessionState.RUNNING, SessionState.STOPPED):
                    status, published = 'failed', []
                    error = 'Correction release requires a RUNNING or STOPPED provisioned session'
                else:
                    try:
                        if upload_root is not None:
                            result = self.runtime.publish_corrections(session, selected, target_path=TARGET_PATH,
                                                                      upload_root=upload_root)
                        else:
                            result = self.runtime.publish_corrections(session, selected, target_path=TARGET_PATH)
                        status = result['status']
                        published = result['files']
                        error = result.get('error')
                    except (ValidationError, OSError) as exc:
                        status, published, error = 'failed', [], str(exc)[:1000]
                record = self.repository.complete_correction_release(
                    pending['id'], status, published, error)
                target_results.append({
                    'session_id': session.id, 'group_id': session.group_id,
                    'participant_id': session.participant_id, 'lab_id': session.lab_id,
                    'status': status, 'release_id': record['id'], 'files': published, 'error': error,
                })

        statuses = [item['status'] for item in target_results]
        if statuses and all(status == 'published' for status in statuses):
            overall = 'published'
        elif any(status in ('published', 'partial') for status in statuses):
            overall = 'partial'
        else:
            overall = 'failed'
        return {'batch_id': batch_id, 'status': overall, 'released_by': released_by,
                'target_path': TARGET_PATH, 'targets': target_results}

    def release_uploaded(self, data, files, stage):
        if data.get('confirmed') is not True:
            raise ValidationError('Explicit correction disclosure confirmation required')
        return self.release(group_id=data['group_id'], lab_id=data['lab_id'],
                            target_session_ids=data['session_ids'], released_by='trainer_dashboard',
                            _upload=(stage, files))

    def history(self, *, session_id=None, group_id=None, lab_id=None, limit=500):
        return self.repository.list_correction_releases(
            session_id=session_id, group_id=group_id, lab_id=lab_id, limit=limit)
