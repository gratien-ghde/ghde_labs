"""Optional administrator-authored learning manifests, independent of lab runtime."""
import hashlib
import json
import re
from pathlib import Path, PurePosixPath

import yaml

from ..validation import CatalogManager, ValidationError, validate


class UniqueYamlLoader(yaml.SafeLoader):
    pass


def _mapping(loader, node):
    loader.flatten_mapping(node)
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if not isinstance(key, str) or key in result:
            raise ValidationError('Learning YAML requires unique string mapping keys')
        result[key] = loader.construct_object(value_node)
    return result


UniqueYamlLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def canonical_json(data):
    try:
        return json.dumps(data, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)
    except (ValueError, TypeError, RecursionError) as exc:
        raise ValidationError('Data must be finite JSON-compatible values') from exc


def retired_collector(spec):
    """Retain WebGoat manifests and pinned attempts, but prohibit new progress capture."""
    return spec.get('type') == 'progress' and spec.get('provider') == 'webgoat'


class LearningCatalog:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()

    def get(self, lab_id: str) -> dict:
        lab = CatalogManager(self.root).list().get(lab_id)
        if lab is None:
            raise ValidationError(f'Unknown lab: {lab_id}')
        path = self.root / 'labs' / lab.id / 'learning.yaml'
        if not path.is_file():
            raise ValidationError(f'No learning.yaml defined for {lab_id}')
        if not path.resolve().is_relative_to((self.root / 'labs' / lab.id).resolve()):
            raise ValidationError('Learning manifest must be inside its lab directory')
        if path.stat().st_size > 1024 * 1024:
            raise ValidationError('Learning manifest exceeds 1 MiB')
        try:
            data = yaml.load(path.read_text(encoding='utf-8-sig'), Loader=UniqueYamlLoader)
        except yaml.YAMLError as exc:
            raise ValidationError('Invalid learning YAML: ' + str(exc)) from exc
        validate(data, self.root / 'schemas/learning.schema.json')
        if (data['lab_id'], data['lab_version']) != (lab.id, lab.version):
            raise ValidationError('Learning manifest lab ID/version must match lab.yaml')
        seen = set()
        for exercise in data['exercises']:
            if exercise['id'] == 'GHDE-SYSTEM-WORKSPACE-SNAPSHOT':
                raise ValidationError('Reserved system workspace snapshot ID')
            if exercise['id'] in ('GHDE-SYSTEM-CODING-OBSERVATION', 'GHDE-SYSTEM-CODING-EVALUATION'):
                raise ValidationError('Reserved system coding observation ID')
            if exercise['id'] in seen:
                raise ValidationError(f'Duplicate exercise: {exercise["id"]}')
            seen.add(exercise['id'])
            collector_ids = set()
            if sum(c['type']=='progress' for c in exercise.get('collectors', [])) > 1:
                raise ValidationError('Only one progress provider per exercise in this sprint')
            for collector in exercise.get('collectors', []):
                if collector['id'] in collector_ids:
                    raise ValidationError(f'Duplicate collector: {collector["id"]}')
                collector_ids.add(collector['id'])
                if collector['type'] == 'progress':
                    from .progress import transport_spec
                    transport_spec(collector)
                    if not any(a.service == collector['service'] and a.port == collector['port'] for a in lab.access):
                        raise ValidationError('Progress collector must use a declared lab endpoint')
                if collector['type'] == 'api':
                    # No host, URL scheme, query, redirects or user-controlled target.
                    if not re.fullmatch(r'/[A-Za-z0-9_./~-]*', collector['path']) or collector['path'].startswith('//') or any(x in ('.','..') for x in collector['path'].split('/')):
                        raise ValidationError('API collector requires a simple absolute HTTP path')
                    if not any(a.service == collector['service'] and a.port == collector['port'] for a in lab.access):
                        raise ValidationError('API collector must use a declared lab endpoint')
                if collector['type'] in ('command', 'test'):
                    if any('\x00' in arg for arg in collector['argv']):
                        raise ValidationError('Invalid command argument')
                if collector['type'] in ('file', 'directory'):
                    value = collector['path']
                    p = PurePosixPath(value)
                    if (not p.is_absolute() or value.startswith('//') or p == PurePosixPath('/')
                            or '..' in p.parts or '\\' in value or any(ord(c) < 32 for c in value)):
                        raise ValidationError('Collector path must be a non-root absolute POSIX path without traversal')
        encoded = canonical_json(data).encode('utf-8')
        # Keep the canonical source digest unchanged for existing Juice Shop results.
        # Only expose currently supported collectors to new attempts and dashboard.
        exercises = []
        for exercise in data['exercises']:
            collectors = exercise.get('collectors', [])
            if any(retired_collector(c) for c in collectors):
                active = [c for c in collectors if not retired_collector(c)]
                if not active:
                    continue
                exercise = {**exercise, 'collectors': active}
            exercises.append(exercise)
        return {**data, 'exercises': exercises, 'manifest_sha256': hashlib.sha256(encoded).hexdigest()}
