"""Evaluation orchestration over a registered adapter, pinned rules and evidence."""
from ...validation import ValidationError
from .catalog import EvaluationCatalog
from .models import EvaluationResult, digest, exact, identifier
from .registry import adapter
from .repository import SQLiteEvaluationStore


def settings_of(config):
    return {k:config[k] for k in ('scoring','passing_threshold')}


def summary(record, context=None):
    if record is None:return None
    r=record['result']
    return {**{k:record[k] for k in ('id','number','evaluation_id','state','created_at','validated_at','published_at')},
            **{k:r[k] for k in ('status','earned_points','max_points','score_percent','passed','message')},
            'title':record['context']['rule']['configuration']['title'],
            'passing_threshold':record['context']['rule']['configuration']['passing_threshold'],
            'current':context is not None and record['context']['token']==context['token']}


class EvaluationEngine:
    def __init__(self,learning,collection_factory=None):
        self.learning=learning
        self.catalog=EvaluationCatalog(learning.catalog.root)
        self.store=SQLiteEvaluationStore(learning.sessions)
        self.collection_factory=collection_factory

    def _manifest(self,lab_id):
        manifest=self.catalog.get(lab_id)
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

    def lab(self,lab_id):
        manifest=self.catalog.get(lab_id)
        if manifest is None:return {'supported':False}
        with self.store.transaction() as db:
            rule=self._rule(db,manifest)
        return {'supported':True,**rule,'editable':True}

    def configure_lab(self,lab_id,data):
        exact(data,('expected_token','settings'))
        manifest=self._manifest(lab_id)
        with self.store.transaction() as db:
            old=self._rule(db,manifest)
            if data['expected_token']!=old['token']:raise ValidationError('Evaluation rules changed; refresh')
            settings=None if data['settings'] is None else adapter(manifest['evaluation']['evaluator']).settings(data['settings'])
            self.store.append_rule(db,'lab',lab_id,manifest,settings)
            return {'supported':True,**self._rule(db,manifest),'editable':True}

    def _context(self,db,row,manifest,definition=None):
        if row['lab_version']!=manifest['lab_version']:
            raise ValidationError('Evaluation definition differs from assigned lab version')
        rule=self._rule(db,manifest,row)
        cfg=rule['configuration']
        plan=adapter(cfg['evaluator']).plan(self.learning,db,row,cfg,definition)
        withdrawn=self.store.withdrawn(db,row['id'])
        locked=plan.get('mode')=='autonomous' and row['state']!='NEW'
        editable=not withdrawn and row['state'] not in ('DESTROYING','EXPIRED') and not locked
        error=None
        if plan.get('mode')=='autonomous':
            # No automatic commercial workflow yet. A pre-provision explicit
            # participant rule is the stable contract; inherited live defaults
            # must never silently change a running autonomous assignment.
            override=self.store.rule(db,'session',row['id'],manifest)
            if override['settings'] is None or override['manifest_sha256']!=manifest['manifest_sha256']:
                error='Autonomous evaluation requires a participant rule saved before provisioning, under this manifest version.'
        if withdrawn:error='Withdrawn assignments are read-only.'
        context={'rule':rule,'plan':plan}
        context['token']=digest(context)
        return context,editable,error

    def session_rule(self,sid):
        with self.store.transaction() as db:
            row=self.store.session(db,sid)
            manifest=self.catalog.get(row['lab_id'])
            if manifest is None:return {'supported':False}
            context,editable,error=self._context(db,row,manifest)
            return {'supported':True,**context['rule'],'editable':editable,'error':error,
                    'context_token':context['token'],'mode':context['plan'].get('mode')}

    def configure_session(self,sid,data):
        exact(data,('expected_token','settings'))
        with self.store.transaction() as db:
            row=self.store.session(db,sid);manifest=self._manifest(row['lab_id'])
            context,editable,error=self._context(db,row,manifest)
            if not editable:raise ValidationError('Evaluation configuration is locked or withdrawn')
            if data['expected_token']!=context['rule']['token']:raise ValidationError('Evaluation rules changed; refresh')
            settings=None if data['settings'] is None else adapter(manifest['evaluation']['evaluator']).settings(data['settings'])
            self.store.append_rule(db,'session',sid,manifest,settings)
            context,editable,error=self._context(db,row,manifest)
            return {'supported':True,**context['rule'],'editable':editable,'error':error,
                    'context_token':context['token'],'mode':context['plan'].get('mode')}

    def scope(self,gid,lid):
        manifest=self.catalog.get(lid)
        rows=self.learning.repository.dashboard_sessions(gid,lid)
        if not rows:raise ValidationError('No sessions for this group and lab')
        if manifest is None:return {'supported':False}
        result=[]
        definition=self.learning.definition(lid)
        with self.store.transaction() as db:
            for item in rows:
                row=self.store.session(db,item['id'])
                ctx=None;editable=False;error=None
                try:ctx,editable,error=self._context(db,row,manifest,definition)
                except (ValueError,OSError) as exc:error=str(exc)
                latest=self.store.latest(db,row['id'],manifest['evaluation']['id'])
                result.append({'session_id':row['id'],'participant_id':row['participant_id'],
                    'display_name':item['display_name'],'session_state':row['state'],'withdrawn':bool(item.get('withdrawn')),
                    'configuration':ctx['rule'] if ctx else None,'context_token':ctx['token'] if ctx else None,
                    'editable':editable,'error':error,'latest':summary(latest,ctx),
                    'published':summary(self.store.published(db,row['id']),ctx)})
        return {'supported':True,'participants':result,'title':manifest['evaluation']['title']}

    def history(self,sid,offset=0):
        if type(offset) is not int or not 0<=offset<=1000000:raise ValidationError('Invalid history offset')
        with self.store.transaction() as db:
            row=self.store.session(db,sid);ctx=None
            try:
                manifest=self.catalog.get(row['lab_id'])
                if manifest:ctx,_,_=self._context(db,row,manifest)
            except (ValueError,OSError):pass
            records=self.store.history(db,sid,51,offset)
            return {'results':[summary(r,ctx) for r in records[:50]],'has_more':len(records)>50}

    def _fresh_evidence(self,db,sid,record):
        evidence=record['evidence']
        if not evidence:return False
        config=record['context']['rule']['configuration']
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
                current_context,_,context_error=self._context(db,row,self._manifest(row['lab_id']))
            except (ValueError,OSError) as exc:context_error=str(exc)
            is_current=current_context is not None and current_context['token']==record['context']['token']
            latest=self.store.latest(db,sid,record['evaluation_id'])
            reason=None
            if record['state']=='published':
                reason='This result has already been published.'
            elif db.execute('SELECT 1 FROM evaluation_archive_origin_v1 WHERE result_id=?',(rid,)).fetchone():
                reason='Imported historical evaluation; evaluate again before validation or publication.'
            elif record['result']['status']!='complete':
                reason=record['result'].get('message') or 'Incomplete evaluation. Evaluate again.'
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
            return {**record,'current':is_current,'ready_for_transition':reason is None,
                    'transition_block_reason':reason}

    def check_targets(self,data):
        exact(data,('group_id','lab_id','targets'))
        gid,lid=data['group_id'],data['lab_id']
        if not isinstance(gid,str) or not isinstance(lid,str):raise ValidationError('Select a group and lab')
        items=data['targets']
        if not isinstance(items,list) or not 1<=len(items)<=100:raise ValidationError('Select 1–100 participants')
        manifest=self._manifest(lid);seen=set()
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
                record=self._evaluate_one(sid,item['context_token'])
                result.update(result_id=record['id'],status=record['result']['status'],score_percent=record['result']['score_percent'])
            except (ValueError,OSError) as exc:result['error']=str(exc)[:1000]
            log(f"{row.participant_id}: {result['status']}")
            targets.append(result)
        complete=sum(r['status']=='complete' for r in targets)
        return {'status':'evaluated' if complete==len(targets) else 'partial' if complete else 'unavailable','targets':targets}

    def _evaluate_one(self,sid,token):
        # Use the same lock as Docker lifecycle and evidence capture; the public
        # collect method still acquires its own lock for existing callers.
        with self.learning.sessions.operation_lock():
            with self.store.transaction() as db:
                row=self.store.session(db,sid);manifest=self._manifest(row['lab_id'])
                context,_,error=self._context(db,row,manifest)
                if error or context['token']!=token:raise ValidationError(error or 'Evaluation configuration changed')
            config=context['rule']['configuration'];plan=context['plan'];evaluator=adapter(config['evaluator'])
            evidence=None
            if plan.get('selection',{}).get('mode')=='none':
                result=EvaluationResult.unavailable('not_assigned','No assigned objectives')
            elif row['state']!='RUNNING':
                result=EvaluationResult.unavailable('unavailable','A RUNNING session is required for a fresh observation')
            else:
                try:
                    attempt=self.learning.start_attempt(sid,config['exercise_id'],expected_manifest_sha256=plan['manifest_sha256'])
                    if attempt['exercise_definition']!=plan['exercise_definition']:
                        raise ValidationError('Assignment changed before evaluation collection')
                    capture=self.collection_factory().collect_locked(attempt['id'],config['collector_id'])
                    if capture['status']!='collected':
                        raise ValidationError('Fresh progress collection failed; inspect collection history')
                    observation,evidence=evaluator.observe(self.learning,attempt,config['collector_id'])
                    result=evaluator.evaluate(config,plan,observation)
                except (ValueError,OSError,KeyError,TypeError) as exc:
                    evidence=None
                    result=EvaluationResult.unavailable('unavailable',str(exc)[:500])
            with self.store.transaction() as db:
                current_row=self.store.session(db,sid);current_manifest=self._manifest(current_row['lab_id'])
                current_context,_,error=self._context(db,current_row,current_manifest)
                if error or context['token']!=current_context['token']:
                    raise ValidationError('Evaluation configuration changed during collection; evaluate again')
                if evidence:
                    latest=self.store.latest_evidence(db,sid,config)
                    if latest is None or any(evidence[k]!=v for k,v in latest.items()):
                        raise ValidationError('Evidence changed during evaluation; evaluate again')
                return self.store.append_result(db,sid,context,result.json(),evidence)

    def transition(self,sid,rid,state,data):
        if state=='validated':
            exact(data,('feedback',)); feedback=data['feedback']
            if not isinstance(feedback,str) or len(feedback)>10000:raise ValidationError('Feedback must be text of at most 10000 characters')
        elif state=='published':
            exact(data,('confirmed',));feedback=''
            if data['confirmed'] is not True:raise ValidationError('Explicit publication confirmation required')
        else:raise ValidationError('Invalid evaluation transition')
        # Re-read the immutable evidence/hash before authorizing a transition.
        record=self.detail(sid,rid)
        if record['result']['status']!='complete' or not record['evidence']:
            raise ValidationError('Incomplete evaluation cannot be validated or published')
        config=record['context']['rule']['configuration'];evidence=record['evidence']
        with self.learning.sessions.operation_lock():
            attempt=self.learning.detail(evidence['attempt_id'])
            if attempt['session_id']!=sid:raise ValidationError('Evidence session mismatch')
            _,verified=adapter(config['evaluator']).observe(self.learning,attempt,config['collector_id'])
            if verified!=evidence:raise ValidationError('Evaluation evidence changed; reassess')
            with self.store.transaction() as db:
                row=self.store.session(db,sid);ctx,_,error=self._context(db,row,self._manifest(row['lab_id']))
                record=self.store.detail(db,sid,rid)
                latest=self.store.latest(db,sid,record['evaluation_id'])
                if db.execute('SELECT 1 FROM evaluation_archive_origin_v1 WHERE result_id=?',(rid,)).fetchone():
                    raise ValidationError('Imported historical evaluation; evaluate again before publication')
                if error or ctx['token']!=record['context']['token'] or latest['id']!=rid:
                    raise ValidationError('Evaluation is historical or configuration changed; evaluate again')
                if not self._fresh_evidence(db,sid,record):
                    raise ValidationError('Evidence or deployment changed; evaluate again')
                if record['state']!=('draft' if state=='validated' else 'validated'):
                    raise ValidationError('Invalid evaluation state transition')
                self.store.transition(db,rid,state,feedback)
                return self.store.detail(db,sid,rid)

    @staticmethod
    def _participant_result(record):
        result=record['result'];cfg=record['context']['rule']['configuration']
        return {
            'title':cfg['title'],'version':record['number'],'published_at':record['published_at'],
            'score_percent':result['score_percent'],'earned_points':result['earned_points'],
            'max_points':result['max_points'],'passing_threshold':cfg['passing_threshold'],
            'passed':result['passed'],'feedback':record['feedback'],
            'criteria':[{k:c[k] for k in ('title','state','earned_points','max_points','excluded')} for c in result['criteria']]}

    def participant(self,row,offset=0):
        # Published results only; never include host IDs, evidence, rules or drafts.
        if type(offset) is not int or not 0<=offset<=1000000:
            raise ValidationError('Invalid history offset')
        sid=row['session_id']
        with self.store.transaction() as db:
            records=self.store.published_history(db,sid,51,offset)
            latest=self.store.published(db,sid)
            return {'session_id':sid,
                    'published':self._participant_result(latest) if latest else None,
                    'history':[self._participant_result(r) for r in records[:50]],
                    'has_more':len(records)>50}
