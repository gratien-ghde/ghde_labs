"""Score trusted, normalized collection records, never client-supplied scores."""
from ..workspace import WorkspaceCapabilities
from ..models import EvaluationResult, exact, threshold
from ...appsec import AppsecStore, LAB, effective_exercise
from ...assignments import current
from ...progress import KEY, MAX_CHALLENGES
from ....application.progress_management import progress_detail
from ....validation import ValidationError

WEIGHTS = {str(n): n for n in range(1,7)}
STATES = ('solved','unsolved','missing','disabled','unknown')


class JuiceShopEvaluator:
    version = '2'
    allows_interim_publication = True
    # Workflow declaration only; no self-service dispatch is enabled in 05.4.2.
    supports_automatic_policy = True
    participant_data_reader = 'juice-shop'
    workspace = WorkspaceCapabilities('automatic','automatic_draft','difficulty_weights','assignment','observation','json')

    def describe_content(self, db, config, plan):
        selection=plan['selection']
        catalogue=AppsecStore.catalogue_in_transaction(db)['juice-shop']
        known={c['key']:c for c in catalogue['items']} if catalogue['source']!='starter_examples' else {}
        mode=selection['mode']
        keys=selection['keys'] if mode=='selected' else sorted(known) if mode=='all' else []
        items=[]
        for key in keys:
            c=known.get(key)
            difficulty=c.get('difficulty') if c else None
            disabled=c is not None and c.get('availability')=='disabled'
            items.append({'id':key,'title':c['name'] if c else key,
                          'description':c.get('category','') if c else 'Not in cached catalogue',
                          'difficulty':difficulty,'availability':'disabled' if disabled else 'unverified',
                          'max_points':None if disabled else config['scoring']['weights'].get(str(difficulty))})
        return {'mode':mode,'source':catalogue['source'],
                'complete':mode!='all' or bool(known),'items':items}

    def collection_plan(self, engine, db, row, context):
        return context['plan']

    def collection_available(self, row, plan):
        return row['state']=='RUNNING' and plan['selection']['mode']!='none'

    def last_observation(self, engine, row, config, context, plan):
        from ..observations import challenge_observation
        return challenge_observation(engine.learning,row,config,plan)

    def collect_data(self, engine, row, context, plan):
        observation,_=engine.capture_observation(row,context)
        # The existing normalized lab observation is the export, not a score.
        return {k:observation[k] for k in ('schema_version','provider','summary','challenges','observed_at')}


    def validate(self, config):
        if (config['exercise_id'],config['collector_id'],config['objectives']) != (
                'APPSEC-JUICE-ASSIGNED','juice-progress','assigned_challenges'):
            raise ValidationError('Juice Shop evaluation requires the assigned-challenge progress collector')
        return {**config, **self.settings({k:config[k] for k in ('scoring','passing_threshold')})}

    def settings(self, settings):
        exact(settings, ('scoring','passing_threshold'))
        scoring = settings['scoring']
        exact(scoring, ('method','weights'))
        method, weights = scoring['method'], scoring['weights']
        if method not in ('weighted_difficulty','equal','custom'):
            raise ValidationError('Unknown Juice Shop scoring method')
        exact(weights, WEIGHTS)
        if any(type(n) is not int or not 1 <= n <= 1000 for n in weights.values()):
            raise ValidationError('Difficulty weights must be integers between 1 and 1000')
        expected = WEIGHTS if method=='weighted_difficulty' else {k:1 for k in WEIGHTS}
        if method!='custom' and weights!=expected:
            raise ValidationError('Use the fixed weights for this scoring method, or choose custom')
        return {'scoring':{'method':method,'weights':dict(weights)},
                'passing_threshold':threshold(settings['passing_threshold'])}

    def plan(self, learning, db, row, config, definition=None):
        if row['lab_id']!=LAB:
            raise ValidationError('Juice Shop evaluator requires the APPSEC lab')
        definition = definition if definition is not None else learning.definition(row['lab_id'])
        if definition['lab_version']!=row['lab_version']:
            raise ValidationError('Learning definition differs from the assigned lab version')
        assignment = current(db,row)
        scope = AppsecStore._with_context(assignment)
        exercise = next((e for e in definition['exercises'] if e['id']==config['exercise_id']),None)
        if exercise is None:
            raise ValidationError('Evaluation exercise missing from learning.yaml')
        effective = effective_exercise(exercise,scope)
        spec = next((c for c in effective['collectors'] if c['id']==config['collector_id']),None)
        if spec is None or (spec.get('type'),spec.get('provider'),spec.get('service'),spec.get('port')) != (
                'progress','juice-shop','juice-shop',3000):
            raise ValidationError('Evaluation collector is not the expected Juice Shop provider')
        return {'manifest_sha256':definition['manifest_sha256'],'learning_version':definition['learning_version'],
                'exercise_definition':effective, 'assignment_revision':assignment['revision'],
                'mode':assignment['mode'],'selection':scope['profile']['juice-shop']}

    def observe(self, learning, attempt, collector_id):
        observation = progress_detail(learning,attempt['session_id'],attempt['id'])
        if observation.get('provider')!='juice-shop':
            raise ValidationError('Unexpected progress evidence provider')
        return observation, {k:observation[k] for k in ('attempt_id','artifact_id','sha256','observed_at',
                                                        'manifest_sha256','container_id')}

    def evaluate(self, config, plan, observation):
        selection = plan['selection']
        if selection['mode']=='none':
            return EvaluationResult.unavailable('not_assigned','No Juice Shop objectives assigned')
        rows = observation.get('challenges')
        if not isinstance(rows,list) or not 1<=len(rows)<=MAX_CHALLENGES:
            raise ValidationError('Invalid challenge evidence')
        keys=set()
        counts={s:0 for s in STATES}
        criteria=[]
        earned=maximum=0
        incomplete=False
        excluded=0
        for c in rows:
            if not isinstance(c,dict):raise ValidationError('Invalid challenge record')
            key,state,difficulty=c.get('key'),c.get('state'),c.get('difficulty')
            if not isinstance(key,str) or not KEY.fullmatch(key) or key in keys or state not in STATES:
                raise ValidationError('Invalid challenge identity or state in evidence')
            keys.add(key);counts[state]+=1
            if state=='missing':
                if difficulty is not None:raise ValidationError('Invalid missing challenge')
            elif type(difficulty) is not int or not 1<=difficulty<=6:
                raise ValidationError('Invalid challenge difficulty in evidence')
            weight=config['scoring']['weights'].get(str(difficulty))
            # Disabled objectives do not contribute to any scoring denominator.
            excluded_here=state=='disabled'
            points=None
            if excluded_here:
                excluded+=1
            elif state in ('solved','unsolved'):
                points=weight if state=='solved' else 0
                earned+=points;maximum+=weight
            else:
                incomplete=True
            criteria.append({'id':key,'title':c['name'],'category':c.get('category'),
                             'difficulty':difficulty,'state':state,'excluded':excluded_here,
                             'earned_points':points,'max_points':None if excluded_here else weight})
        if selection['mode']=='selected' and (keys!=set(selection['keys']) or len(rows)!=len(selection['keys'])):
            raise ValidationError('Evidence does not match the assigned objectives')
        summary=observation.get('summary',{})
        expected={'requested_count':len(rows),'available_count':counts['solved']+counts['unsolved'],**counts}
        if any(type(summary.get(k)) is not int or summary[k]!=v for k,v in expected.items()):
            raise ValidationError('Progress evidence counters disagree with challenge states')
        if (summary.get('mode')!=('selected' if selection['mode']=='selected' else 'catalogue')
                or type(summary.get('catalogue_count')) is not int
                or (selection['mode']=='all' and summary['catalogue_count']!=len(rows))):
            raise ValidationError('Progress evidence has an invalid selection mode')
        if incomplete or not maximum:
            return EvaluationResult.unavailable('incomplete',
                ('Missing or unknown objective(s); no score calculated.' if incomplete else
                 'No eligible objective remains after exclusions; no score calculated.'),criteria)
        message=(f'{excluded} Docker-disabled objective(s) explicitly excluded from scoring.' if excluded else '')
        return EvaluationResult.complete(earned,maximum,config['passing_threshold'],criteria,message)
