"""Local, deployment-specific operator review. Not a participant setting."""
import json
from pathlib import Path
from .coding_observation import MAPPINGS
from .juice_shop_coding import IMAGE_ID
from ..validation import ValidationError

REVIEW_FILE = 'coding-mapping-review.local.json'

def load_review(root):
    path=Path(root)/'config'/REVIEW_FILE
    if not path.is_file():
        return None
    try:
        with path.open('rb') as f:
            data=json.loads(f.read(16385))
        return validated_review(data)
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return None

def validated_review(data):
    try:
        version=data['application_version']
        mapping=MAPPINGS[version]
        if (type(data['schema_version']) is not int or data['schema_version']!=1 or not IMAGE_ID.fullmatch(data['image_id'])
                or data['coding_enabled'] is not True
                or data['classic_prerequisite'] not in ('required','not_required')
                or data['reviewed_cases']!={str(k):list(v) for k,v in mapping.items()}):
            return None
        return {k:data[k] for k in ('schema_version','application_version','image_id','coding_enabled','classic_prerequisite','reviewed_cases')}
    except (ValueError,KeyError,TypeError,AttributeError):
        return None


def verify_observation(review, document, config):
    """Fail closed on unreviewed image/version, inconsistent or unknown states."""
    if any(document.get(k)!=review[k] for k in ('application_version','image_id')):
        raise ValidationError('Coding runtime image/version differs from the reviewed deployment')
    defaults=config['default_difficulties']
    assigned={r['id']:r for r in config['challenges']}
    for row in document['items']:
        stage_states=[s['state'] for s in row['stages']]
        if row['availability']=='listed':
            code=row['raw_coding_status']
            if type(code) is not int or review['reviewed_cases'].get(str(code))!=stage_states:
                raise ValidationError('Coding runtime status has not been reviewed')
            if (review['classic_prerequisite']=='required' and code>0
                    and row['classic_state']!='solved'):
                raise ValidationError('Coding state contradicts the reviewed classic prerequisite')
        elif row['availability'] not in ('disabled','missing','unknown') or stage_states!=[row['availability']]*2:
            raise ValidationError('Invalid Coding availability')
        for stage in row['stages']:
            k=stage['id']
            if stage['difficulty']!=assigned[row['id']].get(k+'_difficulty',defaults[k]):
                raise ValidationError('Coding stage difficulty differs from pinned configuration')
