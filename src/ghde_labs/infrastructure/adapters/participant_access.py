"""Additive feature table in the existing SQLite database; hashes only."""
from contextlib import contextmanager
from ...storage import SessionRepository
from ...application.participant_access import AccessDenied, AccessConflict, AccessNotFound

SCHEMA = '''CREATE TABLE IF NOT EXISTS participant_access_v1 (
 session_id TEXT PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
 created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL,
 invite_hash TEXT NOT NULL UNIQUE, invite_expires_at INTEGER NOT NULL,
 used_at INTEGER, revoked_at INTEGER, browser_hash TEXT UNIQUE
)'''

SELECT = '''SELECT s.id AS session_id, s.group_id, g.name AS group_name, s.participant_id,
 p.display_name, s.lab_id, s.lab_version, s.state,
 a.created_at, a.expires_at, a.invite_expires_at, a.used_at, a.revoked_at,
 CASE WHEN a.browser_hash IS NULL THEN 0 ELSE 1 END AS browser_active
 FROM sessions s JOIN groups g ON g.id=s.group_id
 JOIN participants p ON p.id=s.participant_id
 LEFT JOIN participant_access_v1 a ON a.session_id=s.id'''


def public(row, now):
    d = dict(row)
    if d['created_at'] is None: status = 'NOT_GENERATED'
    elif d['revoked_at'] is not None: status = 'REVOKED'
    elif d['expires_at'] <= now: status = 'EXPIRED'
    elif d['used_at'] is None: status = 'INVITED' if d['invite_expires_at'] > now else 'INVITATION_EXPIRED'
    else: status = 'ACTIVE' if d['browser_active'] else 'SIGNED_OUT'
    return {**d, 'status': status}


class SQLiteParticipantAccessAdapter:
    def __init__(self, path):
        self.repo = SessionRepository(path)

    @contextmanager
    def transaction(self):
        with self.repo.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            db.execute(SCHEMA)
            yield db

    def list(self, now):
        with self.transaction() as db:
            return [public(r, now) for r in db.execute(SELECT + ' WHERE NOT EXISTS (SELECT 1 FROM withdrawn_lab_assignments w WHERE w.session_id=s.id) ORDER BY s.group_id,s.participant_id,s.lab_id')]

    def issue(self, session_id, digest, now, expiry, invite_expiry, replace):
        with self.transaction() as db:
            row = db.execute(SELECT + ' WHERE s.id=?', (session_id,)).fetchone()
            if row is None or db.execute('SELECT 1 FROM withdrawn_lab_assignments WHERE session_id=?',(session_id,)).fetchone():
                raise AccessNotFound('Unknown or withdrawn session')
            if public(row, now)['status'] in ('INVITED', 'ACTIVE') and not replace:
                raise AccessConflict('Active access exists; explicit renewal required')
            db.execute('''INSERT INTO participant_access_v1(session_id,created_at,expires_at,invite_hash,invite_expires_at)
                VALUES(?,?,?,?,?) ON CONFLICT(session_id) DO UPDATE SET created_at=excluded.created_at,
                expires_at=excluded.expires_at,invite_hash=excluded.invite_hash,invite_expires_at=excluded.invite_expires_at,
                used_at=NULL,revoked_at=NULL,browser_hash=NULL''', (session_id, now, expiry, digest, invite_expiry))
            return public(db.execute(SELECT + ' WHERE s.id=?', (session_id,)).fetchone(), now)

    def revoke(self, session_id, now):
        with self.transaction() as db:
            changed = db.execute('UPDATE participant_access_v1 SET revoked_at=?,browser_hash=NULL WHERE session_id=?', (now, session_id)).rowcount
            if not changed: raise AccessNotFound('No access to revoke')

    def activate(self, digest, browser_digest, now, expected_session_id=None):
        with self.transaction() as db:
            row = db.execute('''SELECT session_id,expires_at FROM participant_access_v1
                WHERE invite_hash=? AND used_at IS NULL AND revoked_at IS NULL
                AND invite_expires_at>? AND expires_at>?''', (digest, now, now)).fetchone()
            if row is None or (expected_session_id is not None and row['session_id'] != expected_session_id):
                raise AccessDenied('Invalid or expired invitation')
            db.execute('UPDATE participant_access_v1 SET used_at=?,browser_hash=? WHERE session_id=?', (now,browser_digest,row['session_id']))
            return row['expires_at'], row['session_id']

    def authenticate(self, digest, now):
        with self.transaction() as db:
            return self.authenticate_in_transaction(db, digest, now)

    @staticmethod
    def authenticate_in_transaction(db, digest, now):
        row = db.execute(SELECT + ' WHERE a.browser_hash=? AND a.revoked_at IS NULL AND a.expires_at>? AND a.used_at IS NOT NULL', (digest, now)).fetchone()
        if row is None: raise AccessDenied('Invalid or expired access')
        return {k: row[k] for k in ('session_id','group_id','group_name','participant_id','display_name','lab_id','lab_version','state','expires_at')}

    def appsec_scope(self,session_id,participant_id):
        # Called by the authorised portal view only, not by gateway request authentication.
        from ...learning.appsec import AppsecStore
        with self.repo.connect() as db,db:
            db.execute('BEGIN IMMEDIATE')
            config=AppsecStore.session(db,session_id,participant_id)
            labels={}
            import json
            for row in db.execute('SELECT provider,items FROM appsec_catalogues'):
                requested=set(config['profile'][row['provider']]['keys'])
                labels[row['provider']]={i['key']:i['name'] for i in json.loads(row['items']) if i['key'] in requested}
            return {**config,'labels':labels}

    def logout(self, digest):
        with self.transaction() as db:
            db.execute('UPDATE participant_access_v1 SET browser_hash=NULL WHERE browser_hash=?', (digest,))

    def _gateway_schema(self, db):
        db.execute('''CREATE TABLE IF NOT EXISTS gateway_grants_v1 (
            session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
            endpoint TEXT NOT NULL, browser_hash TEXT NOT NULL,
            ticket_hash TEXT UNIQUE, ticket_expires INTEGER NOT NULL,
            cookie_hash TEXT UNIQUE, PRIMARY KEY(session_id, endpoint))''')

    @staticmethod
    def _gateway_endpoint(db, sid, endpoint):
        import json
        from ...application.gateway import endpoint_id, safe_endpoint
        row = db.execute('''SELECT s.state, r.details FROM sessions s LEFT JOIN session_resources r
                           ON s.id=r.session_id WHERE s.id=?''', (sid,)).fetchone()
        if row is None or row['state'] != 'RUNNING': raise AccessDenied('Environment unavailable')
        details = json.loads(row['details'] or '{}')
        matches = [x for x in details.get('access', []) if safe_endpoint(x) and endpoint_id(x) == endpoint]
        if len(matches) != 1: raise AccessDenied('Environment unavailable')
        return matches[0]['url']

    def gateway_issue(self, browser_hash, sid, endpoint, ticket_hash, now):
        with self.transaction() as db:
            self._gateway_schema(db)
            a = db.execute('''SELECT 1 FROM participant_access_v1 WHERE session_id=? AND browser_hash=?
                AND revoked_at IS NULL AND expires_at>? AND used_at IS NOT NULL''', (sid,browser_hash,now)).fetchone()
            if not a: raise AccessDenied('Invalid or expired access')
            self._gateway_endpoint(db,sid,endpoint)
            db.execute('''INSERT INTO gateway_grants_v1 VALUES(?,?,?,?,?,NULL)
                ON CONFLICT(session_id,endpoint) DO UPDATE SET browser_hash=excluded.browser_hash,
                ticket_hash=excluded.ticket_hash,ticket_expires=excluded.ticket_expires,cookie_hash=NULL''',
                (sid,endpoint,browser_hash,ticket_hash,now+60))

    def gateway_activate(self, sid, endpoint, ticket_hash, cookie_hash, now):
        from urllib.parse import urlsplit
        with self.transaction() as db:
            self._gateway_schema(db)
            row = db.execute('''SELECT a.expires_at FROM gateway_grants_v1 g JOIN participant_access_v1 a
                ON a.session_id=g.session_id AND a.browser_hash=g.browser_hash
                WHERE g.session_id=? AND g.endpoint=? AND g.ticket_hash=? AND g.ticket_expires>?
                AND a.revoked_at IS NULL AND a.expires_at>? AND a.used_at IS NOT NULL''',
                (sid,endpoint,ticket_hash,now,now)).fetchone()
            if not row: raise AccessDenied('Invalid or expired launch')
            target = self._gateway_endpoint(db,sid,endpoint)
            db.execute('UPDATE gateway_grants_v1 SET ticket_hash=NULL,cookie_hash=? WHERE session_id=? AND endpoint=?',
                       (cookie_hash,sid,endpoint))
            return row['expires_at']-now, urlsplit(target).path or '/'

    def gateway_target(self, sid, endpoint, cookie_hash, now):
        import sqlite3
        from contextlib import closing
        try:
            with closing(sqlite3.connect(self.repo.path.resolve().as_uri()+'?mode=ro', uri=True, timeout=5)) as db:
                db.row_factory = sqlite3.Row
                db.execute('BEGIN')
                row = db.execute('''SELECT 1 FROM gateway_grants_v1 g JOIN participant_access_v1 a
                    ON a.session_id=g.session_id AND a.browser_hash=g.browser_hash
                    WHERE g.session_id=? AND g.endpoint=? AND g.cookie_hash=?
                    AND a.revoked_at IS NULL AND a.expires_at>? AND a.used_at IS NOT NULL''', (sid,endpoint,cookie_hash,now)).fetchone()
                if not row: raise AccessDenied('Invalid or expired access')
                return self._gateway_endpoint(db,sid,endpoint)
        except sqlite3.Error as exc:
            raise AccessDenied('Environment unavailable') from exc
