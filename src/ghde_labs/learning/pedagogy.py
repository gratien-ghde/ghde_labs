"""Declarative learning activities; no execution, scoring, or file access."""
from pathlib import Path, PurePosixPath
import json
import yaml

from ..validation import CatalogManager, ValidationError, validate
from .manifest import UniqueYamlLoader
from .evaluation.catalog import EvaluationCatalog
from .evaluation.models import digest

MAX_BYTES = 128 * 1024


def portable_reference(value):
    """Logical relative file reference, never resolved against a client path."""
    if (not isinstance(value, str) or not value or len(value) > 256
            or value.startswith('/') or '\\' in value or ':' in value
            or any(ord(c) < 32 or ord(c) == 127 for c in value)
            or any(not part or part in ('.', '..') or part.endswith((' ', '.'))
                   for part in value.split('/')) or PurePosixPath(value).is_absolute()):
        raise ValidationError('Invalid relative file reference')
    if any(part.startswith('.') for part in value.split('/')):
        raise ValidationError('Hidden paths are not activity references')
    return value


def bounded(data):
    try:
        size = len(json.dumps(data, ensure_ascii=False, allow_nan=False).encode('utf-8'))
    except (ValueError, TypeError, RecursionError, UnicodeError) as exc:
        raise ValidationError('Invalid activity content') from exc
    if size > MAX_BYTES:
        raise ValidationError('Activity content exceeds 128 KiB')


class PedagogyCatalog:
    def __init__(self, root):
        self.root = Path(root).resolve()

    def context(self, lab_id):
        lab = CatalogManager(self.root).list().get(lab_id)
        if lab is None:
            raise ValidationError('Unknown lab')
        definitions, _ = EvaluationCatalog(self.root).definitions(lab_id)
        return lab, definitions

    def get(self, lab_id):
        lab = CatalogManager(self.root).list().get(lab_id)
        if lab is None:
            raise ValidationError('Unknown lab')
        directory = self.root / 'labs' / lab.id
        path = directory / 'pedagogy.yaml'
        if not path.exists():
            return None
        if (not directory.resolve().is_relative_to(self.root / 'labs')
                or not path.is_file() or not path.resolve().is_relative_to(directory.resolve())
                or path.stat().st_size > MAX_BYTES):
            raise ValidationError('Invalid pedagogy manifest path or size')
        try:
            raw = path.read_text(encoding='utf-8-sig')
            if any(isinstance(event, yaml.AliasEvent) for event in yaml.parse(raw, Loader=yaml.SafeLoader)):
                raise ValidationError('YAML aliases are not supported in pedagogy manifests')
            data = yaml.load(raw, Loader=UniqueYamlLoader)
            bounded(data)
        except (yaml.YAMLError, UnicodeError, RecursionError) as exc:
            raise ValidationError('Invalid pedagogy YAML') from exc
        validate(data, self.root / 'schemas/pedagogy.schema.json')
        if (data['lab_id'], data['lab_version']) != (lab.id, lab.version):
            raise ValidationError('Pedagogy lab/version must match lab.yaml')
        definitions, _ = EvaluationCatalog(self.root).definitions(lab_id)
        self.check_activities(data['activities'], lab, definitions)
        return {**data, 'manifest_sha256': digest(data)}

    def check_activities(self, activities, lab, definitions, expected_ids=None):
        bounded(activities)
        # Reuse the exact manifest schema for session overrides.
        validate({'schema_version': 1, 'lab_id': lab.id, 'lab_version': lab.version,
                  'pedagogy_version': 'override', 'activities': activities},
                 self.root / 'schemas/pedagogy.schema.json')
        ids = [a['id'] for a in activities]
        if len(ids) != len(set(ids)):
            raise ValidationError('Duplicate activity ID')
        if expected_ids is not None and set(ids) != set(expected_ids):
            raise ValidationError('Activities must retain catalogue IDs; disable rather than remove')
        services = {a.service for a in lab.access}
        eval_ids = {d['evaluation']['id'] for d in definitions}
        for a in activities:
            if not set(a['applications']) <= services:
                raise ValidationError('Unknown application reference')
            if a.get('requires_assigned_evaluation') and not a['evaluations']:
                raise ValidationError('Conditional activity requires an evaluation reference')
            if not set(a['evaluations']) <= eval_ids:
                raise ValidationError('Unknown evaluation reference')
            deliverable_ids = [d['id'] for d in a['deliverables']]
            if len(deliverable_ids) != len(set(deliverable_ids)):
                raise ValidationError('Duplicate deliverable ID')
            for r in a['resources']:
                portable_reference(r['path'])
            for d in a['deliverables']:
                from .deliverables import path_reference
                path_reference(d['path'])
        from .deliverables import targets_from_activities
        for eid in eval_ids:
            targets_from_activities(activities,eid)
        return activities
