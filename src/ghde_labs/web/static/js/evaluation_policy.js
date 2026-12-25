/* Workflow policy editor — no evaluation, collection or publication actions. */
(() => {
  'use strict';
  const ghdeT=(key, fallback, values=[])=>(typeof window !== 'undefined' ? window.GHDEI18n?.t(key, fallback, values) : undefined) ?? fallback.replace(/⟦(\d+)⟧/g, (_,i)=>String(values[Number(i)]));
  const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);if(cls)n.className=cls;return n;};
  const button=(name,fn)=>{const b=el('button',name,'action-button');b.type='button';b.onclick=fn;return b;};
  function select(form,title,choices,value){
    const label=el('label',title,'group-search-label'),s=el('select');
    for(const [key,name] of choices){const o=el('option',name);o.value=key;s.append(o);}
    s.value=value;label.append(s);form.append(label);return s;
  }
  const trainer=[['trainer',ghdeT("ui.trainer_9f085ee951","Trainer")]];
  const automatic=[...trainer,['automatic',ghdeT("ui.automatic_d461a493a3","Automatic")]];
  const policyText=p=>[p.mode,p.partial_publication,p.final_validation,p.final_publication].map(x=>x.replaceAll('_',' ')).join(' · ');
  async function open(sid,eid,title,onSaved=()=>{}){
    const ev=window.GHDEEvaluation,url=ev.base+'/sessions/'+encodeURIComponent(sid)+'/policies/'+encodeURIComponent(eid);
    const r=await ev.api(url);
    if(r.session_id!==sid||r.evaluation_id!==eid)throw Error(ghdeT("ui.workflow_policy_scope_changed_e6d5fd96c0","Workflow policy scope changed"));
    const d=el('dialog',undefined,'panel appsec-dialog manual-rubric-dialog'),form=el('form',undefined,'group-form');
    d.setAttribute('aria-label',ghdeT("ui.evaluation_workflow_policy_38155d1638","Evaluation workflow policy"));
    d.append(el('h2',ghdeT("ui.evaluation_workflow_policy_38155d1638","Evaluation workflow policy")),el('p',title,'panel-subtitle'));
    form.append(el('p',ghdeT("ui.revision_e330d85ff9","Revision ")+r.revision+' · '+r.source+ghdeT("ui.policy_6ed51a6bfb"," · policy ")+r.policy_version,'panel-subtitle'),
      el('p',ghdeT("ui.active_workflow_trainer_led_self_servi_53551391e0","Active workflow: trainer-led. Self-service is not enabled in this sprint; the saved configuration prepares a future activation. Scoring rules, existing results and current buttons are unchanged."),'panel-subtitle'));
    if(r.status!=='ready')form.append(el('p',ghdeT("ui.policy_status_27340bbda4","Policy status: ")+r.status.replaceAll('_',' ')+'. Review or restore catalogue defaults.','diag-error'));
    const config=r.configured_policy, mode=select(form,ghdeT("ui.evaluation_workflow_d512c09881","Evaluation workflow"),[['manual',ghdeT("ui.trainer_controlled_ffbe514bf5","Trainer-controlled")],['automatic',ghdeT("ui.automatic_participant_requested_planne_f9c33197aa","Automatic / participant-requested (planned)")]],config.mode);
    const partial=select(form,ghdeT("ui.provisional_publication_2adb249ee1","Provisional publication"),automatic,config.partial_publication);
    const validation=select(form,ghdeT("ui.final_validation_3fa519aa4b","Final validation"),automatic,config.final_validation);
    const final=select(form,ghdeT("ui.final_publication_e2c0eee0de","Final publication"),[...trainer,['participant_confirmation',ghdeT("ui.participant_explicit_confirmation_plan_780c85e72a","Participant explicit confirmation (planned)")]],config.final_publication);
    const message=el('p',r.editable?'':ghdeT("ui.this_assignment_is_read_only_6bda67c7a3","This assignment is read-only."),'diag-error');message.setAttribute('role','status');
    const controls=el('div',undefined,'detail-actions'),save=el('button',ghdeT("ui.save_policy_57ee14ce14","Save policy"),'action-button primary');save.type='submit';
    const reset=button(ghdeT("ui.use_catalogue_policy_f1307faf9c","Use catalogue policy"),()=>{if(confirm(ghdeT("ui.restore_the_inherited_workflow_policy__49c9dab42c","Restore the inherited workflow policy? Existing results are unchanged.")))return write(null);});
    const close=button(ghdeT("ui.close_7d9eb7acb1","Close"),()=>d.close());
    let busy=false;
    const canEdit=r.editable&&r.status!=='reset_required';
    function sync(){
      mode.disabled=busy||!canEdit||!r.supports_automatic;
      const automaticMode=r.supports_automatic&&mode.value==='automatic';
      if(!automaticMode){partial.value='trainer';validation.value='trainer';final.value='trainer';}
      for(const s of [partial,validation,final])s.disabled=busy||!canEdit||!automaticMode;
      if(validation.value==='trainer'&&final.value==='participant_confirmation')final.value='trainer';
      save.disabled=busy||!canEdit;reset.disabled=busy||!r.editable;close.disabled=busy;
    }
    mode.onchange=sync;validation.onchange=sync;final.onchange=()=>{if(final.value==='participant_confirmation')validation.value='automatic';sync();};
    function read(){return {mode:mode.value,partial_publication:partial.value,final_validation:validation.value,final_publication:final.value};}
    async function write(policy){
      if(busy||!r.editable||(policy!==null&&!canEdit))return;
      busy=true;message.textContent='';sync();
      try{await ev.api(url,'evaluation-policy-configure',{expected_token:r.expected_token,policy});d.close();await onSaved();}
      catch(e){message.textContent=e.message;}
      finally{busy=false;sync();}
    }
    form.onsubmit=e=>{e.preventDefault();return write(read());};
    if(!r.supports_automatic)form.append(el('p',ghdeT("ui.this_evaluator_needs_human_scoring_no__edbafeee93","This evaluator needs human scoring. No automatic policy is available."),'panel-subtitle'));
    form.append(el('p',ghdeT("ui.catalogue_defaults_467e0e7030","Catalogue defaults: ")+policyText(r.catalogue_policy),'panel-subtitle'),message);controls.append(save,reset,close);form.append(controls);sync();
    const details=el('details',undefined,'learning-artifacts-collapse');details.append(el('summary',ghdeT("ui.policy_revision_history_ac900b7378","Policy revision history"),'learning-subhead'));
    const history=el('div');history.append(el('p',ghdeT("ui.loading_ba3bbbe10d","Loading…"),'panel-subtitle'));details.append(history);form.append(details);
    d.append(form);document.body.append(d);d.addEventListener('close',()=>d.remove(),{once:true});d.addEventListener('cancel',e=>{if(busy)e.preventDefault();});d.showModal();
    try{
      const result=await ev.api(url+'/history');
      if(result.session_id!==sid||result.evaluation_id!==eid)throw Error(ghdeT("ui.history_scope_changed_fd75dadd6a","History scope changed"));
      history.replaceChildren();
      for(const rev of result.revisions)history.append(el('p','#'+rev.revision+' · '+rev.source+' · '+policyText(rev.policy)+' · '+new Date(rev.created_at).toLocaleString(window.GHDEI18n?.intlLocale),'panel-subtitle'));
      if(!result.revisions.length)history.append(el('p',ghdeT("ui.no_saved_policy_revisions_5fa851229d","No saved policy revisions."),'panel-subtitle'));
    }catch(e){history.replaceChildren(el('p',ghdeT("ui.policy_history_unavailable_0db41cc86d","Policy history unavailable: ")+e.message,'diag-error'));}
  }
  window.GHDEEvaluationPolicies={open};
})();
