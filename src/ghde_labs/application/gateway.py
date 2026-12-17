"""Stable application identities and scoped gateway credentials."""
import re
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID
from urllib.parse import urlsplit
from .participant_access import AccessDenied, digest


def endpoint_id(item):
    return sha256(f"{item['service']}:{item['container_port']}".encode()).hexdigest()[:12]


def label_for(sid, endpoint):
    return f's{UUID(sid).hex}-{endpoint}'


def parse_label(label):
    m = re.fullmatch(r's([a-f0-9]{32})-([a-f0-9]{12})', label)
    if not m: raise AccessDenied('Unknown application')
    return str(UUID(hex=m[1])), m[2]


def safe_endpoint(item):
    try:
        u = urlsplit(item['url'])
        return (u.scheme == 'http' and u.hostname == '127.0.0.1' and u.port is not None
                and u.netloc == f'127.0.0.1:{u.port}' and not u.query and not u.fragment
                and (u.path or '/').startswith('/') and not (u.path or '/').startswith('//'))
    except (ValueError, KeyError, TypeError): return False


class GatewayAccess:
    def __init__(self, access, deployment):
        self.access, self.deployment = access, deployment

    def launch(self, browser_token, endpoint, expected_session_id):
        if not isinstance(endpoint, str) or not re.fullmatch(r'[a-f0-9]{12}', endpoint): raise AccessDenied('Unknown application')
        # Live runtime inspection before issuing a short-lived one-use ticket.
        hashed = digest(browser_token)
        row = self.access.adapter.authenticate(hashed, self.access.clock())
        if row['session_id'] != expected_session_id:
            raise AccessDenied('Participant session mismatch')
        if row['state'] != 'RUNNING': raise AccessDenied('Environment unavailable')
        live = self.access.sessions.inspect(row['session_id'])
        if not any(safe_endpoint(x) and endpoint_id(x) == endpoint for x in live.get('access', [])):
            raise AccessDenied('Environment unavailable')
        token = token_urlsafe(32)
        self.access.adapter.gateway_issue(hashed, row['session_id'], endpoint, digest(token), self.access.clock())
        return self.deployment.app_origin(label_for(row['session_id'], endpoint)) + '/_ghde/activate#' + token

    def activate(self, sid, endpoint, ticket):
        token = token_urlsafe(32)
        ttl, path = self.access.adapter.gateway_activate(sid, endpoint, digest(ticket), digest(token), self.access.clock())
        return token, ttl, path

    def target(self, sid, endpoint, cookie):
        return self.access.adapter.gateway_target(sid, endpoint, digest(cookie), self.access.clock())
