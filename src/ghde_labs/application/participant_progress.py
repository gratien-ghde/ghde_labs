"""Participant-facing projection of stored and live progress; no grading.

Only the authenticated session is queried. Do not copy trainer-only errors,
artefact locations, credentials, container metadata or other participants.
"""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import monotonic

from ..learning.appsec import AppsecStore, LAB, effective_exercise
from ..learning.progress import normalize_capture, transport_spec
from ..models import SessionState
from ..validation import ValidationError
from .progress_management import progress_view, progress_detail

EXERCISE = 'APPSEC-JUICE-ASSIGNED'
SUMMARY_FIELDS = ('requested_count', 'available_count', 'solved', 'unsolved', 'missing', 'disabled', 'unknown')
CHALLENGE_FIELDS = ('key', 'name', 'category', 'difficulty', 'state')


def participant_progress(learning, row):
    sid = row['session_id']
    if row['lab_id'] != LAB:
        return {'session_id': sid, 'supported': False}
    base = {'session_id': sid, 'supported': True, 'provider': 'juice-shop'}
    try:
        # Keep the same effective assignment and latest-attempt semantics as Learning.
        store = AppsecStore(learning.sessions)
        config = store.get(sid, row['participant_id'])
        definition = learning.definition(LAB)
        report = progress_view(
            learning, row['group_id'], LAB, EXERCISE, [{**row, 'id': sid}],
            definition=definition, configs={sid: config}, session_id=sid
        )['participants'][0]
        result = {**base, 'status': report['status'], 'observed_at': report['observed_at']}
        if report['status'] != 'collected':
            return result
        observed = progress_detail(learning, sid, report['attempt_id'])
        # A concurrent recollection, configuration change or integrity error must
        # not make an older observation look current.
        if (observed['artifact_id'] != report['artifact_id']
                or observed['manifest_sha256'] != definition['manifest_sha256']
                or store.get(sid, row['participant_id']) != config):
            return {**base, 'status': 'definition_changed', 'observed_at': None}
        return {**result,
                'summary': {k: observed['summary'][k] for k in SUMMARY_FIELDS},
                'challenges': [{k: c.get(k) for k in CHALLENGE_FIELDS} for c in observed['challenges']]}
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError):
        # No raw exceptions, host paths or internal IDs in a participant response.
        return {**base, 'status': 'unavailable', 'observed_at': None}


class ParticipantProgressRefresh:
    """Live preview only: reuse the trusted runtime and normalized assignment.

    No attempts, events, artifacts or catalogue writes on participant refresh.
    Serialize with local lifecycle operations; bound concurrent and repeated
    participant requests without changing the trainer's collection service.
    """
    MIN_INTERVAL = 3

    def __init__(self, learning, runtime_factory, clock=monotonic):
        self.learning = learning
        self.runtime_factory = runtime_factory
        self.clock = clock
        self._gate = Lock()
        self._last = {}

    def export_data(self,row):
        """Participant-only JSON projection, independent of scoring and evidence."""
        result=self(row)
        response={k:result.get(k) for k in ('session_id','provider','status')}
        if result.get('status')=='collected':
            response['data']={'schema_version':1,'provider':result['provider'],
                'source':result['source'],'observed_at':result['observed_at'],
                'summary':{k:result['summary'][k] for k in SUMMARY_FIELDS},
                'challenges':[{k:c.get(k) for k in CHALLENGE_FIELDS} for c in result['challenges']]}
        return response

    def __call__(self, row):
        sid = row['session_id']
        if row['lab_id'] != LAB:
            return {'session_id': sid, 'supported': False}
        base = {'session_id': sid, 'supported': True, 'provider': 'juice-shop',
                'source': 'live', 'observed_at': None}
        try:
            if row['state'] != 'RUNNING':
                saved = participant_progress(self.learning, row)
                return {**saved, 'source': 'stored'} if saved['status'] == 'collected' else {
                    **base, 'status': 'not_assigned' if saved['status'] == 'not_assigned' else 'not_running'}
            if not self._gate.acquire(blocking=False):
                return {**base, 'status': 'busy'}
            try:
                now = self.clock()
                self._last = {key: when for key, when in self._last.items()
                              if now - when < self.MIN_INTERVAL}
                if sid in self._last:
                    return {**base, 'status': 'busy'}
                try:
                    # Use the same cross-process lock as trainer lifecycle and
                    # collections. No stored URL or client-supplied target.
                    with self.learning.sessions.operation_lock():
                        session = self.learning.sessions.get_session(sid)
                        if (session.lab_id != LAB or session.participant_id != row['participant_id']
                                or session.group_id != row['group_id']
                                or self.learning.sessions.is_withdrawn(sid)):
                            return {**base, 'status': 'unavailable'}
                        if session.state != SessionState.RUNNING:
                            return {**base, 'status': 'not_running'}
                        store = AppsecStore(self.learning.sessions)
                        config = store.get(sid, row['participant_id'])
                        definition = self.learning.definition(LAB)
                        exercise = next(e for e in definition['exercises'] if e['id'] == EXERCISE)
                        effective = effective_exercise(exercise, config)
                        if effective['assignment_selection']['mode'] == 'none':
                            return {**base, 'status': 'not_assigned'}
                        spec = next(c for c in effective['collectors'] if c['id'] == 'juice-progress')
                        # This endpoint is deliberately not a generic collector API.
                        if (spec.get('type'), spec.get('provider'), spec.get('service'), spec.get('port')) != (
                                'progress', 'juice-shop', 'juice-shop', 3000):
                            raise ValidationError('Invalid participant progress provider')
                        transport = transport_spec(spec)
                        transport['timeout_seconds'] = min(transport['timeout_seconds'], 5)
                        self._last[sid] = self.clock()
                        with TemporaryDirectory(prefix='ghde-live-progress-') as temp:
                            captured = self.runtime_factory().capture(session, transport, Path(temp))
                            captured = normalize_capture(captured, spec, temp)
                            document = json.loads(captured.files[0].read_bytes())
                            observed_at = datetime.now(timezone.utc).isoformat()
                        if (store.get(sid, row['participant_id']) != config
                                or self.learning.definition(LAB)['manifest_sha256'] != definition['manifest_sha256']):
                            return {**base, 'status': 'definition_changed'}
                        return {**base, 'status': 'collected', 'observed_at': observed_at,
                                'summary': {k: document['summary'][k] for k in SUMMARY_FIELDS},
                                'challenges': [{k: c.get(k) for k in CHALLENGE_FIELDS}
                                               for c in document['challenges']]}
                except ValidationError as exc:
                    if str(exc) == 'Another local lifecycle command is active; retry later':
                        return {**base, 'status': 'busy'}
                    raise
            finally:
                self._gate.release()
        except (ValueError, OSError, sqlite3.Error, KeyError, TypeError, StopIteration, RecursionError):
            return {**base, 'status': 'unavailable'}
