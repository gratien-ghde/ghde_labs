"""Trusted local Docker Compose deployment; not an internet-facing sandbox."""
import hashlib
import json
import os
import os
import stat
import subprocess
from pathlib import Path
from uuid import UUID

from .validation import ValidationError


def project_name(session):
    return 'ghde-s-' + UUID(session.id).hex


def run_command(args, cwd, *, log=None, timeout=600, stdin=None):
    env = os.environ.copy()
    # Explicit project/file, no ambient Compose profiles or alternate files.
    for key in ('COMPOSE_FILE', 'COMPOSE_PROJECT_NAME', 'COMPOSE_PROFILES', 'COMPOSE_ENV_FILES'):
        env.pop(key, None)
    env['COMPOSE_DISABLE_ENV_FILE'] = '1'
    try:
        result = subprocess.run(args, cwd=cwd, env=env, capture_output=True, stdin=stdin,
                                text=True, encoding='utf-8', errors='replace', timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValidationError(f'Docker command could not complete: {exc}') from exc
    if log is not None:
        for output in (result.stdout, result.stderr):
            if output.strip():
                log(output[-64000:])
    if result.returncode:
        raise ValidationError(f'Docker command failed ({result.returncode}): {result.stderr.strip()[-3000:]}')
    return result.stdout.strip()


def json_records(raw):
    if not raw.strip():
        return []
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else [data]
    except json.JSONDecodeError:
        return [json.loads(line) for line in raw.splitlines() if line.strip()]


class DockerBackend:
    def __init__(self, lab, runner=run_command):
        self.lab = lab
        self.runner = runner

    def command(self, session, *args):
        return self.runner(['docker', 'compose', '-p', project_name(session),
                            '-f', str(self.lab.compose_file), *args], self.lab.compose_file.parent)

    def _compose_config(self, session=None):
        """Return the normalized Compose config, with a session project when supplied."""
        if not self.lab.compose_file.is_file():
            raise ValidationError(f'Compose file missing for {self.lab.id}; session not deployable yet')
        if session is None:
            args = ['docker', 'compose', '-f', str(self.lab.compose_file), 'config', '--format', 'json']
            raw = self.runner(args, self.lab.compose_file.parent)
        else:
            raw = self.command(session, 'config', '--format', 'json')
        try:
            cfg = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValidationError(f'Invalid Docker Compose configuration for {self.lab.id}') from exc
        if not isinstance(cfg, dict):
            raise ValidationError(f'Invalid Docker Compose configuration for {self.lab.id}')
        return cfg

    def image_definitions(self):
        """Describe effective Compose image references without creating resources."""
        cfg = self._compose_config()
        return [{'service': name, 'reference': spec.get('image'), 'buildable': bool(spec.get('build'))}
                for name, spec in cfg.get('services', {}).items()]

    def build(self, selected_services=None):
        """Build the lab's reusable images explicitly, outside participant provisioning."""
        cfg = self._compose_config()
        services = cfg.get('services', {})
        if not services:
            raise ValidationError('Compose must have at least one service')

        if selected_services is not None:
            selected_services = set(selected_services)
            if not selected_services or any(name not in services or not services[name].get("build") for name in selected_services):
                raise ValidationError("Selected service is not buildable")
        build_services = []
        images = []
        for name, spec in services.items():
            if spec.get('build') and (selected_services is None or name in selected_services):
                image = spec.get('image')
                if not image:
                    raise ValidationError(
                        f'{name}: a service with build: must declare image: so participants can share one image'
                    )
                build_services.append(name)
                images.append(image)

        if not build_services:
            raise ValidationError(f'No services with build: configuration found for {self.lab.id}')

        args = ['docker', 'compose', '-f', str(self.lab.compose_file),
                'build', *build_services]
        self.runner(args, self.lab.compose_file.parent)
        return {
            'lab_id': self.lab.id,
            'built_services': build_services,
            'images': sorted(set(images)),
        }

    def _ensure_build_images_exist(self, session):
        """Never build during provisioning; require local images for build-backed services."""
        cfg = self._compose_config(session)
        for name, spec in cfg.get('services', {}).items():
            if not spec.get('build'):
                continue
            image = spec.get('image')
            if not image:
                raise ValidationError(
                    f'{name}: a service with build: must declare image: for reusable participant sessions'
                )
            try:
                self.runner(['docker', 'image', 'inspect', image], self.lab.compose_file.parent)
            except ValidationError as exc:
                raise ValidationError(
                    f"Image '{image}' for service '{name}' is not available locally. "
                    f"Build it first with: python -m ghde_labs lab build {self.lab.id}"
                ) from exc

    def ensure_images_exist(self, session):
        """Preflight every image before a destructive reprovision operation."""
        cfg = self._compose_config(session)
        for name, spec in cfg.get('services', {}).items():
            image = spec.get('image')
            if not image:
                if spec.get('build'):
                    raise ValidationError(
                        f"{name}: build-backed service must declare image: for reusable participant sessions"
                    )
                continue
            try:
                self.runner(['docker', 'image', 'inspect', image], self.lab.compose_file.parent)
            except ValidationError as exc:
                hint = (f"Build it first with: python -m ghde_labs lab build {self.lab.id}"
                        if spec.get('build') else
                        f"Pull it first with: python -m ghde_labs lab pull {self.lab.id}")
                raise ValidationError(
                    f"Image '{image}' for service '{name}' is not available locally. {hint}"
                ) from exc

    @staticmethod
    def _validate_resource_directory(source: Path):
        """Resources are a flat, trainer-managed set of regular files only."""
        try:
            root_info = source.lstat()
            if (stat.S_ISLNK(root_info.st_mode)
                    or getattr(root_info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)
                    or not stat.S_ISDIR(root_info.st_mode)):
                raise ValidationError('Lab resources must be a real directory, not a link or reparse point')
            with os.scandir(source) as entries:
                for entry in entries:
                    if entry.name == '.gitkeep':
                        continue
                    info = entry.stat(follow_symlinks=False)
                    if (stat.S_ISLNK(info.st_mode)
                            or getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)
                            or not stat.S_ISREG(info.st_mode)):
                        raise ValidationError('Lab resources must be flat regular files; subdirectories and links are refused')
        except ValidationError:
            raise
        except OSError as exc:
            raise ValidationError('Cannot safely inspect the lab resources directory') from exc

    def validate(self, session):
        cfg = self._compose_config(session)
        services = cfg.get('services', {})
        if not services:
            raise ValidationError('Compose must have at least one service')
        expected = {(a.service, a.port) for a in self.lab.access}
        if len(expected) != len(self.lab.access):
            raise ValidationError('Duplicate manifest access endpoint')
        observed = set()
        for name, spec in services.items():
            if any(spec.get(k) for k in ('container_name', 'network_mode', 'privileged', 'pid', 'ipc',
                                          'devices', 'volumes_from', 'profiles', 'external_links')):
                raise ValidationError(f'{name}: shared or privileged service configuration not supported')
            if spec.get('scale', 1) != 1 or spec.get('deploy', {}).get('replicas', 1) != 1:
                raise ValidationError(f'{name}: exactly one replica required')
            for volume in spec.get('volumes', []):
                if not isinstance(volume, dict):
                    raise ValidationError(f'{name}: invalid volume declaration')
                if volume.get('type') == 'bind':
                    # The only permitted host bind is the lab's own read-only
                    # pedagogical resources directory on the workstation.
                    expected_source = (self.lab.compose_file.parent / 'ressources').resolve()
                    source_value = volume.get('source')
                    source_path = Path(source_value) if isinstance(source_value, str) else None
                    if source_path is not None and not source_path.is_absolute():
                        source_path = self.lab.compose_file.parent / source_path
                    source = source_path.resolve() if source_path is not None else None
                    if (name != 'workstation' or volume.get('target') != '/opt/ressources'
                            or volume.get('read_only') is not True or source is None
                            or source != expected_source or source_path is None):
                        raise ValidationError('Only ./ressources -> /opt/ressources as a read-only workstation bind is allowed')
                    bind_options = volume.get('bind') or {}
                    if not isinstance(bind_options, dict) or set(bind_options) - {'create_host_path'}:
                        raise ValidationError('Unsupported bind options for lab resources')
                    self._validate_resource_directory(source_path)
                elif volume.get('type') not in ('volume', 'tmpfs'):
                    raise ValidationError(f'{name}: unsupported volume type')
            for port in spec.get('ports', []):
                if (port.get('host_ip') != '127.0.0.1' or port.get('protocol', 'tcp') != 'tcp'
                        or port.get('published') not in (None, '', 0, '0')):
                    raise ValidationError(f'{name}: use dynamic TCP ports bound to 127.0.0.1')
                key = (name, int(port['target']))
                if key in observed:
                    raise ValidationError(f'{name}: duplicate port mapping')
                observed.add(key)
        if observed != expected:
            raise ValidationError('Compose published ports must match manifest access exactly')
        for section in ('networks', 'volumes'):
            for name, spec in cfg.get(section, {}).items():
                if (spec.get('external') or spec.get('name') != project_name(session) + '_' + name
                        or spec.get('driver_opts')):
                    raise ValidationError(f'{section}/{name}: must be owned by this session')
                if section == 'networks' and (spec.get('driver', 'bridge') != 'bridge' or spec.get('ipam')):
                    raise ValidationError('Only automatically allocated bridge networks supported in Sprint 03')
        # Hash normalized effective configuration (not a hash of image contents).
        digest = hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()
        return digest, set(services)

    def provision(self, session, lab):
        self._ensure_build_images_exist(session)
        self.command(session, 'up', '-d', '--no-build', '--no-recreate', '--wait', '--wait-timeout', '180')

    def start(self, session):
        self._ensure_build_images_exist(session)
        self.command(session, 'up', '-d', '--no-build', '--no-recreate', '--wait', '--wait-timeout', '180')

    def stop(self, session):
        self.command(session, 'stop')

    def reset(self, session, lab):
        self.destroy(session)
        self.provision(session, lab)

    def destroy(self, session):
        self.command(session, 'down', '--volumes', '--remove-orphans')

    @staticmethod
    def _project_label(project):
        return 'label=com.docker.compose.project=' + project

    def _project_resources(self, session):
        """Enumerate and verify only Docker objects carrying this session's project label."""
        project = project_name(session)
        label = self._project_label(project)
        cwd = self.lab.compose_file.parent

        container_ids = [value.strip() for value in self.runner(
            ['docker', 'ps', '-aq', '--filter', label], cwd
        ).splitlines() if value.strip()]
        containers = []
        if container_ids:
            rows = json_records(self.runner(['docker', 'container', 'inspect', *container_ids], cwd))
            if len(rows) != len(container_ids):
                raise ValidationError('Docker returned an incomplete container inspection')
            for row in rows:
                labels = (row.get('Config') or {}).get('Labels') or {}
                if labels.get('com.docker.compose.project') != project:
                    raise ValidationError('Unexpected container owner; refusing to manage it')
                state = row.get('State') or {}
                health = state.get('Health') or {}
                containers.append({
                    'id': row.get('Id'),
                    'name': str(row.get('Name') or '').lstrip('/'),
                    'service': labels.get('com.docker.compose.service'),
                    'state': state.get('Status', 'unknown'),
                    'health': health.get('Status') or None,
                })

        network_ids = [value.strip() for value in self.runner(
            ['docker', 'network', 'ls', '--filter', label, '--format', '{{.ID}}'], cwd
        ).splitlines() if value.strip()]
        networks = []
        if network_ids:
            rows = json_records(self.runner(['docker', 'network', 'inspect', *network_ids], cwd))
            if len(rows) != len(network_ids):
                raise ValidationError('Docker returned an incomplete network inspection')
            for row in rows:
                if (row.get('Labels') or {}).get('com.docker.compose.project') != project:
                    raise ValidationError('Unexpected network owner; refusing to manage it')
                networks.append({
                    'id': row.get('Id'),
                    'name': row.get('Name'),
                    'subnets': [item.get('Subnet') for item in (row.get('IPAM') or {}).get('Config', [])],
                })

        volume_names = [value.strip() for value in self.runner(
            ['docker', 'volume', 'ls', '--filter', label, '--format', '{{.Name}}'], cwd
        ).splitlines() if value.strip()]
        volumes = []
        if volume_names:
            rows = json_records(self.runner(['docker', 'volume', 'inspect', *volume_names], cwd))
            if len(rows) != len(volume_names):
                raise ValidationError('Docker returned an incomplete volume inspection')
            for row in rows:
                if (row.get('Labels') or {}).get('com.docker.compose.project') != project:
                    raise ValidationError('Unexpected volume owner; refusing to manage it')
                volumes.append({'name': row.get('Name')})

        return {'project': project, 'containers': containers, 'networks': networks, 'volumes': volumes}

    def inspect_project(self, session):
        """Observe session resources from Docker labels, independent of today's Compose file."""
        resources = self._project_resources(session)
        return {
            'project': resources['project'],
            'networks': [{'name': item['name'], 'id': item['id'], 'subnets': item['subnets']}
                         for item in resources['networks']],
            'volumes': [item['name'] for item in resources['volumes']],
            'containers': [{'id': item['id'], 'name': item['name'], 'service': item['service'],
                            'state': item['state'], 'health': item['health']}
                           for item in resources['containers']],
        }

    def destroy_project(self, session):
        """Remove only containers, networks and volumes owned by this session project.

        This deliberately does not invoke Docker Compose: the deployed Compose file may
        have changed or disappeared since the project was created.
        """
        resources = self._project_resources(session)
        cwd = self.lab.compose_file.parent
        container_ids = [item['id'] for item in resources['containers'] if item['id']]
        network_ids = [item['id'] for item in resources['networks'] if item['id']]
        volume_names = [item['name'] for item in resources['volumes'] if item['name']]

        if container_ids:
            self.runner(['docker', 'container', 'rm', '--force', *container_ids], cwd)
        if network_ids:
            self.runner(['docker', 'network', 'rm', *network_ids], cwd)
        if volume_names:
            self.runner(['docker', 'volume', 'rm', *volume_names], cwd)

        remaining = self._project_resources(session)
        if remaining['containers'] or remaining['networks'] or remaining['volumes']:
            raise ValidationError('Session resources remain after project cleanup')
        return {'project': resources['project'], 'removed': {
            'containers': len(container_ids), 'networks': len(network_ids), 'volumes': len(volume_names)
        }}

    def inspect(self, session):
        """Backward-compatible alias for label-based live inspection."""
        return self.inspect_project(session)

    def access(self, session):
        urls = []
        for a in self.lab.access:
            raw = self.command(session, 'port', a.service, str(a.port))
            host, sep, port = raw.rpartition(':')
            if host != '127.0.0.1' or not sep or not port.isdecimal() or not 1 <= int(port) <= 65535:
                raise ValidationError(f'Unexpected published endpoint: {raw!r}')
            urls.append({'service': a.service, 'container_port': a.port, 'host_port': int(port),
                         'type': a.type, 'url': 'http://' + raw + a.path})
        return {'access': urls}

    def verify_gateway_access(self, session, details):
        """One targeted Docker read for the already validated deployed project.

        The full Compose/manifest validation remains part of launching and
        lifecycle operations. Do not rediscover networks, volumes or Compose
        configuration for every HTTP asset request.
        """
        from urllib.parse import urlsplit
        from .application.gateway import safe_endpoint
        containers = (details.get('observed') or {}).get('containers') or []
        access = details.get('access') or []
        names = [c.get('name') for c in containers]
        services = [c.get('service') for c in containers]
        if (not names or not access or any(not isinstance(n, str) or not n or n.startswith('-') for n in names)
                or len(set(names)) != len(names) or len(set(services)) != len(services)):
            raise ValidationError('Incomplete persisted deployment')
        expected = {}
        for item in access:
            if not safe_endpoint(item) or item.get('service') not in services:
                raise ValidationError('Invalid persisted endpoint')
            key = (item['service'], str(item['container_port']) + '/tcp')
            if key in expected:
                raise ValidationError('Duplicate persisted endpoint')
            expected[key] = str(urlsplit(item['url']).port)
        rows = json_records(self.runner(
            ['docker', 'container', 'inspect', '--', *names], self.lab.compose_file.parent, timeout=10))
        if len(rows) != len(names):
            raise ValidationError('Incomplete live inspection')
        seen = set()
        published = {}
        for row in rows:
            name = str(row.get('Name') or '').lstrip('/')
            labels = (row.get('Config') or {}).get('Labels') or {}
            service = labels.get('com.docker.compose.service')
            state = row.get('State') or {}
            health = (state.get('Health') or {}).get('Status')
            if (name not in names or name in seen or containers[names.index(name)].get('service') != service
                    or labels.get('com.docker.compose.project') != project_name(session)
                    or state.get('Status') != 'running' or health not in (None, 'healthy')):
                raise ValidationError('Container ownership or readiness changed')
            seen.add(name)
            for port, bindings in ((row.get('NetworkSettings') or {}).get('Ports') or {}).items():
                if not bindings:
                    continue
                if len(bindings) != 1 or bindings[0].get('HostIp') != '127.0.0.1':
                    raise ValidationError('Unexpected live port binding')
                published[(service, port)] = bindings[0].get('HostPort')
        if published != expected:
            raise ValidationError('Live port bindings changed')
        return access

    def diagnostics(self, session, service):
        """Bounded read-only diagnostic snapshot for a single owned service."""
        if service not in self._compose_config(session).get('services', {}):
            raise ValidationError('Unknown service for this lab')
        rows = [c for c in self.inspect(session)['containers'] if c['service'] == service]
        if len(rows) != 1 or not rows[0]['name']:
            raise ValidationError('Expected exactly one observed service container')
        name = rows[0]['name']
        # Never accept a container name from the HTTP client. Check ownership before reading logs.
        info = json.loads(self.runner(['docker', 'container', 'inspect', '--', name], self.lab.compose_file.parent))[0]
        labels = info.get('Config', {}).get('Labels') or {}
        if labels.get('com.docker.compose.project') != project_name(session) or labels.get('com.docker.compose.service') != service:
            raise ValidationError('Unexpected container owner')
        cid = info['Id']
        state = info.get('State') or {}
        health = state.get('Health') or {}
        # Bound outputs and avoid returning full inspect data (environment, secrets, mounts).
        checks = [{**{k: row.get(k) for k in ('Start', 'End', 'ExitCode')},
                   'Output': str(row.get('Output', ''))[-4096:]} for row in health.get('Log', [])[-5:]]
        log_parts = []
        # Default runner returns stdout; log callback also collects stderr.
        try:
            stdout = self.runner(['docker', 'logs', '--tail', '100', '--timestamps', cid],
                                 self.lab.compose_file.parent, log=log_parts.append, timeout=15)
            logs = '\n'.join(log_parts) if log_parts else stdout
            log_error = None
        except ValidationError as exc:
            logs, log_error = '', str(exc)
        stats, stats_error = None, None
        if state.get('Running'):
            try:
                raw = self.runner(['docker', 'stats', '--no-stream', '--format', '{{json .}}', cid],
                                  self.lab.compose_file.parent, timeout=15)
                data = json_records(raw)
                if len(data) != 1:
                    raise ValidationError('No unique statistics sample')
                stats = {k: data[0].get(k) for k in ('CPUPerc', 'MemUsage', 'MemPerc', 'PIDs')}
            except (ValueError, OSError) as exc:
                stats_error = str(exc)
        return {'service': service, 'container': name, 'state': state.get('Status'),
                'health': health.get('Status'), 'healthchecks': checks,
                'exit_code': state.get('ExitCode'), 'oom_killed': state.get('OOMKilled'),
                'logs': logs[-32000:], 'logs_error': log_error,
                'stats': stats, 'stats_error': stats_error, 'source': 'LIVE'}
