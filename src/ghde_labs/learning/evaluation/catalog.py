"""Validated, optional per-lab evaluation manifests. No scripts or dynamic imports."""
from pathlib import Path
import yaml

from ...validation import CatalogManager, ValidationError
from ..manifest import UniqueYamlLoader
from .models import exact, identifier, digest
from .registry import adapter


class EvaluationCatalog:
    def __init__(self, root):
        self.root=Path(root).resolve()

    def get(self, lab_id):
        lab=CatalogManager(self.root).list().get(lab_id)
        if lab is None:
            raise ValidationError('Unknown lab')
        directory=self.root/'labs'/lab.id
        path=directory/'evaluation.yaml'
        if not path.exists():
            return None
        if not path.is_file() or not path.resolve().is_relative_to(directory.resolve()) or path.stat().st_size>65536:
            raise ValidationError('Invalid evaluation manifest path or size')
        try:
            document=yaml.load(path.read_text(encoding='utf-8-sig'),Loader=UniqueYamlLoader)
        except (yaml.YAMLError,UnicodeError,RecursionError) as exc:
            raise ValidationError('Invalid evaluation YAML') from exc
        exact(document,('schema_version','lab_id','lab_version','evaluation'))
        if type(document['schema_version']) is not int or document['schema_version']!=1:
            raise ValidationError('Unsupported evaluation manifest version')
        if (document['lab_id'],document['lab_version'])!=(lab.id,lab.version):
            raise ValidationError('Evaluation lab/version must match lab.yaml')
        config=document['evaluation']
        exact(config,('id','title','evaluator','exercise_id','collector_id','objectives','scoring','passing_threshold','publication'))
        for key in ('id','exercise_id','collector_id','evaluator','objectives'):
            identifier(config[key])
        if not isinstance(config['title'],str) or not 1<=len(config['title'].strip())<=200:
            raise ValidationError('Invalid evaluation title')
        if config['publication']!={'mode':'manual'}:
            raise ValidationError('Only explicit manual publication is implemented')
        document['evaluation']=adapter(config['evaluator']).validate(config)
        return {**document,'manifest_sha256':digest(document)}
