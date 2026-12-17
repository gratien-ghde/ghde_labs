(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const base = '/api/v1/groups';
  let selected = null, labs = [], busy = false, previewed = null, preset=null;
  const APPSEC='GHDE-APPSEC-001',providers=['juice-shop','webgoat'];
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
  function describe(profile){return providers.map(p=>p+': '+(profile[p].mode==='selected'?profile[p].keys.length+' selected':profile[p].mode==='all'?'all':'none')).join(' · ');}
  function labOptions(container, excluded=[], participantId=null) {
    container.replaceChildren();delete container.dataset.appsec;
    for(const lab of labs.filter(x=>!excluded.includes(x.id))){
      const label=el('label'),input=document.createElement('input'); input.type='checkbox';input.name='labs';input.value=lab.id;
      label.append(input,document.createTextNode(' '+lab.id+' · '+lab.title));container.append(label);
      if(lab.id===APPSEC){
        const settings=el('div','','appsec-inline');settings.hidden=true;
        const desc=el('small','Group defaults');const configure=button('Configure APPSEC',async()=>{
          const pid=participantId||$('add-participant').elements.id.value.trim();
          if(!pid)throw Error('Enter the participant ID first.');
          const value=container.dataset.appsec?JSON.parse(container.dataset.appsec):{profile:preset,webgoat_user:pid};
          await editProfile(value,'APPSEC — '+pid,false,async v=>{container.dataset.appsec=JSON.stringify(v);desc.textContent=describe(v.profile)+' · WebGoat: '+v.webgoat_user;});
        });
        settings.append(configure,desc);container.append(settings);
        input.addEventListener('change',()=>{settings.hidden=!input.checked;if(input.checked&&!container.dataset.appsec)desc.textContent='Group defaults: '+describe(preset);});
      }
    }
    if(!container.children.length)container.append(el('span','No additional labs available','muted-cell'));
  }
  const selectedLabs = container => [...container.querySelectorAll('input[name=labs]:checked')].map(e=>e.value);
  function assignmentData(container){const labs=selectedLabs(container);return {labs,...(labs.includes(APPSEC)&&container.dataset.appsec?{appsec:JSON.parse(container.dataset.appsec)}:{})};}
  let modalSave=null;
  async function editProfile(config,title,groupOnly,onSave){
    const catalogue=await api(base+'/appsec/catalogue');
    $('appsec-title').textContent=title;$('appsec-error').textContent='';
    $('appsec-user-wrap').hidden=groupOnly;$('appsec-user').value=config.webgoat_user||'';
    const root=$('appsec-providers');root.replaceChildren();
    const read={};
    for(const p of providers){
      const section=el('fieldset','','appsec-provider'),legend=el('legend',p==='juice-shop'?'Juice Shop challenges':'WebGoat lessons');
      const info=catalogue[p],state=config.profile[p],keys=new Set(state.keys),mode=el('select');
      for(const [v,label] of [['all','All available objectives'],['selected','Selected objectives'],['none','Not assigned']]){const opt=el('option',label);opt.value=v;mode.append(opt);}mode.value=state.mode;
      const source=el('p',info.source==='runtime_catalogue'?'Catalogue captured on '+new Date(info.observed_at).toLocaleString():'Example list only. Collect the full catalogue in Learning from a reference session to discover the installed version.','panel-subtitle');
      const filter=el('input');filter.type='search';filter.placeholder='Search by name, category or key';filter.setAttribute('aria-label','Filter '+p);
      const list=el('div','','appsec-choices'),count=el('small'),actions=el('div','','detail-actions');
      const items=new Map(info.items.map(i=>[i.key,i]));
      for(const k of keys)if(!items.has(k))items.set(k,{key:k,name:k,category:'Previously selected; not in current catalogue'});
      const add=el('input');add.placeholder='Optional known technical key';add.setAttribute('aria-label','Add '+p+' key');
      const updateCount=()=>count.textContent=keys.size+' selected';
      const render=()=>{
        list.replaceChildren();const q=normalize(filter.value);
        for(const i of [...items.values()].sort((a,b)=>a.name.localeCompare(b.name))){
          if(!normalize(i.name+' '+i.key+' '+(i.category||'')).includes(q))continue;
          const label=el('label','','appsec-choice'),check=el('input');check.type='checkbox';check.checked=keys.has(i.key);
          check.addEventListener('change',()=>{if(check.checked)keys.add(i.key);else keys.delete(i.key);updateCount();});
          const desc=el('span',i.name);desc.append(el('small',i.key+' · '+(i.category||'—')+(i.difficulty?' · '+i.difficulty+'/6':'')+(i.availability==='disabled'?' · disabled in observed runtime':'')));
          label.append(check,desc);list.append(label);
        }updateCount();
      };
      const selectAll=el('button','Select visible','action-button');selectAll.type='button';selectAll.onclick=()=>{const q=normalize(filter.value);for(const i of items.values())if(normalize(i.name+' '+i.key+' '+(i.category||'')).includes(q))keys.add(i.key);render();};
      const clear=el('button','Clear','action-button');clear.type='button';clear.onclick=()=>{keys.clear();render();};
      const addButton=el('button','Add key','action-button');addButton.type='button';addButton.onclick=()=>{const k=add.value.trim();if(!/^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/.test(k)){$('appsec-error').textContent='Enter a valid technical key.';return;}if(!items.has(k))items.set(k,{key:k,name:k,category:'Manual key (not verified)'});keys.add(k);add.value='';filter.value='';render();};
      const selection=el('div','','appsec-selection');actions.append(selectAll,clear,count);const addRow=el('div','','detail-actions');addRow.append(add,addButton);
      selection.append(filter,actions,list,addRow);selection.hidden=mode.value!=='selected';
      mode.addEventListener('change',()=>selection.hidden=mode.value!=='selected');filter.addEventListener('input',render);
      section.append(legend,mode,source,selection);root.append(section);render();
      read[p]=()=>({mode:mode.value,keys:mode.value==='selected'?[...keys]:[]});
    }
    modalSave=async()=>{
      const profile=Object.fromEntries(providers.map(p=>[p,read[p]()]));
      if(providers.some(p=>profile[p].mode==='selected'&&!profile[p].keys.length))throw Error('Select at least one objective or choose Not assigned.');
      const v={profile};if(!groupOnly){v.webgoat_user=$('appsec-user').value.trim();if(!v.webgoat_user)throw Error('Enter the dedicated WebGoat username.');}
      await onSave(v);$('appsec-dialog').close();
    };
    $('appsec-dialog').showModal();
  }
  $('appsec-cancel').onclick=()=>$('appsec-dialog').close();
  $('appsec-save').onclick=async()=>{if(!modalSave||$('appsec-save').disabled)return;$('appsec-save').disabled=true;try{await modalSave();}catch(e){$('appsec-error').textContent=e.message;}finally{$('appsec-save').disabled=false;}};
  $('appsec-preset').onclick=()=>run(()=>editProfile({profile:preset},'APPSEC — group defaults',true,async v=>{await api(path(selected)+'/appsec/preset','POST','appsec-preset',v);await refresh();feedback('Group defaults saved. Existing assignments not changed.');}));
  $('appsec-assign-group').onclick=()=>run(async()=>{if(!confirm('Create APPSEC assignments for all currently unassigned participants using these group defaults? No containers will be started.'))return;const r=await api(path(selected)+'/appsec/assign','POST','appsec-assign-group',{confirmed:true});await refresh();feedback(r.created+' APPSEC assignment(s) created.');});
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
    renderedGroup=g.id;preset=g.appsec_preset;
    $('appsec-preset-summary').textContent=describe(preset);
    $('appsec-assign-group').disabled=!g.participants.some(p=>!p.sessions.some(s=>s.lab_id===APPSEC));
    if(!same)labOptions($('participant-labs'));
    $('selected-group').textContent=g.name;$('selected-group-id').textContent=g.id;
    $('participant-total').textContent=g.participant_count;$('session-total').textContent=g.session_count;
    $('rename-group').elements.name.value=g.name;$('delete-group').disabled=g.participant_count!==0||g.session_count!==0;
    list.replaceChildren();
    for(const p of g.participants){
      const card=el('details','','participant-row');card.dataset.participant=p.id;card.open=expanded.has(p.id);
      card.dataset.search=normalize([p.display_name,p.id,...p.sessions.map(s=>s.lab_id)].join(' '));
      const summary=el('summary','','participant-summary');
      const identity=el('span','','participant-identity');identity.append(el('strong',p.display_name),el('span',p.id,'group-row-id'));
      summary.append(identity,el('span',`${p.sessions.length} session${p.sessions.length===1?'':'s'}`,'count-pill'));card.append(summary);
      const body=el('div','','participant-body');
      for(const s of p.sessions){
        body.append(el('p',`${s.lab_id} · ${s.lab_version} · ${s.state} · ${s.id}`,'group-session'));
        if(s.appsec){
          body.append(el('p',describe(s.appsec.profile)+' · WebGoat: '+s.appsec.webgoat_user,'panel-subtitle'),
            button('Configure assigned APPSEC',()=>editProfile(s.appsec,'APPSEC — '+p.display_name,false,async v=>{
              await api(path(g.id)+'/participants/'+encodeURIComponent(p.id)+'/appsec','POST','appsec-session',v);await refresh();feedback('Pedagogical scope updated. No Docker changes.');
            })));
        }
      }
      if(!p.sessions.length)body.append(el('p','No lab assignments.','muted-cell'));
      const actions=el('div','','detail-actions');const member=path(g.id)+'/participants/'+encodeURIComponent(p.id);
      actions.append(button('Rename participant',async()=>{const name=prompt('New display name (applies to this identity in all groups):',p.display_name);if(name===null)return;await api(member,'PATCH','participant-rename',{display_name:name});await refresh();feedback('Participant renamed.');}),button('Remove participant',async()=>{if(!confirm('Remove this participant from the group?'))return;await api(member,'DELETE','participant-remove');await refresh();feedback('Participant removed.');},p.sessions.length>0));body.append(actions);
      const options=el('div','','group-options');labOptions(options,p.sessions.map(s=>s.lab_id),p.id);body.append(options,button('Assign selected labs',async()=>{const ids=selectedLabs(options);if(!ids.length)throw new Error('Select at least one lab.');const r=await api(member+'/labs','POST','participant-assign',assignmentData(options));await refresh();feedback(`${r.created} new session(s), ${r.existing} existing. No containers started.`);},!options.querySelector('input')));card.append(body);list.append(card);
    }
    filterParticipants();list.scrollTop=scroll;
  }
  $('group-refresh').addEventListener('click',()=>run(async()=>{labs=(await api('/api/v1/labs')).labs;labOptions($('participant-labs'));await refresh();feedback('Refreshed.');}));
  $('create-group').addEventListener('submit',e=>{e.preventDefault();run(async()=>{const data=Object.fromEntries(new FormData(e.target));const g=await api(base,'POST','group-create',data);selected=g.id;$('group-search').value='';e.target.reset();await refresh();feedback('Group created.');});});
  $('rename-group').addEventListener('submit',e=>{e.preventDefault();run(async()=>{await api(path(selected),'PATCH','group-rename',{name:e.target.elements.name.value});await refresh();feedback('Group renamed.');});});
  $('delete-group').addEventListener('click',()=>run(async()=>{if(!confirm('Delete this empty group?'))return;await api(path(selected),'DELETE','group-delete');selected=null;await refresh();feedback('Group deleted.');}));
  $('add-participant').addEventListener('submit',e=>{e.preventDefault();run(async()=>{const r=await api(path(selected)+'/participants','POST','participant-add',{id:e.target.elements.id.value,display_name:e.target.elements.display_name.value,...assignmentData($('participant-labs'))});e.target.reset();labOptions($('participant-labs'));await refresh();feedback(`Participant saved. ${r.created} new session(s), ${r.existing} existing.`);});});
  $('group-json').addEventListener('input',invalidate);
  $('group-file').addEventListener('change',()=>run(async()=>{invalidate();const file=$('group-file').files[0];if(!file)return;if(file.size>2*1024*1024)throw new Error('JSON exceeds 2 MiB.');$('group-json').value=await file.text();invalidate();}));
  $('preview-import').addEventListener('click',()=>run(async()=>{invalidate();const raw=$('group-json').value;const r=await api(base+'/import/preview','POST','group-preview',raw);$('import-result').textContent=`Preview only: ${r.created} new session(s), ${r.existing} existing. No data changed.`;$('import-result').hidden=false;if($('group-json').value===raw){previewed=raw;$('apply-import').disabled=false;}}));
  $('apply-import').addEventListener('click',()=>run(async()=>{if(previewed===null||previewed!==$('group-json').value)throw new Error('Preview the current JSON first.');if(!confirm('Import this group and its assignments? No containers will be started.'))return;const raw=previewed;invalidate();const r=await api(base+'/import','POST','group-import',raw);selected=JSON.parse(raw.replace(/^\uFEFF/,'')).group.id;$('group-search').value='';await refresh();feedback(`Import completed: ${r.created} new session(s), ${r.existing} existing.`);}));
  run(async()=>{labs=(await api('/api/v1/labs')).labs;labOptions($('participant-labs'));await refresh();});
})();
