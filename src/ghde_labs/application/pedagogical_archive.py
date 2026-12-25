"""Trainer-only export of a selected, readable offline pedagogical dossier.

No live runtime call, extraction or execution of participant files. Only verified
stored snapshots, bounded correction files from the lab, and pinned results.
The separate V1 backup/import contract stays unchanged.
"""
import hashlib
import json
import unicodedata
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from ..learning.artifacts import _portable_name, _open_file, CHUNK
from ..learning.repository import now
from ..validation import ValidationError
from .learning_archive import (_init, _identity, _rows, _artifact, _uuid,
                               evaluation_history_data, MAX_ROWS, MAX_MANIFEST, MAX_ARTIFACTS)
from .workspace_export import latest_snapshot, _copy_archive, MAX_EXPORT_BYTES, MAX_EXPORT_ENTRIES
from . import pedagogical_report as report
from .composite_progress import CompositeProgressEngine
from .composite_grade import CompositeGradeEngine

CONTENTS = ('workspace','resources','corrections','evaluations','artifacts','activities')


def validate_contents(data):
    chosen=data.get('contents') if isinstance(data,dict) else None
    if not isinstance(chosen,list) or not chosen or any(type(c) is not str or c not in CONTENTS for c in chosen) or len(set(chosen))!=len(chosen):
        raise ValidationError('Select at least one valid archive content category')
    return [c for c in CONTENTS if c in chosen]


def _consume(budget,size,entries=1):
    budget['bytes']+=size;budget['entries']+=entries
    if budget['bytes']>MAX_EXPORT_BYTES or budget['entries']>MAX_EXPORT_ENTRIES:
        raise ValidationError('Pedagogical archive exceeds 512 MiB or 100000 entries; select fewer participants or categories')


def _write(z,budget,name,content):
    raw=content.encode('utf-8') if isinstance(content,str) else content
    if len(raw)>MAX_MANIFEST:
        raise ValidationError('An archive report exceeds 32 MiB; select fewer participants')
    _consume(budget,len(raw));z.writestr(name,raw)


def _json(data):
    return json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2).encode('utf-8')


def _folder_names(targets):
    counts={}
    for t in targets:
        key=unicodedata.normalize('NFC',t['participant_id']).casefold()
        counts[key]=counts.get(key,0)+1
    folders={}
    for t in targets:
        name=_portable_name(t['participant_id'])
        if counts[unicodedata.normalize('NFC',name).casefold()]>1:
            name=_portable_name(name+'-'+_uuid(t['id']))
        folders[t['id']]='participants/'+name
    # Guard against collisions with another already-suffixed participant ID.
    if len({unicodedata.normalize('NFC',p).casefold() for p in folders.values()})!=len(folders):
        folders={t['id']:'participants/'+_uuid(t['id']) for t in targets}
    return folders


def _verified(learning,a,payload):
    try:
        learning.artifacts.export(_artifact(a),payload)
    except (ValueError,OSError) as exc:
        raise ValidationError('Cannot verify archived artifact '+a['name']+' ('+a['id']+'). Restore its original bytes or deselect this category.') from exc


def _corrections(z,budget,engine,lab_id):
    # Re-use the exact same fixed lab correction directory and allowlist as
    # explicit trainer publication, but do not publish anything to a session.
    listing=engine.list_corrections(lab_id)
    root=engine._correction_root(lab_id) if listing['files'] else None
    _consume(budget,0);z.writestr('correction/',b'')
    for f in listing['files']:
        name=_portable_name(f['name'])
        _consume(budget,f['size_bytes'])
        digest=hashlib.sha256();size=0
        with _open_file(root/name) as source,z.open('correction/'+name,'w') as dest:
            while chunk:=source.read(CHUNK):
                size+=len(chunk)
                if size>f['size_bytes']:
                    raise ValidationError('Correction changed during archive: '+name)
                digest.update(chunk);dest.write(chunk)
        if size!=f['size_bytes'] or digest.hexdigest()!=f['sha256']:
            raise ValidationError('Correction changed during archive: '+name)
    return {'path':'correction/','source':'current reference files from the lab (not a historical release snapshot)','files':listing['files']}


def _snapshot(learning,target):
    try:return latest_snapshot(learning,target['id'])
    except (ValueError,OSError) as exc:
        raise ValidationError(target['participant_id']+': '+str(exc)+'. Collect workspace again or deselect workspace and resources.') from exc


def _progress_label(value):
    return '—' if value is None else f'{value:.2f} %'


def _progress_section(progress):
    if not progress:return ''
    return ('<h2>Progression du parcours</h2><section class="panel"><p>Progression globale : '+report.esc(_progress_label(progress['global']['percent']))+
            ' · '+report.esc(progress['global']['status'])+'</p><p class="muted">Mesures enregistrées au moment de l’export, distinctes des notes. Aucun relevé en direct.</p>'+
            report.plain_table(['Évaluateur','Traités','Total','Progression','Poids','État'],[
                (c['title'],c['completed'],c['total'],_progress_label(c['percent']),_progress_label(c['weight_percent']),c['status']) for c in progress['components']])+
            '<p>'+report.link('evaluations/progress.json','Progression JSON',True)+'</p></section>')


def _grade_label(grade):
    g=grade['global']
    value=g['score_percent'] if g['status']=='final' else g['provisional_score_percent']
    return _progress_label(value)


def _grade_section(grade):
    if not grade:return ''
    return ('<h2>Note globale du lab</h2><section class="panel"><p>'+
            report.esc(_grade_label(grade))+' · '+report.esc(grade['global']['status'])+'</p>'+
            '<p class="muted">Projection à l’export, uniquement sur les publications actuelles. Les évaluations en attente restent dans le barème global.</p>'+
            report.plain_table(['Évaluateur','Poids','Note publiée','État','Version'],[
                (c['title'],_progress_label(c['weight_percent']),_progress_label(c['score_percent']),c['status'],c['version']) for c in grade['components']])+
            '<p>'+report.link('evaluations/composite-grade.json','Note composite JSON',True)+'</p></section>')


def _participant_index(target, folder, snapshots, correction, chosen, records, artifacts, progress=None, grade=None, activities=None):
    esc=report.esc
    body=['<p>'+report.link('../../index.html','Retour au groupe')+'</p>']
    body.append('<h2>Contenu archivé</h2><section class="panel">')
    if snapshots:
        body.append('<p>Capture #'+esc(snapshots['number'])+' · '+esc(snapshots['collected_at'])+' (UTC)</p><ul>')
        for item in snapshots['roots']:
            path=item['path']
            relative=path[len(folder)+1:] if path.startswith(folder+'/') else '../../'+path
            body.append('<li>'+report.link(relative,item['root'])+' · '+esc(item['file_count'])+' fichier(s) · '+esc(item['directory_count'])+' dossier(s)</li>')
        body.append('</ul>')
    if correction:
        body.append('<p>'+report.link('../../correction/','Corrigés de référence')+' · '+str(len(correction['files']))+' fichier(s). Référence présente sur le serveur au moment de l’export.</p>')
    if 'evaluations' in chosen:
        body.append('<p>'+report.link('evaluations/history.html','Historique complet des évaluations')+' · '+str(len(records))+' version(s)</p>')
        body.append('<p>'+report.link('evaluations/history.csv','Résultats CSV',True)+' · '+report.link('evaluations/criteria.csv','Critères CSV',True)+' · '+report.link('evaluations/history.json','Historique JSON',True)+'</p>')
    if 'artifacts' in chosen:
        body.append('<p>'+str(len(artifacts))+' artefact(s) historique(s) :</p>')
        if artifacts:
            body.append(report.table(['Nom','Tentative','Date (UTC)','Octets','SHA-256'],[
                [report.link(a['archive_path'][len(folder)+1:],a['name'],True),esc(a['attempt_id']),esc(a['created_at']),esc(a['size_bytes']),esc(a['sha256'])] for a in artifacts]))
    body.append('</section><p class="muted">Les fichiers des participants sont archivés sans exécution. N’ouvrir les livrables que s’ils sont de confiance.</p>')
    if activities is not None:
        body.append('<h2>Activités pédagogiques</h2><p>'+report.link('activities.html','Programme et historique des révisions')+' · '+report.link('activities.json','JSON',True)+'</p>')
    body.append(_progress_section(progress))
    body.append(_grade_section(grade))
    if records:
        last={}
        for r in records:last[r['evaluation_id']]=r
        body.append('<h2>Dernières versions enregistrées</h2>'+report.plain_table(['Évaluateur','Version','Résultat','État'],[(report.config(r)['title'],r['number'],report.score(r),r['state']) for r in last.values()]))
    return report.page(target['display_name'],target['participant_id']+' · '+target['lab_id'],''.join(body))


def export_pedagogical_archive(learning, targets, group_id, lab_id, chosen, correction_factory):
    """Call under the local lifecycle lock, with server-validated session scope."""
    chosen=validate_contents({'contents':chosen})
    ids=[t['id'] for t in targets]
    if not ids:raise ValidationError('Select participants')
    folders=_folder_names(targets)
    # Freeze all evaluation metadata and artifact rows from one database view.
    with learning.repository.connect() as db,db:
        db.execute('BEGIN IMMEDIATE');_init(db)
        sessions=[_identity(db,sid) for sid in ids]
        history=evaluation_history_data(db,sessions) if 'evaluations' in chosen else None
        grading=CompositeGradeEngine(learning)
        grades={t['id']:grading.view_in_transaction(db,grading.store.session(db,t['id']),
                grading.evaluation.catalog.definitions(t['lab_id'])[0]) for t in targets} if history is not None else {}
        if history is not None and len(_json(history))>MAX_MANIFEST:
            raise ValidationError('Evaluation history exceeds 32 MiB; select fewer participants')
        policy_data={}
        if history is not None:
            from .evaluation_policy import EvaluationPolicyService
            policies=EvaluationPolicyService(learning)
            size=0
            for sid in ids:
                snapshot=policies.export_view(db,sid)
                size+=len(_json(snapshot))
                if size>MAX_MANIFEST:raise ValidationError('Workflow policy history exceeds 32 MiB; select fewer participants')
                policy_data[sid]=snapshot
        activity_data={}
        if 'activities' in chosen:
            from .pedagogy import PedagogyService
            activity_service=PedagogyService(learning)
            size=0
            for sid in ids:
                snapshot=activity_service.export_view(db,sid)
                size+=len(_json(snapshot))
                if size>MAX_MANIFEST:raise ValidationError('Activity history exceeds 32 MiB; select fewer participants')
                activity_data[sid]=snapshot
        attempts=_rows(db,'learning_attempts','session_id',ids) if 'artifacts' in chosen else []
        artifacts=_rows(db,'learning_artifacts','attempt_id',[a['id'] for a in attempts]) if attempts else []
        if len(artifacts)>MAX_ARTIFACTS or len(attempts)+len(artifacts)>MAX_ROWS:
            raise ValidationError('Too many collected artifacts; select fewer participants')
    by_session={sid:[] for sid in ids};by_attempt={a['id']:a['session_id'] for a in attempts}
    for a in artifacts:by_session[by_attempt[a['attempt_id']]].append(a)
    results={sid:[] for sid in ids}
    for r in (history or {}).get('evaluations',[]):results[r['session_id']].append(r)
    progression={t['id']:CompositeProgressEngine(learning).view(t['id']) for t in targets} if history is not None else {}
    captures={}
    if 'workspace' in chosen or 'resources' in chosen:
        captures={t['id']:_snapshot(learning,t) for t in targets}
    # Share only byte-identical verified captures; different resources stay scoped.
    shared_resources=('resources' in chosen and len({a['ressources']['sha256'] for _,a in captures.values()})==1)
    temp=TemporaryDirectory(prefix='ghde-pedagogical-')
    path=Path(temp.name)/'pedagogical.zip';payload=Path(temp.name)/'verified'
    budget={'bytes':0,'entries':0};timestamp=now()
    manifest={'kind':'ghde-pedagogical-archive','schema_version':1,'exported_at':timestamp,
              'group_id':group_id,'lab_id':lab_id,'contents':chosen,'restorable':False,
              'participants':[],'corrections':None}
    group_rows=[]
    try:
        with ZipFile(path,'w',compression=ZIP_DEFLATED,compresslevel=3) as z:
            correction=_corrections(z,budget,correction_factory(),lab_id) if 'corrections' in chosen else None
            manifest['corrections']=correction
            shared_inventory=None
            for target,identity in zip(targets,sessions):
                sid=target['id'];folder=folders[sid];records=results[sid]
                record={**identity,'display_name':target['display_name'],'folder':folder,'snapshot':None,'artifacts':[],
                        'evaluation_count':len(records) if history is not None else None}
                if sid in captures:
                    attempt,roots=captures[sid]
                    snap={'attempt_id':attempt['id'],'number':attempt['number'],'collected_at':attempt['created_at'],'roots':[]}
                    for key,root in [('workspace','workspace'),('resources','ressources')]:
                        if key not in chosen:continue
                        a=roots[root];prefix=root if root=='ressources' and shared_resources else folder+'/'+root
                        _verified(learning,a,payload)
                        try:
                            if root=='ressources' and shared_resources and shared_inventory is not None:
                                inventory=shared_inventory
                            else:
                                inventory=_copy_archive(payload,z,prefix,a,budget)
                                if root=='ressources' and shared_resources:shared_inventory=inventory
                        finally:payload.unlink(missing_ok=True)
                        snap['roots'].append({'root':root,'path':prefix+'/','artifact_id':a['id'],'sha256':a['sha256'],'source_bytes':a['source_bytes'],**inventory})
                    record['snapshot']=snap
                artifact_paths={}
                if 'artifacts' in chosen:
                    for a in sorted(by_session[sid],key=lambda a:(a['created_at'],a['id'])):
                        aid=_uuid(a['id']);name=_portable_name(a['name'])
                        if a['kind']=='directory':name=_portable_name(name+'.zip')
                        member=folder+'/artifacts/'+_uuid(a['attempt_id'])+'/'+aid+'/'+name
                        _consume(budget,a['size_bytes'])
                        _verified(learning,a,payload)
                        try:z.write(payload,member)
                        finally:payload.unlink(missing_ok=True)
                        artifact_paths[aid]='../'+member[len(folder)+1:]
                        record['artifacts'].append({**a,'archive_path':member})
                if history is not None:
                    prefix=folder+'/evaluations/'
                    record['progression']=progression[sid]
                    record['composite_grade']=grades[sid]
                    _write(z,budget,prefix+'composite-grade.json',_json(grades[sid]))
                    _write(z,budget,prefix+'progress.json',_json(progression[sid]))
                    requests=[r for r in history.get('evaluation_requests',[]) if r['session_id']==sid]
                    subset={**history,'sessions':[identity],'evaluations':records,'evaluation_requests':requests}
                    _write(z,budget,prefix+'history.json',_json(subset))
                    _write(z,budget,prefix+'history.csv',report.csv_text(report.RESULT_HEADERS,report.result_rows(target['participant_id'],records)))
                    _write(z,budget,prefix+'criteria.csv',report.csv_text(report.CRITERIA_HEADERS,report.criterion_rows(target['participant_id'],records)))
                    content='<p>'+report.link('../index.html','Retour au participant')+' · '+report.link('history.csv','CSV',True)+' · '+report.link('history.json','JSON',True)+'</p>'
                    content+=report.evaluation_section(records,artifact_paths)
                    result_versions={r['id']:r['number'] for r in records}
                    if requests:
                        content+='<h2>Demandes d’évaluation / réévaluation</h2>'+report.plain_table(
                            ['Date (UTC)','Évaluateur','Critères','Commentaire','Statut','Capture','Résultat publié','Résolution'],
                            [(r['created_at'],r['title'],', '.join(c['title'] for c in r['criteria']),
                              r['comment'],r['status'],r['artifact_id'] or '—',
                              result_versions.get(r['result_id'],'—'),r['resolution']) for r in requests])

                    workflow=policy_data[sid]
                    _write(z,budget,prefix+'workflow-policies.json',_json(workflow))
                    content+='<h2>Politiques d’évaluation (configuration au moment de l’export)</h2><p>Intentions configurées ; le parcours autonome reste inactif. Ces révisions ne constituent pas le contexte des notes historiques.</p><p>'+report.link('workflow-policies.json','Politiques et révisions JSON',True)+'</p>'
                    def policy_row(p):
                        v=p.get('configured_policy',{})
                        return (p['evaluation_id'],p.get('revision'),p.get('source'),p['status'],v.get('mode'),v.get('partial_publication'),v.get('final_validation'),v.get('final_publication'))
                    content+=report.plain_table(['Évaluateur','Révision','Source','État','Mode','Publication partielle','Validation finale','Publication finale'],[policy_row(p) for p in workflow['policies']])
                    content+=report.plain_table(['Évaluateur','Révision','Date (UTC)','Mode','Publication partielle','Validation finale','Publication finale'],[(r['evaluation_id'],r['revision'],r['created_at'],r['policy']['mode'],r['policy']['partial_publication'],r['policy']['final_validation'],r['policy']['final_publication']) for r in workflow['revisions']])
                    _write(z,budget,prefix+'history.html',report.page('Historique des évaluations',target['display_name']+' · '+target['participant_id']+' · '+lab_id,content))
                    group_rows.extend(report.result_rows(target['participant_id'],records))
                if sid in activity_data:
                    programme=activity_data[sid]
                    _write(z,budget,folder+'/activities.json',_json(programme))
                    effective=programme['effective']
                    content='<p>'+report.link('index.html','Retour au participant')+' · '+report.link('activities.json','Révisions JSON',True)+'</p>'
                    content+='<p>État : '+report.esc(effective.get('status','not_configured'))+' · Révision '+report.esc(effective.get('revision',0))+'</p>'
                    for a in effective['activities']:
                        content+='<h2>'+report.esc(a['title'])+'</h2><p>'+report.esc(a['description'])+'</p>'
                        content+=report.plain_table(['Activité','Active','Durée'],[(a['id'],a['enabled'],a['duration_minutes'])])
                        for label,items in [('Objectifs',a['objectives']),('Prérequis',a['prerequisites']),('Consignes',a['instructions']),('Applications',a['applications']),('Références d’évaluation',a['evaluations'])]:
                            if items:content+='<h3>'+label+'</h3><ul>'+''.join('<li>'+report.esc(x)+'</li>' for x in items)+'</ul>'
                        content+=report.plain_table(['Ressource','Source','Chemin'],[(r['title'],r['source'],r['path']) for r in a['resources']])
                        content+=report.plain_table(['Livrable','Chemin','Attendu'],[(d['title'],d['path'],d['required']) for d in a['deliverables']])
                    content+='<h2>Historique de configuration</h2>'+report.plain_table(['Révision','Source','Date','Empreinte'],[(r['revision'],r['source'],r['created_at'],r['manifest_sha256']) for r in programme['revisions']])
                    _write(z,budget,folder+'/activities.html',report.page('Activités pédagogiques',target['display_name'],content))
                    record['activities']={'revision':effective.get('revision',0),'status':effective.get('status','not_configured'),'history_count':len(programme['revisions']),'path':folder+'/activities.json'}
                _write(z,budget,folder+'/index.html',_participant_index(target,folder,record['snapshot'],correction,chosen,records,record['artifacts'],record.get('progression'),record.get('composite_grade'),activity_data.get(sid)))
                manifest['participants'].append(record)
            body=['<p class="muted">Export privé formateur · '+report.esc(timestamp)+' (UTC) · '+report.esc(lab_id)+'</p>']
            body.append('<section class="panel"><h2>Participants</h2><p>'+str(len(targets))+' participant(s) · '+report.esc(', '.join(chosen))+'</p>')
            rows=[]
            for record in manifest['participants']:
                rows.append([report.link(record['folder']+'/index.html',record['display_name']),report.esc(record['participant_id']),
                             report.esc(record['snapshot']['collected_at'] if record['snapshot'] else None),report.esc(record['evaluation_count']),report.esc(len(record['artifacts']) if 'artifacts' in chosen else None)])
            body.append(report.table(['Participant','Identifiant','Capture (UTC)','Versions évaluées','Artefacts'],rows)+'</section>')
            if correction:body.append('<p>'+report.link('correction/','Corrigés de référence')+'</p>')
            if shared_resources:body.append('<p>'+report.link('ressources/','Ressources communes')+'</p>')
            if history is not None:
                body.append('<h2>Progression globale</h2><p class="muted">Progression composite des objectifs, pas une note.</p>'+report.table(['Participant','Progression','État'],[
                    [report.link(folders[t['id']]+'/index.html',t['display_name']),report.esc(_progress_label(progression[t['id']]['global']['percent'])),report.esc(progression[t['id']]['global']['status'])] for t in targets]))
                body.append('<h2>Notes globales du lab</h2><p>'+report.link('group-composite-grades.csv','Notes composites CSV',True)+'</p>'+report.table(['Participant','Note globale','État'],[
                    [report.link(folders[t['id']]+'/index.html',t['display_name']),report.esc(_grade_label(grades[t['id']])),report.esc(grades[t['id']]['global']['status'])] for t in targets]))
                _write(z,budget,'group-composite-grades.csv',report.csv_text(['Participant','Session','Note définitive (%)','Note provisoire (%)','État','Évaluateurs définitifs','Évaluateurs requis','Révision des poids'],[
                    (t['participant_id'],t['id'],grades[t['id']]['global']['score_percent'],grades[t['id']]['global']['provisional_score_percent'],grades[t['id']]['global']['status'],grades[t['id']]['global']['final_count'],grades[t['id']]['global']['required_count'],grades[t['id']]['weights_revision']) for t in targets]))
                _write(z,budget,'group-results.csv',report.csv_text(report.RESULT_HEADERS,group_rows))
                body.append('<h2>Synthèse des résultats</h2><p>'+report.link('group-results.csv','Télécharger toutes les versions (CSV)',True)+'</p><p class="muted">Dernière version enregistrée et dernière version publiée, par instance, séparées de la note composite ci-dessus.</p>')
                rows=[]
                for t in targets:
                    grouped={}
                    for r in results[t['id']]:grouped.setdefault(r['evaluation_id'],[]).append(r)
                    for eid,rs in grouped.items():
                        latest=rs[-1];published=next((r for r in reversed(rs) if r['state']=='published'),None)
                        rows.append([report.link(folders[t['id']]+'/evaluations/history.html',t['display_name']),report.esc(report.config(latest)['title']),report.esc(eid),report.esc('#'+str(latest['number'])),report.esc(report.score(latest)),report.esc(latest['state']),report.esc(report.score(published) if published else None),report.esc('#'+str(published['number']) if published else None)])
                body.append(report.table(['Participant','Évaluateur','ID','Version','Résultat','État','Publié','Version publiée'],rows))
            body.append('<p class="muted">Dossier de consultation hors ligne, pas une sauvegarde restaurable. La restauration utilise le ZIP technique séparé.</p>')
            _write(z,budget,'index.html',report.page('Groupe '+group_id,lab_id,''.join(body)))
            _write(z,budget,'metadata/manifest.json',_json(manifest))
        filename='GHDE-'+_portable_name(group_id)+'-'+_portable_name(lab_id)+'-'+timestamp[:10]+'.zip'
        # Keep the attachment name portable even for unusually long IDs.
        if len(filename.encode('utf-8'))>240:filename='GHDE-pedagogical-'+timestamp[:10]+'.zip'
        return temp,path,filename
    except BaseException:
        temp.cleanup();raise
