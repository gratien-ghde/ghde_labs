"""Small non-root, same-workstation UTF-8 editor. No host mounts or shell API.

Run behind the GHDE session-scoped gateway. The container's published port is
host-loopback only. Direct loopback access is for the local administrator.
"""
import ctypes
import errno
import hashlib
import json
import os
import re
import stat
import sys
import struct
import shutil
import tempfile
import time
import zipfile
import threading
import unicodedata
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit
from uuid import uuid4

MAX_TEXT = 1024 * 1024
MAX_BODY = 6 * MAX_TEXT + 8192
MAX_ENTRIES = 2000
MAX_UPLOAD = 12 * 1024 * 1024  # below the existing gateway's 16 MiB request cap
MAX_TRANSFER = 100 * 1024 * 1024
MAX_TREE = 10000
MAX_ARCHIVE = MAX_TRANSFER + 16 * 1024 * 1024
RESOURCE_ROOT = Path("/opt/ressources")
CORRECTION_ROOT = Path("/opt/correction")
CHUNK = 64 * 1024
STANDARD_DIRS = {'exercises', 'projects', 'exchange', 'livrable'}
ARCHIVE_API_VERSION = 2

ROOT = Path('/home/student/workspace')
STATIC = Path(__file__).parent / 'static'
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK


class EditorError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def name_ok(name):
    if (not isinstance(name, str) or not name or name in ('.','..')
            or name.startswith('.ghde-editor-') or name[-1] in ' .'
            or len(name.encode('utf-8')) > 255
            or any(ord(c) < 32 or ord(c) == 127 or c in '<>:"/\\|?*' for c in name)
            or re.fullmatch(r'(?i:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])', name.split('.')[0])):
        raise EditorError(400, 'Nom de fichier non autorisé ou non portable.')
    return name


def parts(path, *, allow_root=False):
    if not isinstance(path, str) or len(path) > 4096 or (not path and not allow_root):
        raise EditorError(400, 'Chemin relatif invalide.')
    if not path:
        return []
    p = path.split('/')
    if len(p) > 64:
        raise EditorError(400, 'Chemin trop profond.')
    return [name_ok(n) for n in p]


def bounded_zip_layout(path, limit):
    """Only single-disk, bounded, standard ZIPs; count real central entries first."""
    with open(path,'rb') as stream:
        stream.seek(0,2)
        length=stream.tell()
        stream.seek(max(0,length-65557))
        tail=stream.read()
        index=tail.rfind(b"PK\x05\x06")
        if index<0 or len(tail)-index<22:
            raise EditorError(400,'Structure ZIP invalide ou limite dépassée.')
        end=length-len(tail)+index
        _,disk,start_disk,on_disk,count,size,offset,comment=struct.unpack_from('<4s4H2IH',tail,index)
        if (disk or start_disk or on_disk!=count or not 1<=count<=limit or
                offset+size!=end or index+22+comment!=len(tail)):
            raise EditorError(400,'Structure ZIP invalide ou limite dépassée.')
        stream.seek(offset)
        for _ in range(count):
            header=stream.read(46)
            if len(header)!=46 or header[:4]!=b"PK\x01\x02":
                raise EditorError(400,'Structure ZIP invalide ou limite dépassée.')
            flags,method=struct.unpack_from('<2H',header,8)
            if flags&1 or method not in (0,8):
                raise EditorError(400,'Compression ZIP non autorisée.')
            name,extra,comment=struct.unpack_from('<3H',header,28)
            if stream.tell()+name+extra+comment>end:
                raise EditorError(400,'Structure ZIP invalide ou limite dépassée.')
            stream.seek(name+extra+comment,1)
        if stream.tell()!=end:
            raise EditorError(400,'Structure ZIP invalide ou limite dépassée.')


class Workspace:
    def __init__(self, root=ROOT, *, archive_root="workspace", staging_dir=None):
        self.root = Path(root).absolute()
        self.archive_root = name_ok(archive_root)
        self.staging_dir = Path(staging_dir) if staging_dir is not None else self.root.parent
        self.lock = threading.RLock()
        self.tickets = {}
        self.uploads = {}

    @contextmanager
    def directory(self, components):
        # Walk the absolute root and each relative component without following
        # symlinks. Descendant names never become arbitrary OS paths.
        fd = os.open('/', DIR_FLAGS)
        try:
            for n in (*self.root.parts[1:], *components):
                child = os.open(n, DIR_FLAGS, dir_fd=fd)
                os.close(fd)
                fd = child
            yield fd
        finally:
            os.close(fd)

    @staticmethod
    def key(name):
        return unicodedata.normalize('NFC', name).casefold()

    def entries(self, path):
        items, skipped = [], 0
        with self.directory(parts(path, allow_root=True)) as fd, os.scandir(fd) as entries:
            for index, entry in enumerate(entries):
                if index >= MAX_ENTRIES:
                    raise EditorError(413, 'Plus de 2000 entrées dans ce dossier. Organisez les fichiers dans des sous-dossiers.')
                try:
                    name_ok(entry.name)
                    info = entry.stat(follow_symlinks=False)
                except (EditorError, OSError, UnicodeError):
                    skipped += 1
                    continue
                if stat.S_ISDIR(info.st_mode):
                    items.append({'name':entry.name, 'kind':'directory'})
                elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                    items.append({'name':entry.name, 'kind':'file', 'size':info.st_size})
                else:
                    skipped += 1
        items.sort(key=lambda i: (i['kind'] != 'directory', self.key(i['name']), i['name']))
        return {'path':path, 'entries':items, 'skipped':skipped}

    @staticmethod
    def read_at(fd, name):
        f = os.open(name, FILE_FLAGS, dir_fd=fd)
        with os.fdopen(f, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise EditorError(403, 'Seuls les fichiers ordinaires sans liens sont éditables.')
            if info.st_size > MAX_TEXT:
                raise EditorError(413, 'Fichier trop volumineux (limite : 1 Mio). Utilisez le terminal.')
            data = stream.read(MAX_TEXT + 1)
        if len(data) > MAX_TEXT:
            raise EditorError(413, 'Fichier trop volumineux (limite : 1 Mio). Utilisez le terminal.')
        try:
            text = data.decode('utf-8')
        except UnicodeDecodeError as exc:
            raise EditorError(415, 'Ce fichier n’est pas un texte UTF-8. Utilisez le terminal.') from exc
        if '\x00' in text:
            raise EditorError(415, 'Fichier binaire non éditable.')
        return text, hashlib.sha256(data).hexdigest(), info

    def read(self, path):
        p = parts(path)
        with self.directory(p[:-1]) as fd:
            text, revision, info = self.read_at(fd,p[-1])
        return {'path':path,'content':text,'revision':revision,
                'writable':info.st_uid == os.geteuid() and bool(info.st_mode & stat.S_IWUSR)}

    def create(self, path, kind):
        if kind not in ('file','directory'):
            raise EditorError(400, 'Type de création invalide.')
        p = parts(path)
        with self.lock, self.directory(p[:-1]) as fd:
            with os.scandir(fd) as entries:
                for index, e in enumerate(entries):
                    if index >= MAX_ENTRIES:
                        raise EditorError(413, 'Trop de fichiers dans ce dossier.')
                    if self.key(e.name) == self.key(p[-1]):
                        raise EditorError(409, 'Ce nom existe déjà. Aucun fichier n’a été remplacé.')
            if kind == 'directory':
                os.mkdir(p[-1], 0o755, dir_fd=fd)
            else:
                os.close(os.open(p[-1],os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o644,dir_fd=fd))
        return {'path':path,'kind':kind}

    def save(self, path, content, revision):
        p = parts(path)
        if not isinstance(content,str) or '\x00' in content:
            raise EditorError(400, 'Contenu texte invalide.')
        if not isinstance(revision,str) or not re.fullmatch(r'[a-f0-9]{64}',revision):
            raise EditorError(400, 'Révision manquante. Ouvrez d’abord le fichier.')
        data = content.encode('utf-8')
        if len(data) > MAX_TEXT:
            raise EditorError(413, 'Le fichier dépasse 1 Mio.')
        with self.lock, self.directory(p[:-1]) as fd:
            _, current, info = self.read_at(fd,p[-1])
            if info.st_uid != os.geteuid() or not (info.st_mode & stat.S_IWUSR):
                raise EditorError(403, 'Ce fichier est en lecture seule.')
            if current != revision:
                raise EditorError(409, 'Le fichier a changé depuis son ouverture. Copiez votre texte, puis rechargez-le.')
            temp = '.ghde-editor-'+uuid4().hex+'.tmp'
            f = os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
            try:
                with os.fdopen(f,'wb') as out:
                    os.fchmod(out.fileno(),info.st_mode & 0o777)
                    out.write(data)
                    out.flush()
                    os.fsync(out.fileno())
                # Optimistic re-check against concurrent terminal edits; the
                # final replace is atomic, not an OS-wide compare-and-swap.
                _, again, latest = self.read_at(fd,p[-1])
                if again != revision or (latest.st_dev,latest.st_ino) != (info.st_dev,info.st_ino):
                    raise EditorError(409, 'Le fichier a changé. Rechargez avant de sauvegarder.')
                os.replace(temp,p[-1],src_dir_fd=fd,dst_dir_fd=fd)
            finally:
                try: os.unlink(temp,dir_fd=fd)
                except FileNotFoundError: pass
        return {'path':path,'revision':hashlib.sha256(data).hexdigest(),'size':len(data)}


    def absent(self, fd, name, ignore=None):
        with os.scandir(fd) as entries:
            for index, entry in enumerate(entries):
                if index >= MAX_ENTRIES:
                    raise EditorError(413, 'Trop de fichiers dans ce dossier.')
                if entry.name != ignore and self.key(entry.name) == self.key(name):
                    raise EditorError(409, 'Ce nom existe déjà. Aucun élément remplacé.')

    @staticmethod
    def movable(p):
        if len(p) == 1 and p[0] in STANDARD_DIRS:
            raise EditorError(403, 'Les dossiers pédagogiques standards ne peuvent pas être déplacés, renommés ou supprimés.')

    @staticmethod
    def checked(fd, name):
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
        if not (stat.S_ISDIR(info.st_mode) or
                (stat.S_ISREG(info.st_mode) and info.st_nlink == 1)):
            raise EditorError(403, 'Liens et fichiers spéciaux interdits.')
        return info

    @staticmethod
    @contextmanager
    def opened(fd, name, info):
        flags = DIR_FLAGS if stat.S_ISDIR(info.st_mode) else FILE_FLAGS
        child = os.open(name, flags, dir_fd=fd)
        try:
            actual = os.fstat(child)
            if ((actual.st_dev, actual.st_ino, stat.S_IFMT(actual.st_mode)) !=
                    (info.st_dev, info.st_ino, stat.S_IFMT(info.st_mode)) or
                    (stat.S_ISREG(actual.st_mode) and actual.st_nlink != 1)):
                raise EditorError(409, 'Élément modifié pendant le transfert.')
            yield child
        finally:
            os.close(child)

    @staticmethod
    def rename_noreplace(src_fd, src, dst_fd, dst):
        # Linux/glibc: no ordinary rename fallback, since that could overwrite.
        libc = ctypes.CDLL(None, use_errno=True)
        rename = getattr(libc, 'renameat2', None)
        if rename is None:
            raise EditorError(503, 'Renommage sécurisé non disponible sur ce système.')
        rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        rename.restype = ctypes.c_int
        if rename(src_fd, os.fsencode(src), dst_fd, os.fsencode(dst), 1):
            code = ctypes.get_errno()
            raise OSError(code, os.strerror(code))

    def tree(self, fd, name, relative, budget, directory, file, *, depth=0):
        """Descriptor-relative, bounded traversal; visitors never receive an arbitrary host path."""
        if depth > 64:
            raise EditorError(413, 'Dossier trop profond.')
        budget[0] += 1
        if budget[0] > MAX_TREE:
            raise EditorError(413, 'Trop d’éléments (limite : 10 000).')
        info = self.checked(fd, name)
        with self.opened(fd, name, info) as child:
            if stat.S_ISDIR(info.st_mode):
                directory(relative, info)
                seen = set()
                with os.scandir(child) as entries:
                    for entry in entries:
                        name_ok(entry.name)
                        key = self.key(entry.name)
                        if key in seen:
                            raise EditorError(409, 'Noms incompatibles avec Windows dans ce dossier.')
                        seen.add(key)
                        self.tree(child, entry.name, relative + (entry.name,), budget, directory, file, depth=depth+1)
            else:
                budget[1] += info.st_size
                if budget[1] > MAX_TRANSFER:
                    raise EditorError(413, 'Sélection supérieure à 100 Mio.')
                file(relative, info, child)

    @staticmethod
    def copy_bytes(fd, output, size):
        # Copy exactly the observed length, checking growth and truncation.
        remaining = size
        while remaining:
            data = os.read(fd, min(CHUNK, remaining))
            if not data:
                raise EditorError(409, 'Fichier modifié pendant le transfert.')
            output.write(data)
            remaining -= len(data)
        if os.read(fd, 1):
            raise EditorError(409, 'Fichier modifié pendant le transfert.')
        if os.fstat(fd).st_nlink != 1:
            raise EditorError(409, 'Fichier modifié pendant le transfert.')

    def validate_tree(self, fd, name, prefix=()):
        def validate(rel, *_):
            parts('/'.join((*prefix,*rel)))
        self.tree(fd, name, (name,), [0,0], validate, validate)

    def transfer(self, source, destination, operation):
        src, dst = parts(source), parts(destination)
        if operation not in ('move', 'copy'):
            raise EditorError(400, 'Opération non autorisée.')
        if operation == 'move':
            self.movable(src)
        if src == dst or dst[:len(src)] == src:
            raise EditorError(409, 'Destination identique ou située dans le dossier source.')
        with self.lock, self.directory(src[:-1]) as sfd, self.directory(dst[:-1]) as dfd:
            same_parent = os.path.samestat(os.fstat(sfd), os.fstat(dfd))
            ignore = src[-1] if same_parent and operation == 'move' else None
            self.absent(dfd, dst[-1], ignore)
            if operation == 'move':
                # Validate destination spelling and length, including descendants.
                def check_destination(rel, *_):
                    parts('/'.join((*src,*rel[1:])))
                    parts('/'.join((*dst,*rel[1:])))
                self.tree(sfd, src[-1], (src[-1],), [0,0], check_destination, check_destination)
                self.rename_noreplace(sfd, src[-1], dfd, dst[-1])
            else:
                # Stage outside workspace (not visible to artifact collection).
                with tempfile.TemporaryDirectory(prefix='.ghde-editor-', dir=self.root.parent) as temp:
                    staging = Path(temp)
                    def mkdir(rel, info):
                        parts('/'.join((*dst,*rel[1:])))
                        (staging.joinpath(*rel)).mkdir(mode=0o755)
                    def copy(rel, info, fd):
                        parts('/'.join((*dst,*rel[1:])))
                        with staging.joinpath(*rel).open('xb') as out:
                            self.copy_bytes(fd, out, info.st_size)
                            os.fchmod(out.fileno(), 0o644 | (info.st_mode & 0o111))
                    self.tree(sfd, src[-1], ('payload',), [0,0], mkdir, copy)
                    tfd = os.open(temp, DIR_FLAGS)
                    try:
                        self.absent(dfd, dst[-1])
                        self.rename_noreplace(tfd, 'payload', dfd, dst[-1])
                    finally:
                        os.close(tfd)
        return {'source':source, 'path':destination, 'operation':operation}

    def delete(self, path):
        p = parts(path)
        self.movable(p)
        with self.lock, self.directory(p[:-1]) as fd:
            info = self.checked(fd, p[-1])
            self.validate_tree(fd, p[-1], p[:-1])
            if stat.S_ISDIR(info.st_mode):
                # Linux fd-based rmtree does not follow directory symlinks.
                if not shutil.rmtree.avoids_symlink_attacks:
                    raise EditorError(503, 'Suppression sécurisée indisponible.')
                shutil.rmtree(p[-1], dir_fd=fd)
            else:
                os.unlink(p[-1], dir_fd=fd)
        return {'path':path}

    def upload(self, path, stream, size):
        p = parts(path)
        if size > MAX_UPLOAD:
            raise EditorError(413, 'Fichier supérieur à 12 Mio.')
        with self.lock, self.directory(p[:-1]) as fd:
            self.absent(fd, p[-1])
            # Stage outside the collected workspace; publish atomically.
            with tempfile.TemporaryDirectory(prefix='.ghde-editor-', dir=self.root.parent) as temp:
                with (Path(temp)/'payload').open('xb') as output:
                    remaining = size
                    while remaining:
                        data = stream.read(min(CHUNK, remaining))
                        if not data:
                            raise EditorError(400, 'Transfert incomplet.')
                        output.write(data)
                        remaining -= len(data)
                tfd = os.open(temp, DIR_FLAGS)
                try:
                    self.absent(fd, p[-1])
                    self.rename_noreplace(tfd, 'payload', fd, p[-1])
                finally:
                    os.close(tfd)
        return {'path':path,'size':size}


    def prune_uploads(self):
        expired = [token for token, state in self.uploads.items() if state['expiry'] <= time.monotonic()]
        for token in expired:
            temp = self.uploads.pop(token)['temp']
            try:
                temp.cleanup()
            except OSError:
                # A participant may have altered their own staging directory
                # from the terminal. Do not stop the workstation accept loop.
                pass

    def upload_begin(self, path, size):
        p = parts(path)
        if type(size) is not int or not 0 <= size <= MAX_TRANSFER:
            raise EditorError(413, 'Fichier supérieur à 100 Mio ou taille invalide.')
        with self.lock, self.directory(p[:-1]) as fd:
            self.prune_uploads()
            self.absent(fd,p[-1])
            if len(self.uploads)>=4 or sum(s['size'] for s in self.uploads.values())+size>2*MAX_TRANSFER:
                raise EditorError(429, 'Trop de transferts en cours.')
            temp = tempfile.TemporaryDirectory(prefix='.ghde-editor-',dir=self.root.parent)
            try:
                (Path(temp.name)/'payload').touch(exist_ok=False)
                token = uuid4().hex+uuid4().hex
                self.uploads[token] = {'temp':temp,'path':path,'size':size,'offset':0,'expiry':time.monotonic()+300}
            except BaseException:
                temp.cleanup()
                raise
            return {'ticket':token}

    def upload_state(self, ticket):
        self.prune_uploads()
        if not isinstance(ticket,str) or ticket not in self.uploads:
            raise EditorError(404, 'Transfert expiré ou inexistant.')
        return self.uploads[ticket]

    def upload_chunk(self, ticket, offset, stream, size):
        with self.lock:
            state = self.upload_state(ticket)
            if offset != state['offset'] or not 0 < size <= MAX_UPLOAD or offset+size>state['size']:
                raise EditorError(409, 'Bloc hors séquence ou taille incorrecte.')
            tfd=os.open(state['temp'].name,DIR_FLAGS)
            try:
                payload_fd=os.open('payload',os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=tfd)
            finally:
                os.close(tfd)
            with os.fdopen(payload_fd,'r+b') as out:
                info=os.fstat(out.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_size!=offset:
                    raise EditorError(409,'Fichier temporaire modifié.')
                out.seek(offset)
                remaining=size
                try:
                    while remaining:
                        data=stream.read(min(CHUNK,remaining))
                        if not data:
                            raise EditorError(400,'Transfert incomplet.')
                        out.write(data)
                        remaining-=len(data)
                except BaseException:
                    out.truncate(offset)
                    raise
            state['offset']+=size
            state['expiry']=time.monotonic()+300
            return {'offset':state['offset']}

    def upload_finish(self, ticket):
        with self.lock:
            state=self.upload_state(ticket)
            if state['offset']!=state['size']:
                raise EditorError(409,'Transfert incomplet.')
            p=parts(state['path'])
            try:
                with self.directory(p[:-1]) as fd:
                    self.absent(fd,p[-1])
                    tfd=os.open(state['temp'].name,DIR_FLAGS)
                    try:
                        info=self.checked(tfd,'payload')
                        if not stat.S_ISREG(info.st_mode) or info.st_size!=state['size']:
                            raise EditorError(409,'Fichier temporaire modifié.')
                        self.rename_noreplace(tfd,'payload',fd,p[-1])
                    finally:
                        os.close(tfd)
                return {'path':state['path'],'size':state['size']}
            finally:
                self.uploads.pop(ticket)['temp'].cleanup()

    def upload_abort(self, ticket):
        with self.lock:
            self.upload_state(ticket)
            self.uploads.pop(ticket)['temp'].cleanup()
        return {'aborted':True}

    def download_ticket(self, path, archive):
        if not isinstance(archive, bool):
            raise EditorError(400, 'Format de téléchargement invalide.')
        p = parts(path, allow_root=archive)
        with self.lock:
            if p:
                with self.directory(p[:-1]) as fd:
                    info = self.checked(fd, p[-1])
                    archive = archive or stat.S_ISDIR(info.st_mode)
            filename = (p[-1] if p else self.archive_root) + ('.zip' if archive else '')
            now = time.monotonic()
            self.tickets = {k:v for k,v in self.tickets.items() if v[0] > now}
            if len(self.tickets) >= 128:
                self.tickets.pop(next(iter(self.tickets)))
            token = uuid4().hex + uuid4().hex
            self.tickets[token] = (now+300, path, archive, filename)
        return {'url':'/api/download?ticket='+token, 'filename':filename,
                'media':'application/zip' if archive else 'application/octet-stream'}

    def append_archive(self, archive, budget, components=()):
        """Write a bounded snapshot using the same safe traversal for every root.

        Explicit ZIP member names use a portable timestamp (1980), independent
        of the source mtime: corrections copied via TAR can have mtime zero.
        """
        def directory(rel, info):
            archive.writestr('/'.join(rel)+'/', b'')

        def file(rel, info, fd):
            with archive.open('/'.join(rel), 'w') as out:
                self.copy_bytes(fd, out, info.st_size)

        with self.lock:
            if components:
                with self.directory(components[:-1]) as fd:
                    self.tree(fd, components[-1], (components[-1],), budget, directory, file)
            else:
                archive.writestr(self.archive_root+'/', b'')
                with self.directory([]) as fd, os.scandir(fd) as entries:
                    seen = set()
                    for e in entries:
                        name_ok(e.name)
                        key = self.key(e.name)
                        if key in seen:
                            raise EditorError(409, 'Noms incompatibles avec Windows.')
                        seen.add(key)
                        self.tree(fd, e.name, (self.archive_root, e.name), budget, directory, file)

    @contextmanager
    def download(self, ticket):
        with self.lock:
            entry = self.tickets.get(ticket)
            if not entry or entry[0] <= time.monotonic():
                raise EditorError(404, 'Lien de téléchargement expiré. Sélectionnez de nouveau le fichier.')
            _, path, archive, filename = entry
            p = parts(path, allow_root=archive)
            # Stage a bounded snapshot before sending headers. It is not stored
            # in the participant workspace and never includes external resources.
            tmp = tempfile.TemporaryFile(dir=self.staging_dir)
            try:
                if archive:
                    with zipfile.ZipFile(tmp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=1) as z:
                        self.append_archive(z, [0, 0], p)
                else:
                    with self.directory(p[:-1]) as fd:
                        info = self.checked(fd,p[-1])
                        if not stat.S_ISREG(info.st_mode):
                            raise EditorError(400,'Sélectionnez un fichier.')
                        if info.st_size > MAX_TRANSFER:
                            raise EditorError(413,'Fichier supérieur à 100 Mio.')
                        with self.opened(fd,p[-1],info) as child:
                            self.copy_bytes(child,tmp,info.st_size)
                size = tmp.tell()
                tmp.seek(0)
            except BaseException:
                tmp.close()
                raise
        try:
            yield tmp, size, filename, 'application/zip' if archive else 'application/octet-stream'
        finally:
            tmp.close()

    def inventory(self):
        """Content-based revision, not a client-supplied path or file timestamp."""
        records = {}
        budget = [0, 0]
        def directory(rel, info):
            records['/'.join(rel)] = ('directory', 0, '')
        def file(rel, info, fd):
            digest = hashlib.sha256()
            class Sink:
                def write(self, data): digest.update(data)
            self.copy_bytes(fd, Sink(), info.st_size)
            records['/'.join(rel)] = ('file', info.st_size, digest.hexdigest())
        with self.directory([]) as fd, os.scandir(fd) as entries:
            root = os.fstat(fd)
            seen = set()
            for e in entries:
                name_ok(e.name)
                key = self.key(e.name)
                if key in seen:
                    raise EditorError(409, 'Noms non portables dans le workspace.')
                seen.add(key)
                self.tree(fd,e.name,(e.name,),budget,directory,file)
        revision = hashlib.sha256(json.dumps([root.st_dev,root.st_ino,sorted(records.items())],
                                  ensure_ascii=True,separators=(',',':')).encode()).hexdigest()
        return records, revision

    def stage_archive(self, archive, destination):
        """Normalize the two archive layouts, then validate and stage privately."""
        seen, spellings, records = set(), {}, {}
        total = 0
        try:
            bounded_zip_layout(archive,MAX_TREE+1)
            with zipfile.ZipFile(archive) as z:
                entries = z.infolist()
                if not 1 <= len(entries) <= MAX_TREE + 1:
                    raise EditorError(413,'Archive trop volumineuse ou vide.')
                if sum(e.file_size for e in entries) > MAX_TRANSFER:
                    raise EditorError(413,'Archive décompressée supérieure à 100 Mio.')
                if shutil.disk_usage(destination).free < sum(e.file_size for e in entries):
                    raise EditorError(507,'Espace de stockage insuffisant.')
                # The historic wrapper is reserved at the top level. Never
                # flatten a mixed archive or guess a different wrapper name.
                rooted = any(self.key(e.filename.split('/')[0])=='workspace' for e in entries)
                wrapped = rooted and all(e.filename.startswith('workspace/') for e in entries)
                if rooted and not wrapped:
                    raise EditorError(400,'Formats ZIP mélangés : utilisez une racine workspace/ seule ou le contenu direct.')
                if wrapped and not any(e.filename=='workspace/' and e.is_dir() for e in entries):
                    raise EditorError(400,'Racine workspace/ manquante.')
                for entry in entries:
                    if entry.orig_filename != entry.filename or entry.flag_bits & 1:
                        raise EditorError(400,'Nom ou chiffrement ZIP non autorisé.')
                    name = entry.filename[:-1] if entry.is_dir() else entry.filename
                    components = parts(name)
                    relative = components[1:] if wrapped else components
                    mode = stat.S_IFMT(entry.external_attr >> 16)
                    if mode not in (0,stat.S_IFDIR if entry.is_dir() else stat.S_IFREG):
                        raise EditorError(400,'Liens et fichiers spéciaux interdits.')
                    for i in range(1,len(relative)+1):
                        spelling = '/'.join(relative[:i])
                        key = self.key(spelling)
                        if spellings.setdefault(key,spelling) != spelling:
                            raise EditorError(400,'Noms ambigus dans l’archive.')
                        if len(spellings)>MAX_TREE:
                            raise EditorError(413,'Trop d’éléments dans l’archive.')
                    key=self.key('/'.join(relative))
                    if key in seen:
                        raise EditorError(400,'Entrée ZIP dupliquée.')
                    seen.add(key)
                    if not relative:
                        if not entry.is_dir() or entry.file_size:
                            raise EditorError(400,'Racine ZIP invalide.')
                        continue
                    target = destination.joinpath(*relative)
                    if entry.is_dir():
                        if entry.file_size:
                            raise EditorError(400,'Dossier ZIP invalide.')
                        # Parent directories can precede or follow explicit entries.
                        target.mkdir(parents=True,exist_ok=True)
                    else:
                        total += entry.file_size
                        target.parent.mkdir(parents=True,exist_ok=True)
                        digest = hashlib.sha256()
                        remaining = entry.file_size
                        with z.open(entry) as src,target.open('xb') as out:
                            while remaining:
                                block = src.read(min(CHUNK,remaining))
                                if not block:
                                    raise EditorError(400,'Archive tronquée.')
                                out.write(block)
                                digest.update(block)
                                remaining -= len(block)
                            if src.read(1):
                                raise EditorError(400,'Taille ZIP invalide.')
                        records['/'.join(relative)] = ('file',entry.file_size,digest.hexdigest())
                for directory in STANDARD_DIRS:
                    if spellings.get(self.key(directory),directory) != directory:
                        raise EditorError(400,'Nom de dossier pédagogique invalide.')
                    (destination/directory).mkdir(exist_ok=True)
                # Count implicit directories too; no expansion beyond the limit.
                if len(records)>MAX_TREE:raise EditorError(413,'Trop d’éléments dans l’archive.')
                for parent,dirs,_ in os.walk(destination):
                    for d in dirs:
                        relative = (Path(parent)/d).relative_to(destination).as_posix()
                        records[relative] = ('directory',0,'')
                        if len(records)>MAX_TREE:
                            raise EditorError(413,'Trop d’éléments dans l’archive.')
        except (zipfile.BadZipFile,RuntimeError,NotImplementedError,ValueError,UnicodeError,EOFError,FileExistsError,NotADirectoryError) as exc:
            raise EditorError(400,'Archive ZIP invalide ou chemins incompatibles.') from exc
        return records,total

    def restore_archive(self, stream, size, *, expected_archive=None, expected_revision=None):
        """Preview or commit a complete restore. No current files modified until exchange."""
        if not 0 < size <= MAX_ARCHIVE:
            raise EditorError(413,'Archive supérieure à 116 Mio ou vide.')
        if (expected_archive is None) != (expected_revision is None):
            raise EditorError(400,'Confirmation invalide.')
        if expected_archive is not None and not all(isinstance(x,str) and re.fullmatch('[a-f0-9]{64}',x)
                                                   for x in (expected_archive,expected_revision)):
            raise EditorError(400,'Empreintes de confirmation invalides.')
        with self.lock, tempfile.TemporaryDirectory(prefix='.ghde-editor-',dir=self.root.parent,ignore_cleanup_errors=True) as temp:
            stage=Path(temp)
            incoming=stage/'incoming.zip'
            if shutil.disk_usage(stage).free < size:
                raise EditorError(507,'Espace de stockage insuffisant.')
            digest=hashlib.sha256()
            with incoming.open('xb') as out:
                remaining=size
                while remaining:
                    block=stream.read(min(CHUNK,remaining))
                    if not block:raise EditorError(400,'Archive incomplète.')
                    out.write(block);digest.update(block);remaining-=len(block)
            archive_sha=digest.hexdigest()
            candidate=stage/'candidate'
            candidate.mkdir(mode=0o700)
            new,total=self.stage_archive(incoming,candidate)
            old,revision=self.inventory()
            added=sorted(new.keys()-old.keys())
            removed=sorted(old.keys()-new.keys())
            changed=sorted(k for k in old.keys()&new.keys() if old[k]!=new[k])
            summary={'archive_sha256':archive_sha,'workspace_revision':revision,
                     'files':sum(v[0]=='file' for v in new.values()),'bytes':total,
                     'added':len(added),'removed':len(removed),'changed':len(changed),
                     'examples':{'added':added[:30],'removed':removed[:30],'changed':changed[:30]}}
            if expected_archive is None:
                return {**summary,'status':'preview'}
            if (archive_sha,revision)!=(expected_archive,expected_revision):
                raise EditorError(409,'Le workspace ou l’archive a changé. Recommencez la prévisualisation.')
            # Atomic exchange on the same filesystem. No destructive fallback.
            # Recheck the current tree immediately before the commit.
            if self.inventory()[1]!=revision:
                raise EditorError(409,'Le workspace a changé pendant la restauration.')
            libc=ctypes.CDLL(None,use_errno=True)
            rename=getattr(libc,'renameat2',None)
            if rename is None:
                raise EditorError(503,'Restauration atomique non disponible.')
            rename.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
            rename.restype=ctypes.c_int
            tfd=os.open(stage,DIR_FLAGS)
            try:
                with self.directory([]) as rootfd:
                    parentfd=os.open(self.root.parent,DIR_FLAGS)
                    try:
                        current=os.stat(self.root.name,dir_fd=parentfd,follow_symlinks=False)
                        if (current.st_dev,current.st_ino)!=(os.fstat(rootfd).st_dev,os.fstat(rootfd).st_ino):
                            raise EditorError(409,'Workspace modifié.')
                        if rename(tfd,b'candidate',parentfd,os.fsencode(self.root.name),2):
                            code=ctypes.get_errno()
                            if code==errno.EXDEV:
                                raise EditorError(503,'Échange atomique impossible sur ce workspace (EXDEV). Mettez à jour la workstation ; le contenu initial est intact.')
                            if code in (errno.EINVAL,errno.ENOSYS,errno.EOPNOTSUPP,errno.EBUSY):
                                raise EditorError(503,'Le système de fichiers ne permet pas la restauration atomique. Le contenu initial est intact.')
                            raise OSError(code,os.strerror(code))
                    finally:
                        os.close(parentfd)
            finally:
                os.close(tfd)
            return {**summary,'status':'restored'}


class EditorServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 12

    def __init__(self, address, workspace):
        self.workspace = workspace
        self.slots = threading.BoundedSemaphore(12)
        super().__init__(address, Handler)

    def service_actions(self):
        # serve_forever polls periodically; do not block the accept loop while
        # a file is being uploaded or a ZIP is being prepared.
        if self.workspace.lock.acquire(blocking=False):
            try:
                self.workspace.prune_uploads()
            finally:
                self.workspace.lock.release()

    def server_close(self):
        super().server_close()
        with self.workspace.lock:
            for state in self.workspace.uploads.values():
                state['temp'].cleanup()
            self.workspace.uploads.clear()

    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(8)
        return sock, addr

    def process_request(self,request,client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request,client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self,request,client_address):
        try:
            super().process_request_thread(request,client_address)
        finally:
            self.slots.release()


class Handler(BaseHTTPRequestHandler):
    server_version = 'GHDE-Editor'
    sys_version = ''

    def log_message(self, *_):
        # Avoid logging file names from query strings and request metadata.
        pass

    def reply(self,status,data,media='application/json; charset=utf-8'):
        if isinstance(data,dict):
            data = json.dumps(data,ensure_ascii=True,separators=(',',':')).encode('utf-8')
        self.response_start(status, len(data), media)
        if self.command != 'HEAD':
            self.wfile.write(data)

    def response_start(self, status, size, media, filename=None):
        self.send_response(status)
        self.send_header('Content-Type',media)
        self.send_header('Content-Length',str(size))
        if filename is not None:
            fallback = 'workspace.zip' if media == 'application/zip' else 'download'
            self.send_header('Content-Disposition', "attachment; filename="+fallback+"; filename*=UTF-8''"+quote(filename, safe=''))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header('Connection','close')
        self.end_headers()

    def api_guard(self):
        # Browser same-origin enforced by gateway. No CORS, no simple form
        # posts, and no cross-site reads even on the local loopback port.
        if (self.headers.get('X-GHDE-Editor') != 'workspace-v1'
                or self.headers.get('Sec-Fetch-Site','') in ('cross-site','same-site')):
            raise EditorError(403,'Requête non autorisée.')

    def dispatch(self):
        if not self.path.startswith('/') or self.path.startswith('//'):
            raise EditorError(400,'Chemin HTTP invalide.')
        u = urlsplit(self.path)
        if self.command in ('GET','HEAD'):
            assets = {'/':('index.html','text/html; charset=utf-8'),
                      '/style.css':('style.css','text/css; charset=utf-8'),
                      '/editor.js':('editor.js','application/javascript; charset=utf-8')}
            if u.path in assets:
                file,media = assets[u.path]
                return self.reply(200,(STATIC/file).read_bytes(),media)
            if u.path == '/healthz':
                with self.server.workspace.directory([]): pass
                return self.reply(200,{'status':'ok'})
            if u.path == '/api/archive/capabilities':
                self.api_guard()
                if u.query:raise EditorError(400,'Paramètres invalides.')
                return self.reply(200,{'archive_api_version':ARCHIVE_API_VERSION,
                    'import_formats':['direct','workspace-root'],
                    'operations':['preview','restore','resources','corrections','all']})
            if u.path == '/api/download':
                # A short-lived unguessable ticket is issued only via guarded
                # same-origin POST. Native browser drag-out cannot set headers.
                if self.headers.get('Sec-Fetch-Site','') in ('cross-site','same-site'):
                    raise EditorError(403,'Requête non autorisée.')
                q = parse_qs(u.query,keep_blank_values=True,max_num_fields=1)
                if set(q) != {'ticket'} or len(q['ticket']) != 1:
                    raise EditorError(400,'Lien de téléchargement invalide.')
                with self.server.workspace.download(q['ticket'][0]) as (stream,size,filename,media):
                    self.response_start(200,size,media,filename)
                    if self.command != 'HEAD':
                        shutil.copyfileobj(stream,self.wfile,CHUNK)
                return
            if u.path in ('/api/list','/api/read'):
                self.api_guard()
                q = parse_qs(u.query,keep_blank_values=True,max_num_fields=1)
                if set(q) != {'path'} or len(q['path']) != 1:
                    raise EditorError(400,'Chemin manquant ou invalide.')
                method = self.server.workspace.entries if u.path == '/api/list' else self.server.workspace.read
                return self.reply(200,method(q['path'][0]))
        if self.command == 'POST' and u.path in ('/api/archive/resources','/api/archive/corrections','/api/archive/all','/api/archive/preview','/api/archive/restore'):
            self.api_guard()
            if u.query:raise EditorError(400,'Paramètres invalides.')
            if u.path == '/api/archive/resources':
                if self.body_size(0)!=0:raise EditorError(400,'Paramètres invalides.')
                resources=Workspace(RESOURCE_ROOT,archive_root='ressources',staging_dir=self.server.workspace.root.parent)
                ticket=resources.download_ticket('',True)['url'].split('=')[1]
                with resources.download(ticket) as (stream,size,filename,media):
                    self.response_start(200,size,media,filename)
                    shutil.copyfileobj(stream,self.wfile,CHUNK)
                return
            if u.path in ('/api/archive/corrections','/api/archive/all'):
                if self.body_size(0)!=0:raise EditorError(400,'Paramètres invalides.')
                workspace = self.server.workspace
                corrections = Workspace(CORRECTION_ROOT, archive_root='corrections',
                                        staging_dir=workspace.staging_dir)
                combined = u.path.endswith('/all')
                sources = [corrections]
                if combined:
                    sources = [workspace, Workspace(RESOURCE_ROOT, archive_root='ressources',
                                                     staging_dir=workspace.staging_dir), corrections]
                # One ZIP, one shared budget, no decompression/recompression
                # intermediate and no memory allocation of entire source files.
                with tempfile.TemporaryFile(dir=workspace.staging_dir) as stream:
                    budget = [len(sources), 0]
                    with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=1) as out:
                        for source in sources:
                            try:
                                source.append_archive(out, budget)
                            except (EditorError, OSError, ValueError, TypeError, UnicodeError, RecursionError) as exc:
                                status = (exc.status if isinstance(exc, EditorError) else
                                          403 if isinstance(exc, PermissionError) else
                                          422 if isinstance(exc, FileNotFoundError) else
                                          507 if isinstance(exc, OSError) and exc.errno == errno.ENOSPC else 500)
                                # Fixed root labels and exception types only; never log names or paths.
                                print(f'GHDE archive export: source={source.archive_root} status={status} error={type(exc).__name__}',
                                      file=sys.stderr, flush=True)
                                reason = (str(exc) if isinstance(exc, EditorError) else
                                          'Répertoire ou fichier indisponible.' if status == 422 else
                                          'Accès refusé.' if status == 403 else
                                          'Espace de stockage insuffisant.' if status == 507 else
                                          'Impossible de générer l’archive.')
                                raise EditorError(status, f'{source.archive_root}: {reason}') from exc
                    size = stream.tell()
                    if size > MAX_ARCHIVE:
                        raise EditorError(413, 'Archive exportée trop volumineuse.')
                    stream.seek(0)
                    self.response_start(200, size, 'application/zip',
                                        'ghde-export-complet.zip' if combined else 'corrections.zip')
                    shutil.copyfileobj(stream, self.wfile, CHUNK)
                return
            if self.headers.get('Content-Type','').split(';',1)[0].strip().lower()!='application/zip':
                raise EditorError(415,'Archive ZIP requise.')
            confirm=u.path.endswith('/restore')
            return self.reply(200,self.server.workspace.restore_archive(
                self.rfile,self.body_size(MAX_ARCHIVE),
                expected_archive=self.headers.get('X-GHDE-Archive-SHA256','') if confirm else None,
                expected_revision=self.headers.get('X-GHDE-Workspace-Revision','') if confirm else None))
        if self.command == 'POST' and u.path in ('/api/upload','/api/upload-chunk'):
            self.api_guard()
            if self.headers.get('Content-Type','').split(';',1)[0].strip().lower() != 'application/octet-stream':
                raise EditorError(415,'Flux binaire requis.')
            q = parse_qs(u.query,keep_blank_values=True,max_num_fields=2)
            size = self.body_size(MAX_UPLOAD)
            if u.path == '/api/upload-chunk':
                if set(q) != {'ticket','offset'} or any(len(v)!=1 for v in q.values()) or not q['offset'][0].isdigit():
                    raise EditorError(400,'Paramètres du bloc invalides.')
                return self.reply(200,self.server.workspace.upload_chunk(q['ticket'][0],int(q['offset'][0]),self.rfile,size))
            if set(q) != {'path'} or len(q['path']) != 1:
                raise EditorError(400,'Chemin manquant ou invalide.')
            return self.reply(201,self.server.workspace.upload(q['path'][0],self.rfile,size))
        methods = {
            '/api/create':('create',{'path','kind'}),
            '/api/save':('save',{'path','content','revision'}),
            '/api/transfer':('transfer',{'source','destination','operation'}),
            '/api/delete':('delete',{'path'}),
            '/api/download-ticket':('download_ticket',{'path','archive'}),
            '/api/upload-begin':('upload_begin',{'path','size'}),
            '/api/upload-finish':('upload_finish',{'ticket'}),
            '/api/upload-abort':('upload_abort',{'ticket'}),
        }
        if self.command == 'POST' and u.path in methods:
            self.api_guard()
            if self.headers.get('Content-Type','').split(';',1)[0].strip().lower() != 'application/json':
                raise EditorError(415,'Requête JSON requise.')
            size = self.body_size(MAX_BODY)
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise EditorError(400,'Requête incomplète.')
            obj = json.loads(raw)
            method, fields = methods[u.path]
            if not isinstance(obj,dict) or set(obj) != fields:
                raise EditorError(400,'Paramètres invalides.')
            return self.reply(201 if u.path == '/api/create' else 200,getattr(self.server.workspace,method)(**obj))
        raise EditorError(404,'Page introuvable.')

    def body_size(self, maximum):
        sizes = self.headers.get_all('Content-Length',[])
        if len(sizes) != 1 or not sizes[0].isdigit() or self.headers.get('Transfer-Encoding'):
            raise EditorError(400,'Taille de requête invalide.')
        size = int(sizes[0])
        if size > maximum:
            raise EditorError(413,'Requête trop volumineuse.')
        return size

    def handle_request(self):
        try:
            self.dispatch()
        except EditorError as exc:
            self.reply(exc.status,{'error':str(exc)})
        except (ValueError,TypeError,UnicodeError,RecursionError):
            self.reply(400,{'error':'Requête invalide.'})
        except OSError as exc:
            if isinstance(exc, (BrokenPipeError,ConnectionResetError,TimeoutError)):
                return
            status, message = {
                errno.ENOENT:(404,'Fichier ou dossier introuvable. Actualisez l’explorateur.'),
                errno.EEXIST:(409,'Un fichier existe déjà sous ce nom.'),
                errno.ELOOP:(403,'Les liens symboliques sont interdits.'),
                errno.ENOTDIR:(403,'Chemin non autorisé ou dossier absent.'),
                errno.EISDIR:(400,'Ce chemin désigne un dossier.'),
                errno.EACCES:(403,'Accès refusé.'),
                errno.EPERM:(403,'Accès refusé.'),
                errno.ENOSPC:(507,'Espace de stockage insuffisant.'),
            }.get(exc.errno,(500,'Impossible de réaliser cette opération.'))
            self.reply(status,{'error':message})

    do_GET = handle_request
    do_HEAD = handle_request
    do_POST = handle_request


if __name__ == '__main__':
    if os.geteuid() == 0:
        raise SystemExit('Refusing to run the workspace editor as root')
    with EditorServer(('0.0.0.0',7682),Workspace()) as server:
        server.serve_forever()
