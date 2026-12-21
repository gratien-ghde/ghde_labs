(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  const scope=location.pathname.match(/^\/participant\/s\/([a-f0-9-]{36})\/$/);
  const sessionId=scope?scope[1]:null, base=sessionId?location.pathname+'api/':'/participant/api/';
  async function api(path,action,data){const options={cache:'no-store',credentials:'same-origin'};if(action)Object.assign(options,{method:'POST',headers:{'Content-Type':'application/json','X-GHDE-Action':action},body:JSON.stringify(data)});const r=await fetch(base+path,options),v=await r.json();if(!r.ok){const e=Error(v.detail||`HTTP ${r.status}`);e.status=r.status;throw e;}return v;}
  let progressRequest=0,evaluationRequest=0;
  function signedOut(){window.GHDEParticipantChat?.disconnect();progressRequest++;evaluationRequest++;$('participant-evaluation').hidden=true;$('evaluation-results').replaceChildren();$('evaluation-refresh').disabled=false;$('progress-refresh').disabled=false;$('participant-progress').hidden=true;$('progress-results').replaceChildren(); $('session').hidden=true;$('logout').hidden=true;$('activation').hidden=false;$('apps').replaceChildren();$('apps-empty').hidden=true;$('assigned-objectives').replaceChildren();$('title').textContent='Votre espace de formation';$('subtitle').textContent='Accès individuel'; }
  const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);if(cls)n.className=cls;return n;};
  function card(a){
    const div=node('article',undefined,'app');
    const path=a.path||(a.url?new URL(a.url).pathname:'/'), segment=path.split('/').filter(Boolean)[0];
    const label=a.type==='editor'?'Éditeur et fichiers':a.type==='terminal'?'Terminal Linux':
      a.service==='juice-shop'?'Juice Shop':
      segment==='WebGoat'?'WebGoat':segment==='WebWolf'?'WebWolf':segment||a.service;
    const description=a.type==='editor'?'Espace de travail':a.type==='terminal'?'Ligne de commande':
      a.service==='juice-shop'?'Challenges OWASP':
      segment==='WebGoat'?'Leçons pratiques':segment==='WebWolf'?'Application complémentaire':path;
    const info=node('div',undefined,'app-info');
    info.append(node('h3',label),node('span',description,'muted'));
    let link;
    if(a.endpoint){
      link=node('button','Ouvrir ↗','open');link.type='button';
      link.onclick=async()=>{const tab=window.open('about:blank','_blank');if(tab)tab.opener=null;try{const v=await api('launch','gateway-launch',{endpoint:a.endpoint});if(tab)tab.location.replace(v.url);else location.assign(v.url);}catch(e){if(tab)tab.close();$('feedback').textContent=e.message;}};
    }else{
      const u=new URL(a.url);if(u.protocol!=='http:'||u.hostname!=='127.0.0.1')return null;
      link=node('a','Ouvrir ↗','open');link.href=u.href;link.target='_blank';link.rel='noopener noreferrer';
    }
    link.setAttribute('aria-label','Ouvrir '+label+' (nouvel onglet)');
    div.append(info,link);return div;
  }
  function showApplications(access){
    // Keep the workspace tools together, then retain the lab's own application order.
    const rank=a=>a.type==='terminal'?0:a.type==='editor'?1:2;
    const cards=[...access].sort((a,b)=>rank(a)-rank(b)).map(card).filter(Boolean);
    $('apps').replaceChildren(...cards);
    $('apps-empty').hidden=cards.length>0;
  }
  function assigned(config){
    const root=$('assigned-objectives');
    root.replaceChildren();
    if(!config){
      root.append(node('p','Suivez les consignes de votre formateur pour les activités de ce laboratoire.','muted'));
      return;
    }
    const selection=config.profile['juice-shop'];
    const juice=node('div',undefined,'pathway-item');
    juice.append(node('h3','Juice Shop'));
    juice.append(node('p',selection.mode==='all'?'Tous les challenges disponibles':selection.mode==='none'?'Non demandé dans ce parcours':selection.keys.length+' challenges demandés','muted'));
    if(selection.mode==='selected'&&selection.keys.length){
      const details=node('details',undefined,'pathway-details'),list=node('ul');
      details.append(node('summary','Objectifs attribués ('+selection.keys.length+')'));
      for(const key of selection.keys){
        const name=config.labels?.['juice-shop']?.[key];
        list.append(node('li',name&&name!==key?name+' ('+key+')':key));
      }
      details.append(list);juice.append(details);
    }
    const goat=node('div',undefined,'pathway-item');
    goat.append(node('h3','WebGoat'),node('p','Leçons pratiques de sécurité applicative. Créez votre propre compte dans WebGoat ; aucun mot de passe à transmettre au formateur.','muted'));
    root.append(juice,goat);
  }
  const progressMessages={
    not_collected:'Aucun relevé disponible. Actualisez votre progression lorsque le laboratoire est démarré.',
    not_recorded:'La dernière collecte n’a pas encore de résultat.',
    not_assigned:'Aucun challenge Juice Shop n’est demandé dans ce parcours.',
    definition_changed:'Vos objectifs ont changé. Actualisez de nouveau votre progression.',
    failed:'La dernière lecture n’a pas abouti. Réessayez.',
    not_running:'Le laboratoire doit être démarré pour consulter votre progression en direct.',
    busy:'Le laboratoire est occupé ou vient d’être actualisé. Réessayez dans quelques secondes.',
    unavailable:'La progression est momentanément indisponible. Réessayez.'
  };
  const challengeStates={solved:'Résolu',unsolved:'À réaliser',disabled:'Désactivé',missing:'Introuvable',unknown:'Non vérifié'};
  function renderProgress(data){
    if(data.session_id!==sessionId)throw Error('La progression ne correspond pas à cette invitation.');
    const root=$('progress-results');root.replaceChildren();root.hidden=true;
    $('progress-provider').textContent=data.supported?(data.source==='stored'?'Juice Shop · dernier relevé enregistré':'Juice Shop · progression en direct'):'';
    if(!data.supported){$('progress-status').textContent='Aucun suivi automatique de progression disponible pour ce laboratoire.';return;}
    if(data.status!=='collected'||!data.summary){
      $('progress-status').textContent=progressMessages[data.status]||progressMessages.unavailable;
      return;
    }
    const s=data.summary;
    $('progress-status').textContent=(data.source==='stored'?'Dernier relevé enregistré : ':'Dernière actualisation : ')+new Date(data.observed_at).toLocaleString()+' · Observation, pas une note.';
    const metrics=node('div',undefined,'progress-metrics');
    const hasAvailable=s.available_count>0;
    const value=hasAvailable?Math.round(100*s.solved/s.available_count):null;
    const stats=[
      ['Challenges résolus',hasAvailable?s.solved+' / '+s.available_count:'—','is-solved'],
      ['Progression',hasAvailable?value+' %':'—','']
    ];
    for(const [label,stat,cls] of stats){
      const metric=node('div',undefined,'progress-stat'+(cls?' '+cls:''));
      metric.append(node('span',label,'muted'),node('strong',stat));metrics.append(metric);
    }
    root.append(metrics);
    if(hasAvailable){
      const bar=node('progress');bar.max=s.available_count;bar.value=s.solved;bar.setAttribute('aria-label','Challenges résolus sur les challenges disponibles');
      root.append(bar);
    }else root.append(node('p','Aucun objectif disponible dans le dernier relevé.','muted'));
    root.append(node('p',s.requested_count+' objectifs demandés · '+s.unsolved+' à réaliser','progress-count'));
    const issues=[['désactivés',s.disabled],['introuvables',s.missing],['non vérifiés',s.unknown]].filter(([,n])=>n>0);
    if(issues.length)root.append(node('p','Hors du calcul de progression : '+issues.map(([label,n])=>n+' '+label).join(' · '),'muted'));
    const details=node('details',undefined,'progress-details');
    const summary=node('summary','Afficher les challenges ('+data.challenges.length+')');
    details.addEventListener('toggle',()=>{summary.textContent=(details.open?'Masquer les challenges':'Afficher les challenges')+' ('+data.challenges.length+')';});
    details.append(summary);
    const list=node('ul',undefined,'challenge-list');
    for(const c of data.challenges){
      const item=node('li',undefined,'challenge-row');const identity=node('div');
      identity.append(node('strong',c.name||c.key));
      if(c.category||c.difficulty)identity.append(node('small',[c.category,c.difficulty?'Difficulté '+c.difficulty+'/6':null].filter(Boolean).join(' · '),'muted'));
      item.append(identity,node('span',challengeStates[c.state]||'Non vérifié','challenge-state state-'+(Object.hasOwn(challengeStates,c.state)?c.state:'unknown')));list.append(item);
    }
    details.append(list);root.append(details);root.hidden=false;
  }
  async function loadProgress(){
    const panel=$('participant-progress'),refresh=$('progress-refresh');
    if(refresh.disabled)return;
    const generation=++progressRequest;
    panel.hidden=false;refresh.disabled=true;
    $('progress-results').replaceChildren();$('progress-results').hidden=true;
    $('progress-status').textContent='Chargement de votre progression…';
    try{
      const data=await api('progress/refresh','participant-progress-refresh',{});
      if(generation!==progressRequest)return;
      renderProgress(data);
    }catch(error){
      if(generation!==progressRequest)return;
      if(error.status===401){signedOut();$('feedback').textContent='Une invitation valide est nécessaire.';}
      else $('progress-status').textContent=progressMessages.unavailable;
    }finally{
      if(generation===progressRequest)refresh.disabled=false;
    }
  }
  async function loadEvaluation(){
    const generation=++evaluationRequest,panel=$('participant-evaluation'),root=$('evaluation-results'),refresh=$('evaluation-refresh');
    refresh.disabled=true;
    try{
      const data=await api('evaluation');
      if(generation!==evaluationRequest)return;
      if(data.session_id!==sessionId)throw Error('Évaluation de session incorrecte.');
      root.replaceChildren();
      const p=data.published;
      panel.hidden=false;
      const pending=(data.assigned_evaluators||[]).filter(a=>!(data.published_evaluations||[]).some(r=>r.evaluation_id===a.evaluation_id));
      function showPending(){for(const a of pending){
        const card=node('div',undefined,'progress-details');card.append(node('strong',a.title),node('p','En attente d’un résultat publié','muted'));root.append(card);
      }}
      if(!p){$('evaluation-status').textContent='Aucun résultat publié par le formateur.';showPending();return;}
      const latest=data.published_evaluations||[p],currentKeys=new Set(latest.map(x=>JSON.stringify([x.evaluation_id,x.version,x.published_at])));
      $('evaluation-status').textContent=latest.length>1?latest.length+' évaluations publiées':'Résultat publié le '+new Date(p.published_at).toLocaleString()+' · Évaluation n° '+p.version;
      function renderResult(p,target){
      const metrics=node('div',undefined,'progress-metrics'),score=node('div',undefined,'progress-stat is-solved'),points=node('div',undefined,'progress-stat');
      const pct=n=>Number(n).toLocaleString('fr-FR',{maximumFractionDigits:2})+' %';
      score.append(node('span',p.title,'muted'),node('strong',pct(p.score_percent)));
      points.append(node('span','Points obtenus','muted'),node('strong',p.earned_points+' / '+p.max_points));
      metrics.append(score,points);target.append(metrics);
      if(p.passed!==null)target.append(node('p',(p.passed?'Objectif atteint':'Objectif non atteint')+' · Seuil '+pct(p.passing_threshold),'muted'));
      if(p.feedback)target.append(node('h3','Retour du formateur'),node('p',p.feedback));
      const details=node('details',undefined,'progress-details'),list=node('ul',undefined,'challenge-list');
      details.append(node('summary','Détail des critères ('+p.criteria.length+')'));
      for(const c of p.criteria){
        const li=node('li',undefined,'challenge-row');li.append(node('strong',c.title),node('span',c.excluded?'Exclu du barème (désactivé)':(c.earned_points??'—')+' / '+(c.max_points??'—')+' points','muted'));if(c.comment)li.append(node('p',c.comment,'muted'));list.append(li);
      }
      details.append(list);target.append(details);
      }
      if(latest.length===1){if(latest[0].assigned===false)root.append(node('p','Évaluateur retiré — résultat historique','muted'));renderResult(latest[0],root);}
      else for(const entry of latest){
        const card=node('section',undefined,'progress-details');
        card.append(node('h3',entry.title),node('p','Évaluation n° '+entry.version+' · '+new Date(entry.published_at).toLocaleString()+(entry.assigned===false?' · Historique (évaluateur retiré)':''),'muted'));
        renderResult(entry,card);root.append(card);
      }
      showPending();
      const older=node('details',undefined,'progress-details');
      older.append(node('summary','Historique des évaluations publiées'));
      const items=node('div'),loadMore=node('button','Afficher les évaluations précédentes');
      loadMore.type='button';
      older.append(items,loadMore);root.append(older);
      let offset=0;
      function appendHistory(page,first){
        const records=page.history||[];
        const old=data.published_evaluations?records.filter(entry=>!currentKeys.has(JSON.stringify([entry.evaluation_id,entry.version,entry.published_at]))):(first?records.slice(1):records);
        for(const entry of old){
          const card=node('details',undefined,'progress-details');
          card.append(node('summary',(data.published_evaluations?entry.title+' · ':'')+'Évaluation n° '+entry.version+' · '+Number(entry.score_percent).toLocaleString('fr-FR')+' % · '+new Date(entry.published_at).toLocaleString()));
          renderResult(entry,card);items.append(card);
        }
        offset+=records.length;
        loadMore.hidden=!page.has_more;
        if(first&&!old.length&&!page.has_more)items.append(node('p','Aucun résultat antérieur publié.','muted'));
      }
      appendHistory(data,true);
      loadMore.onclick=async()=>{
        loadMore.disabled=true;
        try{
          const next=await api('evaluation?offset='+offset);
          if(generation!==evaluationRequest)return;
          if(next.session_id!==sessionId)throw Error('Évaluation de session incorrecte.');
          appendHistory(next,false);
        }catch(e){
          if(generation!==evaluationRequest)return;
          if(e.status===401)signedOut();
          else $('evaluation-status').textContent='Impossible de charger les résultats antérieurs. Réessayez.';
        }finally{loadMore.disabled=false;}
      };
    }catch(error){
      if(generation!==evaluationRequest)return;
      if(error.status===401){signedOut();$('feedback').textContent='Une invitation valide est nécessaire.';}
      else {root.replaceChildren();panel.hidden=false;$('evaluation-status').textContent='Évaluation momentanément indisponible.';}
    }finally{if(generation===evaluationRequest)refresh.disabled=false;}
  }
  async function load(){try{const d=await api('session');if(d.session_id!==sessionId)throw Error('La session affichée ne correspond pas à cette invitation.');$('activation').hidden=true;$('session').hidden=false;$('logout').hidden=false;$('title').textContent=`Bienvenue, ${d.display_name}`;$('subtitle').textContent=d.group_name+' · Participant : '+d.participant_id;$('lab').textContent=`${d.lab_id} · ${d.lab_version}`;$('status').textContent=d.availability==='READY'?'Environnement disponible':`Environnement indisponible · ${d.state}`;$('status').classList.toggle('ready',d.availability==='READY');$('session-state').textContent=d.state;$('session-state').classList.toggle('ready',d.availability==='READY');$('expiry').textContent='Accès valable jusqu’au '+new Date(d.expires_at*1000).toLocaleString();assigned(d.appsec);showApplications(d.access);window.GHDEParticipantChat?.connect(sessionId);$('feedback').textContent='';void loadProgress();void loadEvaluation();}catch(e){signedOut();$('feedback').textContent=e.status===401?'Une invitation valide est nécessaire.':e.message;}}
  async function start(){const token=location.hash.slice(1);if(token){history.replaceState(null,'',location.pathname);try{const activated=await api('activate','participant-activate',{token});
    const expected='/participant/s/'+activated.session_id+'/';
    if(activated.path!==expected||!/^\/participant\/s\/[a-f0-9-]{36}\/$/.test(expected)||(sessionId&&activated.session_id!==sessionId))throw Error('Invitation invalide pour cette session.');
    if(!sessionId){location.replace(expected);return;}
    }catch(e){signedOut();$('feedback').textContent=e.message;return;}}await load();}
  document.addEventListener('ghde-chat-expired',()=>{signedOut();$('feedback').textContent='Une invitation valide est nécessaire.';});
  $('progress-refresh').onclick=loadProgress;$('evaluation-refresh').onclick=loadEvaluation;$('refresh').onclick=load;$('logout').onclick=async()=>{try{await api('logout','participant-logout',{});signedOut();$('feedback').textContent='Vous êtes déconnecté. Demandez une nouvelle invitation pour vous reconnecter.';}catch(e){$('feedback').textContent=e.message;}};start();
})();
