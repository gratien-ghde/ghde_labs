"""Runtime-neutral progress providers. Observations are not assessments/grades.

Adapters define the endpoint and allowed output fields. Only configured, declared
session endpoints are contacted by the existing bounded HTTP collector.
"""
import json
import re
from pathlib import Path

from ..validation import ValidationError, unique_pairs
from .manifest import canonical_json

PROVIDER = 'juice-shop'
MAX_CHALLENGES = 500
MAX_BYTES = 1024 * 1024
KEY = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}')


def transport_spec(spec):
    """Fixed read-only provider route, never a participant-supplied URL."""
    if spec.get('provider') not in (PROVIDER,'webgoat'):
        raise ValidationError('Unsupported progress provider')
    if not isinstance(spec.get('service'), str) or type(spec.get('port')) is not int:
        raise ValidationError('Invalid progress endpoint')
    if any(k in spec for k in ('path', 'format', 'argv', 'user')):
        raise ValidationError('Progress provider defines its own read-only transport')
    selection = spec.get('challenges')
    if 'challenges' in spec and (not isinstance(selection, list) or not 1 <= len(selection) <= MAX_CHALLENGES
                                 or any(not isinstance(k, str) or not KEY.fullmatch(k) for k in selection)
                                 or len(set(selection)) != len(selection)):
        raise ValidationError('Select unique challenge keys, or omit challenges for catalogue discovery')
    if spec['provider']=='webgoat':
        if (spec['service'],spec['port'])!=('webgoat',8080):
            raise ValidationError('WebGoat progress requires the declared WebGoat endpoint')
        return {'id':spec['id'],'type':'webgoat','service':'webgoat','port':8080,'path':'/WebGoat/service/lessonmenu.mvc','format':'json',
                'timeout_seconds':spec.get('timeout_seconds',90),**{k:spec[k] for k in ('challenges','webgoat_user') if k in spec}}
    return {'id': spec['id'], 'type': 'api', 'service': spec['service'],
            'port': spec['port'], 'path': '/api/Challenges', 'format': 'json',
            'timeout_seconds': spec.get('timeout_seconds', 30)}


def _text(value, label, maximum):
    if (not isinstance(value, str) or not value.strip() or len(value) > maximum
            or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValidationError('Invalid Juice Shop '+label)
    return value


def _disabled(value):
    """Normalize documented environment metadata; unknown encoding is explicit."""
    if value is None or value == '':
        return 'not_reported'
    if isinstance(value, str):
        if len(value) > 1024:
            raise ValidationError('Invalid Juice Shop disabledEnv')
        # Versions have represented the configured environment list as a
        # serialized string, or returned it as an actual list.
        if value.lstrip().startswith('['):
            try:
                value = json.loads(value)
            except ValueError:
                return 'unknown'
        else:
            value = re.split(r'[,;\s]+', value.strip())
    if not isinstance(value, list) or len(value) > 32 or any(not isinstance(v, str) or len(v)>100 for v in value):
        return 'unknown'
    return 'docker_disabled' if any(v.strip().casefold() == 'docker' for v in value) else 'not_reported_disabled'


def normalize_juice_shop(document, spec):
    """Whitelist fields from the API; do not retain descriptions, hints, flags or solutions."""
    transport_spec(spec)
    if (not isinstance(document, dict) or document.get('status') != 'success'
            or not isinstance(document.get('data'), list)
            or not 1 <= len(document['data']) <= MAX_CHALLENGES):
        raise ValidationError('Unexpected Juice Shop Challenges response (expected success/data list)')
    rows = {}
    for item in document['data']:
        if not isinstance(item, dict):
            raise ValidationError('Invalid Juice Shop challenge record')
        key = item.get('key')
        if not isinstance(key, str) or not KEY.fullmatch(key) or key in rows:
            raise ValidationError('Invalid or duplicate Juice Shop challenge key')
        solved = item.get('solved')
        difficulty = item.get('difficulty')
        if type(solved) is not bool or type(difficulty) is not int or not 1 <= difficulty <= 6:
            raise ValidationError('Invalid Juice Shop challenge state or difficulty')
        availability = _disabled(item.get('disabledEnv'))
        state = ('disabled' if availability == 'docker_disabled' else
                 'unknown' if availability == 'unknown' else 'solved' if solved else 'unsolved')
        rows[key] = {'key': key, 'name': _text(item.get('name'), 'name', 200),
                     'category': _text(item.get('category'), 'category', 120),
                     'difficulty': difficulty, 'state': state}
    keys = spec.get('challenges')
    mode = 'selected' if keys is not None else 'catalogue'
    if keys is None:
        keys = sorted(rows)
    challenges = [rows.get(k, {'key': k, 'name': k, 'category': None,
                              'difficulty': None, 'state': 'missing'}) for k in keys]
    events = {state: sum(c['state'] == state for c in challenges)
              for state in ('solved', 'unsolved', 'missing', 'disabled', 'unknown')}
    summary = {'mode': mode, 'catalogue_count': len(rows), 'requested_count': len(keys),
               'available_count': events['solved'] + events['unsolved'], **events}
    return {'schema_version': 1, 'provider': PROVIDER, 'trust': 'unverified_runtime',
            'summary': summary, 'challenges': challenges}


def normalize_capture(captured, spec, staging):
    from .collectors import Capture
    if len(captured.files) != 1:
        raise ValidationError('Progress provider requires one HTTP JSON response')
    source = captured.files[0]
    if not source.is_file() or source.stat().st_size > MAX_BYTES:
        raise ValidationError('Invalid progress response size')
    try:
        doc = json.loads(source.read_bytes(), object_pairs_hook=unique_pairs)
        if spec['provider']=='webgoat':
            if not isinstance(doc,dict) or doc.get('provider')!='webgoat' or doc.get('schema_version')!=1 or not isinstance(doc.get('challenges'),list) or not isinstance(doc.get('summary'),dict):
                raise ValidationError('Invalid normalized WebGoat evidence')
            normalized=doc
        else:
            normalized = normalize_juice_shop(doc, spec)
        encoded = canonical_json(normalized).encode('utf-8')
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ValidationError('Invalid Juice Shop progress response: ' + str(exc)[:300]) from exc
    if len(encoded) > MAX_BYTES:
        raise ValidationError('Normalized challenge catalogue exceeds 1 MiB')
    dest = Path(staging) / (spec['provider']+'-progress.json')
    dest.write_bytes(encoded)
    return Capture([dest], {**captured.metadata, 'type': 'progress',
                           'provider': normalized['provider'], 'progress': normalized['summary']})
