"""Local SQLite adapter, using the existing import transaction and schema."""
from ...application.group_management import GroupConflict, GroupNotFound
from ...storage import SessionRepository
from ...validation import CatalogManager, ParticipantManager


class SQLiteGroupAdapter:
    def __init__(self, root):
        self.repo = SessionRepository(root / 'runtime/ghde-labs.sqlite3')
        self.catalog = CatalogManager(root)
        self.parser = ParticipantManager(root)

    @staticmethod
    def _group(db, group_id):
        row = db.execute('SELECT id,name FROM groups WHERE id=?', (group_id,)).fetchone()
        if row is None:
            raise GroupNotFound(f'Unknown group: {group_id}')
        return dict(row)

    @staticmethod
    def _member(db, group_id, participant_id):
        row = db.execute('SELECT p.id,p.display_name FROM participants p JOIN memberships m ON m.participant_id=p.id WHERE m.group_id=? AND p.id=?', (group_id, participant_id)).fetchone()
        if row is None:
            raise GroupNotFound(f'Unknown participant in group: {participant_id}')
        return dict(row)

    def list_groups(self):
        with self.repo.connect() as db, db:
            db.execute('BEGIN')
            return [dict(row) for row in db.execute('''SELECT g.id,g.name,
                (SELECT count(*) FROM memberships m WHERE m.group_id=g.id) AS participant_count,
                (SELECT count(*) FROM sessions s WHERE s.group_id=g.id) AS session_count
                FROM groups g ORDER BY g.id''')]

    def detail(self, group_id):
        with self.repo.connect() as db, db:
            db.execute('BEGIN')
            group = self._group(db, group_id)
            participants = [dict(r) for r in db.execute('SELECT p.id,p.display_name FROM participants p JOIN memberships m ON p.id=m.participant_id WHERE m.group_id=? ORDER BY p.id', (group_id,))]
            sessions = [dict(r) for r in db.execute('SELECT * FROM sessions WHERE group_id=? ORDER BY participant_id,lab_id', (group_id,))]
            by_participant = {p['id']: [] for p in participants}
            for s in sessions:
                by_participant[s['participant_id']].append(s)
            for p in participants:
                p['sessions'] = by_participant[p['id']]
            return {**group, 'participants': participants, 'participant_count': len(participants), 'session_count': len(sessions), 'source': 'PERSISTED'}

    def create(self, group_id, name):
        with self.repo.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM groups WHERE id=?', (group_id,)).fetchone():
                raise GroupConflict('Group already exists')
            db.execute('INSERT INTO groups(id,name) VALUES (?,?)', (group_id, name))

    def rename(self, group_id, name):
        with self.repo.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            self._group(db, group_id)
            db.execute('UPDATE groups SET name=? WHERE id=?', (name, group_id))

    def delete(self, group_id):
        with self.repo.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            self._group(db, group_id)
            if db.execute('SELECT 1 FROM memberships WHERE group_id=?', (group_id,)).fetchone() or db.execute('SELECT 1 FROM sessions WHERE group_id=?', (group_id,)).fetchone():
                raise GroupConflict('Only empty groups without sessions can be deleted')
            db.execute('DELETE FROM groups WHERE id=?', (group_id,))

    def rename_participant(self, group_id, participant_id, name):
        with self.repo.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            self._member(db, group_id, participant_id)
            db.execute('UPDATE participants SET display_name=? WHERE id=?', (name, participant_id))

    def remove_participant(self, group_id, participant_id):
        with self.repo.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            self._member(db, group_id, participant_id)
            if db.execute('SELECT 1 FROM sessions WHERE group_id=? AND participant_id=?', (group_id, participant_id)).fetchone():
                raise GroupConflict('Participant has session records; removal is not permitted')
            db.execute('DELETE FROM memberships WHERE group_id=? AND participant_id=?', (group_id, participant_id))
            # Keep global identity if used by another group.
            db.execute('DELETE FROM participants WHERE id=? AND NOT EXISTS (SELECT 1 FROM memberships WHERE participant_id=?)', (participant_id, participant_id))

    def import_group(self, data, dry_run):
        catalog = self.catalog.list()
        spec = self.parser.parse(data, catalog)
        return self.repo.import_group(spec, catalog, dry_run=dry_run)

    def assign(self, group_id, participant_id, name, labs):
        catalog = self.catalog.list()
        with self.repo.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            group = self._group(db, group_id)
            if name is None:
                name = self._member(db, group_id, participant_id)['display_name']
            if not labs:
                db.execute('INSERT OR IGNORE INTO participants(id,display_name) VALUES (?,?)', (participant_id, name))
                if db.execute('SELECT display_name FROM participants WHERE id=?', (participant_id,)).fetchone()[0] != name:
                    raise GroupConflict('Conflicting participant identity')
                db.execute('INSERT OR IGNORE INTO memberships(group_id,participant_id) VALUES (?,?)', (group_id, participant_id))
                return {'created': 0, 'existing': 0, 'containers_created': 0}
            spec = self.parser.parse({'schema_version': 1, 'group': group,
                'participants': [{'id': participant_id, 'display_name': name, 'labs': labs}]}, catalog)
            return {**self.repo._import_in_transaction(db, spec, catalog), 'containers_created': 0}
