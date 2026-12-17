"""Small non-root, same-workstation UTF-8 editor. No host mounts or shell API.

Run behind the GHDE session-scoped gateway. The container's published port is
host-loopback only. Direct loopback access is for the local administrator.
"""
import errno
import hashlib
import json
import os
import re
import stat
import threading
import unicodedata
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

MAX_TEXT = 1024 * 1024
MAX_BODY = 6 * MAX_TEXT + 8192
MAX_ENTRIES = 2000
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


class Workspace:
    def __init__(self, root=ROOT):
        self.root = Path(root).absolute()
        self.lock = threading.RLock()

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


class EditorServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 12

    def __init__(self, address, workspace):
        self.workspace = workspace
        self.slots = threading.BoundedSemaphore(12)
        super().__init__(address, Handler)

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
        self.send_response(status)
        self.send_header('Content-Type',media)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header('Connection','close')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(data)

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
            if u.path in ('/api/list','/api/read'):
                self.api_guard()
                q = parse_qs(u.query,keep_blank_values=True,max_num_fields=1)
                if set(q) != {'path'} or len(q['path']) != 1:
                    raise EditorError(400,'Chemin manquant ou invalide.')
                method = self.server.workspace.entries if u.path == '/api/list' else self.server.workspace.read
                return self.reply(200,method(q['path'][0]))
        if self.command == 'POST' and u.path in ('/api/create','/api/save'):
            self.api_guard()
            if self.headers.get('Content-Type','').split(';',1)[0].strip().lower() != 'application/json':
                raise EditorError(415,'Requête JSON requise.')
            sizes = self.headers.get_all('Content-Length',[])
            if len(sizes) != 1 or not sizes[0].isdigit() or self.headers.get('Transfer-Encoding'):
                raise EditorError(400,'Taille de requête invalide.')
            size = int(sizes[0])
            if size > MAX_BODY:
                raise EditorError(413,'Requête trop volumineuse.')
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise EditorError(400,'Requête incomplète.')
            obj = json.loads(raw)
            fields = {'path','kind'} if u.path == '/api/create' else {'path','content','revision'}
            if not isinstance(obj,dict) or set(obj) != fields:
                raise EditorError(400,'Paramètres invalides.')
            method = self.server.workspace.create if u.path == '/api/create' else self.server.workspace.save
            return self.reply(201 if u.path == '/api/create' else 200,method(**obj))
        raise EditorError(404,'Page introuvable.')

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
