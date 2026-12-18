"""Participant-facing projection of stored progress; no collection or grading.

Only the authenticated session is queried. Do not copy trainer-only errors,
artefact locations, credentials, container metadata or other participants.
"""
import sqlite3

from ..learning.appsec import AppsecStore, LAB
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
