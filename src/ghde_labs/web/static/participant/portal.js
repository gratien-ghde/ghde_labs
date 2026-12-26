(() => {
  'use strict';
  const ghdeError=message=>(typeof window !== 'undefined' ? window.GHDEI18n?.error(message) : undefined) ?? message;
  const ghdeStatus=value=>(typeof window !== 'undefined' ? window.GHDEI18n?.status(value) : undefined) ?? value;
  const ghdeT=(key, fallback, values=[])=>(typeof window !== 'undefined' ? window.GHDEI18n?.t(key, fallback, values) : undefined) ?? fallback.replace(/⟦(\d+)⟧/g, (_,i)=>String(values[Number(i)]));
  const $=id=>document.getElementById(id);
  const scope=location.pathname.match(/^\/participant\/s\/([a-f0-9-]{36})\/$/);
  const sessionId=scope?scope[1]:null, base=sessionId?location.pathname+'api/':'/participant/api/';
  async function api(path,action,data){const options={cache:'no-store',credentials:'same-origin'};if(action)Object.assign(options,{method:'POST',headers:{'Content-Type':'application/json','X-GHDE-Action':action},body:JSON.stringify(data)});const r=await fetch(base+path,options),v=await r.json();if(!r.ok){const e=Error(ghdeError(v.detail)||`HTTP ${r.status}`);e.status=r.status;throw e;}return v;}
  let progressRequest=0,evaluationRequest=0,sessionRequest=0;
  function signedOut(){sessionRequest++;window.GHDEParticipantNavigation?.disconnect();window.GHDEParticipantTransfers?.disconnect();window.GHDEParticipantActivities?.disconnect();window.GHDEParticipantChat?.disconnect();window.GHDEReviewRequests?.disconnect();progressRequest++;evaluationRequest++;$('participant-evaluation').hidden=true;$('evaluation-results').replaceChildren();$('evaluation-refresh').disabled=false;$('progress-refresh').disabled=false;$('participant-progress').hidden=true;$('progress-results').replaceChildren(); $('session').hidden=true;$('logout').hidden=true;$('session-state').hidden=true;$('session-state').textContent='';$('portal-content').classList.toggle('is-connected',false);$('activation').hidden=false;$('apps').replaceChildren();$('apps-empty').hidden=true;$('assigned-objectives').replaceChildren();$('title').textContent=ghdeT("ui.votre_espace_de_formation_1232f00854","Votre espace de formation");$('subtitle').textContent=ghdeT("ui.acces_individuel_2872763e0d","Accès individuel"); }
  const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);if(cls)n.className=cls;return n;};
  function card(a){
    const div=node('article',undefined,'app');
    const path=a.path||(a.url?new URL(a.url).pathname:'/'), segment=path.split('/').filter(Boolean)[0];
    const label=a.type==='editor'?ghdeT("ui.editeur_et_fichiers_cf0752480d","Éditeur et fichiers"):a.type==='terminal'?ghdeT("ui.terminal_linux_67460ceb38","Terminal Linux"):
      a.service==='juice-shop'?'Juice Shop':
      segment==='WebGoat'?'WebGoat':segment==='WebWolf'?'WebWolf':segment||a.service;
    const description=a.type==='editor'?ghdeT("ui.espace_de_travail_3f680c5fc8","Espace de travail"):a.type==='terminal'?ghdeT("ui.ligne_de_commande_c591ccab18","Ligne de commande"):
      a.service==='juice-shop'?ghdeT("ui.challenges_owasp_2ce2bc88d7","Challenges OWASP"):
      segment==='WebGoat'?ghdeT("ui.lecons_pratiques_b050e20557","Leçons pratiques"):segment==='WebWolf'?ghdeT("ui.application_complementaire_6d20f1895a","Application complémentaire"):path;
    const info=node('div',undefined,'app-info');
    info.append(node('h3',label),node('span',description,'muted'));
    let link;
    if(a.endpoint){
      link=node('button',ghdeT("ui.ouvrir_6e17b8d39f","Ouvrir ↗"),'open');link.type='button';
      link.onclick=async()=>{const tab=window.open('about:blank','_blank');if(tab)tab.opener=null;try{const v=await api('launch','gateway-launch',{endpoint:a.endpoint});if(tab)tab.location.replace(v.url);else location.assign(v.url);}catch(e){if(tab)tab.close();$('feedback').textContent=e.message;}};
    }else{
      const u=new URL(a.url);if(u.protocol!=='http:'||u.hostname!=='127.0.0.1')return null;
      link=node('a',ghdeT("ui.ouvrir_6e17b8d39f","Ouvrir ↗"),'open');link.href=u.href;link.target='_blank';link.rel='noopener noreferrer';
    }
    link.setAttribute('aria-label',ghdeT("ui.ouvrir_80b64c70c8","Ouvrir ")+label+ghdeT("ui.nouvel_onglet_f8be44cc6b"," (nouvel onglet)"));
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
      root.append(node('p',ghdeT("ui.suivez_les_consignes_de_votre_formateu_c08eae5656","Suivez les consignes de votre formateur pour les activités de ce laboratoire."),'muted'));
      return;
    }
    const goat=node('div',undefined,'pathway-item');
    goat.append(node('h3','WebGoat'),node('p',ghdeT("ui.lecons_pratiques_de_securite_applicati_cb1f4118cc","Leçons pratiques de sécurité applicative. Créez votre propre compte dans WebGoat ; aucun mot de passe à transmettre au formateur."),'muted'));
    root.append(goat);
  }
  const progressMessages={
    not_collected:ghdeT("ui.aucun_releve_disponible_actualisez_vot_22ba61339c","Aucun relevé disponible. Actualisez votre progression lorsque le laboratoire est démarré."),
    not_recorded:ghdeT("ui.la_derniere_collecte_na_pas_encore_de__d8a4807c6e","La dernière collecte n’a pas encore de résultat."),
    not_assigned:ghdeT("ui.aucun_challenge_juice_shop_nest_demand_88c7bcfb0c","Aucun challenge Juice Shop n’est demandé dans ce parcours."),
    definition_changed:ghdeT("ui.vos_objectifs_ont_change_actualisez_de_f63b561f8e","Vos objectifs ont changé. Actualisez de nouveau votre progression."),
    failed:ghdeT("ui.la_derniere_lecture_na_pas_abouti_rees_a00cac3694","La dernière lecture n’a pas abouti. Réessayez."),
    not_running:ghdeT("ui.le_laboratoire_doit_etre_demarre_pour__d9b381a5a4","Le laboratoire doit être démarré pour consulter votre progression en direct."),
    busy:ghdeT("ui.le_laboratoire_est_occupe_ou_vient_det_0b8b08efa6","Le laboratoire est occupé ou vient d’être actualisé. Réessayez dans quelques secondes."),
    unavailable:ghdeT("ui.la_progression_est_momentanement_indis_f832e428cb","La progression est momentanément indisponible. Réessayez.")
  };
  function renderProgress(data){
    if(data.session_id!==sessionId)throw Error(ghdeT("ui.la_progression_ne_correspond_pas_a_cet_69363fdfd5","La progression ne correspond pas à cette invitation."));
    const root=$('progress-results');root.replaceChildren();root.hidden=true;
    $('progress-provider').textContent=ghdeT("ui.indicateurs_de_suivi_distincts_de_la_n_964d9280d4","Indicateurs de suivi · distincts de la note");
    const status=$('progress-status');
    if(!data.supported){status.textContent=data.global?.status==='unavailable'?progressMessages.unavailable:ghdeT("ui.aucun_evaluateur_associe_a_ce_parcours_dac4e3cb5c","Aucun évaluateur associé à ce parcours.");return;}
    const labels={ready:'',partial:ghdeT("ui.releve_partiel_certains_objectifs_sont_423627b53e","Relevé partiel : certains objectifs sont indisponibles."),not_started:ghdeT("ui.en_attente_devaluation_f5f4f32eaf","En attente d’évaluation"),not_applicable:ghdeT("ui.aucun_objectif_mesurable_019da2fde3","Aucun objectif mesurable"),incomplete:ghdeT("ui.progression_globale_en_attente_de_mesu_0d428a5996","Progression globale en attente de mesures."),not_supported:ghdeT("ui.suivi_non_disponible_84b85f8b43","Suivi non disponible")};
    const fmt=v=>v==null?'—':Number(v).toLocaleString(window.GHDEI18n?.intlLocale || 'fr-FR',{maximumFractionDigits:2})+' %';
    status.textContent=labels[data.global.status]||ghdeT("ui.ce_suivi_combine_les_indicateurs_dispo_45b399cdba","Ce suivi combine les indicateurs disponibles ; il ne mesure ni la note ni la quantité de travail réalisée.");
    function card(c,title){
      const div=node('div',undefined,'progress-details composite-progress-card'),head=node('div',undefined,'progress-stat');
      head.append(node('span',title,'muted'),node('strong',fmt(c.percent)));div.append(head);
      if(c.percent!=null){const bar=node('progress');bar.max=100;bar.value=c.percent;bar.setAttribute('aria-label',title);div.append(bar);}
      if(c.title){
        const unit=c.unit==='stages'?ghdeT('coding.stages','étapes réussies'):c.unit==='criteria'?ghdeT("ui.criteres_evalues_a70ba9bc11","critères évalués"):ghdeT("ui.challenges_resolus_8cc5224777","challenges résolus");
        div.append(node('p',(c.completed==null?ghdeT("ui.mesure_en_attente_26c7eec7e8","Mesure en attente"):c.completed+' / '+c.total+' '+unit)+(c.independent?' · '+ghdeT('coding.independent','Suivi indépendant'):ghdeT("ui.poids_a49700f7c4"," · Poids ")+fmt(c.weight_percent)),'progress-count'));
      }
      if(c.mapping_reviewed===false)div.append(node('p',ghdeT('coding.unreviewed','Correspondance des états non encore validée'),'muted'));
      if(c.stage_counts)for(const [id,title] of [['find_it','Find It'],['fix_it','Fix It']]){
        const n=c.stage_counts[id];div.append(node('p',title+' : '+n.solved+' / '+(n.solved+n.unsolved+n.blocked),'muted'));
      }
      const msg=labels[c.status]||progressMessages[c.status];if(msg)div.append(node('p',msg,'muted'));
      if(c.excluded){const excluded=[[ghdeT("ui.desactives_fcbf06e27a","désactivés"),c.excluded.disabled],[ghdeT("ui.introuvables_ac7c0e1b8a","introuvables"),c.excluded.missing],[ghdeT("ui.non_verifies_a946d65af9","non vérifiés"),c.excluded.unknown]].filter(([,n])=>n>0);if(excluded.length)div.append(node('p',ghdeT("ui.hors_du_calcul_dcaf6a7a89","Hors du calcul : ")+excluded.map(([label,n])=>n+' '+label).join(' · '),'muted'));}
      if(c.observed_at)div.append(node('small',(c.source==='live'?ghdeT("ui.lecture_en_direct_422cbfe1bf","Lecture en direct : "):ghdeT("ui.dernier_releve_enregistre_5c29002e77","Dernier relevé enregistré : "))+new Date(c.observed_at).toLocaleString(window.GHDEI18n?.intlLocale),'muted'));
      root.append(div);
    }
    card(data.global,ghdeT("ui.progression_globale_indicateurs_de_sui_a881e3760b","Progression globale (indicateurs de suivi)"));
    for(const c of data.components)card(c,c.title);
    root.hidden=false;
    // Detailed Juice Shop challenges belong to the learning path/application, not Progression.
    // Keep only the aggregate evaluator metrics in this view.
  }
  async function loadProgress(){
    const panel=$('participant-progress'),refresh=$('progress-refresh');
    if(refresh.disabled)return;
    const generation=++progressRequest;
    panel.hidden=false;refresh.disabled=true;
    $('progress-results').replaceChildren();$('progress-results').hidden=true;
    $('progress-status').textContent=ghdeT("ui.chargement_de_votre_progression_d88526e5b9","Chargement de votre progression…");
    try{
      const data=await api('composite-progress/refresh','participant-composite-progress-refresh',{});
      if(generation!==progressRequest)return;
      renderProgress(data);
    }catch(error){
      if(generation!==progressRequest)return;
      if(error.status===401){signedOut();$('feedback').textContent=ghdeT("ui.une_invitation_valide_est_necessaire_f25b88e04f","Une invitation valide est nécessaire.");}
      else $('progress-status').textContent=progressMessages.unavailable;
    }finally{
      if(generation===progressRequest)refresh.disabled=false;
    }
  }
  function renderCompositeGrade(root,grade){
    if(!grade?.supported)return;
    const g=grade.global,fmt=v=>v==null?'—':Number(v).toLocaleString(window.GHDEI18n?.intlLocale || 'fr-FR',{maximumFractionDigits:2})+' %';
    const states={final:ghdeT("ui.definitive_01c8971ebb","Définitive"),partial:ghdeT("ui.provisoire_5f784a79f2","Provisoire"),pending:ghdeT("ui.en_attente_2f6c8477e9","En attente"),definition_changed:ghdeT("ui.configuration_modifiee_nouvelle_public_348e388531","Configuration modifiée — nouvelle publication attendue"),unavailable:ghdeT("ui.indisponible_dae75cff3b","Indisponible"),not_assigned:ghdeT("ui.non_affecte_a95639476f","Non affecté")};
    const section=node('section',undefined,'progress-details composite-grade');
    section.append(node('h3',ghdeT("ui.note_globale_du_lab_a7c2a2219d","Note globale du lab")));
    const metrics=node('div',undefined,'progress-metrics'),score=node('div',undefined,'progress-stat');
    score.append(node('span',states[g.status]||g.status,'muted'),node('strong',fmt(g.status==='final'?g.score_percent:g.provisional_score_percent)));
    const ready=node('div',undefined,'progress-stat');
    ready.append(node('span',ghdeT("ui.evaluations_definitives_requises_2b57b74b48","Évaluations définitives requises"),'muted'),node('strong',g.final_count+' / '+g.required_count));
    metrics.append(score,ready);section.append(metrics);
    if(g.status!=='final')section.append(node('p',ghdeT("ui.note_en_cours_le_bareme_total_inclut_l_888f44fd06","Note en cours — le barème total inclut les évaluations en attente. Aucun résultat définitif tant que toutes les évaluations requises ne sont pas publiées."),'muted'));
    const list=node('ul',undefined,'challenge-list');
    for(const c of grade.components){
      const li=node('li',undefined,'challenge-row'),identity=node('div');
      identity.append(node('strong',c.title),node('small',ghdeT("ui.poids_952565e3ae","Poids : ")+fmt(c.weight_percent)+(c.weight===0?ghdeT("ui.hors_note_globale_b9e044dbe7"," · Hors note globale"):''),'muted'));
      li.append(identity,node('span',fmt(c.score_percent)+' · '+(states[c.status]||c.status),'challenge-state'+(c.status==='final'?'': ' state-unknown')));
      list.append(li);
    }
    section.append(list);root.append(section);
  }
  async function loadEvaluation(){
    const generation=++evaluationRequest,panel=$('participant-evaluation'),root=$('evaluation-results'),refresh=$('evaluation-refresh');
    panel.hidden=false;refresh.disabled=true;
    $('evaluation-status').textContent=ghdeT("ui.chargement_de_vos_notes_217f665bb8","Chargement de vos notes…");
    try{
      const data=await api('evaluation');
      if(generation!==evaluationRequest)return;
      if(data.session_id!==sessionId)throw Error(ghdeT("ui.evaluation_de_session_incorrecte_08a9f79df7","Évaluation de session incorrecte."));
      window.GHDEReviewRequests?.unmount();root.replaceChildren();
      const p=data.published;
      panel.hidden=false;
      renderCompositeGrade(root,data.composite_grade);
      const exports=new Map((data.evaluation_data_exports||[]).map(o=>[o.evaluation_id,o.format]));
      function evaluationData(target,id){
        if(exports.has(id))window.GHDEParticipantTransfers?.attachEvaluationData(target,id,exports.get(id));
      }
      const assignedContent=new Map((data.assigned_evaluators||[]).filter(a=>a.content).map(a=>[a.evaluation_id,a.content]));
      function renderAssignedContent(target,id){
        const content=assignedContent.get(id);
        if(!content||content.kind!=='staged_challenges')return;
        const details=node('details',undefined,'progress-details');
        details.open=false;
        details.append(node('summary',ghdeT('coding.assigned_challenges','Challenges attribués')+' ('+content.items.length+')'));
        if(content.observed_at){
          details.append(node('p',ghdeT('coding.last_observed','Dernière collecte : ')+new Date(content.observed_at).toLocaleString(window.GHDEI18n?.intlLocale),'muted'));
          if(!content.mapping_reviewed)details.append(node('p',ghdeT('coding.unreviewed','Correspondance des états non encore validée'),'muted'));
        }else details.append(node('p',ghdeT('coding.awaiting_collection','En attente d’une collecte : liste attribuée, états inconnus.'),'muted'));
        const labels={solved:ghdeT('coding.status.solved','Réussi'),unsolved:ghdeT('coding.status.unsolved','Non réussi'),blocked:ghdeT('coding.status.blocked','Bloqué'),disabled:ghdeT('coding.status.disabled','Désactivé'),missing:ghdeT('coding.status.missing','Introuvable'),unknown:ghdeT('coding.status.unknown','Non vérifié')};
        const list=node('ul',undefined,'challenge-list');
        for(const item of content.items){
          const li=node('li',undefined,'challenge-row'),identity=node('div');
          identity.append(node('strong',item.title));
          for(const stage of item.stages){
            const label=stage.id==='find_it'?'Find It':'Fix It';
            identity.append(node('small',label+' · '+stage.difficulty+'/6 · '+(labels[stage.state]||labels.unknown),'muted'));
          }
          li.append(identity);list.append(li);
        }
        if(!content.items.length)details.append(node('p',ghdeT('coding.no_assignment','Aucun challenge attribué.'),'muted'));
        details.append(list);target.append(details);
      }
      const reviewTargets=new Map();
      function mountRequests(){
        window.GHDEReviewRequests?.mount(reviewTargets,root);
        void window.GHDEReviewRequests?.refresh();
      }
      const pending=(data.assigned_evaluators||[]).filter(a=>!(data.published_evaluations||[]).some(r=>r.evaluation_id===a.evaluation_id));
      function showPending(){for(const a of pending){
        const card=node('section',undefined,'progress-details evaluation-card');card.append(node('h3',a.title),node('p',ghdeT("ui.en_attente_dun_resultat_publie_e87151dd38","En attente d’un résultat publié"),'muted'));renderAssignedContent(card,a.evaluation_id);evaluationData(card,a.evaluation_id);root.append(card);reviewTargets.set(a.evaluation_id,{element:card,assigned:true});
      }}
      if(!p){$('evaluation-status').textContent=ghdeT("ui.aucun_resultat_publie_par_le_formateur_47db93f456","Aucun résultat publié par le formateur.");showPending();mountRequests();return;}
      const latest=data.published_evaluations||[p],currentKeys=new Set(latest.map(x=>JSON.stringify([x.evaluation_id,x.version,x.published_at])));
      $('evaluation-status').textContent=latest.length>1?latest.length+ghdeT("ui.evaluations_publiees_f5871087af"," évaluations publiées"):ghdeT("ui.resultat_publie_le_48e717ede7","Résultat publié le ")+new Date(p.published_at).toLocaleString(window.GHDEI18n?.intlLocale)+ghdeT("ui.evaluation_n_5e218d5b23"," · Évaluation n° ")+p.version;
      function renderResult(p,target){
      const partial=p.publication_kind==='partial',value=partial?p.provisional:p;
      const manual=p.evaluator_kind==='manual_rubric'||(!p.evaluator_kind&&p.criteria.some(c=>['assessed','not_assessed'].includes(c.state)));
      const metrics=node('div',undefined,'progress-metrics'),score=node('div',undefined,partial?'progress-stat':'progress-stat is-solved'),points=node('div',undefined,'progress-stat');
      const pct=n=>n==null?'—':Number(n).toLocaleString(window.GHDEI18n?.intlLocale || 'fr-FR',{maximumFractionDigits:2})+' %';
      score.append(node('span',p.title+(partial?ghdeT("ui.note_provisoire_c4f5e2c677"," · Note provisoire"):ghdeT("ui.note_definitive_de6dca780f"," · Note définitive")),'muted'),node('strong',pct(value?.score_percent)));
      points.append(node('span',partial?ghdeT("ui.points_obtenus_bareme_total_e8346d7665","Points obtenus / barème total"):ghdeT("ui.points_obtenus_340445897a","Points obtenus"),'muted'),node('strong',(value?.earned_points??'—')+' / '+(value?.max_points??'—')));
      metrics.append(score,points);target.append(metrics);
      if(partial)target.append(node('p',manual?(p.criteria.every(c=>c.state==='assessed')?ghdeT("ui.tous_les_criteres_sont_evalues_mais_la_c3875260fe","Tous les critères sont évalués, mais la note reste provisoire. Vous pouvez améliorer votre travail avant la clôture par le formateur. Aucune note finale ni décision de réussite."):ghdeT("ui.resultat_intermediaire_publie_note_cal_c82e0c6794","Résultat intermédiaire publié — note calculée sur le barème complet. Les critères non évalués restent en attente. Aucune note finale ni décision de réussite.")):ghdeT("ui.resultat_intermediaire_publie_challeng_088f14ea9c","Résultat intermédiaire publié — challenges non résolus comptés à zéro. La note reste provisoire jusqu’à la clôture par le formateur. Aucune note finale ni décision de réussite."),'muted'));
      if(!partial&&p.passed!==null)target.append(node('p',(p.passed?ghdeT("ui.objectif_atteint_8e11f9ae38","Objectif atteint"):ghdeT("ui.objectif_non_atteint_cb6ffe8e39","Objectif non atteint"))+ghdeT("ui.seuil_524a233d3b"," · Seuil ")+pct(p.passing_threshold),'muted'));
      if(p.feedback)target.append(node('h3',ghdeT("ui.retour_du_formateur_2579d152fe","Retour du formateur")),node('p',p.feedback));
      const details=node('details',undefined,'progress-details'),list=node('ul',undefined,'challenge-list');
      if(partial&&manual){
        const assessed=p.criteria.filter(c=>c.state==='assessed').length;
        target.append(node('p',assessed+' / '+p.criteria.length+ghdeT("ui.criteres_evalues_2971cd0fe8"," critères évalués"),'muted'));
        details.open=true;
      }else if(partial){
        const staged=p.evaluator_kind==='juice_shop_coding';
        const eligible=p.criteria.filter(c=>(staged?['solved','unsolved','blocked']:['solved','unsolved']).includes(c.state)&&!c.excluded);
        target.append(node('p',eligible.filter(c=>c.state==='solved').length+' / '+eligible.length+(staged?' '+ghdeT('coding.stages','étapes réussies'):ghdeT("ui.challenges_resolus_2dbff3240e"," challenges résolus")),'muted'));
        details.open=true;
      }
      details.append(node('summary',ghdeT("ui.detail_des_criteres_35d68a9c58","Détail des critères (")+p.criteria.length+')'));
      for(const c of p.criteria){
        const li=node('li',undefined,'challenge-row');
        const pointsText=(c.earned_points??'—')+' / '+(c.max_points??'—')+ghdeT("ui.points_bbbc02efdd"," points");
        const text=c.excluded?ghdeT("ui.exclu_du_bareme_desactive_10d45c2cb8","Exclu du barème (désactivé)"):c.state==='not_assessed'?ghdeT("ui.non_evalue_4a6a6cbcb4","Non évalué · ")+pointsText:c.state==='assessed'?ghdeT("ui.evalue_e5824387cf","Évalué · ")+pointsText:c.state==='solved'?ghdeT("ui.resolu_9103d7434f","Résolu · ")+pointsText:c.state==='unsolved'?ghdeT("ui.non_resolu_63c7a91f07","Non résolu · ")+pointsText:c.state==='blocked'?ghdeT('coding.status.blocked','Bloqué')+' · '+pointsText:pointsText;
        li.append(node('strong',c.title),node('span',text,c.state==='not_assessed'?'challenge-state state-unknown':c.state==='assessed'?'challenge-state':'muted'));
        if(c.comment)li.append(node('p',c.comment,'muted'));list.append(li);
      }
      details.append(list);target.append(details);
      }
      for(const entry of latest){
        const card=node('section',undefined,'progress-details evaluation-card');
        card.append(node('h3',entry.title),node('p',ghdeT("ui.evaluation_n_70d0e4ebe7","Évaluation n° ")+entry.version+' · '+new Date(entry.published_at).toLocaleString(window.GHDEI18n?.intlLocale)+(entry.assigned===false?ghdeT("ui.historique_evaluateur_retire_d7172dc015"," · Historique (évaluateur retiré)"):''),'muted'));
        renderResult(entry,card);if(entry.assigned!==false){renderAssignedContent(card,entry.evaluation_id);evaluationData(card,entry.evaluation_id);}root.append(card);
        reviewTargets.set(entry.evaluation_id,{element:card,assigned:entry.assigned!==false});
      }
      showPending();
      const older=node('details',undefined,'progress-details');
      older.append(node('summary',ghdeT("ui.historique_des_evaluations_publiees_8c3b77dda1","Historique des évaluations publiées")));
      const items=node('div'),loadMore=node('button',ghdeT("ui.afficher_les_evaluations_precedentes_4785dda66d","Afficher les évaluations précédentes"));
      loadMore.type='button';
      older.append(items,loadMore);root.append(older);
      let offset=0;
      function appendHistory(page,first){
        const records=page.history||[];
        const old=data.published_evaluations?records.filter(entry=>!currentKeys.has(JSON.stringify([entry.evaluation_id,entry.version,entry.published_at]))):(first?records.slice(1):records);
        for(const entry of old){
          const card=node('details',undefined,'progress-details');
          card.append(node('summary',(data.published_evaluations?entry.title+' · ':'')+ghdeT("ui.evaluation_n_70d0e4ebe7","Évaluation n° ")+entry.version+' · '+(entry.publication_kind==='partial'?(entry.provisional?.score_percent??'—')+ghdeT("ui.provisoire_3a4d42fd85"," % (provisoire)"):entry.score_percent==null?'—':Number(entry.score_percent).toLocaleString(window.GHDEI18n?.intlLocale || 'fr-FR')+' %')+' · '+new Date(entry.published_at).toLocaleString(window.GHDEI18n?.intlLocale)));
          renderResult(entry,card);items.append(card);
        }
        offset+=records.length;
        loadMore.hidden=!page.has_more;
        if(first&&!old.length&&!page.has_more)items.append(node('p',ghdeT("ui.aucun_resultat_anterieur_publie_08aca98d4e","Aucun résultat antérieur publié."),'muted'));
      }
      appendHistory(data,true);
      mountRequests();
      loadMore.onclick=async()=>{
        loadMore.disabled=true;
        try{
          const next=await api('evaluation?offset='+offset);
          if(generation!==evaluationRequest)return;
          if(next.session_id!==sessionId)throw Error(ghdeT("ui.evaluation_de_session_incorrecte_08a9f79df7","Évaluation de session incorrecte."));
          appendHistory(next,false);
        }catch(e){
          if(generation!==evaluationRequest)return;
          if(e.status===401)signedOut();
          else $('evaluation-status').textContent=ghdeT("ui.impossible_de_charger_les_resultats_an_0dc4c304cc","Impossible de charger les résultats antérieurs. Réessayez.");
        }finally{loadMore.disabled=false;}
      };
    }catch(error){
      if(generation!==evaluationRequest)return;
      if(error.status===401){signedOut();$('feedback').textContent=ghdeT("ui.une_invitation_valide_est_necessaire_f25b88e04f","Une invitation valide est nécessaire.");}
      else {window.GHDEReviewRequests?.unmount();root.replaceChildren();panel.hidden=false;$('evaluation-status').textContent=ghdeT("ui.evaluation_momentanement_indisponible_c7f80a6da2","Évaluation momentanément indisponible.");}
    }finally{if(generation===evaluationRequest)refresh.disabled=false;}
  }
  async function load(){const generation=++sessionRequest;try{const d=await api('session');if(generation!==sessionRequest)return;if(d.session_id!==sessionId)throw Error(ghdeT("ui.la_session_affichee_ne_correspond_pas__a92cbc0fec","La session affichée ne correspond pas à cette invitation."));$('activation').hidden=true;$('session').hidden=false;$('logout').hidden=false;$('title').textContent=ghdeT("ui.bienvenue_0_de74eb7726","Bienvenue, ⟦0⟧", [d.display_name]);$('subtitle').textContent=d.group_name+ghdeT("ui.participant_74ec0601f2"," · Participant : ")+d.participant_id;$('lab').textContent=`${d.lab_id} · ${d.lab_version}`;$('status').textContent=d.availability==='READY'?ghdeT("ui.environnement_disponible_b85cbe1d0c","Environnement disponible"):ghdeT("ui.environnement_indisponible_0_834549f6ac","Environnement indisponible · ⟦0⟧", [ghdeStatus(d.state)]);$('status').classList.toggle('ready',d.availability==='READY');$('session-state').textContent=ghdeStatus(d.state);$('session-state').classList.toggle('ready',d.availability==='READY');$('session-state').hidden=false;$('portal-content').classList.toggle('is-connected',true);$('expiry').textContent=ghdeT("ui.acces_valable_jusquau_0336179fba","Accès valable jusqu’au ")+new Date(d.expires_at*1000).toLocaleString(window.GHDEI18n?.intlLocale);assigned(d.appsec);showApplications(d.access);window.GHDEParticipantNavigation?.connect(sessionId);window.GHDEParticipantTransfers?.connect(sessionId,d.state==='RUNNING'&&d.access.some(a=>a.type==='editor'),signedOut);void window.GHDEParticipantActivities?.load(sessionId,api);window.GHDEParticipantChat?.connect(sessionId);window.GHDEReviewRequests?.connect(sessionId,api);$('feedback').textContent='';void loadProgress();void loadEvaluation();}catch(e){if(generation!==sessionRequest)return;signedOut();$('feedback').textContent=e.status===401?ghdeT("ui.une_invitation_valide_est_necessaire_f25b88e04f","Une invitation valide est nécessaire."):e.message;}}
  async function start(){const token=location.hash.slice(1);if(token){history.replaceState(null,'',location.pathname);try{const activated=await api('activate','participant-activate',{token});
    const expected='/participant/s/'+activated.session_id+'/';
    if(activated.path!==expected||!/^\/participant\/s\/[a-f0-9-]{36}\/$/.test(expected)||(sessionId&&activated.session_id!==sessionId))throw Error(ghdeT("ui.invitation_invalide_pour_cette_session_eaf509a364","Invitation invalide pour cette session."));
    if(!sessionId){location.replace(expected);return;}
    }catch(e){signedOut();$('feedback').textContent=e.message;return;}}await load();}
  document.addEventListener('ghde-chat-expired',()=>{signedOut();$('feedback').textContent=ghdeT("ui.une_invitation_valide_est_necessaire_f25b88e04f","Une invitation valide est nécessaire.");});
  $('progress-refresh').onclick=loadProgress;$('evaluation-refresh').onclick=loadEvaluation;$('refresh').onclick=load;$('logout').onclick=async()=>{try{await api('logout','participant-logout',{});signedOut();$('feedback').textContent=ghdeT("ui.vous_etes_deconnecte_demandez_une_nouv_749ea33b0b","Vous êtes déconnecté. Demandez une nouvelle invitation pour vous reconnecter.");}catch(e){$('feedback').textContent=e.message;}};start();
})();
