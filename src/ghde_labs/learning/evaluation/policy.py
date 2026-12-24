"""Declarative workflow intent, independent of scoring and collector dispatch.

05.4.2 records preferences only. No policy can grant a participant permission
to invoke the evaluation engine, publish a result, or execute a collector.
"""
from pathlib import Path
import yaml

from ...validation import ValidationError, validate
from ..manifest import UniqueYamlLoader
from .models import digest, exact, identifier
from .registry import adapter

DEFAULT = {'mode':'manual','partial_publication':'trainer',
           'final_validation':'trainer','final_publication':'trainer'}
# Opt-in by installed evaluator capability, not by YAML or client input.
# This qualifies a *scoring workflow* for a future self-service integration.
def supports_automatic(kind):
    return getattr(adapter(kind), 'supports_automatic_policy', False) is True


def check_policy(value, kind):
    exact(value,tuple(DEFAULT))
    permitted = {
        'mode': ('manual','automatic'),
        'partial_publication': ('trainer','automatic'),
        'final_validation': ('trainer','automatic'),
        'final_publication': ('trainer','participant_confirmation'),
    }
    for key, choices in permitted.items():
        if not isinstance(value[key],str) or value[key] not in choices:
            raise ValidationError('Invalid workflow policy field: '+key)
    if value['mode']=='manual':
        if value!=DEFAULT:
            raise ValidationError('Manual workflow requires trainer validation and publication')
    elif not supports_automatic(kind):
        raise ValidationError('This evaluator requires a trainer-led workflow')
    if value['final_publication']=='participant_confirmation' and value['final_validation']!='automatic':
        raise ValidationError('Participant final confirmation requires automatic validation')
    return dict(value)


class PolicyCatalog:
    def __init__(self,root):
        self.root=Path(root).resolve()

    def load(self,lab_id,lab_version,definitions):
        # IDs come from the validated evaluation catalogue, never a client path.
        identifier(lab_id)
        directory=self.root/'labs'/lab_id
        path=directory/'evaluation-policy.yaml'
        mapping={m['evaluation']['id']:m['evaluation']['evaluator'] for m in definitions}
        document={'schema_version':1,'lab_id':lab_id,'lab_version':lab_version,
                  'policy_version':'builtin-1','policies':{}}
        source='builtin'
        if path.exists() or path.is_symlink():
            if (not directory.resolve().is_relative_to(self.root/'labs') or
                    not path.is_file() or not path.resolve().is_relative_to(directory.resolve()) or
                    path.stat().st_size>32768):
                raise ValidationError('Invalid evaluation policy manifest path or size')
            try:
                raw=path.read_text(encoding='utf-8-sig')
                if any(isinstance(event,yaml.AliasEvent) for event in yaml.parse(raw,Loader=yaml.SafeLoader)):
                    raise ValidationError('YAML aliases are not supported in evaluation policy manifests')
                document=yaml.load(raw,Loader=UniqueYamlLoader)
            except (yaml.YAMLError,UnicodeError,RecursionError) as exc:
                raise ValidationError('Invalid evaluation policy YAML') from exc
            validate(document,self.root/'schemas/evaluation-policy.schema.json')
            if (document['lab_id'],document['lab_version'])!=(lab_id,lab_version):
                raise ValidationError('Evaluation policy lab/version must match lab.yaml')
            source='yaml'
        if not set(document['policies'])<=set(mapping):
            raise ValidationError('Unknown evaluator ID in policy manifest')
        policies={eid:check_policy(document['policies'].get(eid,DEFAULT),kind)
                  for eid,kind in mapping.items()}
        return {'policy_version':document['policy_version'],'manifest_sha256':digest(document),
                'source':source,'policies':policies}
