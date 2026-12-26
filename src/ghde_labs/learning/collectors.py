"""Runtime-independent orchestration. Collector definitions come from the pinned attempt.

All observations are untrusted evidence, never verified grades. Explicit trainer action only.
"""
from dataclasses import dataclass, field
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol
from uuid import uuid4

from ..validation import ValidationError
from ..models import SessionState
from .manifest import retired_collector

SUPPORTED = frozenset(('file', 'directory', 'command', 'test', 'api', 'progress', 'deliverables', 'coding-observation'))


@dataclass
class Capture:
    files: list[Path] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)


class CollectorRuntime(Protocol):
    def capture(self, session, spec: dict, staging: Path) -> Capture: ...


class CollectionEngine:
    def __init__(self, learning, runtime: CollectorRuntime):
        self.learning, self.runtime = learning, runtime

    def refresh_juice_catalogue(self):
        """Discovery is independent of attempts and does not change learners' results."""
        import json
        from .appsec import AppsecStore, LAB
        from .progress import normalize_capture, transport_spec
        store=AppsecStore(self.learning.sessions)
        with self.learning.sessions.operation_lock():
            error=None
            if hasattr(self.runtime,'juice_image_catalogue'):
                try:
                    document,image_id=self.runtime.juice_image_catalogue()
                    store.remember_catalogue(document,source='local_image_catalogue',image_id=image_id)
                    return store.catalogue()['juice-shop']
                except (ValidationError,OSError) as exc:
                    error=str(exc)
            # Fallback to an existing verified running session; never start one automatically.
            withdrawn=self.learning.sessions.withdrawn_ids()
            definition=self.learning.definition(LAB)
            exercise=next((e for e in definition['exercises'] if e['id']=='APPSEC-JUICE-CATALOGUE'),None)
            spec=next((c for c in (exercise or {}).get('collectors',[]) if c.get('provider')=='juice-shop' and c.get('type')=='progress' and 'challenges' not in c),None)
            if spec is not None:
                sessions=[s for s in self.learning.sessions.list_sessions() if s.lab_id==LAB and s.state==SessionState.RUNNING and s.id not in withdrawn]
                for session in sessions[:3]:
                    try:
                        with TemporaryDirectory(prefix='ghde-catalogue-') as temp:
                            captured=self.runtime.capture(session,transport_spec(spec),Path(temp))
                            captured=normalize_capture(captured,spec,temp)
                            store.remember_catalogue(json.loads(captured.files[0].read_bytes()))
                            return store.catalogue()['juice-shop']
                    except (ValidationError,OSError) as exc:
                        error=str(exc)
            raise ValidationError('No Juice Shop catalogue retrieved. Check the local image or a RUNNING APPSEC reference session. '+(error or ''))
    def collect(self, attempt_id, collector_id=None):
        # Shared cross-process lifecycle lock, not the learning DB transaction.
        with self.learning.sessions.operation_lock():
            return self.collect_locked(attempt_id, collector_id)

    def collect_locked(self, attempt_id, collector_id=None):
        """Internal orchestration entry point; caller holds operation_lock."""
        attempt = self.learning.detail(attempt_id)
        session = self.learning.sessions.get_session(attempt['session_id'])
        if session.state not in (SessionState.RUNNING, SessionState.STOPPED):
            raise ValidationError('Collect from a provisioned RUNNING or STOPPED session')
        specs = attempt['exercise_definition'].get('collectors', [])
        if collector_id is not None:
            specs = [s for s in specs if s['id'] == collector_id]
            if not specs:
                raise ValidationError('Unknown collector for this attempt')
        if any(retired_collector(s) for s in specs):
            raise ValidationError('WebGoat progress collection is disabled; historical observations remain available')
        specs = [s for s in specs if s['type'] in SUPPORTED]
        if not specs:
            raise ValidationError('No automatic collectors in this attempt; manual/event inputs remain separate')
        if any(s['type']=='deliverables' for s in specs):
            from .deliverables import EXERCISE_ID, VERSION
            if (attempt['exercise_id'],attempt['learning_version'])!=(EXERCISE_ID,VERSION):
                raise ValidationError('Deliverables collector requires a generated evaluation attempt')
        if any(s['type'] == 'coding-observation' for s in specs):
            from .coding_observation import validate_attempt, validate_session
            validate_session(session, self.learning.sessions.withdrawn_ids())
            validate_attempt(session, attempt)
            if attempt['events'] or attempt['artifacts'] or attempt['assessments']:
                raise ValidationError('Coding observations are immutable; start a new collection')
        batch = str(uuid4())
        results = []
        for spec in specs:
            source = 'runtime_collector:' + spec['id']
            result = {'collector_id': spec['id'], 'type': spec['type'], 'collection_id': batch,
                      'artifact_ids': [], 'artifact_summaries': [], 'status': 'collected', 'trust': 'unverified_runtime'}
            try:
                with TemporaryDirectory(prefix='ghde-collect-') as temp:
                    if spec['type'] == 'progress':
                        from .progress import normalize_capture, transport_spec
                        if spec.get('not_assigned'):raise ValidationError('No objectives assigned for this provider')
                        transport=transport_spec(spec)
                        captured=self.runtime.capture(session,transport,Path(temp))
                        captured = normalize_capture(captured, spec, temp)
                    elif spec['type'] == 'coding-observation':
                        from .coding_observation import capture
                        captured = capture(self.runtime, session, spec, Path(temp))
                    else:
                        captured = self.runtime.capture(session, spec, Path(temp))
                    result['metadata'] = captured.metadata
                    if not captured.files:
                        raise ValidationError('Collector returned no evidence paths')
                    for path in captured.files:
                        artifact = self.learning.add_artifact(attempt_id, path, spec['id'], provenance=source)
                        result['artifact_ids'].append(artifact['id'])
                        # Stage is private, not the live participant directory.
                        # Record counts without exposing arbitrary file content.
                        count = (sum(len(names) for _, _, names in os.walk(path))
                                 if artifact['kind'] == 'directory' else 1)
                        result['artifact_summaries'].append({
                            'id': artifact['id'], 'name': artifact['name'],
                            'file_count': count, 'entry_count': artifact['entry_count'],
                            'source_bytes': artifact['source_bytes'],
                        })
                    if spec['type']=='progress' and session.lab_id=='GHDE-APPSEC-001' and captured.metadata['progress']['mode']=='catalogue':
                        from .appsec import AppsecStore
                        import json
                        AppsecStore(self.learning.sessions).remember_catalogue(json.loads(captured.files[0].read_bytes()))
            except (ValidationError, OSError) as exc:
                result['status'] = 'failed'
                result['error'] = str(exc)[:1000]
            self.learning.record_event(attempt_id, 'collection.result', result, source=source)
            results.append(result)
        successes = sum(r['status'] == 'collected' for r in results)
        return {'collection_id': batch, 'attempt_id': attempt_id, 'session_id': session.id,
                'status': 'collected' if successes == len(results) else ('partial' if successes else 'failed'),
                'results': results}
