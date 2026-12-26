"""Trainer-side collection and immutable history, independent of scoring."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ..validation import ValidationError
from ..learning import coding_observation as model
from ..learning.evaluation.observations import stored_capture
from ..learning.progress import MAX_BYTES

MAX_SESSIONS = 100


class CodingObservations:
    def __init__(self, learning, collector=None):
        self.learning, self.collector = learning, collector

    def collect(self, session_ids, *, keys=None):
        """An explicit cohort selection; one isolated attempt per session."""
        keys = model.selection(keys)
        if (not isinstance(session_ids, list) or not 1 <= len(session_ids) <= MAX_SESSIONS
                or any(not isinstance(s, str) or not s for s in session_ids)
                or len(set(session_ids)) != len(session_ids)):
            raise ValidationError('Select 1–100 distinct session IDs')
        if self.collector is None:
            raise ValidationError('Coding collection runtime is unavailable')
        repo = self.learning.sessions
        with repo.operation_lock():
            sessions = [repo.get_session(sid) for sid in session_ids]
            withdrawn = repo.withdrawn_ids()
            for session in sessions:
                model.validate_session(session, withdrawn)
            if len({(s.group_id, s.lab_id, s.lab_version) for s in sessions}) != 1:
                raise ValidationError('Collect sessions of the same group, lab and lab version')
            results = []
            for session in sessions:
                attempt = self.learning.start_coding_observation(session.id, keys)
                captured = self.collector.collect_locked(attempt['id'])
                result = captured['results'][0]
                results.append({'session_id': session.id, 'participant_id': session.participant_id,
                                'attempt_id': attempt['id'], 'status': captured['status'],
                                'error': result.get('error'), 'metadata': result.get('metadata'),
                                'artifact_ids': result['artifact_ids']})
        successes = sum(row['status'] == 'collected' for row in results)
        return {'provider': model.PROVIDER, 'assessment_available': False,
                'status': 'collected' if successes == len(results) else 'partial' if successes else 'failed',
                'group_id': sessions[0].group_id, 'sessions': results}

    def _attempt(self, session_id, attempt_id=None, *, evaluation_id=None):
        session = self.learning.sessions.get_session(session_id)
        exercise_id, version = ((model.EXERCISE_ID, model.VERSION) if evaluation_id is None else
                                (model.EVALUATION_EXERCISE_ID, model.EVALUATION_VERSION))
        if attempt_id is None:
            attempt = self.learning.repository.latest_collection_attempt(
                session_id, exercise_id, evaluation_id=evaluation_id, learning_version=version)
        else:
            attempt = self.learning.detail(attempt_id)
        if attempt:
            if attempt['session_id'] != session_id:
                raise ValidationError('Observation does not belong to this session')
            if ((attempt['exercise_id'], attempt['learning_version']) != (exercise_id, version)
                    or attempt['exercise_definition'].get('evaluation_id') != evaluation_id):
                raise ValidationError('Observation does not belong to this evaluation scope')
            model.validate_attempt(session, attempt)
        return attempt

    def _envelope(self, attempt):
        out, payload = stored_capture(attempt, model.COLLECTOR_ID, model.TYPE, None)
        # "current" refers to assignment revisions in generic observations.
        # A capture here has no assignment and does not represent live state.
        out.pop('current')
        if attempt:
            out.update(number=attempt['number'], selection=attempt['exercise_definition']['collectors'][0]['keys'])
        return out, payload

    def history(self, session_id):
        attempts = self.learning.list_attempts(session_id)
        rows = []
        for entry in reversed(attempts):
            if (entry['exercise_id'], entry['learning_version']) != (model.EXERCISE_ID, model.VERSION):
                continue
            attempt = self._attempt(session_id, entry['id'])
            out, payload = self._envelope(attempt)
            out.pop('data')
            if payload is not None:
                try:
                    artifact = self._artifact(attempt, payload)
                    out.update(artifact_id=artifact['id'], sha256=artifact['sha256'],
                               metadata=payload.get('metadata'))
                except ValidationError as exc:
                    out.update(status='unavailable', error=str(exc))
            rows.append(out)
        return {'session_id': session_id, 'provider': model.PROVIDER, 'observations': rows}

    @staticmethod
    def _artifact(attempt, payload):
        ids = payload.get('artifact_ids', [])
        if payload.get('type') != model.TYPE or not isinstance(ids, list) or len(ids) != 1:
            raise ValidationError('Invalid coding observation evidence')
        artifact = next((a for a in attempt['artifacts'] if a['id'] == ids[0]
                         and a['source'] == 'runtime_collector:' + model.COLLECTOR_ID
                         and a['kind'] == 'file' and a['name'] == model.FILENAME
                         and a['size_bytes'] <= MAX_BYTES), None)
        if artifact is None:
            raise ValidationError('Coding observation evidence missing or invalid')
        return artifact

    def show(self, session_id, attempt_id=None):
        return self._show(session_id, attempt_id)

    def show_evaluation(self, session_id, evaluation_id, attempt_id=None):
        from ..learning.evaluation.models import identifier
        return self._show(session_id, attempt_id, evaluation_id=identifier(evaluation_id))

    def _show(self, session_id, attempt_id=None, *, evaluation_id=None):
        attempt = self._attempt(session_id, attempt_id, evaluation_id=evaluation_id)
        out, payload = self._envelope(attempt)
        out.update(session_id=session_id, provider=model.PROVIDER, assessment_available=False)
        if evaluation_id is not None:
            out['evaluation_id'] = evaluation_id
            out['configuration_sha256'] = (attempt['exercise_definition']['configuration_sha256']
                                           if attempt else None)
        if payload is None:
            return out
        try:
            artifact = self._artifact(attempt, payload)
            with TemporaryDirectory(prefix='ghde-coding-read-') as tmp:
                path = Path(tmp) / model.FILENAME
                self.learning.export_artifact(artifact['id'], path)
                document = json.loads(path.read_bytes())
            metadata = payload.get('metadata')
            if (not isinstance(document, dict) or not isinstance(metadata, dict)
                    or document.get('schema_version') != 1 or document.get('provider') != model.PROVIDER
                    or document.get('assessment_available') is not False
                    or document.get('selection') != out['selection']
                    or any(document.get(k) != attempt[k] for k in ('session_id', 'group_id', 'participant_id',
                                                                   'lab_id', 'lab_version'))
                    or any(document.get(k) != metadata.get(k) for k in (
                        'provider', 'summary', 'application_version', 'container_id', 'image_id',
                        'observed_at', 'stage_status_source', 'selection'))):
                raise ValidationError('Stored coding observation does not match its recorded scope')
            out.update(data=document, observed_at=document['observed_at'],
                       artifact_id=artifact['id'], sha256=artifact['sha256'])
        except (ValueError, OSError) as exc:
            out.update(status='unavailable', error=str(exc))
        return out

    def export(self, session_id, destination, attempt_id=None):
        out = self.show(session_id, attempt_id)
        if out['status'] != 'collected':
            raise ValidationError('No exportable observation: ' + out['status'])
        # Export the original immutable JSON with the existing hash check and
        # no-overwrite behavior. No live collection or fallback.
        return self.learning.export_artifact(out['artifact_id'], Path(destination))
