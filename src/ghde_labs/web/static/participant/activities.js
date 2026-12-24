/* Read-only participant programme; display text, never interpret HTML or paths. */
(() => {
  'use strict';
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
      const data=await api('activities');if(g!==generation)return;if(data.session_id!==sid)throw Error('Session incorrecte');
      if(!data.supported){if(data.status==='unavailable'){panel.hidden=false;status.textContent='Les consignes ne sont pas disponibles actuellement.';}return;}
      panel.hidden=false;status.textContent=data.activities.length?'Consignes et livrables · révision '+data.revision:'Aucune activité assignée.';
      for(const a of data.activities){
        const card=el('details',undefined,'progress-details');card.append(el('summary',a.title+(a.duration_minutes?' · '+a.duration_minutes+' min':'')));
        if(a.description)card.append(el('p',a.description));
        section(card,'Objectifs',a.objectives);section(card,'Prérequis',a.prerequisites);section(card,'Consignes',a.instructions);
        section(card,'Applications',a.applications);
        section(card,'Ressources (dans l’éditeur)',a.resources.map(r=>r.title+' — '+(r.source==='resources'?'/opt/ressources/':'workspace/exchange/')+r.path));
        section(card,'Livrables attendus',a.deliverables.map(d=>d.title+' — workspace/'+d.path+(d.required?' (attendu)':' (facultatif)')));
        section(card,'Évaluations associées',a.evaluations.map(e=>e.title));
        if(!a.evaluations.length)card.append(el('p','Aucune évaluation associée attribuée.','muted'));
        root.append(card);
      }
    }catch(e){if(g===generation){panel.hidden=false;status.textContent='Les consignes ne sont pas disponibles actuellement.';}}
  }
  window.GHDEParticipantActivities={load,disconnect(){generation++;root.replaceChildren();panel.hidden=true;status.textContent='';}};
})();
