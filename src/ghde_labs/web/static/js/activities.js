/* Activity definitions, including expected deliverables. No runtime dispatch here. */
(() => {
  'use strict';
  const ghdeError=message=>(typeof window !== 'undefined' ? window.GHDEI18n?.error(message) : undefined) ?? message;
  const ghdeT=(key, fallback, values=[])=>(typeof window !== 'undefined' ? window.GHDEI18n?.t(key, fallback, values) : undefined) ?? fallback.replace(/⟦(\d+)⟧/g, (_,i)=>String(values[Number(i)]));
  const $=id=>document.getElementById(id);
  const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
  const button=(label,fn,cls='action-button')=>{const b=el('button',label,cls);b.type='button';b.addEventListener('click',fn);return b;};
  let sid=null, generation=0, saving=false, current=null;
  const root=$('activity-editor'),feedback=$('activity-feedback'),hist=$('activity-history'),histContent=$('activity-history-content');
  function path(id){return '/api/v1/learning/sessions/'+encodeURIComponent(id)+'/activities';}
  async function api(url,data){
    const opts={cache:'no-store',credentials:'same-origin'};
    if(data!==undefined)Object.assign(opts,{method:'POST',headers:{'Content-Type':'application/json','X-GHDE-Action':'learning-activities-configure'},body:JSON.stringify(data)});
    const r=await fetch(url,opts),v=await r.json();if(!r.ok)throw Error(typeof v.detail==='string'?ghdeError(v.detail):ghdeT("ui.request_failed_cfce761bef","Request failed"));return v;
  }
  function field(parent,label,value,multiline=false){
    const wrap=el('label',label,'group-search-label'),input=el(multiline?'textarea':'input');
    if(multiline)input.rows=3;input.value=value??'';wrap.append(input);parent.append(wrap);return input;
  }
  const lines=s=>s.split('\n').map(x=>x.trim()).filter(Boolean);
  function checkbox(parent,label,value){
    const wrap=el('label',undefined,'group-search-label'),input=el('input');input.type='checkbox';input.checked=value;
    wrap.append(input,el('span',label));parent.append(wrap);return input;
  }
  function pick(parent,title,choices,selected){
    const wrap=el('fieldset');wrap.append(el('legend',title));const refs=[];
    for(const c of choices){const tick=checkbox(wrap,c.label,selected.includes(c.id));refs.push([c.id,tick]);}
    parent.append(wrap);return ()=>refs.filter(([,x])=>x.checked).map(([x])=>x);
  }
  function listRows(parent,title,initial,kind){
    const section=el('div',undefined,'learning-artifacts-collapse'),list=el('div');const rows=[];
    function add(value){
      const row=el('div',undefined,'learning-operation'),title=field(row,ghdeT("ui.title_7e8cd2056d","Title"),value.title),file=field(row,kind==='resource'?ghdeT("ui.path_relative_to_source_844417bdb7","Path relative to source"):ghdeT("ui.path_relative_to_workspace_livrable_fi_f96c36a3dc","Path relative to workspace (livrable/…) — file or folder"),value.path);
      let reader;
      if(kind==='resource'){
        const label=el('label',ghdeT("ui.source_0e570ca6fa","Source"),'group-search-label'),select=el('select');
        for(const [id,name] of [['resources',ghdeT("ui.common_resources_opt_ressources_88270c8df1","Common resources (/opt/ressources)")],['exchange',ghdeT("ui.shared_documents_workspace_exchange_fd99d0f3ed","Shared documents (workspace/exchange)")]]){const item=el('option',name);item.value=id;select.append(item);}
        select.value=value.source||'resources';label.append(select);row.append(label);
        reader=()=>({title:title.value,path:file.value,source:select.value});
      }else{
        const id=field(row,ghdeT("ui.stable_deliverable_id_8ecb5b7855","Stable deliverable ID"),value.id),required=checkbox(row,ghdeT("ui.required_4850b174b7","Required"),value.required!==false);
        reader=()=>({id:id.value,title:title.value,path:file.value,required:required.checked});
      }
      const entry={row,reader};rows.push(entry);
      row.append(button(ghdeT("ui.remove_c3812fc4ac","Remove"),()=>{rows.splice(rows.indexOf(entry),1);row.remove();}));list.append(row);
    }
    section.append(el('h4',title),list,button(ghdeT("ui.add_8d89e4a829","Add ")+kind,()=>add(kind==='resource'?{title:'',source:'resources',path:''}:{id:'',title:'',path:'livrable/',required:true})));
    initial.forEach(add);parent.append(section);return ()=>rows.map(r=>r.reader());
  }
  function render(data){
    root.replaceChildren();current=data;
    if(!data.supported){feedback.textContent=data.status==='version_mismatch'?ghdeT("ui.lab_version_differs_from_the_activity__9c3ffc58bc","Lab version differs from the activity catalogue."):ghdeT("ui.no_activity_catalogue_for_this_lab_4997e23545","No activity catalogue for this lab.");return;}
    feedback.textContent=ghdeT("ui.revision_e330d85ff9","Revision ")+data.revision+' · '+data.source+ghdeT("ui.pedagogy_9c80fa8c7c"," · pedagogy ")+data.pedagogy_version+
      (data.status==='catalogue_changed'?ghdeT("ui.catalogue_changed_review_before_saving_21ae9186c7"," · Catalogue changed: review before saving."):data.status==='reset_required'?ghdeT("ui.catalogue_references_changed_reset_to__6606ca8ba3"," · Catalogue references changed: reset to current defaults."):'');
    const note=el('p',ghdeT("ui.enabled_activities_link_their_expected_d03dfa8c26","Enabled activities link their expected deliverables to the referenced evaluations. Edit paths here to change the participant’s collection scope. Linking does not assign an evaluator or trigger collection."),'panel-subtitle');
    root.append(note);const form=el('form'),cards=[],container=el('div');
    function reorder(index,delta){const next=index+delta;if(next<0||next>=cards.length)return;[cards[index],cards[next]]=[cards[next],cards[index]];container.replaceChildren(...cards.map(c=>c.node));}
    for(const a of data.activities){
      const node=el('details',undefined,'learning-artifacts-collapse');node.append(el('summary',a.title+' · '+a.id+(a.enabled?'':ghdeT("ui.disabled_79fb364bd2"," · disabled")),'learning-subhead'));
      const fields=el('fieldset'),enabled=checkbox(fields,ghdeT("ui.activity_enabled_b9309c4973","Activity enabled"),a.enabled),title=field(fields,ghdeT("ui.title_7e8cd2056d","Title"),a.title),description=field(fields,ghdeT("ui.description_526e0087cc","Description"),a.description,true),duration=field(fields,ghdeT("ui.estimated_minutes_empty_unspecified_96e0b067ab","Estimated minutes (empty = unspecified)"),a.duration_minutes);
      duration.type='number';duration.min=1;duration.max=10080;
      const objectives=field(fields,ghdeT("ui.objectives_one_per_line_8e9a4c5aeb","Objectives (one per line)"),a.objectives.join('\n'),true),prereq=field(fields,ghdeT("ui.prerequisites_one_per_line_d5f817296a","Prerequisites (one per line)"),a.prerequisites.join('\n'),true),instructions=field(fields,ghdeT("ui.instructions_one_per_line_29763a4ca7","Instructions (one per line)"),a.instructions.join('\n'),true);
      const apps=pick(fields,'Applications',data.application_choices.map(id=>({id,label:id})),a.applications);
      const ev=pick(fields,ghdeT("ui.evaluation_references_9abdd56cb9","Evaluation references"),data.evaluation_choices.map(c=>({id:c.id,label:c.title+(c.enabled?'':ghdeT("ui.not_assigned_f7ff3ca7df"," (not assigned)"))})),a.evaluations);
      const conditional=checkbox(fields,ghdeT('activity.requires_assigned_evaluation','Show only when a linked evaluator is assigned'),!!a.requires_assigned_evaluation);
      const resources=listRows(fields,ghdeT("ui.resources_e89b30aa1d","Resources"),a.resources,'resource'),deliverables=listRows(fields,ghdeT("ui.expected_deliverables_2afd0e9ad6","Expected deliverables"),a.deliverables,'deliverable');
      const card={node,read:()=>({id:a.id,enabled:enabled.checked,title:title.value,description:description.value,duration_minutes:duration.value===''?null:Number(duration.value),objectives:lines(objectives.value),prerequisites:lines(prereq.value),instructions:lines(instructions.value),applications:apps(),resources:resources(),deliverables:deliverables(),evaluations:ev(),...((conditional.checked||Object.hasOwn(a,'requires_assigned_evaluation'))?{requires_assigned_evaluation:conditional.checked}:{})})};
      const order=el('div',undefined,'learning-actions');order.append(button(ghdeT("ui.move_up_c66feb5eb8","Move up"),()=>reorder(cards.indexOf(card),-1)),button(ghdeT("ui.move_down_40bb50da16","Move down"),()=>reorder(cards.indexOf(card),1)));fields.append(order);
      fields.disabled=!data.editable||data.status==='reset_required';node.append(fields);cards.push(card);container.append(node);
    }
    form.append(container);const actions=el('div',undefined,'learning-actions');
    const save=button(ghdeT("ui.save_activity_configuration_541ddf0d0a","Save activity configuration"),()=>commit(cards.map(c=>c.read())),'action-button primary');
    const reset=button(ghdeT("ui.restore_catalogue_defaults_d82de65ce5","Restore catalogue defaults"),()=>{if(confirm(ghdeT("ui.restore_the_current_catalogue_activity_bdf4176c50","Restore the current catalogue activity descriptions for this participant?")))commit(null);});
    save.disabled=!data.editable||data.status==='reset_required';reset.disabled=!data.editable;
    actions.append(save,reset);form.append(actions);form.addEventListener('submit',e=>e.preventDefault());root.append(form);
    if(!data.editable)root.append(el('p',ghdeT("ui.read_only_assignment_be0e1b9ae6","Read-only assignment."),'panel-subtitle'));
  }
  async function refresh(){
    const id=sid,g=++generation;current=null;root.replaceChildren();hist.hidden=true;histContent.replaceChildren();
    if(!id){feedback.textContent=ghdeT("ui.select_a_participant_to_configure_acti_3015a67de0","Select a participant to configure activities.");return;}
    feedback.textContent=ghdeT("ui.loading_activities_8d272db623","Loading activities…");
    try{
      const data=await api(path(id));if(g!==generation)return;if(data.session_id!==id)throw Error(ghdeT("ui.session_mismatch_e4c27574d2","Session mismatch"));
      render(data);
      const h=await api(path(id)+'/history');if(g!==generation)return;
      hist.hidden=!data.supported;
      for(const r of h.revisions)histContent.append(el('p','#'+r.revision+' · '+r.source+' · '+new Date(r.created_at).toLocaleString(window.GHDEI18n?.intlLocale),'panel-subtitle'));
      if(!h.revisions.length)histContent.append(el('p',ghdeT("ui.no_individual_revisions_yet_4d2e19c3de","No individual revisions yet."),'panel-subtitle'));
    }catch(e){if(g===generation)feedback.textContent=e.message;}
  }
  async function commit(activities){
    if(saving||!current?.editable||!sid)return;const id=sid,g=generation;saving=true;
    const buttons=[...root.querySelectorAll('button')].map(b=>[b,b.disabled]);buttons.forEach(([b])=>b.disabled=true);
    try{
      await api(path(id),{expected_token:current.expected_token,activities});
      if(g===generation){await refresh();window.dispatchEvent?.(new CustomEvent('ghde-activities-changed'));}
    }catch(e){if(g===generation){feedback.textContent=e.message;buttons.forEach(([b,was])=>b.disabled=was);}}
    finally{saving=false;}
  }
  $('activity-refresh').addEventListener('click',refresh);
  window.GHDEActivities={scope(id){if(id===sid)return;sid=id;void refresh();}};
  feedback.textContent=ghdeT("ui.select_a_participant_to_configure_acti_3015a67de0","Select a participant to configure activities.");
})();
