"""Private trainer use cases; use existing learning engines and their runtime contracts."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_STORED
from uuid import UUID

from ..learning.artifacts import _portable_name
from ..learning.collectors import SUPPORTED
from ..validation import ValidationError

MAX_TARGETS = 100
MAX_EXPORT_ITEMS = 500
MAX_EXPORT_BYTES = 256 * 1024 * 1024


def _ids(values):
    if not isinstance(values, list) or not 1 <= len(values) <= MAX_TARGETS:
        raise ValidationError('Select between 1 and 100 sessions')
    if any(not isinstance(v, str) for v in values) or len(set(values)) != len(values):
        raise ValidationError('Invalid or duplicate session ID')
    try:
        if any(str(UUID(v)) != v for v in values):
            raise ValueError()
    except ValueError as exc:
        raise ValidationError('Invalid session ID') from exc
    return list(values)


def _download_name(artifact):
    name = _portable_name(artifact['name'])
    if artifact['kind'] == 'directory':
        while len((name + '.zip').encode('utf-8')) > 255:
            name = name[:-1]
        name += '.zip'
    return _portable_name(name)


class LearningManagement:
    def __init__(self, learning, collection_factory, correction_factory, delivery_factory=None):
        self.learning = learning
        self.collection_factory = collection_factory
        self.correction_factory = correction_factory
        self.repository = learning.repository
        self.delivery_factory = delivery_factory
        from ..learning.evaluation.engine import EvaluationEngine
        self.evaluation = EvaluationEngine(learning, collection_factory)
        from .evaluation_requests import EvaluationRequests
        self.evaluation_requests = EvaluationRequests(learning,collection_factory,self.evaluation)
        from .composite_progress import CompositeProgressEngine
        self.composite = CompositeProgressEngine(learning)
        from .composite_grade import CompositeGradeEngine
        self.grading = CompositeGradeEngine(learning, self.evaluation)
        from .pedagogy import PedagogyService
        self.activities = PedagogyService(learning)
        from .evaluation_policy import EvaluationPolicyService
        self.policies = EvaluationPolicyService(learning)

    def refresh_juice_catalogue(self):
        return self.collection_factory().refresh_juice_catalogue()

    def pedagogical_progress(self, group_id, lab_id):
        from .progress_management import pedagogical_view
        return pedagogical_view(self.learning,group_id,lab_id,self._scope(group_id,lab_id))

    def composite_progress(self, group_id, lab_id):
        rows=self._scope(group_id,lab_id)
        from .composite_progress import evaluator_group_progress
        participants=[
            {**self.composite.view(row['id']),'participant_id':row['participant_id'],
             'display_name':row['display_name'],'withdrawn':bool(row.get('withdrawn'))}
            for row in rows]
        manifests,_=self.evaluation.catalog.definitions(lab_id)
        titles={m['evaluation']['id']:m['evaluation']['title'] for m in manifests}
        return {'group_id':group_id,'lab_id':lab_id,'participants':participants,
                'evaluators':evaluator_group_progress(participants,titles)}

    def composite_grades(self, group_id, lab_id):
        rows=self._scope(group_id,lab_id)
        return {'group_id':group_id,'lab_id':lab_id,'participants':[
            {**self.grading.view(row['id']),'participant_id':row['participant_id'],
             'display_name':row['display_name'],'withdrawn':bool(row.get('withdrawn'))}
            for row in rows]}

    def _scope(self, group_id, lab_id):
        rows = self.repository.dashboard_sessions(group_id, lab_id)
        if not rows:
            raise ValidationError('No sessions for this group and lab')
        return rows

    def _targets(self, data, active_only=False):
        group_id, lab_id = data.get('group_id'), data.get('lab_id')
        if not isinstance(group_id, str) or not isinstance(lab_id, str):
            raise ValidationError('Select a group and lab')
        ids = _ids(data.get('session_ids'))
        rows = {r['id']: r for r in self._scope(group_id, lab_id)}
        if not set(ids).issubset(rows):
            raise ValidationError('Selected sessions must belong to this group and lab')
        if active_only and any(rows[sid].get("withdrawn") for sid in ids):
            raise ValidationError("Withdrawn assignments are available for historical export only")
        return [rows[sid] for sid in ids]

    def overview(self, group_id, lab_id):
        rows = self._scope(group_id, lab_id)
        if lab_id=='GHDE-APPSEC-001':
            from ..learning.appsec import AppsecStore
            from ..learning.assignments import current_map
            with self.learning.sessions.connect() as db,db:
                db.execute('BEGIN IMMEDIATE')
                configs=current_map(db,rows)
            for row in rows:
                config=configs[row['id']]
                row['learning']={**config,'editable':config['editable'] and not bool(row.get('withdrawn'))}
                row['appsec']=AppsecStore._with_context(config)
        definition_error = None
        exercises, digest = [], None
        try:
            definition = self.learning.definition(lab_id)
            digest = definition['manifest_sha256']
            exercises = [
                {'id': e['id'], 'title': e['title'], 'collectors': [
                    {**{'id': c['id'], 'type': c['type']}, **({'provider': c['provider'], 'challenges': c.get('challenges')} if c['type'] == 'progress' else {})} for c in e.get('collectors', []) if c['type'] in SUPPORTED
                ]} for e in definition['exercises']
            ]
            exercises = [e for e in exercises if e['collectors']]
        except (ValueError, OSError) as exc:
            definition_error = str(exc)
        return {'group_id': group_id, 'lab_id': lab_id, 'sessions': rows,
                'exercises': exercises, 'manifest_sha256': digest, 'definition_error': definition_error}

    def artifacts(self, group_id, lab_id, session_id=None, page=1):
        rows = self._scope(group_id, lab_id)
        if session_id is not None and not any(row['id'] == session_id for row in rows):
            raise ValidationError('Selected session must belong to this group and lab')
        return {'group_id':group_id,'lab_id':lab_id,'session_id':session_id,
                **self.repository.dashboard_artifacts(group_id, lab_id, session_id, page)}

    def progress(self, group_id, lab_id, exercise_id):
        from .progress_management import progress_view
        return progress_view(self.learning, group_id, lab_id, exercise_id, self._scope(group_id, lab_id))

    def progress_detail(self, session_id, attempt_id):
        from .progress_management import progress_detail
        return progress_detail(self.learning, session_id, attempt_id)

    def progress_export(self, data):
        from .progress_management import progress_view, export_progress
        targets = self._targets(data)
        view = progress_view(self.learning, data['group_id'], data['lab_id'], data.get('exercise_id'), targets)
        if data.get('manifest_sha256') != view['manifest_sha256']:
            raise ValidationError('Learning definition changed; refresh and confirm again')
        return export_progress(self.learning, view)

    def session(self, session_id):
        self.learning.sessions.get_session(session_id)
        attempts = self.learning.list_attempts(session_id)
        artifacts = self.repository.session_artifacts(session_id)
        from .workspace_export import workspace_preview
        return {'session_id': session_id, 'review_requests': self.evaluation_requests.queue(session_id=session_id)['requests'], 'workspace': workspace_preview(self.learning, session_id), 'attempts': [
            {k: a[k] for k in ('id', 'exercise_id', 'number', 'created_at', 'learning_version', 'manifest_sha256')}
            for a in attempts
        ], 'artifacts': artifacts, 'corrections': self.repository.list_correction_releases(session_id=session_id),
            'deliveries': self.repository.list_document_deliveries(session_id=session_id)}

    def attempt(self, session_id, attempt_id):
        detail = self.learning.detail(attempt_id)
        if detail['session_id'] != session_id:
            raise ValidationError('Attempt does not belong to this session')
        return detail

    def check_collection(self, data):
        targets = self._targets(data, active_only=True)
        definition = self.learning.definition(data['lab_id'])
        if data.get('manifest_sha256') != definition['manifest_sha256']:
            raise ValidationError('Learning definition changed; refresh and confirm again')
        exercise = next((e for e in definition['exercises'] if e['id'] == data.get('exercise_id')), None)
        if not exercise or not any(c['type'] in SUPPORTED for c in exercise.get('collectors', [])):
            raise ValidationError('Select an exercise with automatic collectors')
        if 'webgoat_passwords' in data:
            raise ValidationError('WebGoat passwords are no longer accepted; refresh the dashboard')
        return targets

    def collect(self, data, log):
        return self._collect(data, log, workspace=False)

    def collect_workspaces(self, data, log):
        return self._collect(data, log, workspace=True)

    def _collect(self, data, log, *, workspace):
        targets = self._targets(data, active_only=True) if workspace else self.check_collection(data)
        collection = self.collection_factory()
        progress_spec = None
        if not workspace:
            definition = self.learning.definition(data['lab_id'])
            exercise = next((e for e in definition['exercises'] if e['id'] == data['exercise_id']), None)
            if exercise:
                progress_spec = next((c for c in exercise.get('collectors', []) if c['type'] == 'progress'), None)
        results = []
        for target in targets:
            sid = target['id']
            result = {'session_id': sid, 'participant_id': target['participant_id'], 'status': 'failed'}
            try:
                # A fresh attempt pins each explicitly requested snapshot; no old attempt is modified.
                session = self.learning.sessions.get_session(sid)
                if not progress_spec and session.state.value not in ('RUNNING', 'STOPPED'):
                    raise ValidationError('Session must be provisioned and RUNNING or STOPPED')
                attempt = (self.learning.start_workspace_snapshot(sid) if workspace else
                           self.learning.start_attempt(sid, data['exercise_id'],
                               expected_manifest_sha256=data['manifest_sha256']))
                result['attempt_id'] = attempt['id']
                if progress_spec and session.state.value not in ('RUNNING', 'STOPPED'):
                    raise ValidationError('Progress collection requires a RUNNING session')
                result.update(collection.collect(attempt['id']))
            except (ValueError, OSError) as exc:
                result['error'] = str(exc)[:1000]
                if workspace and result.get('attempt_id'):
                    self.learning.record_event(result['attempt_id'], 'collection.failure',
                                               {'error': result['error']}, source='trainer_dashboard')
                elif progress_spec and result.get('attempt_id'):
                    self.learning.record_event(result['attempt_id'], 'collection.result',
                        {'collector_id': progress_spec['id'], 'type': 'progress',
                         'status': 'failed', 'artifact_ids': [], 'artifact_summaries': [],
                         'trust': 'unverified_runtime', 'error': result['error']},
                        source='runtime_collector:'+progress_spec['id'])
            log(f"{target['participant_id']}: {result['status']}")
            results.append(result)
        statuses = [r['status'] for r in results]
        status = 'collected' if all(s == 'collected' for s in statuses) else (
            'partial' if any(s in ('collected', 'partial') for s in statuses) else 'failed')
        return {'status': status, 'targets': results}

    def correction_files(self, group_id, lab_id):
        self._scope(group_id, lab_id)
        return self.correction_factory().list_corrections(lab_id)

    def check_corrections(self, data):
        self._targets(data, active_only=True)
        if data.get('confirmed') is not True:
            raise ValidationError('Explicit correction disclosure confirmation required')
        files = data.get('files')
        if not isinstance(files, list) or not files or len(files) > 200 or any(
                not isinstance(f, str) for f in files) or len(set(files)) != len(files):
            raise ValidationError('Select at least one valid correction file')
        preview = self.correction_factory().list_corrections(data['lab_id'])
        available = {f['name']: f['sha256'] for f in preview['files']}
        if not set(files).issubset(available) or data.get('hashes') != {f: available[f] for f in files}:
            raise ValidationError('Correction files changed; refresh and confirm again')

    def publish(self, data, log):
        self.check_corrections(data)
        result = self.correction_factory().release(group_id=data['group_id'], lab_id=data['lab_id'],
            files=data['files'], target_session_ids=data['session_ids'],
            expected_hashes=data['hashes'], released_by='trainer_dashboard')
        for target in result['targets']:
            log(f"{target['participant_id']}: {target['status']}")
        return result

    def prepare_documents(self, wire, stage, correction=False):
        from ..learning.exchange import prepare_upload
        if not correction and self.delivery_factory is None:
            raise ValidationError('Document delivery is not configured')
        if correction and self.correction_factory is None:
            raise ValidationError('Correction publishing is not configured')
        data, files = prepare_upload(wire, stage)
        self._targets(data, active_only=True)
        return data, files

    def send_documents(self, data, files, log):
        self._targets(data, active_only=True)
        return self.delivery_factory().send(data, files, log)

    def publish_uploaded_corrections(self, data, files, stage, log):
        self._targets(data, active_only=True)
        result = self.correction_factory().release_uploaded(data, files, stage)
        for target in result['targets']:
            log(f"{target['participant_id']}: {target['status']}")
        return result

    def individual_export(self, session_id, artifact_id):
        artifact = next((a for a in self.repository.session_artifacts(session_id) if a['id'] == artifact_id), None)
        if artifact is None:
            raise ValidationError('Artifact does not belong to this session')
        name = _download_name(artifact)
        temp = TemporaryDirectory(prefix='ghde-learning-download-')
        try:
            path = Path(temp.name) / 'payload'
            self.learning.export_artifact(artifact_id, path)
            return temp, path, name
        except BaseException:
            temp.cleanup()
            raise

    def workspace_export(self, data):
        from .workspace_export import export_workspaces
        return export_workspaces(self.learning, self._targets(data), data['group_id'], data['lab_id'])

    def pedagogical_archive_export(self, data):
        from .pedagogical_archive import export_pedagogical_archive, validate_contents
        contents=validate_contents(data)
        with self.learning.sessions.operation_lock():
            return export_pedagogical_archive(self.learning, self._targets(data), data['group_id'],
                                              data['lab_id'], contents, self.correction_factory)

    def archive_export(self, data):
        from .learning_archive import export_archive
        with self.learning.sessions.operation_lock():
            return export_archive(self.learning, self._targets(data))

    def evaluation_history_export(self, data):
        from .learning_archive import export_evaluation_history
        return export_evaluation_history(self.learning, self._targets(data))

    def archive_import(self, path, group_id, lab_id):
        from .learning_archive import import_archive
        self._scope(group_id, lab_id)
        with self.learning.sessions.operation_lock():
            return import_archive(self.learning, path, group_id, lab_id)

    def delete_artifact(self, session_id, artifact_id):
        from .learning_archive import delete_artifact
        with self.learning.sessions.operation_lock():
            return delete_artifact(self.learning, session_id, artifact_id)

    def bundle_export(self, data):
        targets = self._targets(data)
        records, total = [], 0
        # Freeze the metadata set before copying. New snapshots are not silently included.
        for target in targets:
            for a in self.repository.session_artifacts(target['id']):
                total += a['size_bytes']
                if len(records) >= MAX_EXPORT_ITEMS or total > MAX_EXPORT_BYTES:
                    raise ValidationError('Export exceeds 500 artifacts or 256 MiB; select fewer sessions or download individually')
                records.append(a)
        if not records:
            raise ValidationError('No collected artifacts in the selected sessions')
        temp = TemporaryDirectory(prefix='ghde-learning-bundle-')
        try:
            path = Path(temp.name) / 'bundle.zip'
            payload = Path(temp.name) / 'artifact'
            manifest = {'schema_version': 1, 'group_id': data['group_id'], 'lab_id': data['lab_id'],
                        'session_ids': [r['id'] for r in targets], 'artifacts': []}
            with ZipFile(path, 'w', compression=ZIP_STORED) as archive:
                for a in records:
                    # Immutable IDs prevent collisions even for repeated snapshots or identical names.
                    arcname = '/'.join([
                        _portable_name('participant-' + a['participant_id']),
                        _portable_name(a['session_id']),
                        _portable_name('exercise-' + a['exercise_id']),
                        _portable_name(a['attempt_id']), _portable_name(a['id']), _download_name(a)])
                    self.learning.export_artifact(a['id'], payload)
                    archive.write(payload, arcname)
                    payload.unlink()
                    manifest['artifacts'].append({**a, 'archive_path': arcname})
                archive.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2))
            return temp, path, 'ghde-learning-artifacts.zip'
        except BaseException:
            temp.cleanup()
            raise
