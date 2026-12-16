"""Docker evidence adapter. No Docker socket in labs, no participant-supplied host targets.

Stage bounded bytes in a private host directory; never extract an untrusted TAR wholesale.
"""
import json
import os
import re
import subprocess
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

    def capture(self, session, spec, staging):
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
        service = spec['service']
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
        kind = spec['type']
        timeout = spec.get('timeout_seconds', 30)
        data = staging / 'data'
        data.mkdir()
        metadata = {'service': service, 'container_id': cid, 'format': spec.get('format'), 'type': kind}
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
