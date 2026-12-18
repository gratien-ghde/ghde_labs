"""SQLite messaging adapter. Identity and access are verified in the same
transaction as the read or write, using the existing invitation credentials.
No data is keyed to the lifetime of a Docker container or an attempt.
"""
from contextlib import contextmanager, closing
from datetime import datetime, timezone
import sqlite3

from ...storage import SessionRepository
from ...application.participant_access import AccessDenied
from ...application.messaging import ChatNotFound, ChatUnavailable, ChatRateLimit, DEFAULT_SETTINGS
from .participant_access import SCHEMA as ACCESS_SCHEMA

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS chat_v1_settings (
        group_id TEXT PRIMARY KEY REFERENCES groups(id) ON DELETE CASCADE,
        enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
        allow_private INTEGER NOT NULL CHECK(allow_private IN (0,1)),
        allow_group INTEGER NOT NULL CHECK(allow_group IN (0,1))
    )""",
    """CREATE TABLE IF NOT EXISTS chat_v1_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        group_id TEXT NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
        channel TEXT NOT NULL CHECK(channel IN ('private','group')),
        target_pid TEXT NOT NULL,
        sender_pid TEXT NOT NULL,
        sender_name TEXT NOT NULL,
        sender_role TEXT NOT NULL CHECK(sender_role IN ('trainer','participant')),
        text TEXT NOT NULL CHECK(length(text) BETWEEN 1 AND 2000),
        created_at TEXT NOT NULL,
        created_epoch INTEGER NOT NULL,
        CHECK((channel='group' AND target_pid='') OR (channel='private' AND target_pid!='')),
        CHECK((sender_role='trainer' AND sender_pid='') OR (sender_role='participant' AND sender_pid!=''))
    )""",
    """CREATE INDEX IF NOT EXISTS chat_v1_conversation ON chat_v1_messages(group_id,channel,target_pid,id)""",
    """CREATE INDEX IF NOT EXISTS chat_v1_sender ON chat_v1_messages(group_id,sender_role,sender_pid,created_epoch)""",
    """CREATE TABLE IF NOT EXISTS chat_v1_reads (
        group_id TEXT NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
        channel TEXT NOT NULL,
        target_pid TEXT NOT NULL,
        reader_pid TEXT NOT NULL,
        last_id INTEGER NOT NULL,
        PRIMARY KEY(group_id,channel,target_pid,reader_pid)
    )""",
)


def has_history(db, group_id, participant_id=None):
    """Keep archived identities from being reused for an old conversation."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='chat_v1_messages'").fetchone():
        return False
    return bool(db.execute("""SELECT 1 FROM chat_v1_messages
        WHERE group_id=? AND (? IS NULL OR target_pid=? OR sender_pid=?) LIMIT 1""",
        (group_id, participant_id, participant_id, participant_id)).fetchone())


class SQLiteMessagingAdapter:
    def __init__(self, path):
        self.path = path
        with SessionRepository(path).connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            db.execute(ACCESS_SCHEMA)
            for sql in SCHEMA:
                db.execute(sql)

    @contextmanager
    def transaction(self, write=False):
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield db

    @staticmethod
    def _group(db, gid):
        group = db.execute("""SELECT id,name FROM groups g WHERE id=?
            AND NOT EXISTS(SELECT 1 FROM archived_groups a WHERE a.group_id=g.id)""", (gid,)).fetchone()
        if group is None:
            raise ChatNotFound('Unknown active group')
        return dict(group)

    @staticmethod
    def _member(db, gid, pid):
        member = db.execute("""SELECT p.id,p.display_name FROM memberships m JOIN participants p ON p.id=m.participant_id
            WHERE m.group_id=? AND m.participant_id=? AND NOT EXISTS(
                SELECT 1 FROM archived_memberships a WHERE a.group_id=m.group_id AND a.participant_id=m.participant_id)""", (gid,pid)).fetchone()
        if member is None:
            raise ChatNotFound('Unknown active participant')
        return dict(member)

    @staticmethod
    def _actor(db, scope, gid, now):
        if scope is None:
            return gid, '', 'Formateur', 'trainer'
        sid, browser_hash = scope
        row = db.execute("""SELECT s.group_id,s.participant_id,p.display_name
            FROM participant_access_v1 a JOIN sessions s ON s.id=a.session_id
            JOIN memberships m ON m.group_id=s.group_id AND m.participant_id=s.participant_id
            JOIN participants p ON p.id=s.participant_id
            WHERE s.id=? AND a.browser_hash=? AND a.revoked_at IS NULL
            AND a.expires_at>? AND a.used_at IS NOT NULL
            AND NOT EXISTS(SELECT 1 FROM withdrawn_lab_assignments w WHERE w.session_id=s.id)
            AND NOT EXISTS(SELECT 1 FROM archived_groups g WHERE g.group_id=s.group_id)
            AND NOT EXISTS(SELECT 1 FROM archived_memberships x WHERE x.group_id=s.group_id AND x.participant_id=s.participant_id)""",
            (sid,browser_hash,now)).fetchone()
        if row is None:
            raise AccessDenied('Invalid or expired invitation')
        return row['group_id'],row['participant_id'],row['display_name'],'participant'

    @staticmethod
    def _settings(db, gid):
        row = db.execute('SELECT enabled,allow_private,allow_group FROM chat_v1_settings WHERE group_id=?',(gid,)).fetchone()
        return dict(DEFAULT_SETTINGS) if row is None else dict(zip(DEFAULT_SETTINGS,(bool(v) for v in row)))

    def get_settings(self, gid):
        with self.transaction() as db:
            self._group(db,gid)
            return self._settings(db,gid)

    def configure(self, gid, config):
        with self.transaction(True) as db:
            self._group(db,gid)
            db.execute("""INSERT INTO chat_v1_settings VALUES (?,?,?,?) ON CONFLICT(group_id)
                DO UPDATE SET enabled=excluded.enabled,allow_private=excluded.allow_private,allow_group=excluded.allow_group""",
                (gid,int(config['enabled']),int(config['private']),int(config['group'])))
            return config

    @staticmethod
    def _read_marker(db,gid,channel,target,viewer):
        row = db.execute("""SELECT last_id FROM chat_v1_reads WHERE group_id=? AND channel=? AND target_pid=? AND reader_pid=?""",
            (gid,channel,target,viewer)).fetchone()
        return row[0] if row else 0

    @classmethod
    def _conversation(cls,db,gid,channel,target,viewer,label):
        last = db.execute("""SELECT text,id,created_at FROM chat_v1_messages WHERE group_id=? AND channel=? AND target_pid=?
            ORDER BY id DESC LIMIT 1""",(gid,channel,target)).fetchone()
        unread = db.execute("""SELECT COUNT(*) FROM chat_v1_messages WHERE group_id=? AND channel=? AND target_pid=?
            AND id>? AND sender_pid!=?""",(gid,channel,target,cls._read_marker(db,gid,channel,target,viewer),viewer)).fetchone()[0]
        return {'channel':channel,'participant_id':target or None,'label':label,'unread':unread,
                'preview':last['text'][:140] if last else '', 'last_id':last['id'] if last else None,
                'last_at':last['created_at'] if last else None}

    def _conversations(self, db, gid, viewer, config):
        if not config['enabled']:
            return []
        rows = []
        if config['group']:
            rows.append(self._conversation(db,gid,'group','',viewer,'Discussion de groupe'))
        if config['private']:
            if viewer:
                rows.append(self._conversation(db,gid,'private',viewer,viewer,'Formateur'))
            else:
                for p in db.execute("""SELECT p.id,p.display_name FROM memberships m JOIN participants p ON p.id=m.participant_id
                    WHERE m.group_id=? AND NOT EXISTS(SELECT 1 FROM archived_memberships a
                    WHERE a.group_id=m.group_id AND a.participant_id=m.participant_id) ORDER BY p.display_name,p.id""",(gid,)):
                    rows.append(self._conversation(db,gid,'private',p['id'],viewer,p['display_name']))
        return rows

    def summary(self):
        """One bounded summary query, no message bodies on the navigation badge."""
        with self.transaction() as db:
            groups=[]
            for row in db.execute("""SELECT g.id,g.name,COALESCE(s.enabled,1) enabled,
                COALESCE(s.allow_private,1) allow_private,COALESCE(s.allow_group,1) allow_group,
                (SELECT COUNT(*) FROM chat_v1_messages m LEFT JOIN chat_v1_reads r
                    ON r.group_id=m.group_id AND r.channel=m.channel AND r.target_pid=m.target_pid AND r.reader_pid=''
                    WHERE m.group_id=g.id AND m.sender_role='participant'
                    AND m.id>COALESCE(r.last_id,0) AND COALESCE(s.enabled,1)=1
                    AND ((m.channel='group' AND COALESCE(s.allow_group,1)=1) OR
                    (m.channel='private' AND COALESCE(s.allow_private,1)=1 AND EXISTS(
                        SELECT 1 FROM memberships mm WHERE mm.group_id=m.group_id AND mm.participant_id=m.target_pid
                        AND NOT EXISTS(SELECT 1 FROM archived_memberships a WHERE a.group_id=mm.group_id
                            AND a.participant_id=mm.participant_id))))) unread
                FROM groups g LEFT JOIN chat_v1_settings s ON s.group_id=g.id
                WHERE NOT EXISTS(SELECT 1 FROM archived_groups a WHERE a.group_id=g.id) ORDER BY g.name,g.id"""):
                groups.append({'id':row['id'],'name':row['name'],'unread':row['unread'],
                    'settings':{'enabled':bool(row['enabled']),'private':bool(row['allow_private']),'group':bool(row['allow_group'])}})
            return {'groups':groups,'unread':sum(g['unread'] for g in groups)}

    @staticmethod
    def _public(row, viewer):
        return {k:row[k] for k in ('id','sender_name','sender_role','text','created_at')} | {'mine':row['sender_pid']==viewer}

    def invoke(self, scope, gid, operation, channel, target, value, before, clock):
        with self.transaction(operation in ('send','read')) as db:
            now = clock()
            gid, viewer, name, role = self._actor(db,scope,gid,now)
            group = self._group(db,gid)
            config = self._settings(db,gid)
            if operation == 'conversations':
                rows=self._conversations(db,gid,viewer,config)
                if scope is not None:
                    # No arbitrary peer target is exposed or accepted by the participant API.
                    for row in rows:
                        row.pop('participant_id',None)
                return {'group':group,'settings':config,'conversations':rows,'unread':sum(r['unread'] for r in rows)}
            if not config['enabled'] or not config[channel]:
                raise ChatUnavailable('Messaging channel disabled')
            target = (viewer if scope is not None else target) if channel=='private' else ''
            if channel=='private':
                self._member(db,gid,target)
            if operation == 'history':
                rows=list(db.execute("""SELECT * FROM chat_v1_messages WHERE group_id=? AND channel=? AND target_pid=?
                    AND (? IS NULL OR id<?) ORDER BY id DESC LIMIT 101""",(gid,channel,target,before,before)))
                more=len(rows)>100
                return {'messages':[self._public(r,viewer) for r in reversed(rows[:100])],
                    'has_older':more}
            if operation == 'read':
                if not db.execute("""SELECT 1 FROM chat_v1_messages WHERE group_id=? AND channel=? AND target_pid=? AND id=?""",
                    (gid,channel,target,value)).fetchone():
                    raise ChatNotFound('Message not found in conversation')
                db.execute("""INSERT INTO chat_v1_reads VALUES (?,?,?,?,?) ON CONFLICT(group_id,channel,target_pid,reader_pid)
                    DO UPDATE SET last_id=MAX(last_id,excluded.last_id)""",(gid,channel,target,viewer,value))
                return {'read_through':value}
            if operation == 'send':
                count=db.execute("""SELECT COUNT(*) FROM chat_v1_messages WHERE group_id=? AND sender_role=?
                    AND sender_pid=? AND created_epoch>?""",(gid,role,viewer,now-60)).fetchone()[0]
                if count>=30:
                    raise ChatRateLimit('Too many messages; retry in one minute')
                mid=db.execute("""INSERT INTO chat_v1_messages(group_id,channel,target_pid,sender_pid,sender_name,
                    sender_role,text,created_at,created_epoch) VALUES (?,?,?,?,?,?,?,?,?)""",
                    (gid,channel,target,viewer,name,role,value,datetime.fromtimestamp(now,timezone.utc).isoformat(),now)).lastrowid
                return self._public(db.execute('SELECT * FROM chat_v1_messages WHERE id=?',(mid,)).fetchone(),viewer)
            raise ValueError('Invalid operation')
