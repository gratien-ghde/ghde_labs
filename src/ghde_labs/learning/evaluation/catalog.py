"""Validated, declarative evaluator instances. V1 manifests remain compatible."""
from pathlib import Path
import yaml

from ...validation import CatalogManager, ValidationError
from ..manifest import UniqueYamlLoader
from .models import exact, identifier, digest
from .registry import adapter


class EvaluationCatalog:
    def __init__(self, root):
        self.root=Path(root).resolve()

    def definitions(self, lab_id):
        lab=CatalogManager(self.root).list().get(lab_id)
        if lab is None:
            raise ValidationError('Unknown lab')
        directory=self.root/'labs'/lab.id
        path=directory/'evaluation.yaml'
        if not path.exists():
            return [], []
        if not path.is_file() or not path.resolve().is_relative_to(directory.resolve()) or path.stat().st_size>65536:
            raise ValidationError('Invalid evaluation manifest path or size')
        try:
            document=yaml.load(path.read_text(encoding='utf-8-sig'),Loader=UniqueYamlLoader)
        except (yaml.YAMLError,UnicodeError,RecursionError) as exc:
            raise ValidationError('Invalid evaluation YAML') from exc
        if not isinstance(document,dict) or type(document.get('schema_version')) is not int:
            raise ValidationError('Invalid evaluation manifest')
        version=document['schema_version']
        if version==1:
            exact(document,('schema_version','lab_id','lab_version','evaluation'))
            configs=[document['evaluation']]
            defaults=None
        elif version==2:
            exact(document,('schema_version','lab_id','lab_version','evaluations','default_evaluation_ids'))
            configs=document['evaluations'];defaults=document['default_evaluation_ids']
            if not isinstance(configs,list) or not 1<=len(configs)<=20:
                raise ValidationError('Declare 1–20 evaluator instances')
            if not isinstance(defaults,list) or len(defaults)>20:
                raise ValidationError('Invalid default evaluation selection')
            defaults=[identifier(eid) for eid in defaults]
            if len(set(defaults))!=len(defaults):raise ValidationError('Duplicate default evaluation ID')
        else:
            raise ValidationError('Unsupported evaluation manifest version')
        if (document['lab_id'],document['lab_version'])!=(lab.id,lab.version):
            raise ValidationError('Evaluation lab/version must match lab.yaml')
        manifests=[];seen=set()
        for config in configs:
            if isinstance(config,dict) and config.get('evaluator')=='manual_rubric':
                exact(config,('id','title','evaluator','criteria','passing_threshold','publication'))
                keys=('id','evaluator')
            elif isinstance(config,dict) and config.get('evaluator')=='juice_shop_coding':
                fields=('id','title','evaluator','exercise_id','collector_id','objectives','challenges','scoring','passing_threshold','publication')
                exact(config, fields + (('default_difficulties',) if 'default_difficulties' in config else ()))
                keys=('id','exercise_id','collector_id','evaluator','objectives')
            else:
                exact(config,('id','title','evaluator','exercise_id','collector_id','objectives','scoring','passing_threshold','publication'))
                keys=('id','exercise_id','collector_id','evaluator','objectives')
            for key in keys:identifier(config[key])
            if config['id'] in seen:raise ValidationError('Duplicate evaluation ID')
            seen.add(config['id'])
            if not isinstance(config['title'],str) or not 1<=len(config['title'].strip())<=200:
                raise ValidationError('Invalid evaluation title')
            if config['publication']!={'mode':'manual'}:
                raise ValidationError('Only explicit manual publication is implemented')
            cfg=adapter(config['evaluator']).validate(config)
            # Each instance hashes its original V1 projection. Adding/removing
            # another evaluator never invalidates existing rules or results.
            manifest={'schema_version':1,'lab_id':lab.id,'lab_version':lab.version,'evaluation':cfg}
            manifests.append({**manifest,'manifest_sha256':digest(manifest)})
        if defaults is None:defaults=[manifests[0]['evaluation']['id']]
        if not set(defaults)<=seen:raise ValidationError('Unknown default evaluation ID')
        if any(m['evaluation']['id'] in defaults and getattr(adapter(m['evaluation']['evaluator']),'preview_only',False)
               for m in manifests):
            raise ValidationError('Preview evaluators cannot be default enabled')
        return [{**m,'default_enabled':m['evaluation']['id'] in defaults,
                 'legacy_primary':i==0} for i,m in enumerate(manifests)],defaults

    def get(self,lab_id,evaluation_id=None):
        manifests,_=self.definitions(lab_id)
        if evaluation_id is None:return manifests[0] if manifests else None
        identifier(evaluation_id)
        for manifest in manifests:
            if manifest['evaluation']['id']==evaluation_id:return manifest
        raise ValidationError('Unknown evaluation ID for this lab')
