"""SQLite local repository; atomic, additive and idempotent imports."""
import sqlite3
import json
from contextlib import contextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .models import GroupImport, Lab, Session, SessionState
from .validation import ValidationError

SCHEMA = """
CREATE TABLE IF NOT EXISTS participants (id TEXT PRIMARY KEY, display_name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS groups (id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS memberships (
    group_id TEXT NOT NULL REFERENCES groups(id), participant_id TEXT NOT NULL REFERENCES participants(id),
    PRIMARY KEY (group_id, participant_id)
);
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY, group_id TEXT NOT NULL, participant_id TEXT NOT NULL,
    lab_id TEXT NOT NULL, lab_version TEXT NOT NULL, backend TEXT NOT NULL,
    state TEXT NOT NULL, created_at TEXT NOT NULL,
    FOREIGN KEY (group_id, participant_id) REFERENCES memberships(group_id, participant_id),
    UNIQUE(group_id, participant_id, lab_id)
);
"""

WITHDRAWN_SCHEMA = """CREATE TABLE IF NOT EXISTS withdrawn_lab_assignments (
    session_id TEXT PRIMARY KEY REFERENCES sessions(id), withdrawn_at TEXT NOT NULL
)"""

ARCHIVE_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS archived_groups (group_id TEXT PRIMARY KEY REFERENCES groups(id), archived_at TEXT NOT NULL)",
    """CREATE TABLE IF NOT EXISTS archived_memberships (
        group_id TEXT NOT NULL, participant_id TEXT NOT NULL, archived_at TEXT NOT NULL,
        PRIMARY KEY(group_id,participant_id),
        FOREIGN KEY(group_id,participant_id) REFERENCES memberships(group_id,participant_id))""",
)

RESOURCE_SCHEMA = """
CREATE TABLE IF NOT EXISTS session_resources (
    session_id TEXT PRIMARY KEY REFERENCES sessions(id),
    details TEXT NOT NULL DEFAULT '{}'
);
"""


class SessionRepository:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                version = db.execute("PRAGMA user_version").fetchone()[0]
                if version not in (0, 1, 2):
                    raise ValidationError(f"Unsupported DB schema version: {version}")
                if version == 0:
                    for statement in SCHEMA.split(";"):
                        if statement.strip():
                            db.execute(statement)
                if version < 2:
                    db.execute(RESOURCE_SCHEMA)
                    db.execute("PRAGMA user_version = 2")
                db.execute(WITHDRAWN_SCHEMA)
                for statement in ARCHIVE_SCHEMA:
                    db.execute(statement)
            yield db
        finally:
            db.close()

    def import_group(self, spec: GroupImport, catalog: dict[str, Lab], *, dry_run=False):
        # A dry run uses a private in-memory snapshot; it never creates/changes the real DB.
        if dry_run:
            db = sqlite3.connect(":memory:")
            db.row_factory = sqlite3.Row
            try:
                if self.path.exists():
                    with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as source:
                        source.backup(db)
                if db.execute("PRAGMA user_version").fetchone()[0] not in (0, 1, 2):
                    raise ValidationError("Unsupported DB schema version")
                db.execute("PRAGMA foreign_keys = ON")
                db.executescript(SCHEMA)
                db.execute(WITHDRAWN_SCHEMA)
                for statement in ARCHIVE_SCHEMA:
                    db.execute(statement)
                return self._import(db, spec, catalog)
            finally:
                db.close()
        with self.connect() as db:
            return self._import(db, spec, catalog)

    @staticmethod
    def _import(db, spec, catalog):
        with db:
            db.execute("BEGIN IMMEDIATE")
            return SessionRepository._import_in_transaction(db, spec, catalog)

    @staticmethod
    def _import_in_transaction(db, spec, catalog):
        created, existing = 0, 0
        group = spec.group
        if db.execute("SELECT 1 FROM archived_groups WHERE group_id=?", (group.id,)).fetchone():
            raise ValidationError("Group ID belongs to an archived group; use a new ID")
        db.execute("INSERT OR IGNORE INTO groups VALUES (?, ?)", (group.id, group.name))
        if db.execute("SELECT name FROM groups WHERE id=?", (group.id,)).fetchone()[0] != group.name:
            raise ValidationError(f"Conflicting group name for {group.id}")
        for a in spec.assignments:
            p = a.participant
            if db.execute("SELECT 1 FROM archived_memberships WHERE group_id=? AND participant_id=?", (group.id,p.id)).fetchone():
                raise ValidationError("Participant ID belongs to an archived membership; use a new ID in this group")
            db.execute("INSERT OR IGNORE INTO participants VALUES (?, ?)", (p.id, p.display_name))
            if db.execute("SELECT display_name FROM participants WHERE id=?", (p.id,)).fetchone()[0] != p.display_name:
                raise ValidationError(f"Conflicting participant identity for {p.id}")
            db.execute("INSERT OR IGNORE INTO memberships VALUES (?, ?)", (group.id, p.id))
            for lab_id in a.lab_ids:
                lab = catalog[lab_id]
                old = db.execute("SELECT lab_version,id FROM sessions WHERE group_id=? AND participant_id=? AND lab_id=?",
                                 (group.id, p.id, lab_id)).fetchone()
                if old:
                    if db.execute("SELECT 1 FROM withdrawn_lab_assignments WHERE session_id=?", (old[1],)).fetchone():
                        raise ValidationError(f"Lab {lab_id} was withdrawn; restore the archived assignment first")
                    if old[0] != lab.version:
                        raise ValidationError(f"Existing assignment pinned to {old[0]} for {lab_id}; explicit upgrade required")
                    existing += 1
                    continue
                db.execute("INSERT INTO sessions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                           (str(uuid4()), group.id, p.id, lab_id, lab.version, "docker", SessionState.NEW.value,
                            datetime.now(timezone.utc).isoformat()))
                created += 1
        return {"created": created, "existing": existing}

    def withdrawn_ids(self):
        with self.connect() as db:
            return {r[0] for r in db.execute("SELECT session_id FROM withdrawn_lab_assignments")}

    def is_withdrawn(self, session_id):
        with self.connect() as db:
            return bool(db.execute("SELECT 1 FROM withdrawn_lab_assignments WHERE session_id=?", (session_id,)).fetchone())

    def list_sessions(self):
        with self.connect() as db:
            rows = db.execute("SELECT * FROM sessions ORDER BY group_id, participant_id, lab_id").fetchall()
        return [Session(r["id"], r["group_id"], r["participant_id"], r["lab_id"], r["lab_version"],
                        r["backend"], SessionState(r["state"]), r["created_at"]) for r in rows]

    def counts(self):
        with self.connect() as db:
            return {"participants": db.execute("SELECT COUNT(*) FROM participants").fetchone()[0],
                    "groups": db.execute("SELECT COUNT(*) FROM groups").fetchone()[0],
                    "sessions": db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]}

    def get_session(self, session_id):
        for session in self.list_sessions():
            if session.id == session_id:
                return session
        raise ValidationError(f"Unknown session: {session_id}")

    def read_deployment(self, session_id):
        """Read one deployed session and its resources atomically, without schema writes."""
        with closing(sqlite3.connect(self.path.resolve().as_uri()+'?mode=ro', uri=True, timeout=5)) as db:
            db.row_factory = sqlite3.Row
            row = db.execute("""SELECT s.*, r.details FROM sessions s LEFT JOIN session_resources r
                                ON s.id=r.session_id WHERE s.id=?""", (session_id,)).fetchone()
        if row is None:
            raise ValidationError(f"Unknown session: {session_id}")
        session = Session(row["id"], row["group_id"], row["participant_id"], row["lab_id"],
                          row["lab_version"], row["backend"], SessionState(row["state"]), row["created_at"])
        return session, json.loads(row["details"] or "{}")

    def resources(self, session_id):
        with self.connect() as db:
            row = db.execute("SELECT details FROM session_resources WHERE session_id=?", (session_id,)).fetchone()
        return json.loads(row[0]) if row else {}

    def list_session_resources(self):
        """Return persisted resource metadata indexed by session ID in one read."""
        with self.connect() as db:
            rows = db.execute("SELECT session_id, details FROM session_resources").fetchall()
        return {row["session_id"]: json.loads(row["details"]) for row in rows}

    def update_session(self, session_id, state, details):
        with self.connect() as db, db:
            changed = db.execute("UPDATE sessions SET state=? WHERE id=?", (state.value, session_id)).rowcount
            if not changed:
                raise ValidationError(f"Unknown session: {session_id}")
            db.execute("INSERT INTO session_resources(session_id, details) VALUES (?, ?) "
                       "ON CONFLICT(session_id) DO UPDATE SET details=excluded.details",
                       (session_id, json.dumps(details, ensure_ascii=True)))

    @contextmanager
    def operation_lock(self):
        # Separate lock DB: serialize local lifecycle commands without holding the data DB.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path.parent / "operations.sqlite3", timeout=2)) as db:
            try:
                db.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as exc:
                raise ValidationError("Another local lifecycle command is active; retry later") from exc
            try:
                yield
            finally:
                db.rollback()
