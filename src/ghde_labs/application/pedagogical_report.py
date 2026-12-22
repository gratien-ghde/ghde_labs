"""Private, offline human-readable report rendering. No external assets or scripts.

All display values are escaped. CSV text is protected from spreadsheet formulas.
Archive-relative links are generated from validated paths, never user-supplied URLs.
"""
import csv
import html
import io
from urllib.parse import quote

CSS = """
:root{color-scheme:light;--ink:#17263a;--sub:#526176;--line:#d8e2ed;--blue:#245e97;--bg:#f4f7fb}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,Arial,sans-serif}
main{width:min(1200px,94%);margin:36px auto 60px}header{border-bottom:3px solid var(--blue);padding-bottom:18px;margin-bottom:24px}
.brand{font-size:12px;letter-spacing:.09em;font-weight:700;color:var(--blue)}h1{font-size:30px;margin:8px 0}h2{font-size:21px;margin:26px 0 12px}h3{font-size:17px}
p{margin:8px 0}.muted{color:var(--sub);font-size:13px}a{color:var(--blue);overflow-wrap:anywhere}
.panel,details{background:white;border:1px solid var(--line);border-radius:8px;padding:16px;margin:12px 0}
summary{cursor:pointer;font-weight:650}summary:focus-visible,a:focus-visible{outline:2px solid var(--blue)}
details[open] summary{border-bottom:1px solid var(--line);padding-bottom:10px;margin-bottom:12px}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px}td,th{text-align:left;padding:9px 10px;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere}td{white-space:pre-wrap}th{background:#edf3fa}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;background:#f4f7fb;padding:8px;border-radius:4px}ul{padding-left:22px}
.bar{appearance:none;width:100%;height:12px;accent-color:var(--blue)}.progress{min-width:120px}.count{font-variant-numeric:tabular-nums}
@media print{body{background:white}main{width:100%;margin:0}.panel,details{break-inside:avoid}a{color:inherit}}
"""


def esc(value):
    return html.escape('—' if value is None else str(value),quote=True)


def link(path, label, download=False):
    return '<a href="'+esc(quote(path,safe='/'))+'"'+(' download' if download else '')+'>'+esc(label)+'</a>'


def page(title, subtitle, content):
    return ('<!doctype html><html lang="fr"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
            '<title>'+esc(title)+'</title><style>'+CSS+'</style></head><body><main>'
            '<header><div class="brand">GHDE FORMATION · ARCHIVE PÉDAGOGIQUE</div><h1>'+esc(title)+
            '</h1><p class="muted">'+esc(subtitle)+'</p></header>'+content+'</main></body></html>')


def table(headers, rows):
    return '<div class="scroll"><table><thead><tr>'+''.join('<th scope="col">'+esc(h)+'</th>' for h in headers)+ '</tr></thead><tbody>'+ ''.join('<tr>'+''.join('<td>'+cell+'</td>' for cell in row)+'</tr>' for row in rows)+'</tbody></table></div>'


def plain_table(headers, rows):
    return table(headers, ([esc(v) for v in row] for row in rows))


def config(r):
    return r['context']['rule']['configuration']


def score(r):
    value=r['result']['score_percent']
    if r.get('provisional'):
        return f"{r['provisional']['score_percent']:g} % (provisoire)"
    return '—' if value is None else f'{value:g} %'


def status_pass(r):
    value=None if r.get('provisional') is not None else r['result']['passed']
    return 'Non déterminé' if value is None else 'Réussi' if value else 'Non réussi'


def transition_date(r, state):
    return next((t['created_at'] for t in r['transitions'] if t['state']==state), None)


def evidence_list(r):
    ev=r.get('evidence') or {}
    return ev.get('artifacts',[]) if 'artifacts' in ev else [ev] if ev.get('artifact_id') else []


def evaluation_section(records, artifact_paths):
    if not records:
        return '<h2>Historique des évaluations</h2><p>Aucune évaluation enregistrée.</p>'
    grouped={}
    for r in records: grouped.setdefault(r['evaluation_id'],[]).append(r)
    out=['<h2>Historique complet des évaluations</h2><p class="muted">Toutes les versions enregistrées, y compris les brouillons et les anciennes affectations. Les notes ne sont pas agrégées entre évaluateurs.</p>']
    for eid, history in grouped.items():
        history=sorted(history,key=lambda r:r['number'])
        latest=history[-1]
        published=next((r for r in reversed(history) if r['state']=='published'),None)
        out.append('<section class="panel"><h3>'+esc(config(latest)['title'])+'</h3><p class="muted">'+esc(eid)+' · '+str(len(history))+' version(s)</p>')
        out.append('<p>Dernière version : <strong>'+esc(score(latest))+'</strong> · '+esc(latest['state'])+' · Dernière publication : <strong>'+esc(score(published) if published else None)+'</strong></p>')
        # A labelled horizontal bar for each successive measured version; unavailable scores stay blank.
        progress=[]
        for r in history:
            v=(r.get('provisional') or {}).get('score_percent',r['result']['score_percent'])
            bar='<progress class="bar" max="100" value="'+esc(v)+'" aria-label="'+esc(score(r))+'"></progress>' if type(v) in (int,float) and 0<=v<=100 else '—'
            progress.append([esc('#'+str(r['number'])),esc(r['state']),esc(score(r)),'<div class="progress">'+bar+'</div>',esc(r['created_at'])])
        out.append(table(['Version','État','Résultat','Progression','Date (UTC)'],progress))
        out.append('</section>')
        for r in reversed(history):
            cfg=config(r);result=r['result']
            out.append('<details><summary>'+esc(cfg['title'])+' · #'+str(r['number'])+' · '+esc(score(r))+' · '+esc(r['state'])+'</summary>')
            out.append(plain_table(['Propriété','Valeur'],[
                ('Identifiant',r['id']),('Évaluateur',cfg['evaluator']),('Date (UTC)',r['created_at']),
                ('État du calcul',result['status']),('Type de publication',r.get('publication_kind')),('Résultat',score(r)),('Points',str(result['earned_points'] if result['earned_points'] is not None else '—')+' / '+str(result['max_points'] if result['max_points'] is not None else '—')),('Points provisoires (barème total)',str(r['provisional']['earned_points'])+' / '+str(r['provisional']['max_points']) if r.get('provisional') else None),
                ('Seuil (%)',cfg.get('passing_threshold')),('Décision',status_pass(r)),('Méthode',cfg.get('scoring',{}).get('method','Grille manuelle' if cfg['evaluator']=='manual_rubric' else cfg['evaluator'])),
                ('Message',result.get('message')),('Validation (UTC)',transition_date(r,'validated')),('Publication (UTC)',transition_date(r,'published'))]))
            rows=[]
            for c in result['criteria']:
                refs=[]
                for aid in c.get('artifact_ids',[]):
                    refs.append(link(artifact_paths[aid],aid,True) if aid in artifact_paths else esc(aid))
                rows.append([esc(c.get('title',c.get('id',c.get('key')))),esc(c.get('description')),esc(c.get('difficulty')),esc(c.get('state')),esc(c.get('earned_points')),esc(c.get('max_points')),esc('Oui' if c.get('excluded') else 'Non'),esc(c.get('comment')),', '.join(refs) or '—'])
            out.append('<h3>Critères et barème historique</h3>'+table(['Critère','Description','Difficulté','État','Points','Maximum','Exclu','Commentaire','Preuves'],rows))
            if r['transitions']:
                out.append('<h3>Validation, publication et feedback</h3>'+plain_table(['État','Date (UTC)','Acteur','Feedback'],[(t['state'],t['created_at'],t['actor'],t['feedback']) for t in r['transitions']]))
            proofs=evidence_list(r)
            if proofs:
                out.append('<h3>Preuves associées</h3><ul>')
                for ev in proofs:
                    aid=ev.get('artifact_id');label=ev.get('name') or aid
                    name=link(artifact_paths[aid],label,True) if aid in artifact_paths else esc(label)+' (fichier non inclus)'
                    out.append('<li>'+name+' · ID '+esc(aid)+' · SHA-256 '+esc(ev.get('sha256'))+'</li>')
                out.append('</ul>')
            out.append('</details>')
    return ''.join(out)


def csv_text(headers, rows):
    """Excel-compatible UTF-8 BOM, semicolon separator, no executable cells."""
    out=io.StringIO(newline='')
    writer=csv.writer(out,delimiter=';',lineterminator='\r\n')
    def cell(v):
        if v is None:return ''
        if isinstance(v,str) and (v.lstrip().startswith(('=','+','-','@')) or v.startswith(('\t','\r','\n'))):
            return "'"+v
        return v
    writer.writerow(headers)
    for row in rows:writer.writerow([cell(v) for v in row])
    return out.getvalue().encode('utf-8-sig')


RESULT_HEADERS=['Participant','Session','Evaluation ID','Titre','Version','État','Calcul','Score (%)','Points','Maximum','Seuil (%)','Décision','Créé (UTC)','Validé (UTC)','Publié (UTC)','Feedback publication / validation','Message','Result ID','Type de publication','Score provisoire (%)','Points provisoires','Maximum provisoire']
CRITERIA_HEADERS=['Participant','Session','Evaluation ID','Version','Critère ID','Critère','Description','Difficulté','État','Points','Maximum','Exclu','Commentaire','Artefacts','Result ID']


def result_rows(participant, records):
    for r in records:
        v=r['result'];cfg=config(r)
        yield [participant,r['session_id'],r['evaluation_id'],cfg['title'],r['number'],r['state'],v['status'],None if r.get('provisional') is not None else v['score_percent'],None if r.get('provisional') is not None else v['earned_points'],None if r.get('provisional') is not None else v['max_points'],cfg.get('passing_threshold'),status_pass(r),r['created_at'],transition_date(r,'validated'),transition_date(r,'published'),next((t['feedback'] for t in r['transitions'] if t['state']=='validated' or r.get('interim_publication') and t['state']=='published'),''),v.get('message'),r['id'],r.get('publication_kind'),(r.get('provisional') or {}).get('score_percent'),(r.get('provisional') or {}).get('earned_points'),(r.get('provisional') or {}).get('max_points')]


def criterion_rows(participant, records):
    for r in records:
        for c in r['result']['criteria']:
            yield [participant,r['session_id'],r['evaluation_id'],r['number'],c.get('id',c.get('key')),c.get('title'),c.get('description'),c.get('difficulty'),c.get('state'),c.get('earned_points'),c.get('max_points'),bool(c.get('excluded')),c.get('comment'),', '.join(c.get('artifact_ids',[])),r['id']]
