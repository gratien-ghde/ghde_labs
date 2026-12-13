"""SQLite local repository; atomic, additive and idempotent imports."""
import sqlite3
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
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1):
                raise ValidationError(f"Unsupported DB schema version: {version}")
            if version == 0:
                db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA + "\nPRAGMA user_version = 1;\nCOMMIT;")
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
                if db.execute("PRAGMA user_version").fetchone()[0] not in (0, 1):
                    raise ValidationError("Unsupported DB schema version")
                db.execute("PRAGMA foreign_keys = ON")
                db.executescript(SCHEMA)
                return self._import(db, spec, catalog)
            finally:
                db.close()
        with self.connect() as db:
            return self._import(db, spec, catalog)

    @staticmethod
    def _import(db, spec, catalog):
        created, existing = 0, 0
        with db:
            db.execute("BEGIN IMMEDIATE")
            group = spec.group
            db.execute("INSERT OR IGNORE INTO groups VALUES (?, ?)", (group.id, group.name))
            if db.execute("SELECT name FROM groups WHERE id=?", (group.id,)).fetchone()[0] != group.name:
                raise ValidationError(f"Conflicting group name for {group.id}")
            for a in spec.assignments:
                p = a.participant
                db.execute("INSERT OR IGNORE INTO participants VALUES (?, ?)", (p.id, p.display_name))
                if db.execute("SELECT display_name FROM participants WHERE id=?", (p.id,)).fetchone()[0] != p.display_name:
                    raise ValidationError(f"Conflicting participant identity for {p.id}")
                db.execute("INSERT OR IGNORE INTO memberships VALUES (?, ?)", (group.id, p.id))
                for lab_id in a.lab_ids:
                    lab = catalog[lab_id]
                    old = db.execute("SELECT lab_version FROM sessions WHERE group_id=? AND participant_id=? AND lab_id=?",
                                     (group.id, p.id, lab_id)).fetchone()
                    if old:
                        if old[0] != lab.version:
                            raise ValidationError(f"Existing assignment pinned to {old[0]} for {lab_id}; explicit upgrade required")
                        existing += 1
                        continue
                    db.execute("INSERT INTO sessions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                               (str(uuid4()), group.id, p.id, lab_id, lab.version, "docker", SessionState.NEW.value,
                                datetime.now(timezone.utc).isoformat()))
                    created += 1
        return {"created": created, "existing": existing}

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
