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
    '''CREATE TABLE IF NOT EXISTS learning_correction_releases (
        id TEXT PRIMARY KEY, batch_id TEXT NOT NULL,
        session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE RESTRICT,
        group_id TEXT NOT NULL, participant_id TEXT NOT NULL, lab_id TEXT NOT NULL, lab_version TEXT NOT NULL,
        target_path TEXT NOT NULL, released_by TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('pending','published','partial','failed')),
        files_json TEXT NOT NULL, error TEXT, created_at TEXT NOT NULL)''',
    'CREATE INDEX IF NOT EXISTS learning_correction_releases_session ON learning_correction_releases(session_id,created_at)',
    'CREATE INDEX IF NOT EXISTS learning_correction_releases_batch ON learning_correction_releases(batch_id)',
    '''CREATE TABLE IF NOT EXISTS learning_document_deliveries (
        id TEXT PRIMARY KEY, batch_id TEXT NOT NULL,
        session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE RESTRICT,
        group_id TEXT NOT NULL, participant_id TEXT NOT NULL, lab_id TEXT NOT NULL, lab_version TEXT NOT NULL,
        target_path TEXT NOT NULL, released_by TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('pending','delivered','failed')),
        files_json TEXT NOT NULL, error TEXT, created_at TEXT NOT NULL, completed_at TEXT,
        UNIQUE(batch_id,session_id))''',
    'CREATE INDEX IF NOT EXISTS learning_document_deliveries_session ON learning_document_deliveries(session_id,created_at)',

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
                current = version[0] if version is not None else 0
                if current not in (0, 1, 2, 3):
                    raise ValidationError(f'Unsupported learning DB schema version: {current}')
                for sql in SCHEMA[1:]:
                    db.execute(sql)
                if current == 0:
                    db.execute('INSERT INTO learning_schema VALUES (1,3)')
                elif current < 3:
                    db.execute('UPDATE learning_schema SET version=3 WHERE singleton=1')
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
            if db.execute('SELECT 1 FROM withdrawn_lab_assignments WHERE session_id=?',(session_id,)).fetchone():
                raise ValidationError('Lab assignment withdrawn')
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

    def latest_collection_attempt(self, session_id, exercise_id, *, evaluation_id=None, learning_version=None):
        """Latest pinned attempt, not merely the last successful capture.

        A generated deliverable exercise is shared by evaluator instances;
        filter its pinned evaluator ID before choosing the latest attempt.
        """
        with self.connect() as db:
            self._session(db, session_id)
            row = db.execute("""
                SELECT id FROM learning_attempts
                WHERE session_id=? AND exercise_id=?
                  AND (? IS NULL OR learning_version=?)
                  AND (? IS NULL OR json_extract(exercise_definition,'$.evaluation_id')=?)
                ORDER BY number DESC LIMIT 1
            """, (session_id, exercise_id, learning_version, learning_version,
                  evaluation_id, evaluation_id)).fetchone()
        return self.detail(row['id']) if row else None

    def latest_progress(self, group_id, lab_id, exercise_id, collector_id, *, session_id=None):
        """One scoped query; latest attempted capture, including failures."""
        with self.connect() as db:
            rows = db.execute("""
                SELECT a.session_id, a.id AS attempt_id, a.number, a.created_at,
                       a.manifest_sha256, a.exercise_definition, e.created_at AS observed_at, e.payload
                FROM learning_attempts a JOIN sessions s ON s.id=a.session_id
                LEFT JOIN learning_events e ON e.id=(
                    SELECT id FROM learning_events
                    WHERE attempt_id=a.id AND event_type='collection.result' AND source=?
                    ORDER BY created_at DESC,id DESC LIMIT 1
                )
                WHERE s.group_id=? AND s.lab_id=? AND a.exercise_id=?
                  AND (? IS NULL OR a.session_id=?)
                  AND a.number=(SELECT MAX(b.number) FROM learning_attempts b
                                WHERE b.session_id=a.session_id AND b.exercise_id=a.exercise_id)
            """, ('runtime_collector:'+collector_id, group_id, lab_id, exercise_id, session_id, session_id)).fetchall()
        return {r['session_id']: {**(decode(r, 'payload') if r['payload'] is not None else dict(r)),
                                 'exercise_definition':json.loads(r['exercise_definition'])} for r in rows}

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


    def record_correction_release(self, session_id, batch_id, target_path, released_by, status, files, error=None):
        if status not in ('pending', 'published', 'partial', 'failed'):
            raise ValidationError('Invalid correction release status')
        with self.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            session = self._session(db, session_id)
            record = {
                'id': str(uuid4()), 'batch_id': batch_id, 'session_id': session_id,
                'group_id': session['group_id'], 'participant_id': session['participant_id'],
                'lab_id': session['lab_id'], 'lab_version': session['lab_version'],
                'target_path': target_path, 'released_by': released_by, 'status': status,
                'files': files, 'error': (str(error)[:1000] if error else None), 'created_at': now(),
            }
            encoded = canonical_json(files)
            if len(encoded.encode('utf-8')) > 256 * 1024:
                raise ValidationError('Correction release manifest exceeds 256 KiB')
            db.execute("""INSERT INTO learning_correction_releases
                       (id,batch_id,session_id,group_id,participant_id,lab_id,lab_version,target_path,
                        released_by,status,files_json,error,created_at)
                       VALUES (:id,:batch_id,:session_id,:group_id,:participant_id,:lab_id,:lab_version,
                               :target_path,:released_by,:status,:files_json,:error,:created_at)""",
                       {**record, 'files_json': encoded})
            return record

    def complete_correction_release(self, release_id, status, files, error=None):
        if status not in ('published', 'partial', 'failed'):
            raise ValidationError('Invalid completed correction release status')
        encoded = canonical_json(files)
        if len(encoded.encode('utf-8')) > 256 * 1024:
            raise ValidationError('Correction release manifest exceeds 256 KiB')
        with self.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            changed = db.execute('''UPDATE learning_correction_releases
                                    SET status=?,files_json=?,error=?
                                    WHERE id=? AND status='pending' ''',
                                 (status, encoded, str(error)[:1000] if error else None, release_id)).rowcount
            if not changed:
                raise ValidationError('Correction release is missing or is no longer pending')
            row = db.execute('SELECT * FROM learning_correction_releases WHERE id=?', (release_id,)).fetchone()
            item = dict(row)
            item['files'] = json.loads(item.pop('files_json'))
            return item

    def list_correction_releases(self, *, session_id=None, group_id=None, lab_id=None, limit=500):
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 5000:
            raise ValidationError('Correction release history limit must be between 1 and 5000')
        clauses, params = [], []
        for field, value in (('session_id', session_id), ('group_id', group_id), ('lab_id', lab_id)):
            if value is not None:
                clauses.append(field + '=?')
                params.append(value)
        sql = 'SELECT * FROM learning_correction_releases'
        if clauses:
            sql += ' WHERE ' + ' AND '.join(clauses)
        sql += ' ORDER BY created_at DESC,id DESC LIMIT ?'
        params.append(limit)
        with self.connect() as db:
            rows = db.execute(sql, params).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item['files'] = json.loads(item.pop('files_json'))
            result.append(item)
        return result

    def record_document_delivery(self, session_id, batch_id, target_path, released_by, files):
        encoded = canonical_json(files)
        if len(encoded.encode('utf-8')) > 64 * 1024:
            raise ValidationError('Document delivery manifest exceeds 64 KiB')
        with self.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            session = self._session(db, session_id)
            record = {'id':str(uuid4()), 'batch_id':batch_id, 'session_id':session_id,
                      'group_id':session['group_id'], 'participant_id':session['participant_id'],
                      'lab_id':session['lab_id'], 'lab_version':session['lab_version'],
                      'target_path':target_path, 'released_by':released_by,
                      'status':'pending', 'files_json':encoded, 'error':None,
                      'created_at':now(), 'completed_at':None}
            db.execute("""INSERT INTO learning_document_deliveries
                VALUES (:id,:batch_id,:session_id,:group_id,:participant_id,:lab_id,:lab_version,
                :target_path,:released_by,:status,:files_json,:error,:created_at,:completed_at)""", record)
            record['files'] = json.loads(record.pop('files_json'))
            return record

    def complete_document_delivery(self, delivery_id, status, error=None):
        if status not in ('delivered','failed'):
            raise ValidationError('Invalid document delivery status')
        with self.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            updated = db.execute("""UPDATE learning_document_deliveries
                SET status=?,error=?,completed_at=? WHERE id=? AND status='pending'""",
                (status, str(error)[:1000] if error else None, now(), delivery_id)).rowcount
            if not updated:
                raise ValidationError('Document delivery is missing or no longer pending')
            item = dict(db.execute('SELECT * FROM learning_document_deliveries WHERE id=?',
                                   (delivery_id,)).fetchone())
            item['files'] = json.loads(item.pop('files_json'))
            return item

    def list_document_deliveries(self, *, session_id, limit=500):
        if type(limit) is not int or not 1 <= limit <= 5000:
            raise ValidationError('Invalid document delivery history limit')
        with self.connect() as db:
            self._session(db, session_id)
            rows = db.execute("""SELECT * FROM learning_document_deliveries WHERE session_id=?
                ORDER BY created_at DESC,id DESC LIMIT ?""",(session_id,limit)).fetchall()
            result = []
            for row in rows:
                item = dict(row)
                item['files'] = json.loads(item.pop('files_json'))
                result.append(item)
            return result

    def dashboard_sessions(self, group_id, lab_id):
        """One scoped persisted summary; no Docker observation or implicit collection."""
        with self.connect() as db, db:
            rows = db.execute("""SELECT s.*,p.display_name,
                EXISTS(SELECT 1 FROM withdrawn_lab_assignments w WHERE w.session_id=s.id) AS withdrawn,
                (SELECT COUNT(*) FROM learning_attempts a WHERE a.session_id=s.id) AS attempt_count,
                (SELECT COUNT(*) FROM learning_artifacts f JOIN learning_attempts a ON f.attempt_id=a.id
                    WHERE a.session_id=s.id) AS artifact_count,
                (SELECT e.created_at FROM learning_events e JOIN learning_attempts a ON a.id=e.attempt_id
                    WHERE a.session_id=s.id AND e.event_type='collection.result'
                    ORDER BY e.created_at DESC,e.id DESC LIMIT 1) AS last_collection_at,
                (SELECT c.status FROM learning_correction_releases c WHERE c.session_id=s.id
                    ORDER BY c.created_at DESC,c.id DESC LIMIT 1) AS last_correction_status
                FROM sessions s JOIN participants p ON p.id=s.participant_id
                WHERE s.group_id=? AND s.lab_id=? ORDER BY s.participant_id,s.id""", (group_id, lab_id)).fetchall()
            return [dict(row) for row in rows]

    def session_artifacts(self, session_id):
        """Metadata only; all immutable snapshots, including previous runtimes."""
        with self.connect() as db, db:
            self._session(db, session_id)
            rows = db.execute("""SELECT f.*,a.session_id,a.exercise_id,a.number AS attempt_number,
                    a.lab_id,a.lab_version,a.learning_version,a.manifest_sha256,
                    s.group_id,s.participant_id
                FROM learning_artifacts f JOIN learning_attempts a ON a.id=f.attempt_id
                    JOIN sessions s ON s.id=a.session_id WHERE a.session_id=?
                ORDER BY a.exercise_id,a.number,f.created_at,f.id""", (session_id,)).fetchall()
            return [dict(row) for row in rows]

    def dashboard_artifacts(self, group_id, lab_id, session_id=None, page=1, page_size=50):
        """One read-only, scoped page of stored metadata; never reads artifact bytes."""
        if type(page) is not int or page < 1 or type(page_size) is not int or not 1 <= page_size <= 100:
            raise ValidationError('Invalid artifact page')
        where = 'WHERE s.group_id=? AND s.lab_id=?'
        args = [group_id, lab_id]
        if session_id is not None:
            where += ' AND s.id=?'
            args.append(session_id)
        joins = """FROM learning_artifacts f JOIN learning_attempts a ON a.id=f.attempt_id
                   JOIN sessions s ON s.id=a.session_id JOIN participants p ON p.id=s.participant_id """
        with self.connect() as db, db:
            db.execute('BEGIN')
            total = db.execute('SELECT COUNT(*) '+joins+where, args).fetchone()[0]
            pages = max(1, (total + page_size - 1) // page_size)
            page = min(page, pages)
            rows = db.execute("""SELECT f.id,f.name,f.kind,f.label,f.source,f.created_at,f.size_bytes,
                    a.session_id,a.exercise_id,a.number AS attempt_number,s.participant_id,p.display_name,
                    EXISTS(SELECT 1 FROM withdrawn_lab_assignments w WHERE w.session_id=s.id) AS withdrawn
                """+joins+where+" ORDER BY f.created_at DESC,f.id DESC LIMIT ? OFFSET ?",
                [*args,page_size,(page-1)*page_size]).fetchall()
            return {'artifacts':[dict(row) for row in rows], 'total':total,
                    'page':page,'page_size':page_size,'pages':pages}

    def get_artifact(self, artifact_id):
        with self.connect() as db:
            row = db.execute('''SELECT id,name,kind,media_type,sha256,size_bytes,source_bytes,entry_count
                                FROM learning_artifacts WHERE id=?''', (artifact_id,)).fetchone()
            if row is None:
                raise ValidationError(f'Unknown artifact: {artifact_id}')
            return StoredArtifact(**dict(row))
