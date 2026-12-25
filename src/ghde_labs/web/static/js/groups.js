(() => {
  'use strict';
  const ghdeError=message=>(typeof window !== 'undefined' ? window.GHDEI18n?.error(message) : undefined) ?? message;
  const ghdeStatus=value=>(typeof window !== 'undefined' ? window.GHDEI18n?.status(value) : undefined) ?? value;
  const ghdeT=(key, fallback, values=[])=>(typeof window !== 'undefined' ? window.GHDEI18n?.t(key, fallback, values) : undefined) ?? fallback.replace(/⟦(\d+)⟧/g, (_,i)=>String(values[Number(i)]));
  const $ = id => document.getElementById(id);
  const base = '/api/v1/groups';
  let selected = null, labs = [], busy = false, previewed = null, currentGroup=null;
  const APPSEC='GHDE-APPSEC-001', objectives=window.GHDEObjectives;
  const el = (tag, value, cls) => {const e = document.createElement(tag); e.textContent = value ?? ''; if(cls) e.className = cls; return e;};
  const path = id => base + '/' + encodeURIComponent(id);
  function feedback(value, error=false) {const e=$('group-feedback'); e.textContent=value; e.className=error?'detail-error':'state-good';}
  async function api(url, method='GET', action, data) {
    const headers={}; if(action) headers['X-GHDE-Action']=action;
    if(data!==undefined) headers['Content-Type']='application/json';
    const response=await fetch(url,{method,headers,cache:'no-store',credentials:'same-origin',body:data===undefined?undefined:typeof data==='string'?data:JSON.stringify(data)});
    const result=await response.json(); if(!response.ok) throw new Error(typeof result.detail==='string'?ghdeError(result.detail):'HTTP '+response.status); return result;
  }
  function button(label, fn, disabled=false) {const b=el('button',label,'action-button'); b.type='button'; b.disabled=disabled; b.addEventListener('click',()=>run(fn)); return b;}
  async function run(fn) {if(busy)return; busy=true; $('groups-page').setAttribute('aria-busy','true'); try{await fn();}catch(e){feedback(e.message,true);}finally{busy=false;$('groups-page').removeAttribute('aria-busy');}}
  function invalidate(){previewed=null;$('apply-import').disabled=true;$('import-result').hidden=true;}
  const describe=objectives.describe;
  const defaultLearning=()=>({mode:'instructor_led',configuration:objectives.defaults()});
  const describeAssignment=cfg=>[cfg.mode==='autonomous'?(cfg.locked?ghdeT("ui.autonomous_locked_00be19eec9","Autonomous · locked"):ghdeT("ui.autonomous_locks_on_provision_d36028e599","Autonomous · locks on provision")):ghdeT("ui.instructor_led_6b70ee68ba","Instructor-led"),describe(cfg.configuration)].join(' · ');
  function labOptions(container, participant=null, onSelection=()=>{}) {
    container.replaceChildren();
    const active=new Set((participant?.sessions||[]).map(s=>s.lab_id));
    const withdrawn=new Set((participant?.withdrawn_labs||[]).map(s=>s.lab_id));
    const list=el('div','','appsec-choices lab-choice-list'),count=el('small',ghdeT("ui.0_selected_08ff49a1bd","0 selected"),'muted-cell');
    const update=()=>{const n=selectedLabs(container).length;count.textContent=n+ghdeT("ui.selected_97a2e8815a"," selected");onSelection(n);};
    for(const lab of labs){
      const label=el('label','','appsec-choice'),input=el('input');
      input.type='checkbox';input.name='labs';input.value=lab.id;
      input.checked=active.has(lab.id);input.disabled=active.has(lab.id);
      const title=el('span',lab.title);
      title.append(el('small',lab.id+(active.has(lab.id)?ghdeT("ui.assigned_c1273bfda2"," · Assigned"):withdrawn.has(lab.id)?ghdeT("ui.previously_assigned_restore_2e6af0bd4f"," · Previously assigned — restore"):'')));
      label.append(input,title);list.append(label);input.addEventListener('change',update);
    }
    container.append(list,count);update();
  }
  const selectedLabs=container=>[...container.querySelectorAll('input[name=labs]:checked')].filter(e=>!e.disabled).map(e=>e.value);
  const assignmentData=container=>({labs:selectedLabs(container)});

  const openAssignment=window.GHDEAssignmentDialog.open;

  function renderBulk(g){
    const create=$('bulk-action').value==='assign',list=$('bulk-targets');list.replaceChildren();
    for(const p of g.participants){
      const s=p.sessions.find(x=>x.lab_id===APPSEC);
      const withdrawn=(p.withdrawn_labs||[]).some(x=>x.lab_id===APPSEC);
      const eligible=create?(!s&&!withdrawn):(s&&s.learning?.editable);
      if(!eligible)continue;
      const label=el('label','','appsec-choice'),ch=el('input');ch.type='checkbox';ch.value=p.id;
      const desc=el('span',p.display_name);desc.append(el('small',p.id+(s?' · '+ghdeStatus(s.state)+ghdeT("ui.revision_3b0e4579f5"," · revision ")+s.learning.revision:'')));
      label.append(ch,desc);list.append(label);
    }
    $('bulk-configure').disabled=!list.children.length;
    $('bulk-empty').hidden=!!list.children.length;
  }
  $('bulk-action').onchange=()=>{if(currentGroup)renderBulk(currentGroup);};
  $('bulk-all').onclick=()=>{for(const c of $('bulk-targets').querySelectorAll('input'))c.checked=true;};
  $('bulk-clear').onclick=()=>{for(const c of $('bulk-targets').querySelectorAll('input'))c.checked=false;};
  $('bulk-configure').onclick=()=>run(async()=>{
    const g=currentGroup,pids=[...$('bulk-targets').querySelectorAll('input:checked')].map(c=>c.value);
    if(!pids.length||pids.length>100)throw Error(ghdeT("ui.select_1100_participants_b2dd84c028","Select 1–100 participants."));
    const create=$('bulk-action').value==='assign';
    const sessions=pids.map(id=>g.participants.find(p=>p.id===id).sessions.find(s=>s.lab_id===APPSEC)).filter(Boolean);
    if(!create&&new Set(sessions.map(s=>s.lab_version)).size!==1)throw Error(ghdeT("ui.select_assignments_of_the_same_lab_ver_65a996be07","Select assignments of the same lab version."));
    await openAssignment(defaultLearning(),(create?ghdeT("ui.assign_8ece895c9b","Assign"):ghdeT("ui.update_c1c1009d3f","Update"))+' APPSEC — '+pids.length+ghdeT("ui.participants_050ddf0107"," participants"),
      {user:false,allowAutonomous:create||sessions.every(s=>s.state==='NEW'),fresh:true},async v=>{
      if(!confirm((create?ghdeT("ui.assign_the_lab_to_152003e6e4","Assign the lab to "):ghdeT("ui.replace_objectives_for_625c4d7bda","Replace objectives for "))+pids.length+ghdeT("ui.selected_participant_s_existing_result_8a53e83d67"," selected participant(s)? Existing results are kept.")))throw Error(ghdeT("ui.operation_cancelled_386cf3b4f8","Operation cancelled."));
      const data=create?{lab_id:APPSEC,participant_ids:pids,learning:v}:{lab_id:APPSEC,targets:sessions.map(s=>({session_id:s.id,revision:s.learning.revision})),learning:v};
      const r=await api(path(g.id)+(create?'/learning-assignments':'/learning-configurations'),'POST',create?'learning-assign':'learning-configure',data);
      await refresh();feedback((r.created??r.updated)+ghdeT("ui.assignment_s_saved_no_docker_changes_027d58ccde"," assignment(s) saved. No Docker changes."));
    });
  });
  const normalize = value => String(value ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();
  function filterList(listId, searchId, countId, emptyId, noun, emptyMessage) {
    const list=$(listId), rows=[...list.children], terms=normalize($(searchId).value).split(/\s+/).filter(Boolean);
    let visible=0;
    for(const row of rows){row.hidden=!terms.every(term=>row.dataset.search.includes(term));if(!row.hidden)visible++;}
    $(countId).textContent=`${visible} / ${rows.length} ${noun}`;
    $(emptyId).textContent=rows.length?ghdeT("ui.no_matching_f7953ef2fe","No matching ")+noun+'.':emptyMessage;
    $(emptyId).hidden=visible!==0;
  }
  const filterGroups=()=>filterList('group-list','group-search','group-count','group-empty','groups',ghdeT("ui.no_groups_yet_bc86aeacdf","No groups yet."));
  const filterParticipants=()=>filterList('group-participants','participant-search','participant-count','participant-empty','participants',ghdeT("ui.no_participants_in_this_group_bb87af00ea","No participants in this group."));
  $('group-search').addEventListener('input',()=>{filterGroups();$('group-list').scrollTop=0;});
  $('participant-search').addEventListener('input',()=>{filterParticipants();$('group-participants').scrollTop=0;});
  let renderedGroup=null;
  async function refresh(){
    const data=await api(base); const list=$('group-list'), scroll=list.scrollTop;
    if(!data.groups.some(g=>g.id===selected))selected=data.groups[0]?.id??null;
    list.replaceChildren();
    for(const g of data.groups){
      const b=button('',async()=>{selected=g.id;await refresh();});
      b.classList.add('group-list-row'); b.classList.toggle('primary',selected===g.id);
      if(selected===g.id)b.setAttribute('aria-current','true');
      b.dataset.search=normalize(`${g.name} ${g.id}`);
      b.append(el('strong',g.name),el('span',g.id,'group-row-id'),el('span',ghdeT("ui.0_participants_1_sessions_864f10e107","⟦0⟧ participants · ⟦1⟧ sessions", [g.participant_count, g.session_count]),'group-row-meta'));
      list.append(b);
    }
    filterGroups();list.scrollTop=scroll;
    $('group-detail').hidden=!selected;$('group-placeholder').hidden=!!selected;
    if(selected)await detail();else renderedGroup=null;
  }
  let chatSettingsGroup=null,chatSettingsRequest=0;
  const chatSettingsForm=$('chat-settings-form');
  function chatSettingsInputs(config){
    for(const k of ['enabled','private','group'])chatSettingsForm.elements[k].checked=config[k];
    chatSettingsForm.elements.private.disabled=!config.enabled;
    chatSettingsForm.elements.group.disabled=!config.enabled;
  }
  async function loadChatSettings(gid){
    const generation=++chatSettingsRequest;
    chatSettingsGroup=null;
    $('chat-settings-save').disabled=true;
    $('group-messages-link').href='/messages?group='+encodeURIComponent(gid);
    $('chat-settings-status').textContent=ghdeT("ui.chargement_66474911d9","Chargement…");
    try{
      const config=await api('/api/v1/messages/groups/'+encodeURIComponent(gid)+'/settings');
      if(generation!==chatSettingsRequest||selected!==gid)return;
      chatSettingsInputs(config);chatSettingsGroup=gid;
      $('chat-settings-save').disabled=false;
      $('chat-settings-status').textContent='';
    }catch(e){if(generation===chatSettingsRequest)$('chat-settings-status').textContent=e.message;}
  }
  chatSettingsForm.elements.enabled.addEventListener('change',()=>{
    for(const k of ['private','group'])chatSettingsForm.elements[k].disabled=!chatSettingsForm.elements.enabled.checked;
  });
  chatSettingsForm.addEventListener('submit',e=>{
    e.preventDefault();
    run(async()=>{
      const gid=chatSettingsGroup;if(!gid||gid!==selected)return;
      const config=Object.fromEntries(['enabled','private','group'].map(k=>[k,chatSettingsForm.elements[k].checked]));
      await api('/api/v1/messages/groups/'+encodeURIComponent(gid)+'/settings','POST','chat-settings',config);
      $('chat-settings-status').textContent=ghdeT("ui.configuration_enregistree_3ac55513e8","Configuration enregistrée.");
    });
  });
  async function detail(){
    const g=await api(path(selected)), same=renderedGroup===g.id, list=$('group-participants');
    const scroll=same?list.scrollTop:0;
    const expanded=new Set(same?[...list.querySelectorAll('details[open]')].map(e=>e.dataset.participant):[]);
    if(!same){$('participant-search').value='';$('add-participant').reset();}
    renderedGroup=g.id;currentGroup=g;renderBulk(g);void loadChatSettings(g.id);
    if(!same)labOptions($('participant-labs'));
    $('selected-group').textContent=g.name;$('selected-group-id').textContent=g.id;
    $('participant-total').textContent=g.participant_count;$('session-total').textContent=g.session_count;
    $('rename-group').elements.name.value=g.name;$('delete-group').disabled=!g.can_delete;$('delete-group-note').hidden=g.can_delete;
    list.replaceChildren();
    for(const p of g.participants){
      const card=el('details','','participant-row');card.dataset.participant=p.id;card.open=expanded.has(p.id);
      card.dataset.search=normalize([p.display_name,p.id,...[...p.sessions,...(p.withdrawn_labs||[])].map(s=>s.lab_id)].join(' '));
      const summary=el('summary','','participant-summary');
      const identity=el('span','','participant-identity');identity.append(el('strong',p.display_name),el('span',p.id,'group-row-id'));
      summary.append(identity,el('span',ghdeT("ui.0_session1_fa0d1a229f","⟦0⟧ session⟦1⟧", [p.sessions.length, p.sessions.length===1?'':'s']),'count-pill'));card.append(summary);
      const body=el('div','','participant-body');
      for(const s of p.sessions){
        const assigned=el('div','','assigned-lab-card');
        assigned.append(el('strong',s.lab_id+' · '+s.lab_version),el('p',ghdeStatus(s.state)+' · '+s.id,'group-row-id'));
        const actions=el('div','','detail-actions');
        if(s.evaluation_supported)actions.append(button(ghdeT("ui.assign_evaluators_b9635ee619","Assign evaluators"),()=>window.GHDEEvaluation.configureSelection(
          s.id,p.display_name,
          async()=>{await refresh();feedback(ghdeT("ui.evaluation_rules_saved_existing_result_09527f0d18","Evaluation rules saved. Existing results unchanged."));}),s.learning?.editable===false));
        if(s.learning){
          assigned.append(el('p',describeAssignment(s.learning),'panel-subtitle'));
          actions.append(button(s.learning.locked?ghdeT("ui.autonomous_locked_d9bea075b8","Autonomous — locked"):ghdeT("ui.configure_lab_f0b7ea3cc2","Configure lab"),()=>openAssignment(s.learning,'APPSEC — '+p.display_name,
            {user:true,allowAutonomous:s.state==='NEW',labVersion:s.lab_version},async v=>{
              await api(path(g.id)+'/learning-configurations','POST','learning-configure',{lab_id:s.lab_id,targets:[{session_id:s.id,revision:s.learning.revision}],learning:v});
              await refresh();feedback(ghdeT("ui.pedagogical_scope_updated_no_docker_ch_504ee13c24","Pedagogical scope updated. No Docker changes."));
            }),!s.learning.editable));

          actions.append(button(ghdeT("ui.history_0e76960093","History"),async()=>{
            const data=await api(path(g.id)+'/assignments/'+encodeURIComponent(s.id)+'/history');
            const history=$('assignment-history');history.replaceChildren();
            for(const r of data.revisions){const block=el('div','','assigned-lab-card');block.append(el('strong',ghdeT("ui.revision_e330d85ff9","Revision ")+r.revision+' · '+r.reason),el('p',r.created_at?new Date(r.created_at).toLocaleString(window.GHDEI18n?.intlLocale):ghdeT("ui.previous_configuration_84d8c03716","Previous configuration"),'panel-subtitle'),el('p',r.mode+' · '+describe(r.configuration)),el('pre',JSON.stringify(r.configuration,null,2),'detail-pre'));history.append(block);}
            $('history-dialog').showModal();
          }));
        }
        actions.append(button(ghdeT("ui.remove_lab_0b62decdf2","Remove lab"),async()=>{
          if(!['NEW','DESTROYED'].includes(s.state)){feedback(ghdeT("ui.destroy_this_session_from_sessions_fir_c8afa02206","Destroy this session from Sessions first, then remove the lab. Artifacts remain available."),true);return;}
          if(!confirm(ghdeT("ui.withdraw_bc334b6b24","Withdraw ")+s.lab_id+ghdeT("ui.from_ed4c06d4db"," from ")+p.display_name+ghdeT("ui.invitations_will_be_revoked_history_wi_4d6d4fb3c8","? Invitations will be revoked. History will be kept.")))return;
          await api(path(g.id)+'/assignments/'+encodeURIComponent(s.id)+'/withdraw','POST','lab-withdraw',{confirm_session_id:s.id});
          await refresh();feedback(ghdeT("ui.lab_withdrawn_history_preserved_7076f01f99","Lab withdrawn. History preserved."));
        }));
        assigned.append(actions);body.append(assigned);
      }
      if(!p.sessions.length)body.append(el('p',ghdeT("ui.no_lab_assignments_a6019303be","No lab assignments."),'muted-cell'));
      const actions=el('div','','detail-actions');const member=path(g.id)+'/participants/'+encodeURIComponent(p.id);
      actions.append(button(ghdeT("ui.rename_participant_6c883588fc","Rename participant"),async()=>{const name=prompt(ghdeT("ui.new_display_name_applies_to_this_ident_7c627a99cf","New display name (applies to this identity in all groups):"),p.display_name);if(name===null)return;await api(member,'PATCH','participant-rename',{display_name:name});await refresh();feedback(ghdeT("ui.participant_renamed_fe8c1434af","Participant renamed."));}),button(ghdeT("ui.remove_participant_54b3a67153","Remove participant"),async()=>{if(!confirm(ghdeT("ui.remove_this_participant_from_the_group_b078ab4c3c","Remove this participant from the group? Sessions must be destroyed first. Existing collected work and history will be archived.")))return;await api(member,'DELETE','participant-remove');await refresh();feedback(ghdeT("ui.participant_removed_e438ea8180","Participant removed."));},!p.can_remove));body.append(actions);if(!p.can_remove)body.append(el('small',ghdeT("ui.destroy_provisioned_sessions_before_re_efccf00f0f","Destroy provisioned sessions before removing this participant."),'muted-cell'));
      const options=el('div','','group-options');
      const assign=button(ghdeT("ui.assign_selected_labs_d312cd67f5","Assign selected labs"),async()=>{
        const ids=selectedLabs(options);if(!ids.length)return;
        if((p.withdrawn_labs||[]).some(s=>ids.includes(s.lab_id))&&!confirm(ghdeT("ui.restore_previously_assigned_labs_with__4836f35b37","Restore previously assigned labs with their original history? A new invitation is required.")))return;
        const r=await api(member+'/labs','POST','participant-assign',assignmentData(options));
        await refresh();feedback(ghdeT("ui.0_new_1_restored_2_already_assigned_no_8362f21395","⟦0⟧ new, ⟦1⟧ restored, ⟦2⟧ already assigned. No containers started.", [r.created, r.restored||0, r.existing]));
      },true);
      labOptions(options,p,n=>assign.disabled=!n);body.prepend(options,assign);
      card.append(body);list.append(card);
    }
    filterParticipants();list.scrollTop=scroll;
  }
  $('history-close').onclick=()=>$('history-dialog').close();
  $('group-refresh').addEventListener('click',()=>run(async()=>{labs=(await api('/api/v1/labs')).labs;labOptions($('participant-labs'));await refresh();feedback(ghdeT("ui.refreshed_5df70e6bd4","Refreshed."));}));
  $('create-group').addEventListener('submit',e=>{e.preventDefault();run(async()=>{const data=Object.fromEntries(new FormData(e.target));const g=await api(base,'POST','group-create',data);selected=g.id;$('group-search').value='';e.target.reset();await refresh();feedback(ghdeT("ui.group_created_8714f568dc","Group created."));});});
  $('rename-group').addEventListener('submit',e=>{e.preventDefault();run(async()=>{await api(path(selected),'PATCH','group-rename',{name:e.target.elements.name.value});await refresh();feedback(ghdeT("ui.group_renamed_821eab9a18","Group renamed."));});});
  $('delete-group').addEventListener('click',()=>run(async()=>{if(!confirm(ghdeT("ui.delete_this_group_and_remove_its_parti_71c2573790","Delete this group and remove its participants? Sessions must be destroyed first. Collected work and history will be archived.")))return;await api(path(selected),'DELETE','group-delete');selected=null;await refresh();feedback(ghdeT("ui.group_deleted_f30aebe47b","Group deleted."));}));
  $('add-participant').addEventListener('submit',e=>{e.preventDefault();run(async()=>{const r=await api(path(selected)+'/participants','POST','participant-add',{id:e.target.elements.id.value,display_name:e.target.elements.display_name.value,...assignmentData($('participant-labs'))});e.target.reset();labOptions($('participant-labs'));await refresh();feedback(ghdeT("ui.participant_saved_0_new_session_s_1_ex_1b5b00ff83","Participant saved. ⟦0⟧ new session(s), ⟦1⟧ existing.", [r.created, r.existing]));});});
  $('group-json').addEventListener('input',invalidate);
  $('group-file').addEventListener('change',()=>run(async()=>{invalidate();const file=$('group-file').files[0];if(!file)return;if(file.size>2*1024*1024)throw new Error(ghdeT("ui.json_exceeds_2_mib_a2eb6c9e2d","JSON exceeds 2 MiB."));$('group-json').value=await file.text();invalidate();}));
  $('preview-import').addEventListener('click',()=>run(async()=>{invalidate();const raw=$('group-json').value;const r=await api(base+'/import/preview','POST','group-preview',raw);$('import-result').textContent=ghdeT("ui.preview_only_0_new_session_s_1_existin_5644b2f1a3","Preview only: ⟦0⟧ new session(s), ⟦1⟧ existing. No data changed.", [r.created, r.existing]);$('import-result').hidden=false;if($('group-json').value===raw){previewed=raw;$('apply-import').disabled=false;}}));
  $('apply-import').addEventListener('click',()=>run(async()=>{if(previewed===null||previewed!==$('group-json').value)throw new Error(ghdeT("ui.preview_the_current_json_first_0b15f194a7","Preview the current JSON first."));if(!confirm(ghdeT("ui.import_this_group_and_its_assignments__d2dd572b30","Import this group and its assignments? No containers will be started.")))return;const raw=previewed;invalidate();const r=await api(base+'/import','POST','group-import',raw);selected=JSON.parse(raw.replace(/^\uFEFF/,'')).group.id;$('group-search').value='';await refresh();feedback(ghdeT("ui.import_completed_0_new_session_s_1_exi_4309e8b77c","Import completed: ⟦0⟧ new session(s), ⟦1⟧ existing.", [r.created, r.existing]));}));
  run(async()=>{labs=(await api('/api/v1/labs')).labs;labOptions($('participant-labs'));await refresh();});
})();
