"""Deployment configuration; never infer public URLs from request headers."""
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit
import ipaddress
import re
import yaml

PRIVATE_LAN_BLOCKS = tuple(ipaddress.ip_network(x) for x in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


def valid_dns_name(name):
    return len(name) <= 253 and all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label)
                                   for label in name.split('.'))


@dataclass(frozen=True)
class Deployment:
    mode: str = 'local-demo'
    public_base_url: str = 'http://localhost:8766'
    bind_host: str = '127.0.0.1'
    port: int = 8766
    app_domain: str = 'localhost'
    lan_isolation_verified: bool = False
    lan_cidr: str = ''

    @property
    def gateway(self): return self.mode != 'local-demo'
    @property
    def secure(self): return self.public_base_url.startswith('https://')
    @property
    def authority(self): return urlsplit(self.public_base_url).netloc
    @property
    def hostname(self): return urlsplit(self.public_base_url).hostname
    @property
    def scope(self): return self.mode.upper().replace('-', '_')

    def permits_peer(self, address):
        """Direct LAN listener only; forwarded headers are never trusted."""
        if self.mode != 'lan': return True
        try:
            return ipaddress.ip_address(address) in ipaddress.ip_network(self.lan_cidr)
        except (ValueError, TypeError): return False

    def app_origin(self, label):
        u = urlsplit(self.public_base_url)
        port = f':{u.port}' if u.port is not None else ''
        return f'{u.scheme}://{label}.{self.app_domain}{port}'

    @classmethod
    def load(cls, root, path=None, *, allow_unverified_lan=False):
        root = Path(root).resolve()
        path = Path(path) if path else Path(root) / 'config/deployment.yaml'
        if not path.is_absolute(): path = Path(root) / path
        if not path.exists():
            if path == Path(root) / 'config/deployment.yaml': return cls()
            raise ValueError('Deployment configuration not found')
        data = yaml.safe_load(path.read_text(encoding='utf-8'))
        if not isinstance(data, dict) or set(data) - set(cls.__dataclass_fields__):
            raise ValueError('Invalid deployment configuration fields')
        return cls(**data).validate(allow_unverified_lan=allow_unverified_lan)

    def validate(self, *, allow_unverified_lan=False):
        d = self
        cls = type(self)
        if d.mode not in ('local-demo', 'local', 'lan', 'online'):
            raise ValueError('Unknown deployment mode')
        if type(d.port) is not int or not 1 <= d.port <= 65535 or d.port == 8765:
            raise ValueError('Invalid participant listener port')
        if type(d.lan_isolation_verified) is not bool:
            raise ValueError('lan_isolation_verified must be a boolean')
        if not all(isinstance(x, str) for x in (d.public_base_url, d.bind_host, d.app_domain, d.lan_cidr)):
            raise ValueError('Invalid deployment strings')
        u = urlsplit(d.public_base_url)
        if (u.scheme not in ('http','https') or not u.hostname or u.username or u.password or u.path or u.query or u.fragment
                or d.public_base_url != f'{u.scheme}://{u.netloc}' or u.netloc != u.netloc.lower()):
            raise ValueError('Public URL must be a canonical HTTP(S) origin without a path')
        if not valid_dns_name(d.app_domain):
            raise ValueError('Invalid app DNS suffix')
        if d.mode != 'lan' and (d.lan_cidr or d.lan_isolation_verified):
            raise ValueError('LAN settings require LAN mode')
        if d.mode == 'local-demo':
            if d != cls(): raise ValueError('Use local mode to configure the gateway')
        elif d.mode == 'local':
            if (d.bind_host != '127.0.0.1' or u.scheme != 'http' or u.hostname != 'localhost'
                    or d.app_domain != 'localhost' or u.port != d.port):
                raise ValueError('Local gateway requires http://localhost:<port> and loopback binding')
        elif d.mode == 'lan':
            ip = ipaddress.ip_address(d.bind_host)
            network = ipaddress.ip_network(d.lan_cidr, strict=True)
            private = any(ip in block and network.version == 4 and network.subnet_of(block)
                          for block in PRIVATE_LAN_BLOCKS)
            if (not private or ip not in network or network.prefixlen > 30
                    or ip in (network.network_address, network.broadcast_address)
                    or u.scheme != 'http' or u.port != d.port or d.port == 80 or not valid_dns_name(u.hostname) or u.hostname == 'localhost'
                    or not u.hostname.endswith(('.test','.internal'))
                    or not d.app_domain.endswith(('.test','.internal')) or len(d.app_domain) > 206
                    or u.hostname.split('.')[-2:] == d.app_domain.split('.')[-2:]
                    or (not d.lan_isolation_verified and not allow_unverified_lan)):
                raise ValueError('LAN requires a private IPv4 listener inside lan_cidr, matching HTTP port, isolated training network confirmation, and dedicated .test/.internal app DNS')
        else:
            # Contract reserved, intentionally cannot expose an unreviewed runtime to Internet.
            if not d.secure or d.bind_host != '127.0.0.1':
                raise ValueError('Online profile requires HTTPS and private listener')
            raise ValueError('Online mode is reserved until production hardening and runtime isolation are validated')
        return d
