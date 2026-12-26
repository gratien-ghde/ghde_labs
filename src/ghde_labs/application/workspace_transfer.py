"""Participant file transfer use cases, independent of HTTP, scoring and publication."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
import re
import json
from contextlib import ExitStack, contextmanager

from ..learning.deliverables import targets_from_activities
from ..learning.evaluation.models import identifier
from ..models import SessionState
from ..validation import ValidationError

MAX_ARCHIVE = 116 * 1024 * 1024


class TransferRejected(ValidationError):
    """A deliberately public, fixed user-facing rejection reason."""


class WorkspaceTransfer:
    def __init__(self, sessions, runtime_factory, activities, *, evaluation_contracts, observation_readers):
        self.sessions, self.runtime_factory, self.activities = sessions, runtime_factory, activities
        self.evaluation_contracts=evaluation_contracts
        self.observation_readers=dict(observation_readers)

    def _activities(self, sid):
        view=self.activities(sid,participant=True)
        if not view.get('supported'):return []
        return [{**activity,'enabled':True,'evaluations':[e['id'] for e in activity['evaluations']]}
                for activity in view['activities']]

    def linked_evaluations(self, sid):
        activities=self._activities(sid)
        ids={eid for a in activities for eid in a['evaluations']}
        linked=[]
        for eid in sorted(ids):
            try:
                if targets_from_activities(activities,eid):linked.append(eid)
            except ValidationError:
                # An invalid plan for one evaluator must not hide other actions.
                continue
        return linked

    def evaluation_data_options(self,sid):
        contracts=self.evaluation_contracts(sid)
        # An invalid Activities configuration must not hide observation downloads.
        try:linked=set(self.linked_evaluations(sid))
        except (ValueError,OSError,KeyError,TypeError):linked=set()
        options=[]
        for eid,contract in contracts.items():
            if ((contract['kind'],contract['format'])==('deliverables','zip') and eid in linked
                or (contract['kind'],contract['format'])==('observation','json')
                and contract['reader'] in self.observation_readers):
                options.append({'evaluation_id':eid,'format':contract['format']})
        return options

    @contextmanager
    def _operation_lock(self):
        # Retry acquisition only, never replay an operation that may have committed.
        with ExitStack() as stack:
            for attempt in range(4):
                try:
                    stack.enter_context(self.sessions.operation_lock())
                    break
                except ValidationError as exc:
                    if str(exc)!='Another local lifecycle command is active; retry later':raise
                    if attempt==3:raise TransferRejected(
                        'Le laboratoire est occupé par une autre opération. Réessayez dans quelques secondes.') from exc
            yield

    def _observation(self,sid,eid,contract,authorize,stage):
        row=authorize()
        reader=self.observation_readers[contract['reader']]
        result=reader(row,eid) if contract.get('reader_scoped') else reader(row)
        current=authorize()
        if result.get('data',{}).get('source')=='live' and current['state']!='RUNNING':
            raise TransferRejected('Le laboratoire a changé d’état pendant la collecte ; réessayez.')
        if self.evaluation_contracts(sid).get(eid)!=contract:
            raise TransferRejected('La configuration de l’évaluation a changé ; réessayez.')
        if result.get('session_id')!=sid or result.get('provider')!=contract['reader']:
            raise TransferRejected('Données d’évaluation indisponibles.')
        if result.get('status')!='collected':
            messages={'busy':'Collecte en cours. Réessayez dans quelques secondes.',
                      'not_running':'Démarrez le laboratoire ; aucune observation enregistrée disponible.',
                      'not_assigned':'Aucun objectif attribué à cette évaluation.',
                      'definition_changed':'La configuration a changé ; réessayez.'}
            raise TransferRejected(messages.get(result.get('status'),'Données d’évaluation indisponibles. Réessayez.'))
        # Export the participant projection, not trainer evidence or scores.
        doc={**result['data'],'evaluation_id':eid}
        path=stage/'evaluation.json'
        path.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        authorize()
        return path,'evaluation-'+eid+'.json'

    def execute(self, sid, operation, authorize, *, source=None, confirmation=None, evaluation_id=None):
        if operation not in ('workspace','resources','corrections','all','preview','restore','deliverables','evaluation-data'):
            raise ValidationError('Invalid transfer operation')
        if operation in ('preview','restore'):
            if source is None or not 0<source.stat().st_size<=MAX_ARCHIVE:
                raise ValidationError('Archive size invalid')
            if operation=='restore' and (not isinstance(confirmation,tuple) or len(confirmation)!=2 or
                  not all(isinstance(x,str) and re.fullmatch('[a-f0-9]{64}',x) for x in confirmation)):
                raise ValidationError('Restore requires a valid confirmation')
        temp=TemporaryDirectory(prefix='ghde-participant-transfer-')
        try:
            stage=Path(temp.name)
            contract=None
            if operation in ('deliverables','evaluation-data'):
                authorize()
                eid=identifier(evaluation_id)
                contract=self.evaluation_contracts(sid).get(eid)
                if not contract:raise TransferRejected('Évaluation non attribuée ou indisponible.')
                if operation=='evaluation-data' and (contract['kind'],contract['format'])==('observation','json') and contract['reader'] in self.observation_readers:
                    # The progress reader owns its lifecycle lock; never nest it.
                    result,filename=self._observation(sid,eid,contract,authorize,stage)
                    return temp,result,filename
                if (contract['kind'],contract['format'])!=('deliverables','zip'):
                    raise TransferRejected('Export de données indisponible pour cette évaluation.')
                operation='deliverables'
            # The same lifecycle lock used by other runtime operations prevents
            # replacing or stopping the container during a transfer.
            with self._operation_lock():
                authorize()
                session=self.sessions.get_session(sid)
                if session.state!=SessionState.RUNNING:
                    raise TransferRejected('Démarrez le laboratoire avant le transfert.')
                runtime=self.runtime_factory()
                if operation=='deliverables':
                    if self.evaluation_contracts(sid).get(eid)!=contract:
                        raise TransferRejected('La configuration de l’évaluation a changé ; réessayez.')
                    activity=self._activities(sid)
                    targets=targets_from_activities(activity,eid)
                    if not targets:
                        raise TransferRejected('Aucun livrable associé à cette évaluation.')
                    # Download the current production, including partial work.
                    # This is not a training collection attempt or grading action.
                    spec={'service':'workstation','type':'deliverables',
                          'targets':[{**target,'required':False} for target in targets]}
                    try:capture=runtime.capture(session,spec,stage)
                    except ValidationError as exc:
                        if str(exc)=='No deliverable files available; all optional targets are absent':
                            raise TransferRejected('Aucun livrable disponible à cet emplacement.') from exc
                        raise
                    if (targets_from_activities(self._activities(sid),eid)!=targets or
                            self.evaluation_contracts(sid).get(eid)!=contract):
                        raise TransferRejected('Les activités associées ont changé ; réessayez.')
                    result=stage/'deliverables.zip'
                    files=iter(capture.files)
                    with ZipFile(result,'w',ZIP_DEFLATED,compresslevel=1) as out:
                        for item in capture.metadata['deliverables']:
                            if item['status']=='missing_optional':continue
                            path=next(files)
                            prefix=item['path']
                            if path.is_dir():
                                out.writestr(prefix+'/',b'')
                                for child in sorted(path.rglob('*')):
                                    name=prefix+'/'+child.relative_to(path).as_posix()
                                    if child.is_dir():out.writestr(name+'/',b'')
                                    else:out.write(child,name)
                            else:out.write(path,prefix)
                        if not out.namelist():raise TransferRejected('Aucun livrable disponible à cet emplacement.')
                    filename='livrables-'+eid+'.zip'
                else:
                    result=runtime.workspace_transfer(session,operation,stage,source,confirmation,authorize)
                    filename={'workspace':'workspace.zip','resources':'ressources.zip','corrections':'corrections.zip','all':'ghde-export-complet.zip'}.get(operation)
                authorize()
            if operation in ('preview','restore'):
                temp.cleanup()
                return result
            return temp,result,filename
        except BaseException:
            temp.cleanup()
            raise
