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

SUPPORTED = frozenset(('file', 'directory', 'command', 'test', 'api', 'progress'))


@dataclass
class Capture:
    files: list[Path] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)


class CollectorRuntime(Protocol):
    def capture(self, session, spec: dict, staging: Path) -> Capture: ...


class CollectionEngine:
    def __init__(self, learning, runtime: CollectorRuntime):
        self.learning, self.runtime = learning, runtime

    def collect(self, attempt_id, collector_id=None, *, webgoat_password=None):
        # Shared cross-process lifecycle lock, not the learning DB transaction.
        with self.learning.sessions.operation_lock():
            attempt = self.learning.detail(attempt_id)
            session = self.learning.sessions.get_session(attempt['session_id'])
            if session.state not in (SessionState.RUNNING, SessionState.STOPPED):
                raise ValidationError('Collect from a provisioned RUNNING or STOPPED session')
            specs = attempt['exercise_definition'].get('collectors', [])
            if collector_id is not None:
                specs = [s for s in specs if s['id'] == collector_id]
                if not specs:
                    raise ValidationError('Unknown collector for this attempt')
            specs = [s for s in specs if s['type'] in SUPPORTED]
            if not specs:
                raise ValidationError('No automatic collectors in this attempt; manual/event inputs remain separate')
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
                            if spec['provider']=='webgoat':
                                captured=self.runtime.capture(session,transport,Path(temp),webgoat_password=webgoat_password)
                            else:
                                captured=self.runtime.capture(session,transport,Path(temp))
                            captured = normalize_capture(captured, spec, temp)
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
