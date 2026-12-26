"""Evaluation orchestration over a registered adapter, pinned rules and evidence."""
from ...validation import ValidationError
from .catalog import EvaluationCatalog
from .models import EvaluationResult, digest, exact, identifier
from .registry import adapter
from .repository import SQLiteEvaluationStore
from .evaluators.manual import inputs_from_result, referenced_ids, provisional_score
from ..models import StoredArtifact
from .. import assignments
from tempfile import TemporaryDirectory
from pathlib import Path


def settings_of(config):
    fields=getattr(adapter(config['evaluator']), 'settings_fields',
                   ('criteria','passing_threshold') if config['evaluator']=='manual_rubric' else ('scoring','passing_threshold'))
    return {k:config[k] for k in fields}


def assessment_block(config, plan=None):
    try:
        evaluator=adapter(config['evaluator'])
        hook=getattr(evaluator,'assessment_block_for_plan',None)
        return hook(plan) if hook else getattr(evaluator,'assessment_block_reason',None)
    except ValidationError:return None  # Retain read-only history for archived adapters.



def preview_evaluator(kind):
    return getattr(adapter(kind), 'preview_only', False)


def measurement_selection(selection, *, purpose="progress"):
    """Include ordinary evaluators and preview opt-ins for the requested composite.

    Preserve the original selection token for all non-preview evaluators, including
    historical custom weights saved before a preview evaluator was installed.
    """
    choices=[c for c in selection['evaluators'] if not preview_evaluator(c['evaluator']) or (
        purpose in ('grade','progress') and selection['mode']=='instructor_led' and c['enabled'] and
        getattr(adapter(c['evaluator']), purpose+'_composite_enabled', False))]
    stat={k:selection[k] for k in ('lab_id','lab_version','mode')}
    token=digest({**stat,'evaluators':[{k:v for k,v in c.items() if k!='title'} for c in choices]})
    return {**selection,'evaluators':choices,'token':token}



def supports_complete_interim(config):
    """Registered evaluators explicitly opting in can publish complete measurements provisionally."""
    try:return getattr(adapter(config['evaluator']), 'allows_interim_publication', False)
    except ValidationError:return False


def provisional(record):
    config=record['context']['rule']['configuration']
    result=record['result']
    if config['evaluator']=='manual_rubric' and result['status']!='complete':
        return provisional_score(result)
    if supports_complete_interim(config) and result['status']=='complete' and (
            record['state']!='published' or record.get('interim_publication',False)):
        return {k:result[k] for k in ('score_percent','earned_points','max_points')}
    return None


def publication_kind(record):
    return ('partial' if provisional(record) is not None else 'final') if record['state']=='published' else None


def summary(record, context=None):
    if record is None:return None
    r=record['result'];interim=provisional(record)
    values={k:r[k] for k in ('status','earned_points','max_points','score_percent','passed','message')}
    if interim is not None:
        values['passed']=None
        if record['state']=='published':
            values.update(score_percent=None,earned_points=None,max_points=None)
    return {**{k:record[k] for k in ('id','number','evaluation_id','state','created_at','validated_at','published_at')},
            **values,
            'title':record['context']['rule']['configuration']['title'],
            'passing_threshold':record['context']['rule']['configuration']['passing_threshold'],
            'current':context is not None and record['context']['token']==context['token'],
            'provisional':interim,'publication_kind':publication_kind(record)}


def present_record(record, readiness=None):
    """Keep immutable measured points in storage but withhold final fields in
    published interim API projections (for trainer as well as participant)."""
    out={**record,**(readiness or {}),'publication_kind':publication_kind(record),'provisional':provisional(record)}
    if out['provisional'] is not None and record['state']=='published':
        out['result']={**record['result'],'score_percent':None,'earned_points':None,'max_points':None,'passed':None}
    return out


class EvaluationEngine:
    def __init__(self,learning,collection_factory=None):
        self.learning=learning
        self.catalog=EvaluationCatalog(learning.catalog.root)
        self.store=SQLiteEvaluationStore(learning.sessions)
        self.collection_factory=collection_factory

    def _manifest(self,lab_id,evaluation_id=None):
        manifest=self.catalog.get(lab_id,evaluation_id)
        if manifest is None:raise ValidationError('No evaluation declared for this lab')
        return manifest

    def _rule(self,db,manifest,row=None):
        config=manifest['evaluation']
        lab=self.store.rule(db,'lab',manifest['lab_id'],manifest)
        session=self.store.rule(db,'session',row['id'],manifest) if row else None
        explicit=session and session['settings'] is not None
        source='participant' if explicit else 'lab_override' if lab['settings'] is not None else 'yaml'
        settings=(session['settings'] if explicit else lab['settings'] if lab['settings'] is not None else settings_of(config))
        effective={**config,**adapter(config['evaluator']).settings(settings)}
        rule={'lab_id':manifest['lab_id'],'lab_version':manifest['lab_version'],
              'manifest_sha256':manifest['manifest_sha256'],'configuration':effective,
              'evaluator_version':adapter(config['evaluator']).version,'source':source,
              'lab_revision':None if explicit else lab['revision'],
              'session_revision':session['revision'] if session else None}
        return {**rule,'token':digest(rule)}

    def lab(self,lab_id,evaluation_id=None):
        manifest=self.catalog.get(lab_id,evaluation_id)
        if manifest is None:return {'supported':False}
        with self.store.transaction() as db:
            rule=self._rule(db,manifest)
        return {'supported':True,**rule,'editable':True,'capabilities':adapter(rule['configuration']['evaluator']).workspace.json()}

    def configure_lab(self,lab_id,data,evaluation_id=None):
        exact(data,('expected_token','settings'))
        manifest=self._manifest(lab_id,evaluation_id)
        with self.store.transaction() as db:
            old=self._rule(db,manifest)
            if data['expected_token']!=old['token']:raise ValidationError('Evaluation rules changed; refresh')
            settings=None if data['settings'] is None else adapter(manifest['evaluation']['evaluator']).settings(data['settings'])
            self.store.append_rule(db,'lab',lab_id,manifest,settings)
            return {'supported':True,**self._rule(db,manifest),'editable':True}

    def _selection(self,db,row,manifest):
        eid=manifest['evaluation']['id']
        saved=self.store.selections(db,row['id'])
        return saved.get(eid,{'enabled':manifest['default_enabled'] and not saved,'revision':0})

    @staticmethod
    def _mode(db,row):
        return assignments.current(db,row)['mode'] if row['lab_id'] in assignments.SCHEMAS else 'instructor_led'

    def _selection_view(self,db,row,manifests):
        saved=self.store.selections(db,row['id'])
        choices=[]
        for m in manifests:
            c=m['evaluation'];eid=c['id']
            status=saved.get(eid,{'enabled':m['default_enabled'] and not saved,'revision':0})
            choices.append({'id':eid,'title':self._rule(db,m,row)['configuration']['title'],'evaluator':c['evaluator'],'default_enabled':m['default_enabled'],
                            'enabled':status['enabled'],'revision':status['revision']})
        mode=self._mode(db,row)
        editable=(not self.store.withdrawn(db,row['id']) and row['state'] not in
                  ('PROVISIONING','RESETTING','DESTROYING','EXPIRED') and
                  (mode!='autonomous' or row['state']=='NEW') and
                  all(m['lab_version']==row['lab_version'] for m in manifests))
        stat={'lab_id':row['lab_id'],'lab_version':row['lab_version'],'evaluators':choices,'mode':mode}
        # An unused optional preview does not invalidate existing selection
        # tokens, activity configuration or policies. Once selected, its revision
        # is included in ordinary selection concurrency checks.
        token_choices=[c for c in choices if not (preview_evaluator(c['evaluator']) and
                                                   not c['enabled'] and c['revision']==0)]
        return {**stat,'token':digest({**stat,'evaluators':[{k:v for k,v in c.items() if k!='title'} for c in token_choices]}),'editable':editable}

    def lab_instances(self,lid):
        manifests,_=self.catalog.definitions(lid)
        with self.store.transaction() as db:
            return {'evaluators':[{'id':m['evaluation']['id'],'title':self._rule(db,m)['configuration']['title'],
                'evaluator':m['evaluation']['evaluator'],'default_enabled':m['default_enabled'],
                'rule':{'supported':True,**self._rule(db,m),'editable':True}} for m in manifests]}

    def session_selection(self,sid):
        with self.store.transaction() as db:
            row=self.store.session(db,sid)
            manifests,_=self.catalog.definitions(row['lab_id'])
            return self._selection_view(db,row,manifests)

    def _selection_change(self,db,sid,ids,expected_token):
        row=self.store.session(db,sid)
        manifests,_=self.catalog.definitions(row['lab_id'])
        old=self._selection_view(db,row,manifests)
        if not old['editable']:raise ValidationError('Evaluation selection is locked or withdrawn')
        if expected_token!=old['token']:raise ValidationError('Evaluation selection changed; refresh')
        if not set(ids)<={c['id'] for c in old['evaluators']}:raise ValidationError('Unknown evaluation ID for this lab')
        if old['mode']=='autonomous' and any(c['id'] in ids and preview_evaluator(c['evaluator']) for c in old['evaluators']):
            raise ValidationError('Preview evaluator is not available in autonomous mode')
        pending={}
        choices={c['id']:c for c in old['evaluators']}
        for manifest in manifests:
            cfg=manifest['evaluation'];eid=cfg['id']
            if eid not in ids or choices[eid]['enabled']:
                continue
            evaluator=adapter(cfg['evaluator'])
            required=getattr(evaluator,'initial_assignment_required',None)
            if required is not None:
                rule=self._rule(db,manifest,row)
                if required(rule):
                    pending[eid]=rule
        return row,manifests,old,pending

    def _commit_selection(self,db,sid,ids,row,manifests,old,initial):
        for manifest in manifests:
            eid=manifest['evaluation']['id']
            if eid in initial:
                self.store.append_rule(db,'session',sid,manifest,initial[eid])
        saved=self.store.selections(db,sid)
        for c in old['evaluators']:
            eid=c['id'];enabled=eid in ids
            # Preserve the context of untouched evaluators, including V1 drafts.
            if eid not in saved or enabled!=c['enabled']:
                self.store.append_selection(db,sid,eid,c['revision']+int(enabled!=c['enabled']),enabled)
        return self._selection_view(db,row,manifests)

    def configure_selection(self,sid,data):
        exact(data,('expected_token','evaluation_ids'))
        ids=data['evaluation_ids']
        if not isinstance(ids,list) or len(ids)>20:raise ValidationError('Invalid evaluation selection')
        ids=[identifier(eid) for eid in ids]
        if len(set(ids))!=len(ids):raise ValidationError('Duplicate evaluation ID')
        with self.store.transaction() as db:
            row,manifests,old,pending=self._selection_change(db,sid,ids,data['expected_token'])
            if not pending:
                return self._commit_selection(db,sid,ids,row,manifests,old,{})
        # Runtime discovery must not run inside SQLite's write transaction.
        # Adapter hooks supply only initial settings, never persist selections.
        initial={}
        for eid,rule in pending.items():
            evaluator=adapter(rule['configuration']['evaluator'])
            initial[eid]=evaluator.settings(evaluator.initial_assignment_settings(self,sid,rule))
        with self.store.transaction() as db:
            row,manifests,old,current=self._selection_change(db,sid,ids,data['expected_token'])
            if ({eid:r['token'] for eid,r in current.items()} !=
                    {eid:r['token'] for eid,r in pending.items()}):
                raise ValidationError('Evaluation rules changed; refresh')
            # Rule and activation are committed together, or neither is.
            return self._commit_selection(db,sid,ids,row,manifests,old,initial)

    def _context(self,db,row,manifest,definition=None):
        if row['lab_version']!=manifest['lab_version']:
            raise ValidationError('Evaluation definition differs from assigned lab version')
        rule=self._rule(db,manifest,row)
        cfg=rule['configuration']
        plan=adapter(cfg['evaluator']).plan(self.learning,db,row,cfg,definition)
        withdrawn=self.store.withdrawn(db,row['id'])
        mode=self._mode(db,row) if cfg['evaluator']=='manual_rubric' else plan.get('mode')
        if cfg['evaluator']=='manual_rubric' and mode=='autonomous':
            plan={**plan,'mode':'autonomous'}
        locked=mode=='autonomous' and row['state']!='NEW'
        editable=not withdrawn and row['state'] not in ('DESTROYING','EXPIRED') and not locked
        error=None
        if plan.get('mode')=='autonomous':
            # No automatic commercial workflow yet. A pre-provision explicit
            # participant rule is the stable contract; inherited live defaults
            # must never silently change a running autonomous assignment.
            override=self.store.rule(db,'session',row['id'],manifest)
            if override['settings'] is None or override['manifest_sha256']!=manifest['manifest_sha256']:
                error='Autonomous evaluation requires a participant rule saved before provisioning, under this manifest version.'
        if cfg['evaluator']=='manual_rubric' and row['state'] in ('PROVISIONING','RESETTING','DESTROYING','EXPIRED'):
            editable=False;error='Session lifecycle in progress or expired.'
        activation=self._selection(db,row,manifest)
        if locked and not manifest['legacy_primary'] and cfg['id'] not in self.store.selections(db,row['id']):
            error='Autonomous evaluation requires explicit evaluator selection before provisioning.'
        if preview_evaluator(cfg['evaluator']) and mode!='instructor_led':
            editable=False;error='Preview evaluator is not available in autonomous mode.'
        if not activation['enabled']:error='This evaluator is not assigned to the participant.'
        if withdrawn:error='Withdrawn assignments are read-only.'
        context={'rule':rule,'plan':plan}
        if activation['revision']:context['activation_revision']=activation['revision']
        context['token']=digest(context)
        return context,editable,error

    def _collection_projection(self,db,row,manifest,context):
        if context is None:return None,'Evaluation context unavailable'
        try:
            return adapter(manifest['evaluation']['evaluator']).collection_plan(self,db,row,context),None
        except (ValueError,OSError) as exc:
            return None,str(exc)

    def workspace_actions(self,db,row,manifest,context,editable,error,active,projection=None):
        evaluator=adapter(manifest['evaluation']['evaluator'])
        capabilities=evaluator.workspace.json()
        plan,collection_error=projection if projection is not None else self._collection_projection(db,row,manifest,context)
        valid=context is not None and active and not error
        collection_token=digest({'session_id':row['id'],'evaluation_id':manifest['evaluation']['id'],
                                 'context_token':context['token'],'state':row['state'],'collection_plan':plan}) if context else None
        available=plan is not None and evaluator.collection_available(row,plan)
        if capabilities['collection_kind']=='deliverables' and not collection_error:
            if not plan or not plan['targets']:
                collection_error='No deliverables linked to this evaluator in enabled Activities.'
            elif row['state']!='RUNNING':
                collection_error='A RUNNING workstation is required to collect deliverables.'
        block=assessment_block(manifest['evaluation'],context['plan'] if context else None)
        return {**capabilities,'collection_token':collection_token,'collection_error':collection_error,
                'collection_targets':plan.get('targets',[]) if plan else [],
                'can_consult':context is not None,
                'can_observe':True,  # Historical reads remain available even when locked.
                'can_collect':bool(valid and available),
                'can_configure':bool(context is not None and active and editable and (not preview_evaluator(manifest['evaluation']['evaluator']) or getattr(evaluator,'configuration_editor_ready',False)) and
                    row['state'] not in ('PROVISIONING','RESETTING','DESTROYING','EXPIRED')),
                'can_evaluate':bool(valid and not block),
                **({'evaluation_error':block}
                   if block else {})}

    def configuration_catalogue(self,sid,eid):
        with self.store.transaction() as db:
            row=self.store.session(db,sid)
            manifest=self._manifest(row['lab_id'],eid)
            context,editable,error=self._context(db,row,manifest)
            if not editable or error:
                raise ValidationError(error or 'Evaluation configuration is read-only')
            hook=getattr(adapter(manifest['evaluation']['evaluator']),'configuration_catalogue',None)
            if not hook:
                raise ValidationError('No configuration catalogue for this evaluator')
        return hook(self,sid)

    def participant_workspace(self,sid,eid):
        """Describe the assigned content without collecting or calculating anything."""
        with self.store.transaction() as db:
            row=self.store.session(db,sid)
            manifest=self._manifest(row['lab_id'],eid)
            ctx,editable,error=self._context(db,row,manifest)
            cfg=ctx['rule']['configuration']
            active=self._selection(db,row,manifest)['enabled']
            actions=self.workspace_actions(db,row,manifest,ctx,editable,error,active)
            content=adapter(cfg['evaluator']).describe_content(db,cfg,ctx['plan'])
            return {'schema_version':1,'session_id':sid,'evaluation_id':eid,
                    'title':cfg['title'],'assigned':active,'error':error,'actions':actions,
                    'context_token':ctx['token'],'source':ctx['rule']['source'],
                    'passing_threshold':cfg['passing_threshold'],'content':content}

    def last_observation(self,sid,eid):
        """Read-only evaluator projection. No collection, grade or transition."""
        with self.store.transaction() as db:
            row=self.store.session(db,sid)
            manifest=self._manifest(row['lab_id'],eid)
            cfg=manifest['evaluation']
            ctx=None;plan=None
            try:
                ctx,_,_=self._context(db,row,manifest)
                plan,_=self._collection_projection(db,row,manifest,ctx)
            except (ValueError,OSError):
                # History remains readable when today's configuration is invalid.
                pass
            active=self._selection(db,row,manifest)['enabled']
            withdrawn=self.store.withdrawn(db,sid)
            latest=self.store.latest(db,sid,eid)
            assessment=present_record(latest,{'current':bool(active and not withdrawn and ctx and
                latest['context']['token']==ctx['token'])}) if latest else None
        # Release the evaluation/SQLite transaction before reading stored artifacts.
        # Each registered evaluator supplies its own observation, not a UI special case.
        try:
            observation=adapter(cfg['evaluator']).last_observation(self,row,cfg,ctx,plan)
        except (ValueError,OSError) as exc:
            # An unavailable capture must not hide the saved assessment.
            observation={'kind':None,'status':'unavailable','attempt_id':None,
                         'observed_at':None,'current':None,'error':str(exc),'data':None}
        if not active or withdrawn:
            if observation['attempt_id'] is not None:observation['current']=False
        return {'schema_version':1,'session_id':sid,'evaluation_id':eid,
                'assigned':active,'observation':observation,'assessment':assessment}

    def collect_data(self,sid,eid,data):
        """One selected participant/evaluator; no evaluation result or publication."""
        exact(data,('collection_token',))
        with self.learning.sessions.operation_lock():
            with self.store.transaction() as db:
                row=self.store.session(db,sid)
                manifest=self._manifest(row['lab_id'],eid)
                ctx,editable,error=self._context(db,row,manifest)
                active=self._selection(db,row,manifest)['enabled']
                projection=self._collection_projection(db,row,manifest,ctx)
                actions=self.workspace_actions(db,row,manifest,ctx,editable,error,active,projection)
                if data['collection_token']!=actions['collection_token']:
                    raise ValidationError('Evaluation configuration or collection target changed; refresh')
                if not actions['can_collect']:
                    raise ValidationError(error or actions['collection_error'] or 'Evaluation data collection unavailable in this state')
            evaluator=adapter(ctx['rule']['configuration']['evaluator'])
            payload=evaluator.collect_data(self,row,ctx,projection[0])
            with self.store.transaction() as db:
                current=self.store.session(db,sid)
                current_manifest=self._manifest(current['lab_id'],eid)
                current_ctx,editable,error=self._context(db,current,current_manifest)
                current_active=self._selection(db,current,current_manifest)['enabled']
                current_actions=self.workspace_actions(db,current,current_manifest,current_ctx,editable,error,current_active)
                if error or not current_actions['can_collect'] or current_actions['collection_token']!=actions['collection_token']:
                    raise ValidationError('Evaluation configuration or activity changed during collection; retry')
            return actions['collection_format'],{
                'schema_version':1,'session_id':sid,'evaluation_id':eid,'participant_id':row['participant_id'],
                'lab_id':row['lab_id'],'lab_version':row['lab_version'],
                'context_token':ctx['token'],'data':payload}

    def capture_deliverables(self,row,context,plan):
        """Persist only declared deliverables as ordinary immutable learning artifacts."""
        if self.collection_factory is None:raise ValidationError('Collection not configured')
        eid=context['rule']['configuration']['id']
        attempt=self.learning.start_evaluation_deliverables(row['id'],eid,plan)
        capture=self.collection_factory().collect_locked(attempt['id'],'evaluation-deliverables')
        if capture['status']!='collected':
            result=capture['results'][0]
            raise ValidationError(result.get('error','Deliverable collection failed; inspect collection history'))
        result=capture['results'][0]
        from ..deliverables import captured_records
        records=captured_records(plan['targets'],result)
        return {'attempt_id':attempt['id'],'activity_revision':plan['revision'],
                'activity_manifest_sha256':plan['manifest_sha256'],'deliverables':records}

    def capture_observation(self,row,context):
        """Reuse the existing registered, pinned collection; caller holds lifecycle lock."""
        config=context['rule']['configuration'];plan=context['plan']
        if self.collection_factory is None:raise ValidationError('Collection not configured')
        evaluator=adapter(config['evaluator'])
        capture_hook=getattr(evaluator, 'capture', None)
        if capture_hook is not None:
            return capture_hook(self,row,context)
        attempt=self.learning.start_attempt(row['id'],config['exercise_id'],expected_manifest_sha256=plan['manifest_sha256'])
        if attempt['exercise_definition']!=plan['exercise_definition']:
            raise ValidationError('Assignment changed before evaluation collection')
        capture=self.collection_factory().collect_locked(attempt['id'],config['collector_id'])
        if capture['status']!='collected':
            raise ValidationError('Fresh progress collection failed; inspect collection history')
        return adapter(config['evaluator']).observe(self.learning,attempt,config['collector_id'])

    def session_rule(self,sid,evaluation_id=None):
        with self.store.transaction() as db:
            row=self.store.session(db,sid)
            manifest=self.catalog.get(row['lab_id'],evaluation_id)
            if manifest is None:return {'supported':False}
            context,editable,error=self._context(db,row,manifest)
            return {'supported':True,**context['rule'],'editable':editable,'error':error,'capabilities':adapter(context['rule']['configuration']['evaluator']).workspace.json(),
                    'context_token':context['token'],'mode':context['plan'].get('mode')}

    def configure_session(self,sid,data,evaluation_id=None):
        exact(data,('expected_token','settings'))
        with self.store.transaction() as db:
            row=self.store.session(db,sid);manifest=self._manifest(row['lab_id'],evaluation_id)
            context,editable,error=self._context(db,row,manifest)
            if not editable:raise ValidationError('Evaluation configuration is locked or withdrawn')
            if data['expected_token']!=context['rule']['token']:raise ValidationError('Evaluation rules changed; refresh')
            settings=None if data['settings'] is None else adapter(manifest['evaluation']['evaluator']).settings(data['settings'])
            self.store.append_rule(db,'session',sid,manifest,settings)
            context,editable,error=self._context(db,row,manifest)
            return {'supported':True,**context['rule'],'editable':editable,'error':error,'capabilities':adapter(context['rule']['configuration']['evaluator']).workspace.json(),
                    'context_token':context['token'],'mode':context['plan'].get('mode')}

    def scope(self,gid,lid,evaluation_id=None):
        manifests,_=self.catalog.definitions(lid)
        rows=self.learning.repository.dashboard_sessions(gid,lid)
        if not rows:raise ValidationError('No sessions for this group and lab')
        if not manifests:return {'supported':False,'evaluations':[]}
        views=[];definition=None;definition_error=None
        if any(m['evaluation']['evaluator']!='manual_rubric' for m in manifests):
            try:definition=self.learning.definition(lid)
            except (ValueError,OSError) as exc:definition_error=str(exc)
        with self.store.transaction() as db:
            for manifest in manifests:
                cfg=manifest['evaluation'];eid=cfg['id'];result=[]
                for item in rows:
                    row=self.store.session(db,item['id'])
                    ctx=None;editable=False;error=None
                    active=self._selection(db,row,manifest)['enabled']
                    try:
                        if cfg['evaluator']!='manual_rubric' and definition_error:
                            raise ValidationError(definition_error)
                        ctx,editable,error=self._context(db,row,manifest,definition)
                    except (ValueError,OSError) as exc:error=str(exc)
                    latest=self.store.latest(db,row['id'],eid)
                    latest_summary=summary(latest,ctx if active else None)
                    if latest:
                        latest_summary.update(self._publication_readiness(db,row['id'],latest,ctx if active else None,error,latest))
                    result.append({'session_id':row['id'],'participant_id':row['participant_id'],
                        'display_name':item['display_name'],'session_state':row['state'],'withdrawn':bool(item.get('withdrawn')),
                        'evaluation_id':eid,'evaluator_title':ctx['rule']['configuration']['title'] if ctx else cfg['title'],'enabled':active,
                        'configuration':ctx['rule'] if ctx else None,'context_token':ctx['token'] if ctx else None,
                        'editable':editable,'error':error,'actions':self.workspace_actions(db,row,manifest,ctx,editable,error,active),'latest':latest_summary,
                        'published':summary(self.store.published(db,row['id'],eid),ctx if active else None)})
                views.append({'supported':True,'participants':result,'title':self._rule(db,manifest)['configuration']['title'],
                              'evaluation_id':eid,'evaluator':cfg['evaluator'],'capabilities':adapter(cfg['evaluator']).workspace.json()})
        view=views[0] if evaluation_id is None else next((v for v in views if v['evaluation_id']==evaluation_id),None)
        if view is None:raise ValidationError('Unknown evaluation ID for this lab')
        return {**view,'evaluations':views}

    def history(self,sid,offset=0):
        if type(offset) is not int or not 0<=offset<=1000000:raise ValidationError('Invalid history offset')
        with self.store.transaction() as db:
            row=self.store.session(db,sid)
            records=self.store.history(db,sid,51,offset)
            contexts={}
            for rec in records[:50]:
                eid=rec['evaluation_id']
                if eid not in contexts:
                    contexts[eid]=None
                    try:
                        ctx,_,error=self._context(db,row,self._manifest(row['lab_id'],eid))
                        if not error:contexts[eid]=ctx
                    except (ValueError,OSError):pass
            return {'results':[summary(r,contexts[r['evaluation_id']]) for r in records[:50]],'has_more':len(records)>50}

    def _fresh_evidence(self,db,sid,record):
        evidence=record['evidence']
        if not evidence:return False
        config=record['context']['rule']['configuration']
        if config['evaluator']=='manual_rubric':
            try:return evidence==self._manual_evidence(db,sid,record['result'])
            except (ValueError,OSError,KeyError,TypeError):return False
        latest=self.store.latest_evidence(db,sid,config)
        if latest is None or any(evidence.get(k)!=v for k,v in latest.items()):return False
        # A stopped/destroyed session may be graded offline from its pinned
        # official snapshot; a different deployed container requires reevaluation.
        import json
        details=db.execute('SELECT details FROM session_resources WHERE session_id=?',(sid,)).fetchone()
        observed=json.loads(details['details'] or '{}').get('observed',{}) if details else {}
        collectors=record['context']['plan']['exercise_definition']['collectors']
        service=next((c.get('service') for c in collectors if c['id']==config['collector_id']),None)
        for container in (observed or {}).get('containers',[]):
            if service and container.get('service')==service:
                # Legacy inspection records omitted Id entirely. Absence of the
                # field is not evidence that Docker replaced the container.
                # New lifecycle observations carry the full ID. When known,
                # a different ID (or a missing captured ID) still blocks publication.
                observed_id=container.get('id')
                if observed_id and observed_id!=evidence.get('container_id'):return False
        return True

    def detail(self,sid,rid):
        with self.store.transaction() as db:
            record=self.store.detail(db,sid,rid)
            current_context=None
            context_error=None
            try:
                row=self.store.session(db,sid)
                current_context,_,context_error=self._context(db,row,self._manifest(row['lab_id'],record['evaluation_id']))
            except (ValueError,OSError) as exc:context_error=str(exc)
            return present_record(record,self._publication_readiness(db,sid,record,current_context,context_error))

    def _publication_readiness(self,db,sid,record,context,context_error=None,latest=None):
        rid=record['id']
        is_current=context is not None and context['token']==record['context']['token']
        latest=latest or self.store.latest(db,sid,record['evaluation_id'])
        reason=None
        if record['state']=='published':
            reason='This result has already been published.'
        elif assessment_block(record['context']['rule']['configuration'],context['plan'] if context else None):
            reason=assessment_block(record['context']['rule']['configuration'],context['plan'] if context else None)
        elif db.execute('SELECT 1 FROM evaluation_archive_origin_v1 WHERE result_id=?',(rid,)).fetchone():
            reason='Imported historical evaluation; evaluate again before validation or publication.'
        elif self.store.withdrawn(db,sid):
            reason='This lab assignment has been withdrawn.'
        elif context_error:
            reason=context_error
        elif not is_current:
            reason='Evaluation rules or assigned objectives changed. Evaluate again.'
        elif latest['id']!=rid:
            reason='A newer evaluation exists. Open the latest result.'
        elif not self._fresh_evidence(db,sid,record):
            reason='Evidence or deployment changed. Evaluate again.'
        interim=provisional(record)
        partial_ready=reason is None and interim is not None and record['state']=='draft'
        if reason is None and record['result']['status']!='complete':
            reason=record['result'].get('message') or 'Incomplete evaluation. Evaluate again.'
        return {'current':is_current,'ready_for_transition':reason is None,
                'ready_for_partial_publication':partial_ready,'provisional':interim,
                'publication_kind':publication_kind(record),'transition_block_reason':reason}

    def _manual_evidence(self,db,sid,result,verify=False):
        artifacts=[]
        with TemporaryDirectory(prefix='ghde-rubric-') as tmp:
            for aid in referenced_ids(result):
                row=db.execute("""SELECT f.* FROM learning_artifacts f
                    JOIN learning_attempts a ON a.id=f.attempt_id
                    WHERE f.id=? AND a.session_id=?""",(aid,sid)).fetchone()
                if row is None:raise ValidationError('Artifact does not belong to this session or no longer exists')
                if verify:
                    stored=StoredArtifact(**{k:row[k] for k in ('id','name','kind','media_type','sha256','size_bytes','source_bytes','entry_count')})
                    dest=Path(tmp)/'verified'
                    self.learning.artifacts.export(stored,dest)
                    dest.unlink()
                artifacts.append({'artifact_id':aid,'attempt_id':row['attempt_id'],'name':row['name'],'sha256':row['sha256']})
        return {'kind':'manual_rubric','artifacts':artifacts}

    def manual_form(self,sid,evaluation_id=None,request_id=None):
        with self.learning.repository.connect():pass
        with self.store.transaction() as db:
            row=self.store.session(db,sid)
            ctx,editable,error=self._context(db,row,self._manifest(row['lab_id'],evaluation_id))
            cfg=ctx['rule']['configuration']
            if cfg['evaluator']!='manual_rubric':raise ValidationError('Not a manual rubric')
            if error:raise ValidationError(error)
            latest=self.store.latest(db,sid,cfg['id'])
            draft=None
            if latest and (latest['state']=='draft' or (latest['state']=='published' and provisional(latest) is not None)) and latest['context']['token']==ctx['token'] and not db.execute(
                    'SELECT 1 FROM evaluation_archive_origin_v1 WHERE result_id=?',(latest['id'],)).fetchone():
                draft=latest['result']['criteria']
            artifacts=[dict(a) for a in db.execute("""SELECT f.id,f.name,f.attempt_id,f.created_at
                FROM learning_artifacts f JOIN learning_attempts a ON a.id=f.attempt_id
                WHERE a.session_id=? ORDER BY f.created_at DESC,f.id LIMIT 501""",(sid,))]
            # Preserve references on a resumed draft even when older than the display limit.
            choices=artifacts[:500]
            if draft:
                existing={a['id'] for a in choices}
                for aid in referenced_ids({'criteria':draft}):
                    if aid not in existing:
                        a=db.execute("""SELECT f.id,f.name,f.attempt_id,f.created_at FROM learning_artifacts f
                            JOIN learning_attempts a ON a.id=f.attempt_id WHERE f.id=? AND a.session_id=?""",(aid,sid)).fetchone()
                        if a:choices.append(dict(a))
            if request_id is not None:
                from ...application.evaluation_requests import init as init_requests
                init_requests(db)
                req=db.execute('''SELECT * FROM evaluation_requests_v1 WHERE id=? AND session_id=?
                    AND evaluation_id=? AND context_token=? AND status IN ('pending','reviewing')''',
                    (request_id,sid,cfg['id'],ctx['token'])).fetchone()
                if not req:raise ValidationError('Review request is closed or no longer matches this rubric')
                aid=req['artifact_id']
                if aid and aid not in {a['id'] for a in choices}:
                    evidence=db.execute('''SELECT f.id,f.name,f.attempt_id,f.created_at FROM learning_artifacts f
                        JOIN learning_attempts a ON a.id=f.attempt_id WHERE f.id=? AND a.session_id=?''',(aid,sid)).fetchone()
                    if evidence:choices.append(dict(evidence))
            return {'configuration':cfg,'context_token':ctx['token'],
                    'expected_result_id':latest['id'] if latest else None,'draft':draft,
                    'artifacts':choices,'truncated':len(artifacts)>500}

    def save_manual(self,sid,data,evaluation_id=None):
        exact(data,('context_token','expected_result_id','scores'))
        with self.learning.repository.connect():pass
        with self.learning.sessions.operation_lock(),self.store.transaction() as db:
            row=self.store.session(db,sid)
            ctx,editable,error=self._context(db,row,self._manifest(row['lab_id'],evaluation_id))
            cfg=ctx['rule']['configuration']
            if cfg['evaluator']!='manual_rubric':raise ValidationError('Not a manual rubric')
            if error:raise ValidationError(error)
            if data['context_token']!=ctx['token']:raise ValidationError('Rubric changed; refresh')
            latest=self.store.latest(db,sid,cfg['id'])
            if data['expected_result_id']!=(latest['id'] if latest else None):
                raise ValidationError('A newer evaluation exists; reopen grading')
            result=adapter('manual_rubric').evaluate(cfg,ctx['plan'],data['scores']).json()
            evidence=self._manual_evidence(db,sid,result,verify=True)
            return self.store.append_result(db,sid,ctx,result,evidence)

    def check_targets(self,data):
        exact(data,('group_id','lab_id','targets','evaluation_id') if isinstance(data,dict) and 'evaluation_id' in data else ('group_id','lab_id','targets'))
        gid,lid=data['group_id'],data['lab_id']
        if not isinstance(gid,str) or not isinstance(lid,str):raise ValidationError('Select a group and lab')
        items=data['targets']
        if not isinstance(items,list) or not 1<=len(items)<=100:raise ValidationError('Select 1–100 participants')
        manifest=self._manifest(lid,data.get('evaluation_id'));seen=set()
        if manifest['evaluation']['evaluator']=='manual_rubric':
            raise ValidationError('Manual rubric requires individual grading')
        definition=self.learning.definition(lid)
        with self.store.transaction() as db:
            for target in items:
                exact(target,('session_id','context_token'))
                sid=identifier(target['session_id'])
                if sid in seen:raise ValidationError('Duplicate session')
                seen.add(sid)
                row=self.store.session(db,sid)
                if (row['group_id'],row['lab_id'])!=(gid,lid):raise ValidationError('Evaluation target outside selected group and lab')
                context,_,error=self._context(db,row,manifest,definition)
                if error:raise ValidationError(error)
                if assessment_block(manifest['evaluation'],context['plan']):
                    raise ValidationError(assessment_block(manifest['evaluation'],context['plan']))
                if target['context_token']!=context['token']:raise ValidationError('Evaluation configuration changed; refresh')
        return items

    def evaluate(self,data,log):
        self.check_targets(data)
        targets=[]
        for item in data['targets']:
            sid=item['session_id']
            row=self.learning.sessions.get_session(sid)
            result={'session_id':sid,'participant_id':row.participant_id,'status':'failed'}
            try:
                record=self._evaluate_one(sid,item['context_token'],data.get('evaluation_id'))
                result.update(result_id=record['id'],status=record['result']['status'],score_percent=record['result']['score_percent'])
            except (ValueError,OSError) as exc:result['error']=str(exc)[:1000]
            log(f"{row.participant_id}: {result['status']}")
            targets.append(result)
        complete=sum(r['status']=='complete' for r in targets)
        return {'status':'evaluated' if complete==len(targets) else 'partial' if complete else 'unavailable','targets':targets}

    def _evaluate_one(self,sid,token,evaluation_id=None):
        # Use the same lock as Docker lifecycle and evidence capture; the public
        # collect method still acquires its own lock for existing callers.
        with self.learning.sessions.operation_lock():
            with self.store.transaction() as db:
                row=self.store.session(db,sid);manifest=self._manifest(row['lab_id'],evaluation_id)
                context,_,error=self._context(db,row,manifest)
                if error or context['token']!=token:raise ValidationError(error or 'Evaluation configuration changed')
            config=context['rule']['configuration'];plan=context['plan'];evaluator=adapter(config['evaluator'])
            if config['evaluator']=='manual_rubric':raise ValidationError('Manual rubric requires individual grading')
            if assessment_block(config,plan):raise ValidationError(assessment_block(config,plan))
            evidence=None
            if plan.get('selection',{}).get('mode')=='none':
                result=EvaluationResult.unavailable('not_assigned','No assigned objectives')
            elif row['state']!='RUNNING':
                result=EvaluationResult.unavailable('unavailable','A RUNNING session is required for a fresh observation')
            else:
                try:
                    observation,evidence=self.capture_observation(row,context)
                    result=evaluator.evaluate(config,plan,observation)
                except (ValueError,OSError,KeyError,TypeError) as exc:
                    evidence=None
                    result=EvaluationResult.unavailable('unavailable',str(exc)[:500])
            with self.store.transaction() as db:
                current_row=self.store.session(db,sid);current_manifest=self._manifest(current_row['lab_id'],config['id'])
                current_context,_,error=self._context(db,current_row,current_manifest)
                if error or context['token']!=current_context['token']:
                    raise ValidationError('Evaluation configuration changed during collection; evaluate again')
                if evidence:
                    latest=self.store.latest_evidence(db,sid,config)
                    if latest is None or any(evidence[k]!=v for k,v in latest.items()):
                        raise ValidationError('Evidence changed during evaluation; evaluate again')
                return self.store.append_result(db,sid,context,result.json(),evidence)

    def transition(self,sid,rid,state,data):
        if state in ('validated','partial_published'):
            exact(data,('feedback','confirmed') if state=='partial_published' else ('feedback',)); feedback=data['feedback']
            if state=='partial_published' and data['confirmed'] is not True:raise ValidationError('Explicit partial publication confirmation required')
            if not isinstance(feedback,str) or len(feedback)>10000:raise ValidationError('Feedback must be text of at most 10000 characters')
        elif state=='published':
            exact(data,('confirmed',));feedback=''
            if data['confirmed'] is not True:raise ValidationError('Explicit publication confirmation required')
        else:raise ValidationError('Invalid evaluation transition')
        # Re-read the immutable evidence/hash before authorizing a transition.
        record=self.detail(sid,rid)
        partial=state=='partial_published'
        if partial:
            if not record['ready_for_partial_publication'] or not record['evidence']:
                raise ValidationError('Partial publication requires a current draft with a publishable intermediate score')
        elif record['result']['status']!='complete' or not record['evidence']:
            raise ValidationError('Incomplete evaluation cannot be validated or published')
        config=record['context']['rule']['configuration'];evidence=record['evidence']
        with self.learning.sessions.operation_lock():
            if config['evaluator']!='manual_rubric':
                attempt=self.learning.detail(evidence['attempt_id'])
                if attempt['session_id']!=sid:raise ValidationError('Evidence session mismatch')
                _,verified=adapter(config['evaluator']).observe(self.learning,attempt,config['collector_id'])
                if verified!=evidence:raise ValidationError('Evaluation evidence changed; reassess')
            with self.store.transaction() as db:
                row=self.store.session(db,sid);ctx,_,error=self._context(db,row,self._manifest(row['lab_id'],record['evaluation_id']))
                record=self.store.detail(db,sid,rid)
                latest=self.store.latest(db,sid,record['evaluation_id'])
                if db.execute('SELECT 1 FROM evaluation_archive_origin_v1 WHERE result_id=?',(rid,)).fetchone():
                    raise ValidationError('Imported historical evaluation; evaluate again before publication')
                if error or ctx['token']!=record['context']['token'] or latest['id']!=rid:
                    raise ValidationError('Evaluation is historical or configuration changed; evaluate again')
                if not self._fresh_evidence(db,sid,record):
                    raise ValidationError('Evidence or deployment changed; evaluate again')
                if record['state']!=('draft' if state in ('validated','partial_published') else 'validated'):
                    raise ValidationError('Invalid evaluation state transition')
                if config['evaluator']=='manual_rubric':
                    verified=self._manual_evidence(db,sid,record['result'],verify=True)
                    calculated=adapter('manual_rubric').evaluate(config,ctx['plan'],inputs_from_result(record['result'])).json()
                    if verified!=record['evidence'] or calculated!=record['result']:
                        raise ValidationError('Manual evaluation or evidence changed; reassess')
                if partial:
                    # Preserve the measured result; a complete interim publication
                    # is explicitly marked and does not imply final validation.
                    if provisional(record) is None:raise ValidationError('No intermediate score available')
                    if record['result']['status']=='complete' and supports_complete_interim(config):
                        db.execute('INSERT INTO evaluation_interim_publications_v1 VALUES (?)',(rid,))
                        self.store.transition(db,rid,'published',feedback)
                    else:
                        # Legacy manual partial format stays compatible.
                        self.store.transition(db,rid,'validated',feedback)
                        self.store.transition(db,rid,'published')
                else:self.store.transition(db,rid,state,feedback)
                updated=self.store.detail(db,sid,rid)
                return present_record(updated)

    @staticmethod
    def _participant_result(record):
        result=record['result'];cfg=record['context']['rule']['configuration'];interim=provisional(record)
        return {
            'evaluation_id':record['evaluation_id'],'title':cfg['title'],'version':record['number'],'published_at':record['published_at'],
            'score_percent':None if interim is not None else result['score_percent'],'earned_points':None if interim is not None else result['earned_points'],
            'max_points':None if interim is not None else result['max_points'],'passing_threshold':cfg['passing_threshold'],
            'passed':None if interim is not None else result['passed'],'feedback':record['feedback'],
            'publication_kind':publication_kind(record),'provisional':interim,'evaluator_kind':cfg['evaluator'],
            'criteria':[{**{k:c[k] for k in ('title','state','earned_points','max_points','excluded')}, **({'comment':c['comment']} if cfg['evaluator']=='manual_rubric' else {})} for c in result['criteria']]}

    def participant_data_contracts(self,sid):
        """Internal read-only export dispatch; never expose trainer rules or tokens."""
        with self.store.transaction() as db:
            row=self.store.session(db,sid)
            manifests,_=self.catalog.definitions(row['lab_id'])
            result={}
            if self.store.withdrawn(db,sid):return result
            for manifest in manifests:
                if not self._selection(db,row,manifest)['enabled']:continue
                try:
                    ctx,_,_=self._context(db,row,manifest)
                except (ValueError,OSError):continue
                evaluator=adapter(manifest['evaluation']['evaluator'])
                if getattr(evaluator,'preview_only',False) and not (getattr(evaluator,'participant_visible',False) and ctx['plan']['mode']=='instructor_led'):continue
                capability=evaluator.workspace
                result[manifest['evaluation']['id']]={
                    'kind':capability.collection_kind,'format':capability.collection_format,
                    'reader':getattr(evaluator,'participant_data_reader',None),
                    'token':ctx['token'],**({'reader_scoped':True} if getattr(evaluator,'participant_reader_scoped',False) else {})}
            return result

    def _participant_observation_contexts(self,sid):
        with self.store.transaction() as db:
            row=self.store.session(db,sid)
            if self.store.withdrawn(db,sid) or self._mode(db,row)!='instructor_led':
                return row,[]
            manifests,_=self.catalog.definitions(row['lab_id'])
            contexts=[]
            for m in manifests:
                cfg=m['evaluation'];evaluator=adapter(cfg['evaluator'])
                if not getattr(evaluator,'participant_observation',None) or not self._selection(db,row,m)['enabled']:continue
                try:ctx,_,error=self._context(db,row,m)
                except (ValueError,OSError,KeyError,TypeError):continue
                if not error:contexts.append(ctx)
            return row,contexts

    def supplemental_progress(self,sid,*,include_context=False):
        row,contexts=self._participant_observation_contexts(sid)
        out=[]
        for ctx in contexts:
            cfg=ctx['rule']['configuration'];evaluator=adapter(cfg['evaluator'])
            hook=getattr(evaluator,'supplemental_progress',None)
            if hook:
                try:
                    data=hook(self,row,cfg,ctx['plan'])
                except (ValueError,OSError,KeyError,TypeError):
                    data={'status':'unavailable','percent':None,'completed':None,'total':None,'unit':'stages','observed_at':None}
                out.append({'id':cfg['id'],'title':cfg['title'],'evaluator':cfg['evaluator'],
                            'weight':0,'weight_percent':0,'independent':True,**data,
                            **({'context_token':ctx['token']} if include_context else {})})
        return out

    def participant_observation_export(self,access_row,eid):
        sid=access_row['session_id'];row,contexts=self._participant_observation_contexts(sid)
        for ctx in contexts:
            cfg=ctx['rule']['configuration']
            if cfg['id']==eid:
                evaluator=adapter(cfg['evaluator'])
                data=evaluator.participant_observation(self,row,cfg,ctx['plan'])
                return {'session_id':sid,'provider':evaluator.participant_data_reader,
                        'status':'collected' if data else 'not_collected','data':data or {}}
        return {'session_id':sid,'status':'not_assigned','data':{}}

    def participant(self,row,offset=0):
        # Published scores only; separately expose current participant-safe assigned content.
        if type(offset) is not int or not 0<=offset<=1000000:
            raise ValidationError('Invalid history offset')
        sid=row['session_id']
        with self.store.transaction() as db:
            records=self.store.published_history(db,sid,51,offset)
            latest=self.store.published(db,sid)
            published_all=self.store.published_all(db,sid)
            # Even deassigned evaluators keep their published results; mark as historical.
            active={};assigned=[];composite_grade=None
            try:
                session=self.store.session(db,sid)
                manifests,_=self.catalog.definitions(session['lab_id'])
                active={m['evaluation']['id']:self._selection(db,session,m)['enabled'] for m in manifests}
                assigned=[{'evaluation_id':m['evaluation']['id'],'title':self._rule(db,m,session)['configuration']['title']}
                          for m in manifests if active[m['evaluation']['id']] and (not preview_evaluator(m['evaluation']['evaluator']) or (getattr(adapter(m['evaluation']['evaluator']),'participant_visible',False) and self._selection_view(db,session,manifests)['mode']=='instructor_led'))]
                from ...application.composite_grade import CompositeGradeEngine
                composite_grade=CompositeGradeEngine(self.learning,self).view_in_transaction(db,session,manifests,participant=True)
            except (ValueError,OSError):pass
            result={'session_id':sid,'composite_grade':composite_grade,
                    'published':self._participant_result(latest) if latest else None,
                    'assigned_evaluators':assigned,
                    'published_evaluations':[{**self._participant_result(r),'assigned':active.get(r['evaluation_id'],False)} for r in published_all],
                    'history':[self._participant_result(r) for r in records[:50]],
                    'has_more':len(records)>50}
        # Read observation artifacts outside the SQLite transaction. The hook
        # owns its participant-safe projection, never returns raw evidence.
        if offset==0 and assigned:
            try:
                session,contexts=self._participant_observation_contexts(sid)
                current={a['evaluation_id']:a for a in assigned}
                for ctx in contexts:
                    cfg=ctx['rule']['configuration']
                    project=getattr(adapter(cfg['evaluator']),'participant_assignment',None)
                    if project and cfg['id'] in current:
                        current[cfg['id']]['content']=project(self,session,cfg,ctx['plan'])
            except (ValueError,OSError,KeyError,TypeError):
                pass
        return result

