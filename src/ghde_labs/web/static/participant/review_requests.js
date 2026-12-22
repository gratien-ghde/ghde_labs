(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
  const labels={pending:'En attente',reviewing:'En cours de correction',completed:'Traitée',cancelled:'Annulée'};
  let connection=null,generation=0,busy=false;
  const panel=$('participant-review-requests'),root=$('review-requests-content'),status=$('review-requests-status');
  const message=text=>{status.textContent=text;};
  function button(text,fn){const b=el('button',text);b.type='button';b.onclick=fn;return b;}
  function card(req){
    const block=el('section',undefined,'progress-details review-request-card');
    const heading=el('div',undefined,'progress-heading');heading.append(el('strong',req.title),el('span',labels[req.status]||req.status,'review-request-state '+req.status));block.append(heading);
    block.append(el('p',new Date(req.created_at).toLocaleString('fr-FR')+' · '+req.criteria.map(c=>c.title).join(', '),'muted'));
    if(req.comment)block.append(el('p',req.comment,'review-request-comment'));
    if(req.has_snapshot)block.append(el('p','Capture du workspace jointe (version conservée).','muted'));
    if(!req.current)block.append(el('p','La grille a changé. Demandez au formateur de clôturer cette demande avant d’en envoyer une nouvelle.','muted'));
    if(req.published_version!=null)block.append(el('p',(req.status==='completed'?'Résultat associé : ':'Résultat publié : ')+'évaluation n° '+req.published_version,'muted'));
    if(req.resolution)block.append(el('p',req.resolution,'review-request-comment'));
    if(req.status==='pending')block.append(button('Annuler la demande',async()=>{
      if(!confirm('Annuler cette demande ? Les fichiers déjà remis restent archivés.'))return;
      await mutate('evaluation-requests/'+encodeURIComponent(req.id)+'/cancel','participant-evaluation-request-cancel',{reason:'Annulée par le participant.'});
    }));
    return block;
  }
  async function mutate(path,action,data){
    if(busy||!connection)return;
    const c=connection;busy=true;const g=++generation;
    panel.querySelectorAll('button,input,textarea').forEach(n=>n.disabled=true);
    message(data.snapshot?'Capture du workspace et envoi en cours…':'Envoi en cours…');
    try{
      await c.api(path,action,data);
      if(connection!==c||generation!==g)return;
      busy=false;await refresh('Demande enregistrée.');
    }catch(e){
      if(connection!==c||generation!==g)return;
      busy=false;await refresh('La demande n’a pas pu être confirmée : '+e.message);
    }finally{if(connection===c)busy=false;}
  }
  function render(data){
    root.replaceChildren();
    panel.hidden=!data.evaluators.length&&!data.requests.length;
    const active=data.requests.filter(r=>['pending','reviewing'].includes(r.status));
    for(const req of active)root.append(card(req));
    for(const evaluator of data.evaluators){
      if(!evaluator.can_request){
        if(evaluator.reason==='final')root.append(el('p',evaluator.title+' : évaluation finale publiée. Contactez le formateur pour une réouverture.','muted'));
        else if(evaluator.reason==='limit')root.append(el('p','Limite de demandes atteinte. Contactez le formateur.','muted'));
        continue;
      }
      const form=el('form',undefined,'progress-details review-request-card');form.append(el('h3',evaluator.title));
      form.append(el('p','Sélectionnez les critères à évaluer ou à réévaluer.','muted'));
      const checks=[];
      for(const criterion of evaluator.criteria){
        const label=el('label',undefined,'review-request-choice'),check=el('input');check.type='checkbox';
        const text=el('span',criterion.title+' · '+criterion.max_points+' pts'+(criterion.assessed?' · Déjà évalué':' · À évaluer'));
        label.append(check,text);form.append(label);
        if(criterion.description)form.append(el('p',criterion.description,'muted review-request-description'));
        checks.push([check,criterion.id]);
      }
      const comment=el('textarea');comment.rows=3;comment.maxLength=2000;comment.placeholder='Précisez le livrable ou ce que vous avez amélioré (facultatif).';
      const commentLabel=el('label','Commentaire','review-request-field');commentLabel.append(comment);form.append(commentLabel);
      const snapshot=el('input');snapshot.type='checkbox';snapshot.disabled=!data.snapshot_available;
      const snapshotLabel=el('label',undefined,'review-request-choice');
      snapshotLabel.append(snapshot,el('span','Joindre une capture du workspace'));form.append(snapshotLabel);
      form.append(el('p',data.snapshot_available?'Enregistrez vos fichiers avant de cocher cette option. Le workspace complet est collecté (ressources standard capturées séparément).':'Capture indisponible : démarrez le lab ou envoyez la demande sans capture.','muted'));
      const send=el('button','Demander une évaluation / réévaluation');send.type='submit';send.disabled=true;
      for(const [check] of checks)check.onchange=()=>{send.disabled=!checks.some(([c])=>c.checked);};
      form.append(send);form.onsubmit=async e=>{
        e.preventDefault();
        const ids=checks.filter(([c])=>c.checked).map(([,id])=>id);
        if(!ids.length)return;
        await mutate('evaluation-requests','participant-evaluation-request',{evaluation_id:evaluator.id,
          context_token:evaluator.context_token,criterion_ids:ids,comment:comment.value,snapshot:snapshot.checked});
      };root.append(form);
    }
    const closed=data.requests.filter(r=>!['pending','reviewing'].includes(r.status));
    if(closed.length){
      const details=el('details',undefined,'progress-details');
      details.append(el('summary','Historique des demandes ('+closed.length+')'));
      for(const req of closed)details.append(card(req));root.append(details);
    }
  }
  async function refresh(note=''){
    if(!connection||busy)return;
    const c=connection,g=++generation;
    $('review-requests-refresh').disabled=true;
    try{
      const data=await c.api('evaluation-requests');
      if(c!==connection||g!==generation)return;
      if(data.session_id!==c.sid)throw Error('Session incorrecte');
      render(data);message(note);
    }catch(e){if(c!==connection||g!==generation)return;root.replaceChildren();panel.hidden=false;message('Demandes indisponibles. '+e.message);}
    finally{if(c===connection&&g===generation)$('review-requests-refresh').disabled=false;}
  }
  function connect(sid,api){
    if(connection?.sid===sid)return;
    disconnect();connection={sid,api};
  }
  function disconnect(){connection=null;generation++;busy=false;root.replaceChildren();panel.hidden=true;message('');}
  $('review-requests-refresh').onclick=()=>refresh();
  window.GHDEReviewRequests={connect,disconnect,refresh};
})();
