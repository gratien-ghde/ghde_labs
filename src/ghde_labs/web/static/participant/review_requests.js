(() => {
  'use strict';
  const ghdeT=(key, fallback, values=[])=>(typeof window !== 'undefined' ? window.GHDEI18n?.t(key, fallback, values) : undefined) ?? fallback.replace(/⟦(\d+)⟧/g, (_,i)=>String(values[Number(i)]));
  const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
  const labels={pending:ghdeT("ui.en_attente_2f6c8477e9","En attente"),reviewing:ghdeT("ui.en_cours_de_correction_292d5a7e31","En cours de correction"),completed:ghdeT("ui.traitee_2bd0acf722","Traitée"),cancelled:ghdeT("ui.annulee_2f7ea8495f","Annulée")};
  // One session-scoped controller; cards are keyed exclusively by evaluation ID.
  let connection=null,generation=0,busy=false,targets=new Map(),fallback=null;
  let data=null,loading=false,error='',notice=null,generated=[];
  function clearSections(){for(const element of generated)element.remove();generated=[];}
  function unmount(){clearSections();targets=new Map();fallback=null;}
  function mount(cards,root){unmount();targets=new Map(cards);fallback=root;render();}

  function button(text,fn){const b=el('button',text);b.type='button';b.onclick=fn;return b;}
  function card(req){
    const block=el('section',undefined,'progress-details review-request-card');
    const heading=el('div',undefined,'progress-heading');heading.append(el('strong',req.title),el('span',labels[req.status]||req.status,'review-request-state '+req.status));block.append(heading);
    block.append(el('p',new Date(req.created_at).toLocaleString(window.GHDEI18n?.intlLocale || 'fr-FR')+' · '+req.criteria.map(c=>c.title).join(', '),'muted'));
    if(req.comment)block.append(el('p',req.comment,'review-request-comment'));
    if(req.has_snapshot)block.append(el('p',ghdeT("ui.capture_du_workspace_jointe_version_co_90057980e6","Capture du workspace jointe (version conservée)."),'muted'));
    if(!req.current)block.append(el('p',ghdeT("ui.la_grille_a_change_demandez_au_formate_8bfb27ad1b","La grille a changé. Demandez au formateur de clôturer cette demande avant d’en envoyer une nouvelle."),'muted'));
    if(req.published_version!=null)block.append(el('p',(req.status==='completed'?ghdeT("ui.resultat_associe_5386798944","Résultat associé : "):ghdeT("ui.resultat_publie_5ebfb79f4c","Résultat publié : "))+ghdeT("ui.evaluation_n_9263b187e9","évaluation n° ")+req.published_version,'muted'));
    if(req.resolution)block.append(el('p',req.resolution,'review-request-comment'));
    if(req.status==='pending')block.append(button(ghdeT("ui.annuler_la_demande_059c582262","Annuler la demande"),async()=>{
      if(!confirm(ghdeT("ui.annuler_cette_demande_les_fichiers_dej_ccda1f9415","Annuler cette demande ? Les fichiers déjà remis restent archivés.")))return;
      await mutate(req.evaluation_id,'evaluation-requests/'+encodeURIComponent(req.id)+'/cancel','participant-evaluation-request-cancel',{reason:'Annulée par le participant.'});
    }));
    return block;
  }
  async function mutate(eid,path,action,payload){
    if(busy||!connection||loading)return;
    const c=connection;busy=true;const g=++generation;
    notice={eid,text:payload.snapshot?ghdeT("ui.capture_du_workspace_et_envoi_en_cours_7dfee559a9","Capture du workspace et envoi en cours…"):ghdeT("ui.envoi_en_cours_33131e9caf","Envoi en cours…")};
    render();
    try{
      await c.api(path,action,payload);
      if(connection!==c||generation!==g)return;
      notice={eid,text:ghdeT("ui.demande_enregistree_499a017910","Demande enregistrée.")};
    }catch(e){
      if(connection!==c||generation!==g)return;
      notice={eid,text:ghdeT("ui.la_demande_na_pas_pu_etre_confirmee_cbb0408be9","La demande n’a pas pu être confirmée : ")+e.message};
    }
    if(connection!==c||generation!==g)return;
    busy=false;await refresh(true);
  }

  function formFor(evaluator,data){
    const form=el('form',undefined,'progress-details review-request-card');
    form.append(el('p',ghdeT("ui.selectionnez_les_criteres_a_evaluer_ou_d7f706a0e1","Sélectionnez les critères à évaluer ou à réévaluer."),'muted'));
    const checks=[];
    for(const criterion of evaluator.criteria){
      const label=el('label',undefined,'review-request-choice'),check=el('input');check.type='checkbox';
      const text=el('span',criterion.title+' · '+criterion.max_points+' pts'+(criterion.assessed?ghdeT("ui.deja_evalue_7b6b510c77"," · Déjà évalué"):ghdeT("ui.a_evaluer_464f86e340"," · À évaluer")));
      label.append(check,text);form.append(label);
      if(criterion.description)form.append(el('p',criterion.description,'muted review-request-description'));
      checks.push([check,criterion.id]);
    }
    const comment=el('textarea');comment.rows=3;comment.maxLength=2000;comment.placeholder=ghdeT("ui.precisez_le_livrable_ou_ce_que_vous_av_b7b0718e20","Précisez le livrable ou ce que vous avez amélioré (facultatif).");
    const commentLabel=el('label',ghdeT("ui.commentaire_48d3e81656","Commentaire"),'review-request-field');commentLabel.append(comment);form.append(commentLabel);
    const snapshot=el('input');snapshot.type='checkbox';snapshot.disabled=!data.snapshot_available;
    const snapshotLabel=el('label',undefined,'review-request-choice');
    snapshotLabel.append(snapshot,el('span',ghdeT("ui.joindre_une_capture_du_workspace_40c1c19340","Joindre une capture du workspace")));form.append(snapshotLabel);
    form.append(el('p',data.snapshot_available?ghdeT("ui.enregistrez_vos_fichiers_avant_de_coch_c93ca8b580","Enregistrez vos fichiers avant de cocher cette option. Le workspace complet est collecté (ressources standard capturées séparément)."):ghdeT("ui.capture_indisponible_demarrez_le_lab_o_80d5358935","Capture indisponible : démarrez le lab ou envoyez la demande sans capture."),'muted'));
    const send=el('button',ghdeT("ui.demander_une_evaluation_reevaluation_7fa9b32586","Demander une évaluation / réévaluation"));send.type='submit';send.disabled=true;
    for(const [check] of checks)check.onchange=()=>{send.disabled=!checks.some(([c])=>c.checked);};
    form.append(send);form.onsubmit=async e=>{
      e.preventDefault();
      const ids=checks.filter(([c])=>c.checked).map(([,id])=>id);
      if(!ids.length)return;
      await mutate(evaluator.id,'evaluation-requests','participant-evaluation-request',{evaluation_id:evaluator.id,
        context_token:evaluator.context_token,criterion_ids:ids,comment:comment.value,snapshot:snapshot.checked});
    };return form;
  }

  function render(){
    clearSections();
    if(!fallback||!connection)return;
    const choices=new Map((data?.evaluators||[]).map(e=>[e.id,e]));
    const groups=new Map();
    for(const req of data?.requests||[]){
      if(!groups.has(req.evaluation_id))groups.set(req.evaluation_id,[]);
      groups.get(req.evaluation_id).push(req);
    }
    const cards=new Map(targets);
    // Historical requests survive withdrawal even when no result was published.
    for(const [eid,requests] of groups){
      if(cards.has(eid))continue;
      const container=el('section',undefined,'progress-details evaluation-card');
      container.append(el('h3',requests[0].title),el('p',ghdeT("ui.review_history_only_054210","Historique des demandes — évaluation non affichée."),'muted'));
      fallback.append(container);generated.push(container);cards.set(eid,{element:container,assigned:false});
    }
    for(const [eid,target] of cards){
      const evaluator=choices.get(eid),requests=groups.get(eid)||[];
      if(!target.assigned&&!requests.length)continue;
      // Keep the request workflow inside its evaluation card, but collapsed by default
      // so long rubrics do not dominate the participant's results view.
      const section=el('details',undefined,'evaluation-review-section progress-details');
      const summary=el('summary',ghdeT("ui.demandes_devaluation_4106aeb96c","Demandes d’évaluation")+(requests.length?' ('+requests.length+')':''));
      section.append(summary);
      target.element.append(section);generated.push(section);
      const say=text=>{const status=el('p',text,'muted');status.setAttribute('role','status');section.append(status);};
      if(notice?.eid===eid)say(notice.text);
      if(loading||busy){
        if(notice?.eid!==eid)say(ghdeT("ui.review_requests_loading_054210","Actualisation des demandes…"));
        continue;
      }
      if(error){say(error);section.append(button(ghdeT("ui.actualiser_d7d646faae","Actualiser"),()=>refresh()));continue;}
      if(!data)continue;
      const active=requests.filter(r=>['pending','reviewing'].includes(r.status));
      for(const req of active)section.append(card(req));
      if(target.assigned&&evaluator?.can_request)section.append(formFor(evaluator,data));
      else if(evaluator?.reason==='final')say(ghdeT("ui.review_final_054210","Évaluation finale publiée. Contactez le formateur pour une réouverture."));
      else if(evaluator?.reason==='limit')say(ghdeT("ui.limite_de_demandes_atteinte_contactez__121403aee9","Limite de demandes atteinte. Contactez le formateur."));
      else if(target.assigned&&!evaluator&&!active.length)say(ghdeT("ui.review_not_available_054210","Les demandes ne sont pas disponibles pour cette évaluation."));
      const closed=requests.filter(r=>!['pending','reviewing'].includes(r.status));
      if(closed.length){
        const details=el('details',undefined,'progress-details');
        details.append(el('summary',ghdeT("ui.historique_des_demandes_70189d3042","Historique des demandes (")+closed.length+')'));
        for(const req of closed)details.append(card(req));
        section.append(details);
      }
    }
    if(error&&!cards.size){
      const status=el('p',error,'muted');status.setAttribute('role','status');
      const retry=button(ghdeT("ui.actualiser_d7d646faae","Actualiser"),()=>refresh());
      fallback.append(status,retry);generated.push(status,retry);
    }
  }
  async function refresh(keepNotice=false){
    if(!connection||busy)return;
    const c=connection,g=++generation;
    if(!keepNotice)notice=null;
    loading=true;error='';render();
    try{
      const result=await c.api('evaluation-requests');
      if(c!==connection||g!==generation)return;
      if(result.session_id!==c.sid)throw Error(ghdeT("ui.session_incorrecte_aa991ff4cb","Session incorrecte"));
      data=result;
    }catch(e){
      if(c!==connection||g!==generation)return;
      data=null;error=ghdeT("ui.demandes_indisponibles_df2ded0f9c","Demandes indisponibles. ")+e.message;
    }finally{
      if(c===connection&&g===generation){loading=false;render();}
    }
  }
  function connect(sid,api){
    if(connection?.sid===sid)return;
    disconnect();connection={sid,api};
  }
  function disconnect(){connection=null;generation++;busy=false;loading=false;data=null;error='';notice=null;unmount();}
  window.GHDEReviewRequests={connect,disconnect,mount,unmount,refresh};
})();
