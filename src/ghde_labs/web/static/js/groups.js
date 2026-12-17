(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const base = '/api/v1/groups';
  let selected = null, labs = [], busy = false, previewed = null, currentGroup=null;
  const APPSEC='GHDE-APPSEC-001', objectives=window.GHDEObjectives;
  const optionsUrl='/api/v1/labs/'+APPSEC+'/learning-options';
  const el = (tag, value, cls) => {const e = document.createElement(tag); e.textContent = value ?? ''; if(cls) e.className = cls; return e;};
  const path = id => base + '/' + encodeURIComponent(id);
  function feedback(value, error=false) {const e=$('group-feedback'); e.textContent=value; e.className=error?'detail-error':'state-good';}
  async function api(url, method='GET', action, data) {
    const headers={}; if(action) headers['X-GHDE-Action']=action;
    if(data!==undefined) headers['Content-Type']='application/json';
    const response=await fetch(url,{method,headers,cache:'no-store',credentials:'same-origin',body:data===undefined?undefined:typeof data==='string'?data:JSON.stringify(data)});
    const result=await response.json(); if(!response.ok) throw new Error(typeof result.detail==='string'?result.detail:'HTTP '+response.status); return result;
  }
  function button(label, fn, disabled=false) {const b=el('button',label,'action-button'); b.type='button'; b.disabled=disabled; b.addEventListener('click',()=>run(fn)); return b;}
  async function run(fn) {if(busy)return; busy=true; $('groups-page').setAttribute('aria-busy','true'); try{await fn();}catch(e){feedback(e.message,true);}finally{busy=false;$('groups-page').removeAttribute('aria-busy');}}
  function invalidate(){previewed=null;$('apply-import').disabled=true;$('import-result').hidden=true;}
  const describe=objectives.describe;
  const defaultLearning=()=>({mode:'instructor_led',configuration:objectives.defaults()});
  const describeAssignment=cfg=>[cfg.mode==='autonomous'?(cfg.locked?'Autonomous · locked':'Autonomous · locks on provision'):'Instructor-led',describe(cfg.configuration)].join(' · ');
  function labOptions(container, participant=null, onSelection=()=>{}) {
    container.replaceChildren();
    const active=new Set((participant?.sessions||[]).map(s=>s.lab_id));
    const withdrawn=new Set((participant?.withdrawn_labs||[]).map(s=>s.lab_id));
    const list=el('div','','appsec-choices lab-choice-list'),count=el('small','0 selected','muted-cell');
    const update=()=>{const n=selectedLabs(container).length;count.textContent=n+' selected';onSelection(n);};
    for(const lab of labs){
      const label=el('label','','appsec-choice'),input=el('input');
      input.type='checkbox';input.name='labs';input.value=lab.id;
      input.checked=active.has(lab.id);input.disabled=active.has(lab.id);
      const title=el('span',lab.title);
      title.append(el('small',lab.id+(active.has(lab.id)?' · Assigned':withdrawn.has(lab.id)?' · Previously assigned — restore':'')));
      label.append(input,title);list.append(label);input.addEventListener('change',update);
    }
    container.append(list,count);update();
  }
  const selectedLabs=container=>[...container.querySelectorAll('input[name=labs]:checked')].filter(e=>!e.disabled).map(e=>e.value);
  const assignmentData=container=>({labs:selectedLabs(container)});

  let modalSave=null;
  async function openAssignment(config,title,opts,onSave){
    const data=await api(optionsUrl);
    $('appsec-title').textContent=title;$('appsec-error').textContent='';
    $('assignment-metadata').hidden=false;
    $('appsec-user-wrap').hidden=!opts.user;$('appsec-user').value=config.account?.webgoat_user||'';
    const mode=$('assignment-mode'),root=$('appsec-providers');
    mode.replaceChildren();
    const guided=el('option','Instructor-led — editable');guided.value='instructor_led';mode.append(guided);
    if(opts.allowAutonomous){const locked=el('option','Autonomous — locks on provisioning');locked.value='autonomous';mode.append(locked);}
    mode.value=config.mode||'instructor_led';
    let catalogueRequest=null;
    const refreshJuice=()=>{
      if(!catalogueRequest)catalogueRequest=api('/api/v1/learning/juice-catalogue/refresh','POST','learning-juice-catalogue',{})
        .then(result=>{data.objective_catalogue['juice-shop']=result;return result;})
        .finally(()=>{catalogueRequest=null;});
      return catalogueRequest;
    };
    let read;
    const render=v=>{read=objectives.editor(root,data.objective_catalogue,v,e=>$('appsec-error').textContent=e,{refreshJuice});};
    render(opts.fresh?data.defaults:config.configuration);
    $('assignment-defaults').onclick=()=>{render(data.defaults);$('appsec-error').textContent='';};
    const note=()=>{
      $('assignment-policy-note').textContent=mode.value==='autonomous'?'Select explicit objectives (or Not assigned). Editing is allowed until first provisioning, then locked.':'Instructor-led: objectives can be adapted without restarting Docker.';
    };
    mode.onchange=note;note();
    modalSave=async()=>{
      const v={mode:mode.value,configuration:read()};
      if(opts.user){v.account={webgoat_user:$('appsec-user').value.trim()};if(!v.account.webgoat_user)throw Error('Enter the dedicated WebGoat username.');}
      if(mode.value==='autonomous'&&(Object.values(v.configuration).some(s=>s.mode==='all')||!Object.values(v.configuration).some(s=>s.mode==='selected')))throw Error('Autonomous mode requires explicitly selected objectives, not All or empty.');
      await onSave(v);$('appsec-dialog').close();
    };
    $('appsec-dialog').showModal();
  }
  $('appsec-cancel').onclick=()=>$('appsec-dialog').close();
  $('appsec-save').onclick=async()=>{if(!modalSave||$('appsec-save').disabled)return;$('appsec-save').disabled=true;try{await modalSave();}catch(e){$('appsec-error').textContent=e.message;}finally{$('appsec-save').disabled=false;}};

  function renderBulk(g){
    const create=$('bulk-action').value==='assign',list=$('bulk-targets');list.replaceChildren();
    for(const p of g.participants){
      const s=p.sessions.find(x=>x.lab_id===APPSEC);
      const withdrawn=(p.withdrawn_labs||[]).some(x=>x.lab_id===APPSEC);
      const eligible=create?(!s&&!withdrawn):(s&&s.learning?.editable);
      if(!eligible)continue;
      const label=el('label','','appsec-choice'),ch=el('input');ch.type='checkbox';ch.value=p.id;
      const desc=el('span',p.display_name);desc.append(el('small',p.id+(s?' · '+s.state+' · revision '+s.learning.revision:'')));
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
    if(!pids.length||pids.length>100)throw Error('Select 1–100 participants.');
    const create=$('bulk-action').value==='assign';
    const sessions=pids.map(id=>g.participants.find(p=>p.id===id).sessions.find(s=>s.lab_id===APPSEC)).filter(Boolean);
    if(!create&&new Set(sessions.map(s=>s.lab_version)).size!==1)throw Error('Select assignments of the same lab version.');
    await openAssignment(defaultLearning(),(create?'Assign':'Update')+' APPSEC — '+pids.length+' participants',
      {user:false,allowAutonomous:create||sessions.every(s=>s.state==='NEW'),fresh:true},async v=>{
      if(!confirm((create?'Assign the lab to ':'Replace objectives for ')+pids.length+' selected participant(s)? Existing results are kept.'))throw Error('Operation cancelled.');
      const data=create?{lab_id:APPSEC,participant_ids:pids,learning:v}:{lab_id:APPSEC,targets:sessions.map(s=>({session_id:s.id,revision:s.learning.revision})),learning:v};
      const r=await api(path(g.id)+(create?'/learning-assignments':'/learning-configurations'),'POST',create?'learning-assign':'learning-configure',data);
      await refresh();feedback((r.created??r.updated)+' assignment(s) saved. No Docker changes.');
    });
  });
  const normalize = value => String(value ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();
  function filterList(listId, searchId, countId, emptyId, noun, emptyMessage) {
    const list=$(listId), rows=[...list.children], terms=normalize($(searchId).value).split(/\s+/).filter(Boolean);
    let visible=0;
    for(const row of rows){row.hidden=!terms.every(term=>row.dataset.search.includes(term));if(!row.hidden)visible++;}
    $(countId).textContent=`${visible} / ${rows.length} ${noun}`;
    $(emptyId).textContent=rows.length?'No matching '+noun+'.':emptyMessage;
    $(emptyId).hidden=visible!==0;
  }
  const filterGroups=()=>filterList('group-list','group-search','group-count','group-empty','groups','No groups yet.');
  const filterParticipants=()=>filterList('group-participants','participant-search','participant-count','participant-empty','participants','No participants in this group.');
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
      b.append(el('strong',g.name),el('span',g.id,'group-row-id'),el('span',`${g.participant_count} participants · ${g.session_count} sessions`,'group-row-meta'));
      list.append(b);
    }
    filterGroups();list.scrollTop=scroll;
    $('group-detail').hidden=!selected;$('group-placeholder').hidden=!!selected;
    if(selected)await detail();else renderedGroup=null;
  }
  async function detail(){
    const g=await api(path(selected)), same=renderedGroup===g.id, list=$('group-participants');
    const scroll=same?list.scrollTop:0;
    const expanded=new Set(same?[...list.querySelectorAll('details[open]')].map(e=>e.dataset.participant):[]);
    if(!same){$('participant-search').value='';$('add-participant').reset();}
    renderedGroup=g.id;currentGroup=g;renderBulk(g);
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
      summary.append(identity,el('span',`${p.sessions.length} session${p.sessions.length===1?'':'s'}`,'count-pill'));card.append(summary);
      const body=el('div','','participant-body');
      for(const s of p.sessions){
        const assigned=el('div','','assigned-lab-card');
        assigned.append(el('strong',s.lab_id+' · '+s.lab_version),el('p',s.state+' · '+s.id,'group-row-id'));
        const actions=el('div','','detail-actions');
        if(s.learning){
          assigned.append(el('p',describeAssignment(s.learning)+' · WebGoat: '+s.appsec.webgoat_user,'panel-subtitle'));
          actions.append(button(s.learning.locked?'Autonomous — locked':'Configure lab',()=>openAssignment(s.learning,'APPSEC — '+p.display_name,
            {user:true,allowAutonomous:s.state==='NEW',labVersion:s.lab_version},async v=>{
              await api(path(g.id)+'/learning-configurations','POST','learning-configure',{lab_id:s.lab_id,targets:[{session_id:s.id,revision:s.learning.revision}],learning:v});
              await refresh();feedback('Pedagogical scope updated. No Docker changes.');
            }),!s.learning.editable));
          actions.append(button('History',async()=>{
            const data=await api(path(g.id)+'/assignments/'+encodeURIComponent(s.id)+'/history');
            const history=$('assignment-history');history.replaceChildren();
            for(const r of data.revisions){const block=el('div','','assigned-lab-card');block.append(el('strong','Revision '+r.revision+' · '+r.reason),el('p',r.created_at?new Date(r.created_at).toLocaleString():'Previous configuration','panel-subtitle'),el('p',r.mode+' · '+describe(r.configuration)),el('pre',JSON.stringify(r.configuration,null,2),'detail-pre'));history.append(block);}
            $('history-dialog').showModal();
          }));
        }
        actions.append(button('Remove lab',async()=>{
          if(!['NEW','DESTROYED'].includes(s.state)){feedback('Destroy this session from Sessions first, then remove the lab. Artifacts remain available.',true);return;}
          if(!confirm('Withdraw '+s.lab_id+' from '+p.display_name+'? Invitations will be revoked. History will be kept.'))return;
          await api(path(g.id)+'/assignments/'+encodeURIComponent(s.id)+'/withdraw','POST','lab-withdraw',{confirm_session_id:s.id});
          await refresh();feedback('Lab withdrawn. History preserved.');
        }));
        assigned.append(actions);body.append(assigned);
      }
      if(!p.sessions.length)body.append(el('p','No lab assignments.','muted-cell'));
      const actions=el('div','','detail-actions');const member=path(g.id)+'/participants/'+encodeURIComponent(p.id);
      actions.append(button('Rename participant',async()=>{const name=prompt('New display name (applies to this identity in all groups):',p.display_name);if(name===null)return;await api(member,'PATCH','participant-rename',{display_name:name});await refresh();feedback('Participant renamed.');}),button('Remove participant',async()=>{if(!confirm('Remove this participant from the group? Sessions must be destroyed first. Existing collected work and history will be archived.'))return;await api(member,'DELETE','participant-remove');await refresh();feedback('Participant removed.');},!p.can_remove));body.append(actions);if(!p.can_remove)body.append(el('small','Destroy provisioned sessions before removing this participant.','muted-cell'));
      const options=el('div','','group-options');
      const assign=button('Assign selected labs',async()=>{
        const ids=selectedLabs(options);if(!ids.length)return;
        if((p.withdrawn_labs||[]).some(s=>ids.includes(s.lab_id))&&!confirm('Restore previously assigned labs with their original history? A new invitation is required.'))return;
        const r=await api(member+'/labs','POST','participant-assign',assignmentData(options));
        await refresh();feedback(`${r.created} new, ${r.restored||0} restored, ${r.existing} already assigned. No containers started.`);
      },true);
      labOptions(options,p,n=>assign.disabled=!n);body.prepend(options,assign);
      card.append(body);list.append(card);
    }
    filterParticipants();list.scrollTop=scroll;
  }
  $('history-close').onclick=()=>$('history-dialog').close();
  $('group-refresh').addEventListener('click',()=>run(async()=>{labs=(await api('/api/v1/labs')).labs;labOptions($('participant-labs'));await refresh();feedback('Refreshed.');}));
  $('create-group').addEventListener('submit',e=>{e.preventDefault();run(async()=>{const data=Object.fromEntries(new FormData(e.target));const g=await api(base,'POST','group-create',data);selected=g.id;$('group-search').value='';e.target.reset();await refresh();feedback('Group created.');});});
  $('rename-group').addEventListener('submit',e=>{e.preventDefault();run(async()=>{await api(path(selected),'PATCH','group-rename',{name:e.target.elements.name.value});await refresh();feedback('Group renamed.');});});
  $('delete-group').addEventListener('click',()=>run(async()=>{if(!confirm('Delete this group and remove its participants? Sessions must be destroyed first. Collected work and history will be archived.'))return;await api(path(selected),'DELETE','group-delete');selected=null;await refresh();feedback('Group deleted.');}));
  $('add-participant').addEventListener('submit',e=>{e.preventDefault();run(async()=>{const r=await api(path(selected)+'/participants','POST','participant-add',{id:e.target.elements.id.value,display_name:e.target.elements.display_name.value,...assignmentData($('participant-labs'))});e.target.reset();labOptions($('participant-labs'));await refresh();feedback(`Participant saved. ${r.created} new session(s), ${r.existing} existing.`);});});
  $('group-json').addEventListener('input',invalidate);
  $('group-file').addEventListener('change',()=>run(async()=>{invalidate();const file=$('group-file').files[0];if(!file)return;if(file.size>2*1024*1024)throw new Error('JSON exceeds 2 MiB.');$('group-json').value=await file.text();invalidate();}));
  $('preview-import').addEventListener('click',()=>run(async()=>{invalidate();const raw=$('group-json').value;const r=await api(base+'/import/preview','POST','group-preview',raw);$('import-result').textContent=`Preview only: ${r.created} new session(s), ${r.existing} existing. No data changed.`;$('import-result').hidden=false;if($('group-json').value===raw){previewed=raw;$('apply-import').disabled=false;}}));
  $('apply-import').addEventListener('click',()=>run(async()=>{if(previewed===null||previewed!==$('group-json').value)throw new Error('Preview the current JSON first.');if(!confirm('Import this group and its assignments? No containers will be started.'))return;const raw=previewed;invalidate();const r=await api(base+'/import','POST','group-import',raw);selected=JSON.parse(raw.replace(/^\uFEFF/,'')).group.id;$('group-search').value='';await refresh();feedback(`Import completed: ${r.created} new session(s), ${r.existing} existing.`);}));
  run(async()=>{labs=(await api('/api/v1/labs')).labs;labOptions($('participant-labs'));await refresh();});
})();
