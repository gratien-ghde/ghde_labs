"""Local SQLite adapter, using the existing import transaction and schema."""
from ...application.group_management import GroupConflict, GroupNotFound
from ...storage import SessionRepository
from ...validation import CatalogManager, ParticipantManager
from ...learning.evaluation.catalog import EvaluationCatalog
from ...learning.appsec import AppsecStore, LAB
from ...learning import assignments as teaching
from .messaging import has_history
from datetime import datetime, timezone
import json


class SQLiteGroupAdapter:
    def __init__(self, root):
        self.repo = SessionRepository(root / 'runtime/ghde-labs.sqlite3')
        self.catalog = CatalogManager(root)
        self.parser = ParticipantManager(root)
        self.evaluations = EvaluationCatalog(root)

    @staticmethod
    def _group(db, group_id, include_archived=False):
        row = db.execute('SELECT g.id,g.name,a.archived_at FROM groups g LEFT JOIN archived_groups a ON a.group_id=g.id WHERE g.id=?', (group_id,)).fetchone()
        if row is None or (row['archived_at'] and not include_archived):
            raise GroupNotFound(f'Unknown group: {group_id}')
        return {k:row[k] for k in ('id','name')} | ({'archived':bool(row['archived_at'])} if include_archived else {})

    @staticmethod
    def _member(db, group_id, participant_id):
        row = db.execute('SELECT p.id,p.display_name FROM participants p JOIN memberships m ON m.participant_id=p.id WHERE m.group_id=? AND p.id=? AND NOT EXISTS(SELECT 1 FROM archived_memberships a WHERE a.group_id=m.group_id AND a.participant_id=m.participant_id)', (group_id, participant_id)).fetchone()
        if row is None:
            raise GroupNotFound(f'Unknown participant in group: {participant_id}')
        return dict(row)

    def list_groups(self, include_archived=False):
        with self.repo.connect() as db, db:
            db.execute('BEGIN')
            return [dict(row) for row in db.execute("""SELECT g.id,g.name,
                EXISTS(SELECT 1 FROM archived_groups a WHERE a.group_id=g.id) AS archived,
                (SELECT count(*) FROM memberships m WHERE m.group_id=g.id AND NOT EXISTS(
                    SELECT 1 FROM archived_memberships a WHERE a.group_id=m.group_id AND a.participant_id=m.participant_id)) AS participant_count,
                (SELECT count(*) FROM sessions s WHERE s.group_id=g.id AND NOT EXISTS(SELECT 1 FROM withdrawn_lab_assignments w WHERE w.session_id=s.id)) AS session_count
                FROM groups g WHERE ? OR NOT EXISTS(SELECT 1 FROM archived_groups a WHERE a.group_id=g.id) ORDER BY g.id""",(include_archived,))]

    @staticmethod
    def _removable(row):
        return row['state'] in ('NEW','DESTROYED') and not json.loads(row['details'] or '{}')

    @staticmethod
    def _removal_rows(db,gid,pid=None):
        return list(db.execute("""SELECT s.*,r.details FROM sessions s LEFT JOIN session_resources r ON r.session_id=s.id
            WHERE s.group_id=? AND (? IS NULL OR s.participant_id=?)""",(gid,pid,pid)))

    @staticmethod
    def _revoke_and_withdraw(db,sid):
        db.execute('INSERT OR IGNORE INTO withdrawn_lab_assignments VALUES (?,?)',(sid,teaching.now()))
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='participant_access_v1'").fetchone():
            db.execute('UPDATE participant_access_v1 SET revoked_at=?,browser_hash=NULL WHERE session_id=?',(int(datetime.now(timezone.utc).timestamp()),sid))
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='gateway_grants_v1'").fetchone():
            db.execute('DELETE FROM gateway_grants_v1 WHERE session_id=?',(sid,))

    def detail(self, group_id, include_archived=False):
        with self.repo.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            group = self._group(db, group_id, include_archived)
            participants = [dict(r) for r in db.execute("""SELECT p.id,p.display_name,a.archived_at FROM participants p JOIN memberships m ON p.id=m.participant_id
                LEFT JOIN archived_memberships a ON a.group_id=m.group_id AND a.participant_id=m.participant_id
                WHERE m.group_id=? AND (? OR a.archived_at IS NULL) ORDER BY p.id""", (group_id,include_archived))]
            sessions = [dict(r) for r in db.execute('SELECT s.*,w.withdrawn_at FROM sessions s LEFT JOIN withdrawn_lab_assignments w ON w.session_id=s.id WHERE group_id=? ORDER BY participant_id,lab_id', (group_id,))]
            by_participant = {p['id']: [] for p in participants}
            preset = AppsecStore.group(db,group_id)
            scopes=AppsecStore.session_map(db,[s for s in sessions if s['lab_id']==LAB])
            metadata=teaching.current_map(db,[s for s in sessions if s['lab_id'] in teaching.SCHEMAS])
            removal=self._removal_rows(db,group_id)
            # Resolve once per lab, without making group management depend on valid grading rules.
            supported={}
            for lab_id in {s['lab_id'] for s in sessions}:
                try:supported[lab_id]=self.evaluations.get(lab_id) is not None
                except (ValueError,OSError):supported[lab_id]=False
            for s in sessions:
                s['evaluation_supported']=supported[s['lab_id']]
                if s['lab_id']==LAB:
                    s['appsec']=scopes[s['id']]
                if s['id'] in metadata:
                    s['learning']=metadata[s['id']]
                if s['participant_id'] in by_participant:
                    by_participant[s['participant_id']].append(s)
            for p in participants:
                p['sessions'] = [s for s in by_participant[p['id']] if not s['withdrawn_at']]
                p['withdrawn_labs'] = [s for s in by_participant[p['id']] if s['withdrawn_at']]
                p['can_remove']=all(self._removable(r) for r in removal if r['participant_id']==p['id'])
            return {**group, 'participants': participants, 'participant_count': len(participants), 'session_count': sum(not s['withdrawn_at'] for s in sessions),
                    'can_delete':all(self._removable(r) for r in removal), 'source': 'PERSISTED', 'appsec_preset':preset}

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
        with self.repo.operation_lock(),self.repo.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            self._group(db, group_id)
            rows=self._removal_rows(db,group_id)
            if not all(self._removable(r) for r in rows):
                raise GroupConflict('Destroy all provisioned environments in this group before deleting it')
            if rows or has_history(db,group_id):
                for r in rows:self._revoke_and_withdraw(db,r['id'])
                db.execute('INSERT INTO archived_groups VALUES (?,?)',(group_id,teaching.now()))
            else:
                ids=[r[0] for r in db.execute('SELECT participant_id FROM memberships WHERE group_id=?',(group_id,))]
                db.execute('DELETE FROM memberships WHERE group_id=?',(group_id,))
                db.execute('DELETE FROM groups WHERE id=?',(group_id,))
                for pid in ids:
                    db.execute('DELETE FROM participants WHERE id=? AND NOT EXISTS (SELECT 1 FROM memberships WHERE participant_id=?)',(pid,pid))

    def rename_participant(self, group_id, participant_id, name):
        with self.repo.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            self._group(db,group_id)
            self._member(db, group_id, participant_id)
            db.execute('UPDATE participants SET display_name=? WHERE id=?', (name, participant_id))

    def remove_participant(self, group_id, participant_id):
        with self.repo.operation_lock(),self.repo.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            self._group(db,group_id)
            self._member(db, group_id, participant_id)
            rows=self._removal_rows(db,group_id,participant_id)
            if not all(self._removable(r) for r in rows):
                raise GroupConflict('Destroy this participant’s provisioned environments before removal')
            if rows or has_history(db,group_id,participant_id):
                for r in rows:self._revoke_and_withdraw(db,r['id'])
                db.execute('INSERT INTO archived_memberships VALUES (?,?,?)',(group_id,participant_id,teaching.now()))
            else:
                db.execute('DELETE FROM memberships WHERE group_id=? AND participant_id=?', (group_id, participant_id))
                db.execute('DELETE FROM participants WHERE id=? AND NOT EXISTS (SELECT 1 FROM memberships WHERE participant_id=?)', (participant_id, participant_id))

    def import_group(self, data, dry_run):
        catalog = self.catalog.list()
        spec = self.parser.parse(data, catalog)
        return self.repo.import_group(spec, catalog, dry_run=dry_run)

    def assign(self, group_id, participant_id, name, labs, appsec=None, learning=None):
        catalog = self.catalog.list()
        with self.repo.operation_lock(), self.repo.connect() as db, db:
            db.execute('BEGIN IMMEDIATE')
            group = self._group(db, group_id)
            if name is None:
                name = self._member(db, group_id, participant_id)['display_name']
            if db.execute('SELECT 1 FROM archived_memberships WHERE group_id=? AND participant_id=?',(group_id,participant_id)).fetchone():
                raise GroupConflict('Participant ID is archived in this group; use a new ID')
            if not labs:
                db.execute('INSERT OR IGNORE INTO participants(id,display_name) VALUES (?,?)', (participant_id, name))
                if db.execute('SELECT display_name FROM participants WHERE id=?', (participant_id,)).fetchone()[0] != name:
                    raise GroupConflict('Conflicting participant identity')
                db.execute('INSERT OR IGNORE INTO memberships(group_id,participant_id) VALUES (?,?)', (group_id, participant_id))
                return {'created': 0, 'existing': 0, 'containers_created': 0}
            spec = self.parser.parse({'schema_version': 1, 'group': group,
                'participants': [{'id': participant_id, 'display_name': name, 'labs': labs}]}, catalog)
            existing={r['lab_id']:r for r in db.execute('SELECT s.*,w.withdrawn_at FROM sessions s LEFT JOIN withdrawn_lab_assignments w ON w.session_id=s.id WHERE group_id=? AND participant_id=?',(group_id,participant_id))}
            if (learning and set(learning)&existing.keys()) or (appsec and LAB in existing):
                raise GroupConflict('Lab already assigned; edit its assignment instead')
            restored=0
            for lab_id in labs:
                old=existing.get(lab_id)
                if old and old['withdrawn_at']:
                    db.execute('DELETE FROM withdrawn_lab_assignments WHERE session_id=?',(old['id'],))
                    restored+=1
            result=self.repo._import_in_transaction(db, spec, catalog)
            for lab_id in labs:
                if lab_id in existing or lab_id not in teaching.SCHEMAS:continue
                row=db.execute('SELECT * FROM sessions WHERE group_id=? AND participant_id=? AND lab_id=?',(group_id,participant_id,lab_id)).fetchone()
                teaching.initial(db,row,(learning or {}).get(lab_id),appsec if lab_id==LAB else None)
            return {**result, 'existing':result['existing']-restored, **({'restored':restored} if restored else {}), 'containers_created': 0}

    def appsec_catalogue(self):
        return AppsecStore(self.repo).catalogue()

    def save_appsec_group(self,gid,value):
        with self.repo.connect() as db,db:
            db.execute('BEGIN IMMEDIATE');self._group(db,gid)
            AppsecStore.save_group(db,gid,value)
        return self.detail(gid)

    def save_appsec_session(self,gid,pid,value):
        with self.repo.connect() as db,db:
            db.execute('BEGIN IMMEDIATE');self._group(db,gid);self._member(db,gid,pid)
            row=db.execute('SELECT * FROM sessions WHERE group_id=? AND participant_id=? AND lab_id=?',(gid,pid,LAB)).fetchone()
            if not row:raise GroupNotFound('No APPSEC assignment')
            self._active(db,row)
            teaching.change(db,row,value,legacy=True)
        return self.detail(gid)

    def assign_appsec_group(self,gid):
        catalog=self.catalog.list()
        with self.repo.connect() as db,db:
            db.execute('BEGIN IMMEDIATE');group=self._group(db,gid)
            members=[dict(r) for r in db.execute("SELECT p.id,p.display_name FROM participants p JOIN memberships m ON m.participant_id=p.id WHERE m.group_id=? AND NOT EXISTS(SELECT 1 FROM archived_memberships a WHERE a.group_id=m.group_id AND a.participant_id=m.participant_id) AND NOT EXISTS(SELECT 1 FROM sessions s WHERE s.group_id=m.group_id AND s.participant_id=p.id AND s.lab_id=?) ORDER BY p.id",(gid,LAB))]
            if not members:return {'created':0,'existing':0,'containers_created':0}
            if len(members)>500:raise GroupConflict('Assign at most 500 participants per group')
            for member in members:
                spec=self.parser.parse({'schema_version':1,'group':group,'participants':[dict(member,labs=[LAB])]},catalog)
                self.repo._import_in_transaction(db,spec,catalog)
                row=db.execute('SELECT * FROM sessions WHERE group_id=? AND participant_id=? AND lab_id=?',(gid,member['id'],LAB)).fetchone()
                teaching.initial(db,row,legacy={'profile':AppsecStore.group(db,gid),'webgoat_user':member['id']})
        return {'created':len(members),'existing':0,'containers_created':0}


    def _lab(self,lab_id):
        lab=self.catalog.list().get(lab_id)
        if lab is None:
            raise GroupNotFound('Unknown lab')
        return lab

    def learning_options(self,lab_id):
        lab=self._lab(lab_id)
        return {'lab_id':lab_id,'lab_version':lab.version,**teaching.options(lab_id),
                'objective_catalogue':self.appsec_catalogue() if lab_id==LAB else {}}

    @staticmethod
    def _assignment(db,gid,sid):
        row=db.execute('SELECT * FROM sessions WHERE group_id=? AND id=?',(gid,sid)).fetchone()
        if not row:raise GroupNotFound('No matching assignment in group')
        SQLiteGroupAdapter._group(db,gid)
        SQLiteGroupAdapter._member(db,gid,row['participant_id'])
        return row

    @staticmethod
    def _active(db,row):
        if db.execute('SELECT 1 FROM withdrawn_lab_assignments WHERE session_id=?',(row['id'],)).fetchone():
            raise GroupConflict('Lab withdrawn; restore the assignment first')

    def learning_history(self,gid,sid):
        with self.repo.connect() as db,db:
            db.execute('BEGIN IMMEDIATE')
            row=self._assignment(db,gid,sid)
            if row['lab_id'] not in teaching.SCHEMAS:raise GroupConflict('No learning configuration schema for this lab')
            return {'session_id':sid,'revisions':teaching.history(db,row)}

    def configure_learning(self,gid,lab_id,targets,value):
        with self.repo.connect() as db,db:
            db.execute('BEGIN IMMEDIATE')
            self._group(db,gid)
            for target in targets:
                row=self._assignment(db,gid,target['session_id'])
                self._active(db,row)
                if row['lab_id']!=lab_id:raise GroupConflict('Selected assignment belongs to another lab')
                teaching.change(db,row,value,target['revision'],reason='trainer_batch' if len(targets)>1 else 'trainer_update')
        return {'updated':len(targets)}

    def assign_learning_batch(self,gid,lab_id,participants,value):
        self._lab(lab_id)
        catalog=self.catalog.list()
        with self.repo.connect() as db,db:
            db.execute('BEGIN IMMEDIATE')
            group=self._group(db,gid)
            for pid in participants:
                member=self._member(db,gid,pid)
                if db.execute('SELECT 1 FROM sessions WHERE group_id=? AND participant_id=? AND lab_id=?',(gid,pid,lab_id)).fetchone():
                    raise GroupConflict('Already assigned or withdrawn: '+pid+'; refresh the selection')
                spec=self.parser.parse({'schema_version':1,'group':group,'participants':[dict(member,labs=[lab_id])]},catalog)
                self.repo._import_in_transaction(db,spec,catalog)
                row=db.execute('SELECT * FROM sessions WHERE group_id=? AND participant_id=? AND lab_id=?',(gid,pid,lab_id)).fetchone()
                teaching.initial(db,row,value)
        return {'created':len(participants),'containers_created':0}

    def withdraw_lab(self,gid,sid,restore=False):
        with self.repo.operation_lock(),self.repo.connect() as db,db:
            db.execute('BEGIN IMMEDIATE')
            row=self._assignment(db,gid,sid)
            if restore:
                if not db.execute('DELETE FROM withdrawn_lab_assignments WHERE session_id=?',(sid,)).rowcount:
                    raise GroupConflict('Assignment is not withdrawn')
            else:
                self._active(db,row)
                resource=db.execute('SELECT details FROM session_resources WHERE session_id=?',(sid,)).fetchone()
                if row['state'] not in ('NEW','DESTROYED') or (resource and json.loads(resource[0])):
                    raise GroupConflict('Destroy the environment from Sessions before withdrawing this lab')
                self._revoke_and_withdraw(db,sid)
        return {'session_id':sid,'withdrawn':not restore}
