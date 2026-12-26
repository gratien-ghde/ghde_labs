"""Independent trainer-led evaluator; scoring requires local runtime review.
Commercial policy and composite weighting remain deliberately unchanged.
"""
from decimal import Decimal
from types import SimpleNamespace

from ..models import EvaluationResult, digest, exact, identifier, threshold
from ..workspace import WorkspaceCapabilities
from ... import coding_observation as observation
from ...assignments import current
from ...appsec import LAB
from ...progress import MAX_CHALLENGES
from ....validation import ValidationError

EVALUATION_ID = 'appsec-coding'
KIND = 'juice_shop_coding'
STAGES = ('find_it', 'fix_it')
BLOCK_REASON = 'Coding Challenge state mapping requires live Score Board validation before assessment.'
SETTINGS_FIELDS = ('challenges', 'scoring', 'passing_threshold', 'default_difficulties')
DEFAULT_DIFFICULTIES = {'find_it': 3, 'fix_it': 4}

def difficulty_for(item, stage, defaults):
    return item.get(stage + '_difficulty', defaults[stage])


def validate_settings(settings):
    if not isinstance(settings, dict):
        raise ValidationError('Invalid Coding settings')
    settings = {'default_difficulties': DEFAULT_DIFFICULTIES, **settings}
    exact(settings, SETTINGS_FIELDS)
    defaults = settings['default_difficulties']
    exact(defaults, STAGES)
    if any(type(v) is not int or not 1 <= v <= 6 for v in defaults.values()):
        raise ValidationError('Coding default difficulties must be integers from 1 to 6')
    challenges = settings['challenges']
    if not isinstance(challenges, list) or len(challenges) > MAX_CHALLENGES:
        raise ValidationError('Select at most 500 Coding Challenges')
    rows = []
    for item in challenges:
        if not isinstance(item, dict) or 'id' not in item or set(item) - {'id', 'find_it_difficulty', 'fix_it_difficulty'}:
            raise ValidationError('Invalid Coding Challenge configuration')
        identifier(item['id'])
        if any(type(difficulty_for(item, s, defaults)) is not int or not 1 <= difficulty_for(item, s, defaults) <= 6 for s in STAGES):
            raise ValidationError('Coding stage difficulties must be integers from 1 to 6')
        rows.append(dict(item))
    if len({r['id'] for r in rows}) != len(rows):
        raise ValidationError('Duplicate Coding Challenge')
    scoring = settings['scoring']
    exact(scoring, ('method', 'weights'))
    if scoring['method'] != 'weighted_stages':
        raise ValidationError('Unknown Coding Challenge scoring method')
    weights = scoring['weights']
    exact(weights, STAGES)
    if any(type(w) is not int or not 1 <= w <= 99 for w in weights.values()) or sum(weights.values()) != 100:
        raise ValidationError('Coding stage weights must be positive integers summing to 100')
    return {'default_difficulties': dict(defaults), 'challenges': sorted(rows, key=lambda r: r['id']),
            'scoring': {'method': 'weighted_stages', 'weights': dict(weights)},
            'passing_threshold': threshold(settings['passing_threshold'])}


def calculate_mark(settings, states):
    """Pure reference marking, tested with synthetic pedagogical stage records.

    This is not a live evaluator entry point. Each assigned objective remains
    in its stage denominator unless both stages are explicitly disabled.
    The two stage totals are normalized separately, then weighted (100 total).
    """
    settings = validate_settings(settings)
    assignments = settings['challenges']
    if not assignments:
        return EvaluationResult.unavailable('not_assigned', 'No Coding Challenges assigned')
    if not isinstance(states, dict) or set(states) != {r['id'] for r in assignments}:
        raise ValidationError('Coding stage evidence differs from assigned objectives')
    denominators = dict.fromkeys(STAGES, 0)
    earned = dict.fromkeys(STAGES, 0)
    criteria = []
    incomplete = False
    for item in assignments:
        cid = item['id']
        pair = states[cid]
        exact(pair, STAGES)
        if any(not isinstance(pair[s], str) or pair[s] not in observation.STATES for s in STAGES):
            raise ValidationError('Invalid Coding Challenge stage state')
        a, b = pair['find_it'], pair['fix_it']
        if (a == 'disabled') != (b == 'disabled'):
            raise ValidationError('Inconsistent disabled Coding Challenge')
        if (a == 'missing') != (b == 'missing'):
            raise ValidationError('Inconsistent missing Coding Challenge')
        if b == 'solved' and a != 'solved':
            raise ValidationError('Fix It cannot be solved without Find It')
        if b == 'blocked' and a == 'solved':
            raise ValidationError('Inconsistent Coding Challenge prerequisite')
        for stage in STAGES:
            state = pair[stage]
            difficulty = difficulty_for(item, stage, settings['default_difficulties'])
            excluded = state == 'disabled'
            if not excluded:
                denominators[stage] += difficulty
                if state == 'solved':
                    earned[stage] += difficulty
                elif state in ('missing', 'unknown'):
                    incomplete = True
            criteria.append({'id': cid+':'+stage, 'challenge_id': cid, 'stage': stage,
                             'title': cid+' — '+('Find It' if stage == 'find_it' else 'Fix It'),
                             'difficulty': difficulty, 'state': state, 'excluded': excluded,
                             'earned_points': None, 'max_points': None})
    if incomplete or not all(denominators.values()):
        return EvaluationResult.unavailable('incomplete',
            'Missing or unknown Coding Challenge evidence; no score calculated.' if incomplete else
            'No eligible Coding Challenge remains after exclusions.', criteria)
    weights = settings['scoring']['weights']
    for criterion in criteria:
        if criterion['excluded']:
            continue
        stage = criterion['stage']
        maximum = Decimal(weights[stage])*criterion['difficulty']/denominators[stage]
        criterion['max_points'] = float(maximum)
        criterion['earned_points'] = float(maximum) if criterion['state'] == 'solved' else 0
    total = sum(Decimal(weights[s])*earned[s]/denominators[s] for s in STAGES)
    return EvaluationResult.complete(float(total), 100, settings['passing_threshold'], criteria)


def calculate_observation_mark(settings, document):
    """Structural bridge for validated normalized observations, not an authority check."""
    settings = validate_settings(settings)
    keys = [r['id'] for r in settings['challenges']]
    if (not isinstance(document, dict) or document.get('provider') != observation.PROVIDER
            or document.get('schema_version') != 1 or document.get('selection') != keys):
        raise ValidationError('Coding observation does not match the configured selection')
    rows = document.get('items')
    if not isinstance(rows,list) or len(rows)!=len(keys):
        raise ValidationError('Invalid Coding Challenge observation records')
    states = {}
    for row in rows:
        if not isinstance(row,dict):
            raise ValidationError('Invalid Coding Challenge observation record')
        cid=identifier(row.get('id'))
        stages=row.get('stages')
        if (cid in states or not isinstance(stages,list) or len(stages)!=2
                or any(not isinstance(v,dict) for v in stages)
                or [v.get('id') for v in stages]!=list(STAGES)):
            raise ValidationError('Invalid Coding Challenge stage records')
        states[cid]={v['id']:v.get('state') for v in stages}
    result=calculate_mark(settings,states)
    summary=document.get('summary')
    if (not isinstance(summary,dict) or type(summary.get('requested_count')) is not int
            or summary['requested_count']!=len(keys) or type(summary.get('catalogue_count')) is not int
            or not 0<=summary['catalogue_count']<=MAX_CHALLENGES):
        raise ValidationError('Invalid Coding Challenge observation summary')
    for stage in STAGES:
        counts=summary.get(stage)
        exact(counts,observation.STATES)
        if any(type(counts[state]) is not int or counts[state]!=sum(row[stage]==state for row in states.values())
               for state in observation.STATES):
            raise ValidationError('Coding Challenge stage counters disagree')
    return result


class JuiceShopCodingEvaluator:
    version = '2-preview'
    settings_fields = SETTINGS_FIELDS
    assessment_block_reason = BLOCK_REASON
    # Trainer-led integration; automatic commercial policy remains locked.
    preview_only = True
    grade_composite_enabled = True
    progress_composite_enabled = True
    configuration_editor_ready = True
    participant_visible = True
    participant_data_reader = "juice-shop-coding"
    participant_reader_scoped = True
    supports_automatic_policy = False
    allows_interim_publication = True
    workspace = WorkspaceCapabilities('automatic', 'automatic_draft', 'coding_stages', None, 'observation', 'json')

    def validate(self, config):
        if (config['exercise_id'], config['collector_id'], config['objectives']) != (
                observation.EVALUATION_EXERCISE_ID, observation.COLLECTOR_ID, 'assigned_coding_challenges'):
            raise ValidationError('Coding evaluator requires its dedicated observation collector')
        return {**config, **self.settings({k: config[k] for k in SETTINGS_FIELDS if k in config})}

    settings = staticmethod(validate_settings)

    @staticmethod
    def initial_assignment_required(rule):
        # An explicitly saved empty selection is intentional, including a
        # reset to inherited defaults. Never silently overwrite a revision.
        return (rule['source']=='yaml' and rule['lab_revision']==0
                and rule['session_revision']==0
                and not rule['configuration']['challenges'])

    def initial_assignment_settings(self, engine, session_id, rule):
        from ....application.coding_discovery import CodingDiscovery
        if engine.collection_factory is None:
            raise ValidationError('Coding catalogue discovery is unavailable')
        catalogue=CodingDiscovery(engine.learning.sessions,engine.collection_factory().runtime).discover(session_id)
        # Availability is catalogue metadata, not an inferred success state.
        # Unknown availability fails closed; disabled objectives are excluded.
        rows=catalogue['items']
        if any(row['availability'] not in ('listed','disabled') for row in rows):
            raise ValidationError('Coding catalogue contains unknown availability; configure objectives explicitly or retry discovery')
        selected=[{'id':row['id']} for row in rows if row['availability']=='listed']
        if not selected:
            raise ValidationError('No available Coding Challenges in the catalogue')
        settings={k:rule['configuration'][k] for k in self.settings_fields}
        return {**settings,'challenges':selected}

    def plan(self, learning, db, row, config, definition=None):
        if row['lab_id'] != LAB:
            raise ValidationError('Coding evaluator requires the APPSEC lab')
        keys = [r['id'] for r in config['challenges']]
        plan = {'mode': current(db, row)['mode'], 'selection': {'mode': 'selected' if keys else 'none', 'keys': keys},
                'configuration_sha256': digest(config)}
        from ...coding_validation import load_review
        review = load_review(learning.catalog.root)
        if review and plan['mode'] == 'instructor_led':
            plan['mapping_review'] = review
        if keys:
            manifest = observation.definition(SimpleNamespace(lab_id=row['lab_id'], lab_version=row['lab_version']),
                keys, evaluation_id=config['id'], configuration_sha256=plan['configuration_sha256'],
                stage_difficulties={r['id']: {stage: difficulty_for(r, stage, config['default_difficulties'])
                                               for stage in STAGES} for r in config['challenges']})
            plan.update(manifest_sha256=manifest['manifest_sha256'], learning_version=manifest['learning_version'],
                        exercise_definition=manifest['exercises'][0])
        return plan

    def describe_content(self, db, config, plan):
        return {'mode': plan['selection']['mode'], 'source': 'assigned_coding_challenges',
                'complete': True, 'items': [
                    {'id': r['id'], 'title': r['id'], 'description': 'Find It / Fix It',
                     'find_it_difficulty': difficulty_for(r, 'find_it', config['default_difficulties']),
                     'fix_it_difficulty': difficulty_for(r, 'fix_it', config['default_difficulties']),
                     'difficulty_overrides': [s for s in STAGES if s+'_difficulty' in r],
                     'availability': 'unverified', 'max_points': None} for r in config['challenges']]}

    def collection_plan(self, engine, db, row, context):
        return context['plan']

    def collection_available(self, row, plan):
        return row['state'] == 'RUNNING' and plan['mode'] == 'instructor_led' and plan['selection']['mode'] == 'selected'

    def capture(self, engine, row, context):
        if engine.collection_factory is None:
            raise ValidationError('Collection not configured')
        config, plan = context['rule']['configuration'], context['plan']
        if not self.collection_available(row, plan):
            raise ValidationError('Coding evaluation collection requires assigned objectives in a RUNNING instructor-led session')
        attempt = engine.learning.start_coding_observation(row['id'], plan['selection']['keys'],
                    evaluation_id=config['id'], configuration_sha256=plan['configuration_sha256'],
                    stage_difficulties={r['id']: {stage: difficulty_for(r, stage, config['default_difficulties'])
                                               for stage in STAGES} for r in config['challenges']})
        if (attempt['exercise_definition'] != plan['exercise_definition']
                or attempt['manifest_sha256'] != plan['manifest_sha256']):
            raise ValidationError('Coding configuration changed before collection')
        result = engine.collection_factory().collect_locked(attempt['id'], config['collector_id'])
        if result['status'] != 'collected':
            raise ValidationError('Fresh Coding Challenge collection failed; inspect observation history')
        return self.observe(engine.learning, attempt, config['collector_id'])

    def observe(self, learning, attempt, collector_id):
        from ....application.coding_observations import CodingObservations
        if collector_id != observation.COLLECTOR_ID:
            raise ValidationError('Unexpected Coding Challenge collector')
        eid = identifier(attempt['exercise_definition'].get('evaluation_id'))
        result = CodingObservations(learning).show_evaluation(attempt['session_id'], eid, attempt['id'])
        if result['status'] != 'collected':
            raise ValidationError('Coding Challenge observation unavailable')
        current_attempt = learning.detail(attempt['id'])
        event = next(e for e in reversed(current_attempt['events']) if e['event_type']=='collection.result'
                     and e['source']=='runtime_collector:'+collector_id)
        return result['data'], {**{k: result[k] for k in ('attempt_id','artifact_id','sha256')},
                                'observed_at': event['created_at'],
                                'manifest_sha256': attempt['manifest_sha256'],
                                'container_id': result['data']['container_id']}

    def collect_data(self, engine, row, context, plan):
        document, _ = self.capture(engine, row, context)
        return document

    def last_observation(self, engine, row, config, context, plan):
        from ....application.coding_observations import CodingObservations
        out = CodingObservations(engine.learning).show_evaluation(row['id'], config['id'])
        out['current'] = bool(plan and out.get('configuration_sha256') == plan.get('configuration_sha256')
                              and out.get('selection') == plan['selection']['keys'])
        return out

    def participant_observation(self, engine, row, config, plan):
        stored=self.last_observation(engine,row,config,None,plan)
        if stored['status']!='collected' or not stored['current']:
            return None
        doc=stored['data']
        # Only the participant's selected stage records, never artifact/host ids.
        return {'source':'stored','observed_at':doc['observed_at'],'summary':doc['summary'],
                'application_version':doc['application_version'], 'mapping_reviewed':bool(plan.get('mapping_review') and all(doc.get(k)==plan['mapping_review'][k] for k in ('application_version','image_id'))),
                'items':[{k:item[k] for k in ('id','title','availability','stages')} for item in doc['items']]}

    def participant_assignment(self, engine, row, config, plan):
        """Current assigned objectives, independent of any published score."""
        try:
            data=self.participant_observation(engine,row,config,plan)
        except (ValueError,OSError,KeyError,TypeError):
            data=None
        observed={item['id']:item for item in data['items']} if data else {}
        items=[]
        for challenge in config['challenges']:
            key=challenge['id']
            item=observed.get(key,{})
            states={stage['id']:stage['state'] for stage in item.get('stages',[])}
            items.append({'id':key,'title':item.get('title') or key,
                'stages':[{'id':stage,'state':states.get(stage,'unknown'),
                           'difficulty':difficulty_for(challenge,stage,config['default_difficulties'])}
                          for stage in STAGES]})
        return {'kind':'staged_challenges','items':items,
                'observed_at':data['observed_at'] if data else None,
                'mapping_reviewed':data['mapping_reviewed'] if data else False}

    def supplemental_progress(self, engine, row, config, plan):
        data=self.participant_observation(engine,row,config,plan)
        base={'completed':None,'total':None,'percent':None,'status':'not_started','unit':'stages',
              'observed_at':None,'excluded':{},'source':'stored'}
        if not data:return base
        counts=data['summary']
        stages=[counts[s] for s in STAGES]
        completed=sum(s['solved'] for s in stages)
        excluded={k:sum(s[k] for s in stages) for k in ('disabled','missing','unknown')}
        total=2*counts['requested_count']-sum(excluded.values())
        return {**base,'completed':completed,'total':total,'percent':round(100*completed/total,2) if total else None,
                'status':('partial' if excluded['missing'] or excluded['unknown'] or not data['mapping_reviewed'] else 'ready') if total else 'not_applicable',
                'excluded':excluded,'observed_at':data['observed_at'],'stage_counts':{s:counts[s] for s in STAGES},'mapping_reviewed':data['mapping_reviewed']}

    def assessment_block_for_plan(self, plan):
        from ...coding_validation import validated_review
        return None if plan and plan.get('mode')=='instructor_led' and validated_review(plan.get('mapping_review')) else BLOCK_REASON

    def configuration_catalogue(self, engine, session_id):
        from ....application.coding_discovery import CodingDiscovery
        if engine.collection_factory is None:
            raise ValidationError('Coding catalogue discovery is unavailable')
        return CodingDiscovery(engine.learning.sessions, engine.collection_factory().runtime).discover(session_id)

    def evaluate(self, config, plan, evidence):
        review = plan.get('mapping_review')
        if self.assessment_block_for_plan(plan):
            return EvaluationResult.unavailable('unavailable', BLOCK_REASON)
        from ...coding_validation import verify_observation
        verify_observation(review, evidence, config)
        return calculate_observation_mark({k:config[k] for k in SETTINGS_FIELDS}, evidence)
