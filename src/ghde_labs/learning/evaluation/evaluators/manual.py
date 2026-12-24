"""Instructor-entered rubric; no execution or automatic analysis of artifacts."""
from decimal import Decimal
from ..workspace import WorkspaceCapabilities
from ..models import EvaluationResult, exact, identifier, threshold
from ....validation import ValidationError


class ManualRubricEvaluator:
    version = '1'
    allows_interim_publication = True
    workspace = WorkspaceCapabilities('manual','manual_rubric','rubric',None,'deliverables','zip')

    def describe_content(self, db, config, plan):
        return {'mode':'selected','source':'effective_rubric','complete':True,
                'items':[{'id':c['id'],'title':c['title'],'description':c['description'],
                          'max_points':c['max_points']} for c in config['criteria']]}

    def collection_plan(self, engine, db, row, context):
        from ....application.pedagogy import PedagogyService
        return PedagogyService(engine.learning).deliverables_for_evaluation(
            db,row['id'],context['rule']['configuration']['id'])

    def collection_available(self, row, plan):
        return row['state']=='RUNNING' and bool(plan['targets'])

    def last_observation(self, engine, row, config, context, plan):
        from ..observations import deliverable_observation
        return deliverable_observation(engine.learning,row,config,plan)

    def collect_data(self, engine, row, context, plan):
        return engine.capture_deliverables(row,context,plan)


    def validate(self, config):
        return {**config, **self.settings({k:config[k] for k in ('criteria','passing_threshold')})}

    def settings(self, settings):
        exact(settings, ('criteria','passing_threshold','title') if isinstance(settings,dict) and 'title' in settings else ('criteria','passing_threshold'))
        custom={}
        if 'title' in settings:
            title=settings['title']
            if not isinstance(title,str) or not 1<=len(title.strip())<=200 or len(title)>200:
                raise ValidationError('Evaluation title must contain 1–200 characters')
            custom['title']=title.strip()
        criteria=settings['criteria']
        if not isinstance(criteria,list) or not 1<=len(criteria)<=50:
            raise ValidationError('Rubric must contain 1–50 criteria')
        seen=set(); result=[]
        for c in criteria:
            if not isinstance(c,dict):raise ValidationError('Invalid rubric criterion')
            c={'description':'',**c}
            exact(c, ('id','title','description','max_points'))
            key=identifier(c['id'])
            if key in seen:raise ValidationError('Duplicate rubric criterion')
            seen.add(key)
            if not isinstance(c['title'],str) or not 1<=len(c['title'].strip())<=200:
                raise ValidationError('Criterion title must contain 1–200 characters')
            if not isinstance(c['description'],str) or len(c['description'])>2000:
                raise ValidationError('Criterion description must contain at most 2000 characters')
            if type(c['max_points']) is not int or not 1<=c['max_points']<=1000:
                raise ValidationError('Criterion maximum must be an integer from 1 to 1000')
            result.append(c)
        return {'criteria':result,'passing_threshold':threshold(settings['passing_threshold']),**custom}

    def plan(self, learning, db, row, config, definition=None):
        return {'mode':'instructor_led','kind':'manual_rubric'}

    def observe(self, learning, attempt, collector_id):
        raise ValidationError('Manual evaluation does not collect observations')

    def evaluate(self, config, plan, observation):
        if not isinstance(observation,list) or len(observation)!=len(config['criteria']):
            raise ValidationError('Submit every rubric criterion exactly once')
        entries={}
        for item in observation:
            exact(item, ('id','points','comment','artifact_ids'))
            key=identifier(item['id'])
            if key in entries:raise ValidationError('Duplicate scored criterion')
            entries[key]=item
        earned=Decimal(0); maximum=0; criteria=[]; incomplete=False
        for c in config['criteria']:
            if c['id'] not in entries:raise ValidationError('Unknown or missing criterion')
            item=entries[c['id']]; points=item['points']; comment=item['comment']; refs=item['artifact_ids']
            if not isinstance(comment,str) or len(comment)>2000:
                raise ValidationError('Criterion comment must contain at most 2000 characters')
            if not isinstance(refs,list) or len(refs)>10:
                raise ValidationError('Select at most 10 artifacts per criterion')
            refs=[identifier(v) for v in refs]
            if len(set(refs))!=len(refs):raise ValidationError('Duplicate artifact reference')
            if points is None:incomplete=True
            else:
                if type(points) not in (int,float) or not 0<=points<=c['max_points']:
                    raise ValidationError('Points must be within the criterion maximum')
                number=Decimal(str(points))
                if number!=number.quantize(Decimal('0.01')):
                    raise ValidationError('Use at most two decimal places')
                earned+=number
            maximum+=c['max_points']
            criteria.append({**c,'earned_points':points,'comment':comment,'artifact_ids':refs,
                             'state':'not_assessed' if points is None else 'assessed','excluded':False})
        if incomplete:
            return EvaluationResult.unavailable('incomplete','Complete every criterion before validation (zero is a valid score).',criteria)
        return EvaluationResult.complete(float(earned),maximum,config['passing_threshold'],criteria)


def inputs_from_result(result):
    return [{'id':c['id'],'points':c['earned_points'],'comment':c['comment'],'artifact_ids':c['artifact_ids']} for c in result['criteria']]


def referenced_ids(result):
    ids=set(v for c in result['criteria'] for v in c['artifact_ids'])
    if len(ids)>100:raise ValidationError('Select at most 100 distinct artifacts')
    return sorted(ids)

def provisional_score(result):
    """Separate intermediate measurement; never populate final score or pass/fail.

    Called only for a validated manual rubric payload, not arbitrary adapters.
    Legacy incomplete results retain their exact immutable stored JSON.
    """
    if result.get('status')!='incomplete':return None
    criteria=result['criteria']
    if not any(c['state']=='not_assessed' for c in criteria):return None
    assessed=[c for c in criteria if c['state']=='assessed' and c['earned_points'] is not None]
    if not assessed:return None
    earned=sum((Decimal(str(c['earned_points'])) for c in assessed),Decimal(0))
    # Use the complete assigned rubric snapshot, not just assessed criteria.
    # Pending points remain None; they contribute no earned points yet.
    maximum=sum(c['max_points'] for c in criteria)
    r=EvaluationResult.complete(float(earned),maximum,None,[])
    return {'score_percent':r.score_percent,'earned_points':r.earned_points,'max_points':r.max_points}
