"""Independent, preview-only evaluator. Pure marking is separate from live evidence.

No live score, draft, publication or automatic commercial policy is enabled
until the deployed state mapping is confirmed in a subsequent release.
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
    # This preview can be configured/collected only by a trainer in instructor-led mode.
    preview_only = True
    supports_automatic_policy = False
    allows_interim_publication = False
    workspace = WorkspaceCapabilities('automatic', 'automatic_draft', 'coding_stages', None, 'observation', 'json')

    def validate(self, config):
        if (config['exercise_id'], config['collector_id'], config['objectives']) != (
                observation.EVALUATION_EXERCISE_ID, observation.COLLECTOR_ID, 'assigned_coding_challenges'):
            raise ValidationError('Coding evaluator requires its dedicated observation collector')
        return {**config, **self.settings({k: config[k] for k in SETTINGS_FIELDS if k in config})}

    settings = staticmethod(validate_settings)

    def plan(self, learning, db, row, config, definition=None):
        if row['lab_id'] != LAB:
            raise ValidationError('Coding evaluator requires the APPSEC lab')
        keys = [r['id'] for r in config['challenges']]
        plan = {'mode': current(db, row)['mode'], 'selection': {'mode': 'selected' if keys else 'none', 'keys': keys},
                'configuration_sha256': digest(config)}
        if keys:
            manifest = observation.definition(SimpleNamespace(lab_id=row['lab_id'], lab_version=row['lab_version']),
                keys, evaluation_id=config['id'], configuration_sha256=plan['configuration_sha256'])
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
                    evaluation_id=config['id'], configuration_sha256=plan['configuration_sha256'])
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

    def evaluate(self, config, plan, evidence):
        # There is deliberately no configurable override, even for otherwise
        # well-formed evidence. The next release must validate source semantics.
        return EvaluationResult.unavailable('unavailable', BLOCK_REASON)
