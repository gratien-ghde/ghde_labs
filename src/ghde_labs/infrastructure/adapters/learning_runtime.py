"""Docker evidence adapter. No Docker socket in labs, no participant-supplied host targets.

Stage bounded bytes in a private host directory; never extract an untrusted TAR wholesale.
"""
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import tarfile
import threading
import time
import unicodedata
from pathlib import Path, PurePosixPath

import httpx

from ...docker_backend import DockerBackend, project_name
from ...learning.artifacts import _portable_name
from ...learning.collectors import Capture
from ...models import SessionState
from ...validation import ValidationError

MAX_BYTES = 100 * 1024 * 1024
MAX_ENTRIES = 10000
MAX_OUTPUT = 1024 * 1024
MAX_API = 1024 * 1024


def bounded_command(args, cwd, stdout, stderr, *, limit, timeout):
    """Drain both pipes concurrently, cap disk use, terminate client on excess/timeout."""
    try:
        proc = subprocess.Popen(args, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, shell=False)
    except OSError as exc:
        raise ValidationError('Docker client unavailable') from exc
    errors = []

    def drain(pipe, destination, maximum):
        try:
            with pipe, destination.open('xb') as out:
                size = 0
                while chunk := pipe.read(65536):
                    size += len(chunk)
                    if size > maximum:
                        raise ValidationError('Collector output limit exceeded')
                    out.write(chunk)
        except Exception as exc:
            errors.append(exc)
            try:
                proc.kill()
            except OSError:
                pass

    threads = [threading.Thread(target=drain, args=(pipe, path, cap), daemon=True)
               for pipe, path, cap in ((proc.stdout, stdout, limit), (proc.stderr, stderr, 65536))]
    for t in threads:
        t.start()
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        proc.kill()
        proc.wait()
        raise ValidationError('Collector command timed out; remote execution may still be running') from exc
    finally:
        for t in threads:
            t.join(timeout=5)
    if any(t.is_alive() for t in threads):
        raise ValidationError('Collector output stream did not close')
    if errors:
        raise ValidationError(str(errors[0]))
    return proc.returncode


def unpack_evidence(archive, staging, expected_name, kind, *, max_bytes=MAX_BYTES, max_entries=MAX_ENTRIES):
    """Accept only one requested root and regular files/directories. Reject links and collisions."""
    _portable_name(expected_name)
    root = staging / expected_name
    seen = set()
    spelling = {}
    count = total = 0
    try:
        with tarfile.open(archive, mode='r:') as tar:
            for entry in tar:
                name = entry.name
                if name.startswith('./'):
                    name = name[2:]
                name = name.rstrip('/')
                parts = name.split('/')
                if not parts or parts[0] != expected_name or len(parts) > 65:
                    raise ValidationError('Unexpected TAR root or path depth')
                for part in parts:
                    _portable_name(part)
                for i in range(1, len(parts)+1):
                    original = '/'.join(parts[:i])
                    key = unicodedata.normalize('NFC', original).casefold()
                    if spelling.setdefault(key, original) != original:
                        raise ValidationError('Case/Unicode-colliding TAR paths')
                if key in seen:
                    raise ValidationError('Duplicate TAR entry')
                seen.add(key)
                count += 1
                if count > max_entries + 1:
                    raise ValidationError('TAR entry limit exceeded')
                target = staging.joinpath(*parts)
                if entry.isdir():
                    if kind == 'file':
                        raise ValidationError('Expected a file, got a directory')
                    target.mkdir(parents=True, exist_ok=True)
                elif entry.isfile() and entry.type in (tarfile.REGTYPE, tarfile.AREGTYPE) and not entry.sparse:
                    if (kind == 'file') != (len(parts) == 1):
                        raise ValidationError('TAR content does not match collector kind')
                    if entry.size < 0:
                        raise ValidationError('Invalid TAR entry size')
                    total += entry.size
                    if total > max_bytes:
                        raise ValidationError('TAR content exceeds configured byte limit')
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with tar.extractfile(entry) as src, target.open('xb') as dst:
                        remaining = entry.size
                        while remaining:
                            chunk = src.read(min(65536, remaining))
                            if not chunk:
                                raise ValidationError('Truncated TAR entry')
                            dst.write(chunk)
                            remaining -= len(chunk)
                else:
                    raise ValidationError('TAR links and special files are not allowed')
    except (tarfile.TarError, OSError, UnicodeError) as exc:
        raise ValidationError('Invalid or non-portable evidence TAR') from exc
    if not root.exists() or (kind == 'directory') != root.is_dir():
        raise ValidationError('Requested evidence missing or wrong type')
    return root


class DockerCollectorRuntime:
    def __init__(self, sessions, catalog, backend_factory=DockerBackend, command=bounded_command, client_factory=httpx.Client):
        self.sessions, self.catalog = sessions, catalog
        self.backend_factory, self.command, self.client_factory = backend_factory, command, client_factory

    @staticmethod
    def _local_daemon(backend, cwd):
        # Host-side HTTP routing is valid only for a local Docker Engine.
        context = os.environ.get('DOCKER_CONTEXT')
        endpoint = None if context else os.environ.get('DOCKER_HOST')
        if not endpoint:
            args = ['docker', 'context', 'inspect', '--format', '{{json .Endpoints.docker.Host}}']
            if context:
                args += ['--', context]
            try:
                endpoint = json.loads(backend.runner(args, cwd, timeout=15))
            except (ValueError, TypeError) as exc:
                raise ValidationError('Cannot identify the Docker daemon endpoint') from exc
        if not isinstance(endpoint, str) or not (endpoint.startswith('unix:///') or endpoint.lower().startswith('npipe:////./pipe/')):
            raise ValidationError('HTTP collector requires a local Docker socket; remote Docker needs a separate adapter')

    @staticmethod
    def _inspect(backend, cid, cwd):
        try:
            rows = json.loads(backend.runner(['docker', 'container', 'inspect', cid], cwd, timeout=15))
        except (ValueError, TypeError) as exc:
            raise ValidationError('Invalid Docker inspection response') from exc
        if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
            raise ValidationError('Incomplete Docker inspection')
        return rows[0]

    def juice_image_catalogue(self):
        """Read metadata from the local configured image, without ever starting it."""
        import yaml
        from uuid import uuid4
        from ...learning.appsec import LAB
        from ...learning.progress import normalize_juice_shop
        lab=self.catalog.get(LAB)
        if lab is None or not lab.compose_file.is_file():
            raise ValidationError('APPSEC Compose definition unavailable')
        try:
            image=yaml.safe_load(lab.compose_file.read_text(encoding='utf-8'))['services']['juice-shop']['image']
        except (KeyError,TypeError,yaml.YAMLError) as exc:
            raise ValidationError('Juice Shop image not declared') from exc
        if not isinstance(image,str) or not re.fullmatch(r'bkimminich/juice-shop(?::[A-Za-z0-9_.-]+|@sha256:[a-f0-9]{64})?',image):
            raise ValidationError('Catalogue discovery requires the declared official Juice Shop image')
        backend=self.backend_factory(lab);cwd=lab.compose_file.parent
        self._local_daemon(backend,cwd)
        try:
            iid=backend.runner(['docker','image','inspect','--format','{{.Id}}',image],cwd,timeout=15)
        except ValidationError as exc:
            raise ValidationError('Configured Juice Shop image unavailable locally; import/pull it or run a reference lab') from exc
        if not re.fullmatch(r'sha256:[a-f0-9]{64}',iid):
            raise ValidationError('Invalid local image identity')
        name='ghde-catalogue-'+uuid4().hex
        created=False
        try:
            cid=backend.runner(['docker','create','--pull=never','--network=none','--name',name,'--entrypoint','/bin/false',iid],cwd,timeout=30)
            created=True
            if not re.fullmatch(r'[a-f0-9]{64}',cid):
                raise ValidationError('Invalid catalogue container identity')
            with tempfile.TemporaryDirectory(prefix='ghde-juice-catalogue-') as tmp:
                stage=Path(tmp);archive=stage/'catalogue.tar'
                code=self.command(['docker','cp',cid+':/juice-shop/data/static/challenges.yml','-'],cwd,archive,stage/'stderr',
                                  limit=2*1024*1024,timeout=30)
                if code:
                    raise ValidationError('This image does not expose the expected challenge metadata file')
                data=stage/'data';data.mkdir()
                source=unpack_evidence(archive,data,'challenges.yml','file',max_bytes=1024*1024,max_entries=1)
                try:
                    rows=yaml.safe_load(source.read_text(encoding='utf-8'))
                    if not isinstance(rows,list) or not all(isinstance(r,dict) for r in rows):
                        raise ValidationError('Unexpected Juice Shop challenge metadata')
                    # Only allowlisted metadata is persisted; solved is a placeholder for the normalizer.
                    # Never record that placeholder as learner progress.
                    doc=normalize_juice_shop({'status':'success','data':[
                        {**{k:r.get(k) for k in ('key','name','category','difficulty','disabledEnv')},'solved':False}
                        for r in rows]}, {'id':'catalogue','provider':'juice-shop','service':'juice-shop','port':3000})
                except (ValueError,TypeError,yaml.YAMLError,RecursionError) as exc:
                    raise ValidationError('Unsupported Juice Shop challenge metadata format') from exc
                return doc,iid
        finally:
            # Remove the stopped helper (and any anonymous volumes) even on copy/parse failure.
            # The random name also lets us clean up a create whose response was lost.
            try:backend.runner(['docker','rm','-v',name],cwd,timeout=30)
            except ValidationError:
                if created:raise

    def _owned_container(self, session, service):
        if session.backend != 'docker':
            raise ValidationError('No collector adapter for this runtime')
        lab = self.catalog.get(session.lab_id)
        if lab is None or lab.version != session.lab_version:
            raise ValidationError('Assigned runtime lab version unavailable')
        backend = self.backend_factory(lab)
        details = self.sessions.resources(session.id)
        digest, services = backend.validate(session)
        if details.get('project') != project_name(session) or details.get('config_sha256') != digest:
            raise ValidationError('Runtime configuration mismatch; inspect/reprovision before collection')
        if service not in services:
            raise ValidationError('Collector service not declared in the deployed lab')
        cwd = lab.compose_file.parent
        project = project_name(session)
        raw = backend.runner(['docker', 'ps', '-aq', '--filter', 'label=com.docker.compose.project='+project,
                              '--filter', 'label=com.docker.compose.service='+service], cwd, timeout=15)
        ids = raw.split()
        if len(ids) != 1 or not re.fullmatch('[a-f0-9]{12,64}', ids[0]):
            raise ValidationError('Expected exactly one owned container for collector service')
        info = self._inspect(backend, ids[0], cwd)
        cid = info.get('Id', '')
        labels = (info.get('Config') or {}).get('Labels') or {}
        state = (info.get('State') or {}).get('Status')
        if (not re.fullmatch('[a-f0-9]{64}', cid) or not cid.startswith(ids[0]) or
                labels.get('com.docker.compose.project') != project or labels.get('com.docker.compose.service') != service or
                labels.get('com.docker.compose.oneoff', 'False').lower() == 'true'):
            raise ValidationError('Collector container ownership mismatch')
        if state not in ('running', 'exited') or (session.state == SessionState.RUNNING) != (state == 'running'):
            raise ValidationError('Live container state differs from the recorded session')
        return lab, backend, cwd, cid, info, state

    def juice_coding_catalogue(self, session):
        """Only fixed metadata reads from one owned, running Juice Shop instance."""
        from ...learning.juice_shop_coding import IMAGE_ID, discovery_specs
        from ...validation import unique_pairs

        def identity():
            _, _, _, cid, info, state = self._owned_container(session, 'juice-shop')
            image_id = info.get('Image')
            started_at = (info.get('State') or {}).get('StartedAt')
            if (state != 'running' or not isinstance(image_id, str)
                    or not IMAGE_ID.fullmatch(image_id)
                    or not isinstance(started_at, str) or not started_at):
                raise ValidationError('Cannot establish running Juice Shop image identity')
            return cid, image_id, started_at

        expected = identity()
        documents = {}
        for name, spec in discovery_specs().items():
            with tempfile.TemporaryDirectory(prefix='ghde-coding-discovery-') as tmp:
                try:
                    capture = self.capture(session, spec, Path(tmp))
                except (ValidationError, OSError) as exc:
                    raise ValidationError(f'Coding discovery ({name}): {exc}') from exc
                if (capture.metadata.get('container_id') != expected[0]
                        or len(capture.files) != 1 or capture.files[0].stat().st_size > MAX_API):
                    raise ValidationError('Invalid coding discovery capture')
                try:
                    documents[name] = json.loads(capture.files[0].read_bytes(), object_pairs_hook=unique_pairs)
                except (ValueError, UnicodeError, RecursionError) as exc:
                    raise ValidationError('Invalid coding discovery metadata') from exc
        if identity() != expected:
            raise ValidationError('Juice Shop runtime changed during coding discovery')
        return {**documents, 'container_id': expected[0], 'image_id': expected[1]}

    def _editor_endpoint(self, session, context):
        lab, backend, cwd, cid, info, state=context
        if state!='running' or not any(a.service=='workstation' and a.port==7682 and a.type=='editor' for a in lab.access):
            raise ValidationError('A running owned workstation editor is required')
        self._local_daemon(backend,cwd)
        ports=((info.get('NetworkSettings') or {}).get('Ports') or {}).get('7682/tcp') or []
        if len(ports)!=1 or ports[0].get('HostIp')!='127.0.0.1' or not str(ports[0].get('HostPort','')).isdigit():
            raise ValidationError('A private loopback editor endpoint is required')
        port=int(ports[0]['HostPort'])
        if not 1<=port<=65535:raise ValidationError('Invalid editor port')
        def recheck():
            live=self._inspect(backend,cid,cwd)
            if (live.get('Id')!=cid or (live.get('State') or {}).get('Status')!='running' or
                    (((live.get('NetworkSettings') or {}).get('Ports') or {}).get('7682/tcp') or [])!=ports):
                raise ValidationError('Editor endpoint changed during transfer')
        return port,recheck

    def workspace_transfer(self, session, operation, staging, source=None, confirmation=None, authorize=lambda:None):
        from .workspace_transfer_runtime import transfer
        from ...application.workspace_transfer import TransferRejected
        try:
            context=self._owned_container(session,'workstation')
            port,recheck=self._editor_endpoint(session,context)
            recheck()
        except (ValidationError,OSError) as exc:
            # Fixed diagnostic categories; do not expose runtime addresses or IDs.
            messages={
                'Runtime configuration mismatch; inspect/reprovision before collection':
                    'Configuration Docker différente de celle enregistrée pour cette session. Vérifiez la session dans le Dashboard sans la réinitialiser.',
                'Expected exactly one owned container for collector service':
                    'Impossible de retrouver un unique conteneur workstation pour cette session.',
                'Live container state differs from the recorded session':
                    'État du conteneur différent de celui enregistré. Actualisez son état dans le Dashboard.',
                'A private loopback editor endpoint is required':
                    'Le port local de l’éditeur workstation n’est pas disponible ou conforme.',
                'HTTP collector requires a local Docker socket; remote Docker needs a separate adapter':
                    'Le transfert nécessite un moteur Docker local.'
            }
            raise TransferRejected(messages.get(str(exc),'Poste de travail non disponible ou accès local non vérifié. Vérifiez son état dans le Dashboard.')) from exc
        authorize()
        result=transfer(self.client_factory,port,operation,staging,source,confirmation)
        try:recheck()
        except (ValidationError,OSError) as exc:
            raise TransferRejected('Le poste de travail a changé pendant le transfert. Vérifiez son état avant de réessayer.') from exc
        return result

    def capture(self, session, spec, staging):
        if spec.get('type') == 'webgoat-snapshot':
            raise ValidationError('WebGoat progress collection is disabled')
        lab, backend, cwd, cid, info, state = self._owned_container(session, spec['service'])
        service=spec['service']
        kind = spec['type']
        timeout = spec.get('timeout_seconds', 30)
        data = staging / 'data'
        data.mkdir()
        metadata = {'service': service, 'container_id': cid, 'format': spec.get('format'), 'type': kind}
        if kind=='deliverables':
            if service!='workstation':
                raise ValidationError('Deliverable collection requires the workstation editor')
            port,recheck=self._editor_endpoint(session,(lab,backend,cwd,cid,info,state))
            from .deliverables_runtime import capture_editor_deliverables
            capture=capture_editor_deliverables(self.client_factory,port,spec['targets'],data)
            recheck()
            return Capture(capture.files,{**metadata,**capture.metadata})
        if kind in ('file', 'directory'):
            archive, errors = staging / 'evidence.tar', staging / 'docker.stderr'
            code = self.command(['docker', 'cp', cid+':'+spec['path'], '-'], cwd, archive, errors,
                                limit=MAX_BYTES+16*1024*1024, timeout=timeout)
            if code:
                raise ValidationError(f'Docker copy failed (exit {code}); check declared source exists')
            path = unpack_evidence(archive, data, PurePosixPath(spec['path']).name, kind)
            return Capture([path], {**metadata, 'path': spec['path']})
        if state != 'running':
            raise ValidationError('Command/API collection requires a running container')
        if kind in ('command', 'test'):
            # Trusted manifest only; no shell wrapping, no root, no TTY, no stdin.
            user = spec['user']
            if not re.fullmatch(r'[1-9][0-9]{0,8}(?::[1-9][0-9]{0,8})?', user):
                raise ValidationError('Collector requires a numeric non-root user')
            out, err = data / 'stdout.txt', data / 'stderr.txt'
            code = self.command(['docker', 'exec', '--user', user, cid, *spec['argv']], cwd, out, err,
                                limit=MAX_OUTPUT, timeout=timeout)
            # Nonzero exit is evidence, not an assessment (may also be Docker client failure).
            return Capture([out, err], {**metadata, 'exit_code': code})
        if kind == 'api':
            self._local_daemon(backend, cwd)
            if not any(a.service == service and a.port == spec['port'] for a in lab.access):
                raise ValidationError('API collector endpoint is not declared')
            path = spec['path']
            if not re.fullmatch(r'/[A-Za-z0-9_./~-]*', path) or path.startswith('//') or any(x in ('.','..') for x in path.split('/')):
                raise ValidationError('Invalid API collector path')
            bindings = (info.get('NetworkSettings') or {}).get('Ports') or {}
            ports = bindings.get(f"{spec['port']}/tcp") or []
            if len(ports) != 1 or ports[0].get('HostIp') != '127.0.0.1' or not str(ports[0].get('HostPort','')).isdigit():
                raise ValidationError('API collector requires one private loopback endpoint')
            port = int(ports[0]['HostPort'])
            if not 1 <= port <= 65535:
                raise ValidationError('Invalid runtime port')
            url = f'http://127.0.0.1:{port}{path}'
            file = data / ('response.json' if spec.get('format') == 'json' else 'response.bin')
            deadline = time.monotonic() + timeout
            try:
                with self.client_factory(trust_env=False, follow_redirects=False, timeout=timeout) as client:
                    with client.stream('GET', url, headers={'Accept-Encoding':'identity'}) as response:
                        if not 200 <= response.status_code < 300:
                            raise ValidationError(f'API collector returned HTTP {response.status_code}')
                        if response.headers.get('content-encoding','identity').lower() != 'identity':
                            raise ValidationError('Compressed API responses are not supported')
                        size = 0
                        with file.open('xb') as out:
                            for chunk in response.iter_raw():
                                size += len(chunk)
                                if size > MAX_API or time.monotonic() > deadline:
                                    raise ValidationError('API collector byte/time limit exceeded')
                                out.write(chunk)
                        status = response.status_code
            except httpx.HTTPError as exc:
                raise ValidationError('API collector request failed') from exc
            live = self._inspect(backend, cid, cwd)
            if (live.get('Id') != cid or (live.get('State') or {}).get('Status') != 'running' or
                    ((live.get('NetworkSettings') or {}).get('Ports') or {}).get(f"{spec['port']}/tcp") != ports):
                raise ValidationError('Runtime endpoint changed during HTTP collection')
            if spec.get('format') == 'json':
                from ...learning.manifest import canonical_json
                from ...validation import unique_pairs
                try:
                    canonical_json(json.loads(file.read_bytes(), object_pairs_hook=unique_pairs))
                except (ValueError, UnicodeError, RecursionError) as exc:
                    raise ValidationError('API returned invalid JSON') from exc
            return Capture([file], {**metadata, 'path': path, 'http_status': status})
        raise ValidationError('Unsupported runtime collector type')


    def publish_corrections(self, session, files, *, target_path='/opt/correction', upload_root=None):
        """Copy trusted, flat correction files into one owned participant container.

        Corrections are deliberately not bind-mounted. The copy occurs only after
        the trainer explicitly invokes the release operation.
        """
        from ...learning.artifacts import _portable_name

        if target_path != '/opt/correction':
            raise ValidationError('Correction destination is fixed to /opt/correction')
        if session.backend != 'docker':
            raise ValidationError('No correction publisher for this runtime')
        lab = self.catalog.get(session.lab_id)
        if lab is None or lab.version != session.lab_version:
            raise ValidationError('Assigned runtime lab version unavailable')
        backend = self.backend_factory(lab)
        details = self.sessions.resources(session.id)
        digest, services = backend.validate(session)
        if details.get('project') != project_name(session) or details.get('config_sha256') != digest:
            raise ValidationError('Runtime configuration mismatch; inspect/reprovision before correction release')
        service = 'workstation'
        if service not in services:
            raise ValidationError('Lab has no workstation service for correction release')
        cwd = lab.compose_file.parent
        project = project_name(session)
        raw = backend.runner(['docker', 'ps', '-aq', '--filter', 'label=com.docker.compose.project='+project,
                              '--filter', 'label=com.docker.compose.service='+service], cwd, timeout=15)
        ids = raw.split()
        if len(ids) != 1 or not re.fullmatch('[a-f0-9]{12,64}', ids[0]):
            raise ValidationError('Expected exactly one owned workstation container for correction release')
        info = self._inspect(backend, ids[0], cwd)
        cid = info.get('Id', '')
        labels = (info.get('Config') or {}).get('Labels') or {}
        state = (info.get('State') or {}).get('Status')
        if (not re.fullmatch('[a-f0-9]{64}', cid) or not cid.startswith(ids[0]) or
                labels.get('com.docker.compose.project') != project or
                labels.get('com.docker.compose.service') != service or
                labels.get('com.docker.compose.oneoff', 'False').lower() == 'true'):
            raise ValidationError('Correction container ownership mismatch')
        if state not in ('running', 'exited') or (session.state == SessionState.RUNNING) != (state == 'running'):
            raise ValidationError('Live container state differs from the recorded session')
        # Never publish through a host mount: /opt/correction must be part of the image.
        for mount in info.get('Mounts') or []:
            destination = str(mount.get('Destination') or '').rstrip('/') or '/'
            if (destination in ('/', '/opt') or destination == target_path
                    or target_path.startswith(destination + '/') or destination.startswith(target_path + '/')):
                raise ValidationError('Correction destination is covered by a container mount')

        correction_root = (lab.compose_file.parent / 'correction').resolve()
        if upload_root is not None:
            upload_root = Path(upload_root).resolve(strict=True)
        results = []
        with tempfile.TemporaryDirectory(prefix='ghde-correction-release-') as temp:
            stage = Path(temp)
            for index, item in enumerate(files):
                name = _portable_name(item.get('name', ''))
                source = Path(item.get('path', '')).absolute()
                if upload_root is None:
                    if source.name != name or source.parent.resolve() != correction_root:
                        raise ValidationError('Correction source must be a direct child of the lab correction directory')
                elif source.parent.resolve(strict=True) != upload_root or source.name != f'payload-{index:02d}':
                    raise ValidationError('Invalid staged correction source')
                try:
                    before = source.lstat()
                    if (stat.S_ISLNK(before.st_mode)
                            or getattr(before, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)
                            or not stat.S_ISREG(before.st_mode)):
                        raise ValidationError('Correction source must be a regular file')
                    staged = stage / name
                    digest_file, size = hashlib.sha256(), 0
                    fd = os.open(source, os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
                    with os.fdopen(fd, 'rb') as src, staged.open('xb') as dst:
                        opened = os.fstat(src.fileno())
                        if not stat.S_ISREG(opened.st_mode) or (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino):
                            raise ValidationError('Correction source changed while opening')
                        while chunk := src.read(1024 * 1024):
                            size += len(chunk)
                            if size > 50 * 1024 * 1024:
                                raise ValidationError('Correction file exceeds the 50 MiB limit')
                            digest_file.update(chunk)
                            dst.write(chunk)
                    after = source.lstat()
                    sha256 = digest_file.hexdigest()
                    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
                            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
                        raise ValidationError('Correction source changed during publication')
                    if size != item.get('size_bytes') or sha256 != item.get('sha256'):
                        raise ValidationError('Correction source changed after it was listed; refresh and retry')
                    try:
                        # Windows chmod cannot express POSIX ownership/mode. Send a
                        # single regular TAR member with explicit Linux metadata.
                        # docker cp accepts a TAR stream even for a stopped container.
                        with tempfile.TemporaryFile(mode='w+b') as archive:
                            with tarfile.open(fileobj=archive, mode='w', format=tarfile.PAX_FORMAT) as tar:
                                entry = tarfile.TarInfo(name)
                                entry.size = size
                                entry.mode = 0o644
                                entry.uid = entry.gid = 0
                                entry.uname = entry.gname = 'root'
                                with staged.open('rb') as payload:
                                    tar.addfile(entry, payload)
                            archive.seek(0)
                            backend.runner(['docker', 'cp', '-', f'{cid}:{target_path}/'], cwd,
                                           timeout=60, stdin=archive)
                        results.append({'name': name, 'size_bytes': size, 'sha256': sha256, 'status': 'published'})
                    except ValidationError as exc:
                        results.append({'name': name, 'size_bytes': size, 'sha256': sha256,
                                        'status': 'failed', 'error': str(exc)[:500]})
                except (OSError, ValueError) as exc:
                    results.append({'name': name, 'status': 'failed', 'error': str(exc)[:500]})
        successes = sum(item['status'] == 'published' for item in results)
        status = 'published' if successes == len(results) else ('partial' if successes else 'failed')
        errors = [item.get('error') for item in results if item.get('error')]
        return {'status': status, 'container_id': cid, 'service': service, 'target_path': target_path,
                'files': results, 'error': '; '.join(errors)[:1000] if errors else None}

    def deliver_documents(self, session, files, batch_id):
        """Write a bounded, trainer-generated archive as the non-root student.

        Unlike correction publishing, exchange is student-writable: never use
        privileged docker cp against a participant-controlled directory.
        """
        from uuid import UUID
        from ...learning.exchange import TARGET_PATH, MAX_FILES, MAX_TOTAL_BYTES
        from ...learning.corrections import _hash_regular_file

        if str(UUID(batch_id)) != batch_id or not 1 <= len(files) <= MAX_FILES:
            raise ValidationError('Invalid document delivery batch')
        if session.backend != 'docker' or session.state != SessionState.RUNNING:
            raise ValidationError('Document delivery requires a RUNNING Docker session')
        lab = self.catalog.get(session.lab_id)
        if lab is None or lab.version != session.lab_version:
            raise ValidationError('Assigned runtime lab version unavailable')
        backend = self.backend_factory(lab)
        details = self.sessions.resources(session.id)
        digest, services = backend.validate(session)
        project = project_name(session)
        if details.get('project') != project or details.get('config_sha256') != digest:
            raise ValidationError('Runtime configuration mismatch; inspect/reprovision before document delivery')
        if 'workstation' not in services:
            raise ValidationError('Lab has no workstation service for document delivery')
        cwd = lab.compose_file.parent
        raw = backend.runner(['docker','ps','-aq','--filter','label=com.docker.compose.project='+project,
                              '--filter','label=com.docker.compose.service=workstation'],cwd,timeout=15)
        ids = raw.split()
        if len(ids) != 1 or not re.fullmatch('[a-f0-9]{12,64}',ids[0]):
            raise ValidationError('Expected exactly one owned workstation container')
        info = self._inspect(backend,ids[0],cwd)
        cid = info.get('Id','')
        labels = (info.get('Config') or {}).get('Labels') or {}
        if (not re.fullmatch('[a-f0-9]{64}',cid) or not cid.startswith(ids[0]) or
                labels.get('com.docker.compose.project') != project or
                labels.get('com.docker.compose.service') != 'workstation' or
                labels.get('com.docker.compose.oneoff','False').lower() == 'true' or
                (info.get('State') or {}).get('Status') != 'running'):
            raise ValidationError('Document container ownership/state mismatch')
        for mount in info.get('Mounts') or []:
            dest = str(mount.get('Destination') or '').rstrip('/') or '/'
            if dest == '/' or dest == TARGET_PATH or TARGET_PATH.startswith(dest+'/') or dest.startswith(TARGET_PATH+'/'):
                raise ValidationError('Exchange destination is covered by a container mount')
        manifest, total = [], 0
        with tempfile.TemporaryFile(mode='w+b') as archive:
            with tarfile.open(fileobj=archive,mode='w',format=tarfile.PAX_FORMAT) as tar:
                seen = set()
                for item in files:
                    name = _portable_name(item['name'])
                    key = unicodedata.normalize('NFC',name).casefold()
                    if key in seen:
                        raise ValidationError('Duplicate document filename')
                    seen.add(key)
                    source = Path(item['path'])
                    sha, size = _hash_regular_file(source)
                    total += size
                    if total > MAX_TOTAL_BYTES or sha != item['sha256'] or size != item['size_bytes']:
                        raise ValidationError('Staged document bytes changed or exceed the batch limit')
                    entry = tarfile.TarInfo(name)
                    entry.size, entry.mode = size, 0o600
                    with source.open('rb') as payload:
                        tar.addfile(entry,payload)
                    manifest.append({'name':name,'sha256':sha,'size_bytes':size})
            archive.seek(0)
            # Fixed receiver script; paths are walked with dirfds + O_NOFOLLOW.
            # File data stays opaque, and no existing file is overwritten.
            # Pass the small fixed program and metadata as independent ASCII arguments.
            # Base64 avoids multiline/JSON quote handling differences in Windows Docker clients.
            import base64
            program = base64.b64encode(DOCUMENT_RECEIVER.encode('utf-8')).decode('ascii')
            args = base64.b64encode(json.dumps(manifest,ensure_ascii=True).encode('ascii')).decode('ascii')
            bootstrap = "import base64,sys;exec(compile(base64.b64decode(sys.argv.pop(1)), '<ghde-receiver>', 'exec'))"
            raw_receipt = backend.runner(['docker','exec','-i','--user','student',cid,'/usr/bin/python3',
                            '-I','-c',bootstrap,program,batch_id,args],cwd,timeout=120,stdin=archive)
            try:
                receipt = json.loads(raw_receipt)
            except (ValueError,TypeError) as exc:
                raise ValidationError('Document receiver returned no valid delivery receipt') from exc
            expected = {'batch':batch_id,'target_path':TARGET_PATH,'files':manifest}
            if receipt != expected:
                raise ValidationError('Document receiver receipt did not match the delivered batch')
            return receipt


# Installed Python is already part of the workstation image. Files are created
# directly in exchange, never overwritten, and only by the non-root student.
DOCUMENT_RECEIVER = r"""
import base64, hashlib, json, os, sys, tarfile, unicodedata
from uuid import UUID
if os.geteuid() == 0:
    raise RuntimeError('Refusing root document delivery')
batch, declared = sys.argv[1], json.loads(base64.b64decode(sys.argv[2]))
if str(UUID(batch)) != batch:
    raise RuntimeError('Invalid delivery batch')
flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
parent = os.open('/', flags)
try:
    for component in ('home','student','workspace','exchange'):
        try:
            child = os.open(component, flags, dir_fd=parent)
        except FileNotFoundError:
            if component != 'exchange':
                raise
            os.mkdir(component, 0o700, dir_fd=parent)
            child = os.open(component, flags, dir_fd=parent)
        os.close(parent)
        parent = child
    # Reject all known filename collisions before copying any file. O_EXCL
    # remains authoritative if the participant creates a file concurrently.
    def key(name):
        return unicodedata.normalize('NFC',name).casefold()
    names = {key(n) for n in os.listdir(parent)}
    for item in declared:
        name = item['name']
        if name in ('','.','..') or '/' in name or chr(92) in name:
            raise RuntimeError('Invalid document member')
        if key(name) in names:
            raise FileExistsError('Exchange already contains '+name+'; rename the file before sending')
        names.add(key(name))
    index = 0
    with tarfile.open(fileobj=sys.stdin.buffer, mode='r|') as archive:
        for entry in archive:
            if index >= len(declared):
                raise RuntimeError('Unexpected document entry')
            expected = declared[index]
            name = entry.name
            if (not entry.isreg() or name != expected['name'] or
                entry.size != expected['size_bytes']):
                raise RuntimeError('Invalid document member')
            source = archive.extractfile(entry)
            if source is None:
                raise RuntimeError('Missing document content')
            digest = hashlib.sha256()
            # Stage in the same directory, then link into the final name
            # only after content verification. link() refuses an existing name.
            temporary = '.ghde-'+batch+'-'+str(index)+'.tmp'
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=parent)
            try:
                count = 0
                with os.fdopen(fd,'wb') as out:
                    while chunk := source.read(1024*1024):
                        count += len(chunk)
                        digest.update(chunk)
                        out.write(chunk)
                if count != expected['size_bytes'] or digest.hexdigest() != expected['sha256']:
                    raise RuntimeError('Document integrity verification failed')
                os.link(temporary,name,src_dir_fd=parent,dst_dir_fd=parent,follow_symlinks=False)
            finally:
                os.unlink(temporary,dir_fd=parent)
            index += 1
    if index != len(declared):
        raise RuntimeError('Incomplete document batch')
    print(json.dumps({'batch':batch,'target_path':'/home/student/workspace/exchange','files':declared},ensure_ascii=True),flush=True)
finally:
    os.close(parent)
"""
