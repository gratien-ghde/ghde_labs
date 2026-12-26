"""Ungraded, versioned Coding Challenges observations from scoped runtime metadata."""
from datetime import datetime, timezone
from pathlib import Path

from ..models import SessionState
from ..validation import ValidationError
from .appsec import LAB
from .evaluation.models import digest, identifier
from .juice_shop_coding import PROVIDER, CONTAINER_ID, IMAGE_ID, normalize_catalogue
from .manifest import canonical_json
from .progress import KEY, MAX_BYTES, MAX_CHALLENGES, normalize_juice_shop

EXERCISE_ID = 'GHDE-SYSTEM-CODING-OBSERVATION'
VERSION = 'coding-observation-v1'
EVALUATION_EXERCISE_ID = 'GHDE-SYSTEM-CODING-EVALUATION'
EVALUATION_VERSION = 'coding-evaluation-observation-v1'
COLLECTOR_ID = 'juice-shop-coding-observation'
FILENAME = 'juice-shop-coding-observation.json'
TYPE = 'coding-observation'
STATES = ('solved', 'unsolved', 'blocked', 'disabled', 'missing', 'unknown')
# Interpretation of upstream completion counters, pending comparison with
# the deployed Score Board. An unknown release must not inherit this mapping.
MAPPINGS = {'20.2.0': {0: ('unsolved', 'blocked'),
                       1: ('solved', 'unsolved'),
                       2: ('solved', 'solved')}}


def validate_session(session, withdrawn):
    if (session.lab_id != LAB or session.backend != 'docker'
            or session.state != SessionState.RUNNING or session.id in withdrawn):
        raise ValidationError('Coding observation requires an active RUNNING APPSEC Docker session')


def selection(keys):
    if keys is None:
        return None
    if (not isinstance(keys, list) or not 1 <= len(keys) <= MAX_CHALLENGES
            or any(not isinstance(k, str) or not KEY.fullmatch(k) for k in keys)
            or len(set(keys)) != len(keys)):
        raise ValidationError('Select unique Coding Challenge keys or omit the selection')
    return sorted(keys)


def definition(session, keys=None, *, evaluation_id=None, configuration_sha256=None, stage_difficulties=None):
    spec = {'id': COLLECTOR_ID, 'type': TYPE, 'keys': selection(keys)}
    if stage_difficulties is not None:
        if (not isinstance(stage_difficulties, dict) or set(stage_difficulties) != set(selection(keys))
                or any(not isinstance(v, dict) or set(v) != {'find_it', 'fix_it'}
                       or any(type(d) is not int or not 1 <= d <= 6 for d in v.values())
                       for v in stage_difficulties.values())):
            raise ValidationError('Invalid Coding Challenge stage difficulties')
        spec['stage_difficulties'] = {k: dict(v) for k, v in stage_difficulties.items()}
    exercise = {'id': EXERCISE_ID, 'title': 'Coding Challenges — observation',
                'description': 'Ungraded runtime evidence; not an assignment',
                'collectors': [spec]}
    version = VERSION
    if evaluation_id is not None:
        identifier(evaluation_id)
        if (not isinstance(configuration_sha256, str) or len(configuration_sha256) != 64
                or any(c not in '0123456789abcdef' for c in configuration_sha256)
                or keys is None):
            raise ValidationError('Coding evaluation observation requires pinned criteria')
        version = EVALUATION_VERSION
        exercise.update(id=EVALUATION_EXERCISE_ID, evaluation_id=evaluation_id,
                        configuration_sha256=configuration_sha256)
        spec['service'] = 'juice-shop'
    elif configuration_sha256 is not None:
        raise ValidationError('Invalid diagnostic observation definition')
    body = {'lab_id': session.lab_id, 'lab_version': session.lab_version,
            'learning_version': version, 'exercises': [exercise]}
    return {**body, 'manifest_sha256': digest(body)}


def validate_attempt(session, attempt):
    kind = (attempt['exercise_id'], attempt['learning_version'])
    if kind not in ((EXERCISE_ID, VERSION), (EVALUATION_EXERCISE_ID, EVALUATION_VERSION)):
        raise ValidationError('Coding observation requires a generated observation attempt')
    exercise = attempt['exercise_definition']
    specs = exercise.get('collectors', [])
    if len(specs) != 1 or not isinstance(specs[0], dict):
        raise ValidationError('Invalid coding observation definition')
    options = {}
    if kind == (EVALUATION_EXERCISE_ID, EVALUATION_VERSION):
        options = {'evaluation_id': identifier(exercise.get('evaluation_id')),
                   'configuration_sha256': exercise.get('configuration_sha256'),
                   'stage_difficulties': specs[0].get('stage_difficulties')}
    expected = definition(session, specs[0].get('keys'), **options)
    if (exercise != expected['exercises'][0]
            or attempt['manifest_sha256'] != expected['manifest_sha256']):
        raise ValidationError('Invalid coding observation definition')
    return specs[0]


def normalize_runtime(raw, session, keys=None, stage_difficulties=None):
    """Whitelist metadata; never store raw catalogue, hints or solutions."""
    keys = selection(keys)
    if stage_difficulties is not None and (not isinstance(stage_difficulties, dict)
            or set(stage_difficulties) != set(keys or [])
            or any(not isinstance(v, dict) or set(v) != {'find_it', 'fix_it'}
                   or any(type(d) is not int or not 1 <= d <= 6 for d in v.values())
                   for v in stage_difficulties.values())):
        raise ValidationError('Invalid Coding Challenge stage difficulties')
    if not isinstance(raw, dict):
        raise ValidationError('Invalid coding observation runtime response')
    cid, iid = raw.get('container_id'), raw.get('image_id')
    if (not isinstance(cid, str) or not CONTAINER_ID.fullmatch(cid)
            or not isinstance(iid, str) or not IMAGE_ID.fullmatch(iid)):
        raise ValidationError('Coding observation requires a verified runtime identity')
    catalogue = normalize_catalogue(raw.get('version'), raw.get('classic'))
    classic = normalize_juice_shop(raw['classic'], {'id': COLLECTOR_ID, 'provider': 'juice-shop',
                                                    'service': 'juice-shop', 'port': 3000})
    classical = {c['key']: c['state'] for c in classic['challenges']}
    index = {c['id']: c for c in catalogue['items']}
    version = catalogue['application_version']
    mapping = MAPPINGS.get(version, {})
    rows = []
    for key in sorted(index) if keys is None else keys:
        item = index.get(key)
        if item is None:
            item = {'id': key, 'title': None, 'category': None, 'classic_challenge_key': key,
                    'classic_difficulty': None, 'availability': 'missing', 'raw_coding_status': None}
        classic_state = classical.get(key, 'missing')
        code = item['raw_coding_status']
        availability = item['availability']
        if availability in ('disabled', 'missing', 'unknown'):
            states = (availability, availability)
        else:
            states = mapping.get(code, ('unknown', 'unknown'))
        # Classic completion is recorded separately. Actual configuration
        # of the default prerequisite has not been observed.
        prerequisite = {'solved': 'satisfied', 'unsolved': 'not_satisfied'}.get(classic_state, 'unknown')
        rows.append({**item, 'classic_state': classic_state,
                     'default_classic_prerequisite': prerequisite,
                     'stages': [{'id': stage, 'difficulty': stage_difficulties.get(key, {}).get(stage) if stage_difficulties else None, 'state': state,
                                 'reason': 'find_it_not_completed_under_reference_policy'
                                 if state == 'blocked' else None}
                                for stage, state in zip(('find_it', 'fix_it'), states)]})
    counts = {stage: {state: sum(r['stages'][i]['state'] == state for r in rows)
                      for state in STATES}
              for i, stage in enumerate(('find_it', 'fix_it'))}
    return {'schema_version': 1, 'provider': PROVIDER, 'trust': 'unverified_runtime',
            'assessment_available': False, 'session_id': session.id, 'group_id': session.group_id,
            'participant_id': session.participant_id, 'lab_id': session.lab_id,
            'lab_version': session.lab_version, 'container_id': cid, 'image_id': iid,
            'observed_at': datetime.now(timezone.utc).isoformat(), 'application_version': version,
            'stage_status_source': 'upstream_reference_mapping_pending_ui_validation' if mapping else 'unmapped_version',
            'coding_enabled': 'unknown', 'classic_prerequisite_configuration': 'unverified',
            'selection': keys, 'summary': {'requested_count': len(rows),
                                           'catalogue_count': len(index), **counts}, 'items': rows}


def capture(runtime, session, spec, staging):
    from .collectors import Capture
    document = normalize_runtime(runtime.juice_coding_catalogue(session), session, spec['keys'],
                                spec.get('stage_difficulties'))
    encoded = canonical_json(document).encode('utf-8')
    if len(encoded) > MAX_BYTES:
        raise ValidationError('Normalized coding observation exceeds 1 MiB')
    path = Path(staging) / FILENAME
    path.write_bytes(encoded)
    return Capture([path], {k: document[k] for k in (
        'provider', 'summary', 'application_version', 'container_id', 'image_id',
        'observed_at', 'stage_status_source', 'selection')})
