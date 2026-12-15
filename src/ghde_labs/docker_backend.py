"""Trusted local Docker Compose deployment; not an internet-facing sandbox."""
import hashlib
import json
import os
import subprocess
from uuid import UUID

from .validation import ValidationError


def project_name(session):
    return 'ghde-s-' + UUID(session.id).hex


def run_command(args, cwd, *, log=None, timeout=600):
    env = os.environ.copy()
    # Explicit project/file, no ambient Compose profiles or alternate files.
    for key in ('COMPOSE_FILE', 'COMPOSE_PROJECT_NAME', 'COMPOSE_PROFILES', 'COMPOSE_ENV_FILES'):
        env.pop(key, None)
    env['COMPOSE_DISABLE_ENV_FILE'] = '1'
    try:
        result = subprocess.run(args, cwd=cwd, env=env, capture_output=True,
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
                if not isinstance(volume, dict) or volume.get('type') not in ('volume', 'tmpfs'):
                    raise ValidationError(f'{name}: host bind mounts not supported in this sprint')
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

    def inspect(self, session):
        rows = json_records(self.command(session, 'ps', '--all', '--format', 'json'))
        project = project_name(session)
        ids = self.runner(['docker', 'network', 'ls', '--filter',
                           'label=com.docker.compose.project=' + project, '--format', '{{.ID}}'],
                          self.lab.compose_file.parent).splitlines()
        networks = []
        if ids:
            raw = self.runner(['docker', 'network', 'inspect', *ids], self.lab.compose_file.parent)
            for network in json.loads(raw):
                if network.get('Labels', {}).get('com.docker.compose.project') != project:
                    raise ValidationError('Unexpected network owner')
                networks.append({'name': network['Name'], 'id': network['Id'],
                                 'subnets': [c.get('Subnet') for c in network.get('IPAM', {}).get('Config', [])]})
        volumes = self.runner(['docker', 'volume', 'ls', '--filter',
                               'label=com.docker.compose.project=' + project, '--format', '{{.Name}}'],
                              self.lab.compose_file.parent).splitlines()
        return {'project': project, 'networks': networks, 'volumes': volumes, 'containers': [
            {'name': r.get('Name'), 'service': r.get('Service'), 'state': r.get('State'),
             'health': r.get('Health') or None} for r in rows]}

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
