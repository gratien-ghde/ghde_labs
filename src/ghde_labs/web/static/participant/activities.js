/* Read-only participant programme; display text, never interpret HTML or paths. */
(() => {
  'use strict';
  const ghdeT=(key, fallback, values=[])=>(typeof window !== 'undefined' ? window.GHDEI18n?.t(key, fallback, values) : undefined) ?? fallback.replace(/⟦(\d+)⟧/g, (_,i)=>String(values[Number(i)]));
  const $=id=>document.getElementById(id),panel=$('participant-activities'),root=$('participant-activity-list'),status=$('participant-activity-status');
  const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
  let generation=0;
  function section(parent,title,items){
    if(!items.length)return;
    parent.append(el('h4',title));const list=el('ul');
    for(const item of items)list.append(el('li',item));parent.append(list);
  }
  async function load(sid,api){
    const g=++generation;panel.hidden=true;root.replaceChildren();status.textContent='';
    try{
      const data=await api('activities');if(g!==generation)return;if(data.session_id!==sid)throw Error(ghdeT("ui.session_incorrecte_aa991ff4cb","Session incorrecte"));
      if(!data.supported){if(data.status==='unavailable'){panel.hidden=false;status.textContent=ghdeT("ui.les_consignes_ne_sont_pas_disponibles__7ae09e2c79","Les consignes ne sont pas disponibles actuellement.");}return;}
      panel.hidden=false;status.textContent=data.activities.length?ghdeT("ui.consignes_et_livrables_revision_c304d32cf9","Consignes et livrables · révision ")+data.revision:ghdeT("ui.aucune_activite_assignee_c2372f7d8a","Aucune activité assignée.");
      for(const a of data.activities){
        const card=el('details',undefined,'progress-details');card.append(el('summary',a.title+(a.duration_minutes?' · '+a.duration_minutes+' min':'')));
        if(a.description)card.append(el('p',a.description));
        section(card,ghdeT("ui.objectifs_336d169afe","Objectifs"),a.objectives);section(card,ghdeT("ui.prerequis_bd25ab27d4","Prérequis"),a.prerequisites);section(card,ghdeT("ui.consignes_81f1b9c526","Consignes"),a.instructions);
        section(card,'Applications',a.applications);
        section(card,ghdeT("ui.ressources_dans_lediteur_ec26e5a8fd","Ressources (dans l’éditeur)"),a.resources.map(r=>r.title+' — '+(r.source==='resources'?'/opt/ressources/':'workspace/exchange/')+r.path));
        section(card,ghdeT("ui.livrables_attendus_4f2d18551e","Livrables attendus"),a.deliverables.map(d=>d.title+' — workspace/'+d.path+(d.required?ghdeT("ui.attendu_cc506a4e4d"," (attendu)"):ghdeT("ui.facultatif_74e2af34eb"," (facultatif)"))));
        section(card,ghdeT("ui.evaluations_associees_bc83cd3e59","Évaluations associées"),a.evaluations.map(e=>e.title));
        if(!a.evaluations.length)card.append(el('p',ghdeT("ui.aucune_evaluation_associee_attribuee_9904319703","Aucune évaluation associée attribuée."),'muted'));
        root.append(card);
      }
    }catch(e){if(g===generation){panel.hidden=false;status.textContent=ghdeT("ui.les_consignes_ne_sont_pas_disponibles__7ae09e2c79","Les consignes ne sont pas disponibles actuellement.");}}
  }
  window.GHDEParticipantActivities={load,disconnect(){generation++;root.replaceChildren();panel.hidden=true;status.textContent='';}};
})();
