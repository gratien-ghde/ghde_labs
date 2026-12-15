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
            return [public(r, now) for r in db.execute(SELECT + ' ORDER BY s.group_id,s.participant_id,s.lab_id')]

    def issue(self, session_id, digest, now, expiry, invite_expiry, replace):
        with self.transaction() as db:
            row = db.execute(SELECT + ' WHERE s.id=?', (session_id,)).fetchone()
            if row is None:
                raise AccessNotFound('Unknown session')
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

    def activate(self, digest, browser_digest, now):
        with self.transaction() as db:
            row = db.execute('''SELECT session_id,expires_at FROM participant_access_v1
                WHERE invite_hash=? AND used_at IS NULL AND revoked_at IS NULL
                AND invite_expires_at>? AND expires_at>?''', (digest, now, now)).fetchone()
            if row is None: raise AccessDenied('Invalid or expired invitation')
            db.execute('UPDATE participant_access_v1 SET used_at=?,browser_hash=? WHERE session_id=?', (now,browser_digest,row['session_id']))
            return row['expires_at']

    def authenticate(self, digest, now):
        with self.transaction() as db:
            row = db.execute(SELECT + ' WHERE a.browser_hash=? AND a.revoked_at IS NULL AND a.expires_at>? AND a.used_at IS NOT NULL', (digest, now)).fetchone()
            if row is None: raise AccessDenied('Invalid or expired access')
            # Only participant-facing information, not admin metadata.
            return {k: row[k] for k in ('session_id','group_name','display_name','lab_id','lab_version','state','expires_at')}

    def logout(self, digest):
        with self.transaction() as db:
            db.execute('UPDATE participant_access_v1 SET browser_hash=NULL WHERE browser_hash=?', (digest,))
