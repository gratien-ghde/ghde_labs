"""Read-only deployment diagnostics and explicit LAN draft creation."""
from dataclasses import asdict
import json
from pathlib import Path
import socket
import subprocess
from uuid import uuid4
from urllib.parse import urlsplit

import yaml
from .deployment import Deployment
from .application.gateway import label_for


def lan_plan(root, ip, cidr, port=8766, portal_host='portal.ghde.test',
             app_domain='apps.ghde-labs.test', output=None):
    deployment = Deployment(mode='lan', public_base_url=f'http://{portal_host}:{port}',
                            bind_host=ip, port=port, app_domain=app_domain, lan_cidr=cidr)
    deployment.validate(allow_unverified_lan=True)
    path = Path(output or 'config/deployment.lan.yaml')
    if not path.is_absolute(): path = Path(root) / path
    # Exclusive creation: never overwrite the existing local/active profile.
    with path.open('x', encoding='utf-8') as f:
        yaml.safe_dump(asdict(deployment), f, sort_keys=False)
    return {'profile': str(path), 'mode': 'LAN_DRAFT', 'portal': deployment.public_base_url,
            'dnsmasq': [f'address=/{portal_host}/{ip}', f'address=/{app_domain}/{ip}'],
            'isolation_verified': False,
            'next': 'Configure training DNS, verify network isolation and run deployment check before activation.'}


def probe_origin(d):
    return d.app_origin(label_for(str(uuid4()), '0' * 12))


def resolve(host):
    return sorted({x[4][0] for x in socket.getaddrinfo(host, None, family=socket.AF_UNSPEC, type=socket.SOCK_STREAM)})


def local_bind(ip):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((ip, 0))


def docker_output(args):
    result = subprocess.run(['docker', *args], capture_output=True, timeout=15, check=True)
    return result.stdout.decode('utf-8')


def check_docker(run=docker_output):
    """Inspect GHDE projects only, never expose environment variables or raw inspect output."""
    ids = run(['ps', '-aq', '--filter', 'label=com.docker.compose.project']).split()
    count = 0
    unsafe = []
    for i in range(0, len(ids), 50):
        rows = json.loads(run(['inspect', *ids[i:i+50]]))
        for row in rows:
            project = (row.get('Config', {}).get('Labels') or {}).get('com.docker.compose.project', '')
            if not project.startswith('ghde-s-'): continue
            count += 1
            host = row['HostConfig']
            bindings = host.get('PortBindings') or {}
            live = (row.get('NetworkSettings') or {}).get('Ports') or {}
            if (host.get('NetworkMode') == 'host' or host.get('Privileged') or host.get('PublishAllPorts')
                    or any(b.get('HostIp') != '127.0.0.1' for ports in (*bindings.values(), *live.values()) for b in (ports or []))):
                unsafe.append(row.get('Name', project))
    if unsafe: return 'FAIL', f'Unsafe host binding or privileges: {", ".join(unsafe)}'
    if not count: return 'WARN', 'No GHDE containers found; provision a test session locally first.'
    return 'PASS', f'{count} GHDE containers inspected; published ports restricted to IPv4 loopback. Egress not verified.'


def check_lan(d, *, live=False, resolver=resolve, bind=local_bind, docker_check=check_docker, http_client=None):
    d.validate(allow_unverified_lan=True)
    if d.mode != 'lan': raise ValueError('deployment check requires a LAN profile')
    checks = []
    def add(name, status, detail): checks.append(dict(check=name, status=status, detail=detail))
    try:
        bind(d.bind_host)
        add('server_ip', 'PASS', 'Training IP is assigned locally.')
    except OSError:
        add('server_ip', 'FAIL', 'Training IP cannot be bound on this server.')
    origin = probe_origin(d)
    for name, hostname in [('portal_dns', d.hostname), ('wildcard_dns', urlsplit(origin).hostname)]:
        try:
            addresses = resolver(hostname)
            add(name, 'PASS' if set(addresses) == {d.bind_host} else 'FAIL', f'{hostname} -> {", ".join(addresses)}; expected {d.bind_host}')
        except OSError:
            add(name, 'FAIL', f'{hostname} did not resolve; configure training DNS.')
    try:
        status, detail = docker_check()
        add('docker_bindings', status, detail)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        add('docker_bindings', 'FAIL', 'Docker inspection failed; check the engine/context.')
    add('isolation_attestation', 'PASS' if d.lan_isolation_verified else 'WARN',
        'Manual attestation present, not technical proof.' if d.lan_isolation_verified else 'Pending manual containment verification. Do not start LAN portal yet.')
    dns_ok = all(c['status']=='PASS' for c in checks if c['check'] in ('portal_dns','wildcard_dns'))
    if live and not dns_ok:
        add('live_http','FAIL','Skipped HTTP probes because DNS did not resolve exclusively to the training IP.')
    if live and dns_ok:
        import httpx
        client = http_client or httpx.Client(trust_env=False, timeout=5, follow_redirects=False)
        try:
            for name, url, expected in [('portal_http', d.public_base_url+'/_ghde/health', 200),
                                        ('app_http_unauthenticated', origin+'/', 401)]:
                try:
                    r = client.get(url)
                    valid = r.status_code == expected
                    if name == 'portal_http' and valid:
                        valid = r.json() == {'service':'ghde-participant','mode':'lan'}
                    if name == 'app_http_unauthenticated' and valid:
                        valid = r.json().get('detail') == 'Open this application from your participant portal'
                    add(name, 'PASS' if valid else 'FAIL', f'HTTP {r.status_code}; expected {expected} from GHDE gateway.')
                except (httpx.HTTPError, ValueError, OSError):
                    add(name, 'FAIL', 'Direct HTTP probe failed; check listener, DNS and firewall.')
        finally:
            if http_client is None: client.close()
    return {'profile': d.scope, 'public_base_url': d.public_base_url, 'lan_cidr': d.lan_cidr,
            'probe_app_origin': origin, 'checks': checks, 'passed': all(c['status'] != 'FAIL' for c in checks),
            'notice': 'Connectivity diagnostics only. A PASS does not prove containment or authorize use on an untrusted network.'}
