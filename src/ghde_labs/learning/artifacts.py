"""Local immutable artifact blobs. Directory inputs are archived, never extracted.

Only trusted local administrators may select input paths in Sprint 05.1.
Untrusted remote uploads/containers will need their own staging adapter.
"""
import hashlib
import mimetypes
import os
import re
import stat
import tempfile
import unicodedata
import zipfile
from pathlib import Path
from uuid import UUID

from ..validation import ValidationError
from .models import StoredArtifact

CHUNK = 1024 * 1024


def _portable_name(name):
    if (not name or name in ('.', '..') or name[-1] in ' .' or len(name.encode('utf-8')) > 255
            or any(ord(c) < 32 or c in '<>:"/\\|?*' for c in name)
            or re.fullmatch(r'(?i:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])', name.split('.')[0])):
        raise ValidationError(f'Unsafe/non-portable artifact name: {name!r}')
    return name


def _mode(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0):
        raise ValidationError('Symbolic links and reparse points are not supported')
    if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
        raise ValidationError('Only regular files and directories are supported')
    return info


def _open_file(path):
    info = _mode(path)
    if not stat.S_ISREG(info.st_mode):
        raise ValidationError('Expected regular file')
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
    try:
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode) or (info.st_dev, info.st_ino) != (opened.st_dev, opened.st_ino):
            raise ValidationError('Artifact changed while opening')
        return os.fdopen(fd, 'rb')
    except BaseException:
        os.close(fd)
        raise


class FilesystemArtifactStore:
    def __init__(self, root: Path, *, max_bytes=100*1024*1024, max_entries=10000):
        self.root = Path(root).resolve()
        if max_bytes <= 0 or max_entries <= 0:
            raise ValueError('Artifact limits must be positive')
        self.max_bytes = max_bytes
        self.max_entries = max_entries

    def _blob(self, artifact_id):
        try:
            key = UUID(artifact_id)
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValidationError('Invalid artifact ID') from exc
        if str(key) != artifact_id:
            raise ValidationError('Invalid artifact ID')
        return self.root / (key.hex + '.blob')

    def _copy(self, source, target, total):
        with _open_file(source) as stream:
            while chunk := stream.read(CHUNK):
                total += len(chunk)
                if total > self.max_bytes:
                    raise ValidationError('Artifact exceeds configured byte limit')
                target.write(chunk)
        return total

    def _archive(self, source, target):
        total, count = 0, 0
        with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
            stack = [(source, '', 0)]
            while stack:
                current, prefix, depth = stack.pop()
                if depth > 64:
                    raise ValidationError('Artifact directory nesting limit exceeded')
                if not stat.S_ISDIR(_mode(current).st_mode):
                    raise ValidationError('Artifact directory changed during collection')
                names = set()
                # Do not materialize an arbitrarily large listing in memory.
                with os.scandir(current) as children:
                    for entry in children:
                        name = _portable_name(entry.name)
                        folded = unicodedata.normalize('NFC', name).casefold()
                        if folded in names:
                            raise ValidationError('Case/Unicode-colliding artifact paths')
                        names.add(folded)
                        count += 1
                        if count > self.max_entries:
                            raise ValidationError('Artifact exceeds configured entry limit')
                        path = Path(entry.path)
                        relative = prefix + name
                        info = _mode(path)
                        if stat.S_ISDIR(info.st_mode):
                            archive.writestr(relative + '/', b'')
                            stack.append((path, relative + '/', depth + 1))
                        else:
                            with archive.open(relative, 'w') as stream:
                                total = self._copy(path, stream, total)
        return total, count

    def put_path(self, source: Path, artifact_id: str) -> StoredArtifact:
        source = Path(source).absolute()
        name = _portable_name(source.name)
        info = _mode(source)
        directory = stat.S_ISDIR(info.st_mode)
        if directory and self.root.is_relative_to(source.resolve()):
            raise ValidationError('Cannot collect a directory containing the artifact store')
        if source.resolve().is_relative_to(self.root):
            raise ValidationError('Cannot collect from the artifact store itself')
        self.root.mkdir(parents=True, exist_ok=True)
        blob = self._blob(artifact_id)
        if blob.exists():
            raise ValidationError('Artifact ID already exists')
        fd, tmp_name = tempfile.mkstemp(prefix='.incoming-', dir=self.root)
        os.close(fd)
        tmp = Path(tmp_name)
        try:
            if directory:
                source_bytes, entries = self._archive(source, tmp)
                media_type, kind = 'application/zip', 'directory'
            else:
                with tmp.open('wb') as out:
                    source_bytes = self._copy(source, out, 0)
                entries = 1
                media_type = mimetypes.guess_type(name)[0] or 'application/octet-stream'
                kind = 'file'
            size = tmp.stat().st_size
            # Bound archive overhead separately from original content size.
            if size > self.max_bytes + self.max_entries * 1024:
                raise ValidationError('Stored artifact exceeds configured size limit')
            digest = hashlib.sha256()
            with tmp.open('rb') as stream:
                while chunk := stream.read(CHUNK):
                    digest.update(chunk)
            os.replace(tmp, blob)
            return StoredArtifact(artifact_id, name, kind, media_type, digest.hexdigest(), size, source_bytes, entries)
        finally:
            tmp.unlink(missing_ok=True)

    def discard(self, artifact_id):
        self._blob(artifact_id).unlink(missing_ok=True)

    def export(self, artifact, destination):
        destination = Path(destination).absolute()
        if destination.resolve().is_relative_to(self.root):
            raise ValidationError('Cannot export into the artifact store')
        blob = self._blob(artifact.id)
        if destination.exists() or destination.is_symlink():
            raise ValidationError('Export destination already exists')
        # Exclusive destination; delete partial output if verification fails.
        digest, size = hashlib.sha256(), 0
        with _open_file(blob) as source:
            out = destination.open('xb')
            try:
                with out:
                    while chunk := source.read(CHUNK):
                        size += len(chunk)
                        if size > artifact.size_bytes:
                            raise ValidationError('Artifact integrity check failed')
                        digest.update(chunk)
                        out.write(chunk)
                if size != artifact.size_bytes or digest.hexdigest() != artifact.sha256:
                    raise ValidationError('Artifact integrity check failed')
            except BaseException:
                destination.unlink(missing_ok=True)
                raise
