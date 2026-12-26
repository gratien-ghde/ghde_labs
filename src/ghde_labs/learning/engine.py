"""Learning application service, called by local CLI now and future adapters."""
import re
import math
from pathlib import Path
from uuid import uuid4

from ..validation import ValidationError
from .manifest import canonical_json
from .models import ArtifactStore, LearningStore


class LearningEngine:
    def __init__(self, sessions, catalog, repository: LearningStore, artifacts: ArtifactStore):
        self.sessions, self.catalog = sessions, catalog
        self.repository, self.artifacts = repository, artifacts

    def definition(self, lab_id):
        return self.catalog.get(lab_id)

    def start_attempt(self, session_id, exercise_id, *, expected_manifest_sha256=None):
        session = self.sessions.get_session(session_id)
        definition = self.definition(session.lab_id)
        if expected_manifest_sha256 is not None and definition['manifest_sha256'] != expected_manifest_sha256:
            raise ValidationError('Learning definition changed; refresh and confirm again')
        exercise = next((e for e in definition['exercises'] if e['id'] == exercise_id), None)
        if exercise is None:
            raise ValidationError(f'Unknown exercise: {exercise_id}')
        if session.lab_id=='GHDE-APPSEC-001':
            from .appsec import AppsecStore,effective_exercise
            exercise=effective_exercise(exercise,AppsecStore(self.sessions).get(session.id,session.participant_id))
        return self.repository.create_attempt(session_id, definition, exercise)

    def start_workspace_snapshot(self, session_id):
        """Create a pinned ungraded system snapshot, not an exercise from learning.yaml."""
        from .workspace import definition
        session = self.sessions.get_session(session_id)
        manifest = definition(session)
        return self.repository.create_attempt(session_id, manifest, manifest['exercises'][0])

    def start_evaluation_deliverables(self, session_id, evaluation_id, plan):
        from .deliverables import definition
        session=self.sessions.get_session(session_id)
        manifest=definition(session,evaluation_id,plan)
        return self.repository.create_attempt(session_id,manifest,manifest['exercises'][0])

    def start_coding_observation(self, session_id, keys=None, *, evaluation_id=None, configuration_sha256=None, stage_difficulties=None):
        from .coding_observation import definition, validate_session
        session = self.sessions.get_session(session_id)
        validate_session(session, self.sessions.withdrawn_ids())
        manifest = definition(session, keys, evaluation_id=evaluation_id, configuration_sha256=configuration_sha256,
                             stage_difficulties=stage_difficulties)
        return self.repository.create_attempt(session_id, manifest, manifest['exercises'][0])

    def list_attempts(self, session_id):
        return self.repository.list_attempts(session_id)

    def detail(self, attempt_id):
        return self.repository.detail(attempt_id)

    def record_event(self, attempt_id, event_type, payload, *, source="trainer_local"):
        if not isinstance(event_type, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,63}', event_type):
            raise ValidationError('Invalid learning event type')
        if not isinstance(payload, dict) or len(canonical_json(payload).encode('utf-8')) > 65536:
            raise ValidationError('Learning event payload must be a JSON object of at most 64 KiB')
        return self.repository.record_event(attempt_id, event_type, payload, source=source)

    def record_assessment(self, attempt_id, score, feedback=''):
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score) or score < 0 or score > 1000000:
            raise ValidationError('Assessment score must be a finite nonnegative number')
        if not isinstance(feedback, str) or len(feedback) > 10000:
            raise ValidationError('Assessment feedback must be a string of at most 10000 characters')
        return self.repository.record_assessment(attempt_id, score, feedback)

    def add_artifact(self, attempt_id, source: Path, label=None, *, provenance="trainer_local"):
        if label is not None and (not isinstance(label, str) or not label.strip() or len(label) > 160):
            raise ValidationError('Artifact label must contain 1–160 characters')
        self.repository.detail(attempt_id)  # Fail before touching filesystem for unknown attempt.
        artifact = self.artifacts.put_path(source, str(uuid4()))
        try:
            return self.repository.record_artifact(attempt_id, artifact, label, source=provenance)
        except Exception:
            # Filesystem and SQLite cannot share a transaction; remove unreferenced blob on failure.
            self.artifacts.discard(artifact.id)
            raise

    def export_artifact(self, artifact_id, destination: Path):
        artifact = self.repository.get_artifact(artifact_id)
        self.artifacts.export(artifact, destination)
        return {'id': artifact.id, 'destination': str(destination), 'sha256': artifact.sha256, 'size_bytes': artifact.size_bytes}
