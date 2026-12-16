"""Additive SQLite learning schema on the existing session DB.

The component has its own schema version. Session lifecycle never deletes
attempts or artifact metadata. All rows derive participant/group from session.
"""
import json
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from uuid import uuid4

from ..validation import ValidationError
from .manifest import canonical_json
from .models import StoredArtifact

SCHEMA = (
    '''CREATE TABLE IF NOT EXISTS learning_schema (
        singleton INTEGER PRIMARY KEY CHECK(singleton=1), version INTEGER NOT NULL)''',
    '''CREATE TABLE IF NOT EXISTS learning_attempts (
        id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE RESTRICT,
        exercise_id TEXT NOT NULL, lab_id TEXT NOT NULL, lab_version TEXT NOT NULL,
        learning_version TEXT NOT NULL, manifest_sha256 TEXT NOT NULL,
        exercise_definition TEXT NOT NULL, number INTEGER NOT NULL CHECK(number>0),
        created_at TEXT NOT NULL, UNIQUE(session_id,exercise_id,number))''',
    '''CREATE TABLE IF NOT EXISTS learning_events (
        id TEXT PRIMARY KEY, attempt_id TEXT NOT NULL REFERENCES learning_attempts(id) ON DELETE RESTRICT,
        event_type TEXT NOT NULL, source TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL)''',
    '''CREATE TABLE IF NOT EXISTS learning_artifacts (
        id TEXT PRIMARY KEY, attempt_id TEXT NOT NULL REFERENCES learning_attempts(id) ON DELETE RESTRICT,
        name TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('file','directory')),
        media_type TEXT NOT NULL, sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL CHECK(size_bytes>=0),
        source_bytes INTEGER NOT NULL CHECK(source_bytes>=0), entry_count INTEGER NOT NULL CHECK(entry_count>=0),
        label TEXT, source TEXT NOT NULL, created_at TEXT NOT NULL)''',
    '''CREATE TABLE IF NOT EXISTS learning_assessments (
        id TEXT PRIMARY KEY, attempt_id TEXT NOT NULL REFERENCES learning_attempts(id) ON DELETE RESTRICT,
        score REAL NOT NULL CHECK(score>=0), max_score REAL NOT NULL CHECK(max_score>0 AND score<=max_score),
        feedback TEXT NOT NULL, source TEXT NOT NULL, created_at TEXT NOT NULL)''',
    'CREATE INDEX IF NOT EXISTS learning_assessments_attempt ON learning_assessments(attempt_id)',
    'CREATE INDEX IF NOT EXISTS learning_events_attempt ON learning_events(attempt_id)',
    'CREATE INDEX IF NOT EXISTS learning_artifacts_attempt ON learning_artifacts(attempt_id)',
)


def now():
    return datetime.now(timezone.utc).isoformat()


def decode(row, *fields):
    data = dict(row)
    for field in fields:
        data[field] = json.loads(data[field])
    return data


class SQLiteLearningStore:
    def __init__(self, session_repository):
        self.sessions = session_repository

    @contextmanager
    def connect(self):
        with self.sessions.connect() as db:
            with db:
                db.execute('BEGIN IMMEDIATE')
                db.execute(SCHEMA[0])
                version = db.execute('SELECT version FROM learning_schema WHERE singleton=1').fetchone()
                if version is not None and version[0] != 1:
                    raise ValidationError(f'Unsupported learning DB schema version: {version[0]}')
                for sql in SCHEMA[1:]:
                    db.execute(sql)
                db.execute('INSERT OR IGNORE INTO learning_schema VALUES (1,1)')
            yield db

    @staticmethod
    def _session(db, session_id):
        row = db.execute('SELECT * FROM sessions WHERE id=?', (session_id,)).fetchone()
        if row is None:
            raise ValidationError(f'Unknown session: {session_id}')
        return row

    @staticmethod
    def _attempt(db, attempt_id):
        row = db.execute('''SELECT a.*,s.group_id,s.participant_id
                            FROM learning_attempts a JOIN sessions s ON s.id=a.session_id
                            WHERE a.id=?''', (attempt_id,)).fetchone()
        if row is None:
            raise ValidationError(f'Unknown learning attempt: {attempt_id}')
        return decode(row, 'exercise_definition')

    def create_attempt(self, session_id, definition, exercise):
        with self.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            session = self._session(db, session_id)
            if (session['lab_id'], session['lab_version']) != (definition['lab_id'], definition['lab_version']):
                raise ValidationError('Session is pinned to a different lab version')
            number = db.execute('SELECT COALESCE(MAX(number),0)+1 FROM learning_attempts WHERE session_id=? AND exercise_id=?',
                                (session_id, exercise['id'])).fetchone()[0]
            aid = str(uuid4())
            db.execute('''INSERT INTO learning_attempts
                       (id,session_id,exercise_id,lab_id,lab_version,learning_version,manifest_sha256,exercise_definition,number,created_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?)''',
                       (aid, session_id, exercise['id'], definition['lab_id'], definition['lab_version'], definition['learning_version'], definition['manifest_sha256'],
                        canonical_json(exercise), number, now()))
            return self._attempt(db, aid)

    def list_attempts(self, session_id):
        with self.connect() as db, db:
            self._session(db, session_id)
            rows = db.execute('SELECT id FROM learning_attempts WHERE session_id=? ORDER BY exercise_id,number', (session_id,)).fetchall()
            return [self._attempt(db, r['id']) for r in rows]

    def detail(self, attempt_id):
        with self.connect() as db, db:
            db.execute('BEGIN')
            a = self._attempt(db, attempt_id)
            a['events'] = [decode(r, 'payload') for r in db.execute('SELECT * FROM learning_events WHERE attempt_id=? ORDER BY created_at,id', (attempt_id,))]
            a['artifacts'] = [dict(r) for r in db.execute('SELECT * FROM learning_artifacts WHERE attempt_id=? ORDER BY created_at,id', (attempt_id,))]
            a['assessments'] = [dict(r) for r in db.execute('SELECT * FROM learning_assessments WHERE attempt_id=? ORDER BY created_at,id', (attempt_id,))]
            return a

    def record_assessment(self, attempt_id, score, feedback):
        with self.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            attempt = self._attempt(db, attempt_id)
            maximum = attempt['exercise_definition'].get('max_score')
            if maximum is None or not 0 <= score <= maximum:
                raise ValidationError('Score outside the attempt scale, or exercise is ungraded')
            record = {'id': str(uuid4()), 'attempt_id': attempt_id, 'score': score, 'max_score': maximum,
                      'feedback': feedback, 'source': 'trainer_local', 'created_at': now()}
            db.execute('INSERT INTO learning_assessments VALUES (:id,:attempt_id,:score,:max_score,:feedback,:source,:created_at)', record)
            return record

    def record_event(self, attempt_id, event_type, payload, *, source="trainer_local"):
        with self.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            self._attempt(db, attempt_id)
            record = {'id': str(uuid4()), 'attempt_id': attempt_id, 'event_type': event_type,
                      'source': source, 'payload': payload, 'created_at': now()}
            db.execute('INSERT INTO learning_events VALUES (?,?,?,?,?,?)',
                       (record['id'], attempt_id, event_type, record['source'], canonical_json(payload), record['created_at']))
            return record

    def record_artifact(self, attempt_id, artifact, label, *, source="trainer_local"):
        with self.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            self._attempt(db, attempt_id)
            record = {**asdict(artifact), 'attempt_id': attempt_id, 'label': label,
                      'source': source, 'created_at': now()}
            db.execute('''INSERT INTO learning_artifacts
                       (id,attempt_id,name,kind,media_type,sha256,size_bytes,source_bytes,entry_count,label,source,created_at)
                       VALUES (:id,:attempt_id,:name,:kind,:media_type,:sha256,:size_bytes,:source_bytes,:entry_count,:label,:source,:created_at)''', record)
            return record

    def get_artifact(self, artifact_id):
        with self.connect() as db:
            row = db.execute('''SELECT id,name,kind,media_type,sha256,size_bytes,source_bytes,entry_count
                                FROM learning_artifacts WHERE id=?''', (artifact_id,)).fetchone()
            if row is None:
                raise ValidationError(f'Unknown artifact: {artifact_id}')
            return StoredArtifact(**dict(row))
