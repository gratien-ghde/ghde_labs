"""Coding Challenges catalogue discovery, not a progress or scoring provider.

The sources are a version document and the public challenge metadata catalogue.
No source code, answers, or scoring operations.
"""
import re

from ..validation import ValidationError
from .progress import normalize_juice_shop, transport_spec

PROVIDER = 'juice-shop-coding'
VERSION = re.compile(r'[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}(?:[-+][A-Za-z0-9.-]{1,64})?')
IMAGE_ID = re.compile(r'sha256:[a-f0-9]{64}')
CONTAINER_ID = re.compile(r'[a-f0-9]{64}')


def discovery_specs():
    """Return fresh, fixed GET specs; reuse the existing classic transport."""
    classic = transport_spec({'id': 'coding-discovery-classic', 'type': 'progress',
                              'provider': 'juice-shop', 'service': 'juice-shop', 'port': 3000})
    common = {'type': 'api', 'service': classic['service'], 'port': classic['port'],
              'format': 'json', 'timeout_seconds': 10}
    return {
        'version': {**common, 'id': 'coding-discovery-version',
                    'path': '/rest/admin/application-version'},
        'classic': {**classic, 'timeout_seconds': 10},
    }


def normalize_catalogue(version_document, classic_document):
    """Discover coding catalogue metadata; keep status codes opaque until validated."""
    version = version_document.get('version') if isinstance(version_document, dict) else None
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValidationError('Unsupported Juice Shop application version response')
    classic = normalize_juice_shop(classic_document, {
        'id': 'coding-discovery-classic', 'provider': 'juice-shop',
        'service': 'juice-shop', 'port': 3000,
    })
    rows = {row['key']: row for row in classic['challenges']}
    # The live 20.2.0 catalogue exposes an explicit boolean. Do not guess
    # from tags, difficulty, title, or the classic challenge completion.
    selected = {}
    for raw in classic_document['data']:
        present = raw.get('hasCodingChallenge')
        if type(present) is not bool:
            raise ValidationError('Unsupported Juice Shop coding catalogue: missing or invalid hasCodingChallenge')
        if present:
            status = raw.get('codingChallengeStatus')
            # Status is diagnostic metadata only; do not assign meaning to
            # any code until the UI and the deployed version are validated.
            selected[raw['key']] = status if type(status) is int and 0 <= status <= 2147483647 else None

    items = []
    for key, raw_status in sorted(selected.items()):
        row = rows[key]
        availability = {'disabled': 'disabled', 'unknown': 'unknown'}.get(row['state'], 'listed')
        items.append({
            'id': key, 'title': row['name'], 'category': row['category'],
            'classic_challenge_key': key, 'classic_difficulty': row['difficulty'],
            'availability': availability,
            'raw_coding_status': raw_status,
            'stages': [
                {'id': 'find_it', 'difficulty': None},
                {'id': 'fix_it', 'difficulty': None},
            ],
        })
    return {
        'provider': PROVIDER, 'schema_version': 2, 'application_version': version,
        'catalogue_source': 'challenge_metadata_hasCodingChallenge',
        'compatibility': 'observed_schema_20_2_0' if version == '20.2.0' else 'structural_only',
        'catalogue_status': 'catalogue_readable' if items else 'empty_catalogue',
        # The flag identifies coding content, not current configuration or validated phases.
        'coding_enabled': 'unknown',
        'stage_status_source': 'unverified',
        'raw_status_field': 'codingChallengeStatus',
        'assessment_available': False,
        'prerequisite_policy': 'classic_challenge_solved_by_default_unverified',
        'trust': 'unverified_runtime',
        'summary': {'classic_count': len(rows), 'coding_count': len(items),
                    'raw_status_readable': sum(r['raw_coding_status'] is not None for r in items),
                    'raw_status_unknown': sum(r['raw_coding_status'] is None for r in items),
                    **{state: sum(r['availability'] == state for r in items)
                       for state in ('listed', 'disabled', 'unknown')}},
        'items': items,
    }
