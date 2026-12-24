"""Participant authorisation use cases, independent of HTTP and storage."""
from datetime import datetime, timezone
from hashlib import sha256
from secrets import token_urlsafe
from typing import Protocol
from urllib.parse import urlsplit
from uuid import UUID
import re
import sqlite3


class AccessDenied(ValueError):
    pass


class AccessNotFound(ValueError):
    pass


class AccessConflict(ValueError):
    pass


class AccessPort(Protocol):
    def list(self, now: int) -> list[dict]: ...
    def issue(self, session_id: str, digest: str, now: int, expiry: int, invite_expiry: int, replace: bool) -> dict: ...
    def revoke(self, session_id: str, now: int) -> None: ...
    def activate(self, digest: str, browser_digest: str, now: int, expected_session_id: str | None = None) -> tuple[int,str]: ...
    def authenticate(self, digest: str, now: int) -> dict: ...
    def logout(self, digest: str) -> None: ...


def digest(token):
    if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}', token):
        raise AccessDenied('Invalid or expired access')
    return sha256(token.encode('ascii')).hexdigest()


def session_scope(session_id):
    try:
        if str(UUID(session_id)) != session_id:
            raise ValueError()
    except (ValueError,TypeError,AttributeError) as exc:
        raise AccessDenied('Invalid participant session') from exc
    return '/participant/s/' + session_id


def utc_now():
    return int(datetime.now(timezone.utc).timestamp())


class ParticipantAccess:
    def __init__(self, adapter: AccessPort, sessions, clock=utc_now, deployment=None, progress_reader=None, messaging=None, progress_refresher=None, evaluation_reader=None, composite_reader=None, evaluation_requests=None, activity_reader=None, workspace_transfer=None):
        self.adapter, self.sessions, self.clock = adapter, sessions, clock
        self.progress_reader = progress_reader
        self.progress_refresher = progress_refresher
        self.evaluation_reader = evaluation_reader
        self.composite_reader = composite_reader
        self.messaging = messaging
        self.evaluation_requests = evaluation_requests
        self.activity_reader = activity_reader
        self.workspace_transfer = workspace_transfer
        from ..deployment import Deployment
        self.deployment = deployment or Deployment()

    def list(self):
        return {'sessions': self.adapter.list(self.clock()), 'scope': self.deployment.scope,
                'public_base_url': self.deployment.public_base_url}

    def issue(self, session_id, hours, replace=False):
        if type(hours) is not int or not 1 <= hours <= 720 or type(replace) is not bool:
            raise ValueError('Access duration must be 1–720 hours; replace must be boolean')
        now = self.clock()
        token = token_urlsafe(32)
        row = self.adapter.issue(session_id, digest(token), now, now + hours * 3600,
                                 now + min(hours, 24) * 3600, replace)
        return {**row, 'invitation_url': self.deployment.public_base_url + session_scope(session_id) + '/#' + token,
                'scope': self.deployment.scope}

    def revoke(self, session_id):
        self.adapter.revoke(session_id, self.clock())
        return {'status': 'REVOKED'}

    def activate_scoped(self, token, expected_session_id=None):
        if expected_session_id is not None:
            session_scope(expected_session_id)
        browser_token = token_urlsafe(32)
        now = self.clock()
        expiry, sid = self.adapter.activate(digest(token), digest(browser_token), now, expected_session_id)
        return browser_token, expiry - now, sid

    def activate(self, token):
        # Preserve Python API compatibility; the HTTP portal uses activate_scoped.
        browser_token, ttl, _ = self.activate_scoped(token)
        return browser_token, ttl

    def logout(self, token, expected_session_id=None):
        if token:
            try:
                hashed = digest(token)
                if expected_session_id is not None and self.adapter.authenticate(hashed,self.clock())['session_id'] != expected_session_id:
                    raise AccessDenied('Participant session mismatch')
                self.adapter.logout(hashed)
            except AccessDenied:
                pass

    def portal(self, token, expected_session_id=None):
        hashed = digest(token)
        row = self.adapter.authenticate(hashed, self.clock())
        if expected_session_id is not None and row['session_id'] != expected_session_id:
            raise AccessDenied('Participant session mismatch')
        # Never disclose stored ports: resolve only live endpoints for the authorised session.
        links, availability = [], 'NOT_RUNNING'
        if row['state'] == 'RUNNING':
            try:
                live = self.sessions.inspect(row['session_id'])
                for item in live.get('access', []):
                    url = urlsplit(item['url'])
                    if (url.scheme == 'http' and url.hostname == '127.0.0.1' and url.port
                            and not url.username and not url.password and not url.query and not url.fragment):
                        if self.deployment.gateway:
                            from .gateway import endpoint_id, safe_endpoint
                            if safe_endpoint(item):
                                links.append({**{k: item[k] for k in ('service','container_port','type')},
                                              'endpoint': endpoint_id(item), 'path': url.path or '/'})
                        else:
                            links.append({k: item[k] for k in ('service', 'container_port', 'type', 'url')})
                availability = 'READY' if links else 'UNAVAILABLE'
            except (ValueError, OSError):
                availability = 'UNAVAILABLE'
        # Check again after runtime inspection in case access was revoked or replaced.
        current = self.adapter.authenticate(hashed, self.clock())
        if current['session_id'] != row['session_id']:
            raise AccessDenied('Participant session changed')
        if current['state'] != 'RUNNING':
            links, availability = [], 'NOT_RUNNING'
        result={**current, 'access': links, 'availability': availability, 'scope': self.deployment.scope}
        if current['lab_id']=='GHDE-APPSEC-001' and hasattr(self.adapter,'appsec_scope'):
            result['appsec']=self.adapter.appsec_scope(current['session_id'],current['participant_id'])
        return result


    def progress(self, token, expected_session_id, *, refresh=False):
        """Read only the authorised session; never expose trainer reporting endpoints."""
        session_scope(expected_session_id)
        hashed = digest(token)
        row = self.adapter.authenticate(hashed, self.clock())
        if row['session_id'] != expected_session_id:
            raise AccessDenied('Participant session mismatch')
        reader = self.progress_refresher if refresh else self.progress_reader
        if reader is None:
            result = {'session_id': expected_session_id, 'supported': False}
        else:
            result = reader(row)
        # Recheck access after reading the snapshot (revocation, expiry or renewal).
        current = self.adapter.authenticate(hashed, self.clock())
        if current['session_id'] != expected_session_id:
            raise AccessDenied('Participant session changed')
        if (refresh and result.get('source') == 'live' and result.get('status') == 'collected'
                and current['state'] != 'RUNNING'):
            return {'session_id': expected_session_id, 'supported': True, 'provider': 'juice-shop',
                    'source': 'live', 'status': 'not_running', 'observed_at': None}
        return result

    def composite_progress(self, token, expected_session_id, *, refresh=False):
        session_scope(expected_session_id)
        hashed=digest(token)
        row=self.adapter.authenticate(hashed,self.clock())
        if row['session_id']!=expected_session_id:
            raise AccessDenied('Participant session mismatch')
        if self.composite_reader is None:
            result={'session_id':expected_session_id,'supported':False,'components':[],
                    'global':{'percent':None,'status':'not_assigned','complete':False}}
        else:
            try:
                result=self.composite_reader(expected_session_id,
                    observer=self.progress_refresher if refresh else None,include_observation=True)
            except (ValueError,OSError,KeyError,TypeError,sqlite3.Error):
                result={'session_id':expected_session_id,'supported':False,'components':[],
                        'global':{'percent':None,'status':'unavailable','complete':False}}
        current=self.adapter.authenticate(hashed,self.clock())
        if current['session_id']!=expected_session_id:
            raise AccessDenied('Participant session changed')
        if result.get('observation',{}).get('source')=='live' and current['state']!='RUNNING':
            # Never present an in-flight live result as current after shutdown.
            try:
                result=self.composite_reader(expected_session_id,include_observation=True)
            except (ValueError,OSError,KeyError,TypeError,sqlite3.Error):
                result={'session_id':expected_session_id,'supported':False,'components':[],
                        'global':{'percent':None,'status':'unavailable','complete':False}}
            current=self.adapter.authenticate(hashed,self.clock())
            if current['session_id']!=expected_session_id:
                raise AccessDenied('Participant session changed')
        return result

    def activities(self, token, expected_session_id):
        session_scope(expected_session_id)
        hashed = digest(token)
        row = self.adapter.authenticate(hashed, self.clock())
        if row['session_id'] != expected_session_id:
            raise AccessDenied('Participant session mismatch')
        try:
            result = self.activity_reader(expected_session_id, participant=True) if self.activity_reader else {
                'session_id': expected_session_id, 'supported': False, 'activities': []}
        except (ValueError, OSError, KeyError, TypeError, sqlite3.Error):
            # Do not reveal server paths, catalogue errors or an invalid configuration.
            result = {'session_id': expected_session_id, 'supported': False, 'status': 'unavailable', 'activities': []}
        current = self.adapter.authenticate(hashed, self.clock())
        if current['session_id'] != expected_session_id:
            raise AccessDenied('Participant session changed')
        return result

    def evaluation(self, token, expected_session_id, offset=0):
        """Published results only, scoped before and after the database read."""
        session_scope(expected_session_id)
        hashed=digest(token)
        row=self.adapter.authenticate(hashed,self.clock())
        if row['session_id']!=expected_session_id:
            raise AccessDenied('Participant session mismatch')
        result=((self.evaluation_reader(row,offset) if offset else self.evaluation_reader(row)) if self.evaluation_reader else
                {'session_id':expected_session_id,'published':None,'history':[],'has_more':False})
        if self.workspace_transfer is not None:
            try:
                options=self.workspace_transfer.evaluation_data_options(expected_session_id)
                result={**result,'evaluation_data_exports':options,
                        'deliverable_evaluations':[o['evaluation_id'] for o in options if o['format']=='zip']}
            except (ValueError,OSError,KeyError,TypeError,sqlite3.Error):
                result={**result,'evaluation_data_exports':[],'deliverable_evaluations':[]}
        current=self.adapter.authenticate(hashed,self.clock())
        if current['session_id']!=expected_session_id:
            raise AccessDenied('Participant session changed')
        return result
 
    def transfer_authorize(self, token, expected_session_id):
        session_scope(expected_session_id)
        row=self.adapter.authenticate(digest(token),self.clock())
        if row['session_id']!=expected_session_id:
            raise AccessDenied('Participant session mismatch')
        return row

    def transfer(self, token, expected_session_id, operation, **kwargs):
        def authorize():
            return self.transfer_authorize(token,expected_session_id)
        authorize()
        if self.workspace_transfer is None:
            raise ValueError('Workspace transfer not configured')
        return self.workspace_transfer.execute(expected_session_id,operation,authorize,**kwargs)


    def review_requests(self, token, expected_session_id, operation='list', data=None, request_id=None):
        session_scope(expected_session_id)
        hashed=digest(token)
        def authorize(db):
            # Recheck credentials in the same DB transaction as request mutation.
            row=self.adapter.authenticate_in_transaction(db,hashed,self.clock())
            if row['session_id']!=expected_session_id:
                raise AccessDenied('Participant session mismatch')
        if self.evaluation_requests is None:
            # Older injected adapters still check the participant identity.
            row=self.adapter.authenticate(hashed,self.clock())
            if row['session_id']!=expected_session_id:raise AccessDenied('Participant session mismatch')
            if operation=='list':return {'session_id':expected_session_id,'evaluators':[],'requests':[],'snapshot_available':False}
            raise ValueError('Evaluation requests not configured')
        row=self.adapter.authenticate(hashed,self.clock())
        if row['session_id']!=expected_session_id:raise AccessDenied('Participant session mismatch')
        svc=self.evaluation_requests
        if operation=='list':return svc.participant(expected_session_id,authorize)
        if operation=='submit':return svc.submit(expected_session_id,data,authorize)
        if operation=='cancel':return svc.transition(expected_session_id,request_id,'cancel',data,authorize)
        raise ValueError('Unknown evaluation request operation')
