(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const base = '/api/v1/learning';
  const enc = encodeURIComponent;
  const el = (tag, text, cls) => {const node=document.createElement(tag);if(text!==undefined)node.textContent=String(text);if(cls)node.className=cls;return node;};
  let groups=[], group=null, labs=[], scope=null, corrections=[], selected=new Set(), files=new Set();
  let progress=null;
  let detailId=null, detail=null, busy=false, loading=false, activeOperation=null, pollTimer=null;
  const feedback = text => {$('learning-feedback').textContent=text||'';};
  const date = value => value ? new Date(value).toLocaleString() : '—';
  const bytes = n => !Number.isFinite(n) ? '—' : n < 1024 ? n+' B' : n < 1048576 ? (n/1024).toFixed(1)+' KiB' : (n/1048576).toFixed(1)+' MiB';
  const statusClass = s => ['RUNNING','collected','published','delivered','SUCCEEDED','solved'].includes(s)?'good':
    ['failed','FAILED','ERROR'].includes(s)?'bad':['partial','pending','PENDING','STOPPED','empty','unknown','missing','definition_changed','disabled'].includes(s)?'warn':'neutral';
  function chip(s){return el('span',s||'—','diag-status '+statusClass(s));}
  function option(select,value,label){const o=el('option',label);o.value=value;select.append(o);}
  function button(text, fn, disabled=false){const b=el('button',text,'action-button');b.type='button';b.disabled=disabled;b.addEventListener('click',()=>run(fn));return b;}
  function payload(){return {group_id:scope.group_id,lab_id:scope.lab_id,session_ids:[...selected]};}
  function scopedPath(){return base+'/groups/'+enc(scope.group_id)+'/labs/'+enc(scope.lab_id);}
  function sessionPath(sid){return base+'/sessions/'+enc(sid);}
  async function response(url, action, data){
    const opts={cache:'no-store',credentials:'same-origin',headers:{}};
    if(action){opts.method='POST';opts.headers['X-GHDE-Action']=action;opts.headers['Content-Type']='application/json';opts.body=JSON.stringify(data);}
    const r=await fetch(url,opts);
    if(!r.ok){let msg='HTTP '+r.status;try{const j=await r.json();if(typeof j.detail==='string')msg=j.detail;}catch(_){}throw Error(msg);}
    return r;
  }
  async function api(url, action, data){return (await response(url,action,data)).json();}
  async function run(fn){
    if(loading||busy)return;
    loading=true;controls();
    try{await fn();}catch(e){feedback(e.message);}finally{loading=false;controls();}
  }
  function controls(){
    const locked=loading||busy;
    const archived=scope?.sessions.some(s=>selected.has(s.id)&&s.withdrawn);
    $('learning-refresh').disabled=locked;
    $('learning-group').disabled=locked||!groups.length;
    $('learning-lab').disabled=locked||!labs.length;
    $('learning-exercise').disabled=locked||!scope?.exercises.length;
    $('learning-all').disabled=locked||!scope?.sessions.length;
    $('learning-none').disabled=locked||!selected.size;
    $('learning-workspace-collect').disabled=locked||archived||!selected.size||selected.size>100;
    $('learning-workspace-export').disabled=locked||!selected.size||selected.size>100;
    $('learning-collect').disabled=locked||archived||!scope?.exercises.length||!selected.size||selected.size>100;
    $('learning-export').disabled=locked||!selected.size||selected.size>100||!scope?.sessions.some(r=>selected.has(r.id)&&r.artifact_count>0);
    $('learning-release').disabled=locked||archived||!selected.size||selected.size>100||!files.size;
    $('learning-ops-refresh').disabled=locked;
    $('learning-progress-export').disabled=locked||!progress||!selected.size||selected.size>100;
    document.querySelectorAll('#learning-progress-panel button:not(#learning-progress-export),#learning-progress-panel input').forEach(n=>{n.disabled=locked;});
    $('learning-documents').disabled=locked||!scope;
    $('learning-send-documents').disabled=locked||archived||!selected.size||selected.size>100||!$('learning-documents').files.length;
    document.querySelectorAll('#learning-page input[type=checkbox],#learning-detail button,.learning-name').forEach(n=>{n.disabled=locked;});
    $('learning-selection-count').textContent=selected.size+' selected';
  }
  function metrics(){
    const root=$('learning-metrics');root.replaceChildren();
    if(!scope)return;
    for(const [name,value] of [
      ['Sessions',scope.sessions.length],
      ['With stored artifacts',scope.sessions.filter(s=>s.artifact_count>0).length],
      ['Stored snapshots',scope.sessions.reduce((n,s)=>n+s.artifact_count,0)]
    ]){const b=el('div',undefined,'learning-metric');b.append(el('strong',value),el('small',name));root.append(b);}
  }
  function renderSessions(){
    const root=$('learning-sessions');root.replaceChildren();
    if(!scope?.sessions.length){const tr=el('tr'),td=el('td','No sessions in this group / lab.');td.colSpan=4;tr.append(td);root.append(tr);return;}
    for(const s of scope.sessions){
      const tr=el('tr',undefined,s.id===detailId?'learning-current':'');
      const select=el('td'),check=el('input');check.type='checkbox';check.checked=selected.has(s.id);check.setAttribute('aria-label','Select '+s.display_name+' ('+s.participant_id+')');
      check.addEventListener('change',()=>{if(check.checked)selected.add(s.id);else selected.delete(s.id);controls();});select.append(check);
      const identity=el('td'),name=button(s.display_name,()=>{detailId=s.id;return loadDetail();});name.className='learning-name';
      identity.append(name,el('div',s.participant_id,'panel-subtitle'));
      const state=el('td');state.append(chip(s.withdrawn?'WITHDRAWN':s.state));
      const count=el('td',s.artifact_count);if(s.last_collection_at)count.append(el('div',date(s.last_collection_at),'panel-subtitle'));
      tr.append(select,identity,state,count);root.append(tr);
    }
    controls();
  }
  function renderExercises(old){
    const select=$('learning-exercise');select.replaceChildren();
    for(const e of scope?.exercises||[])option(select,e.id,e.title+' · '+e.collectors.length+' collector(s)');
    if(!select.options.length)option(select,'','No automatic collectors');
    const preferred=scope?.exercises.find(e=>e.id===old)||scope?.exercises.find(e=>e.collectors.some(c=>c.id==='participant-workspace'));
    if(preferred)select.value=preferred.id;
    $('learning-definition-error').textContent=scope?.definition_error||'';
  }
  function progressSpec(){
    return scope?.exercises.find(e=>e.id===$('learning-exercise').value)?.collectors.find(c=>c.type==='progress');
  }
  function clearProgress(){
    progress=null;
    $('learning-progress-panel').hidden=true;
    $('learning-progress-detail').replaceChildren();
    $('learning-progress-rows').replaceChildren();
    $('learning-collect').textContent=progressSpec()?'Collect progress':'Collect exercise';
  }
  function renderChallengeDetail(root,d,name){
    root.replaceChildren();
    root.append(el('h3',name+' — '+date(d.observed_at),'learning-subhead'));
    root.append(el('p','Stored observation · '+d.provider+(d.container_id?' · container '+d.container_id.slice(0,12):''),'panel-subtitle'));
    const input=el('input');input.type='search';input.placeholder='Filter by objective, key, category or state';input.setAttribute('aria-label','Filter challenges');input.style.width='100%';
    const wrap=el('div',undefined,'learning-table-wrap'),table=el('table',undefined,'learning-table'),head=el('thead'),header=el('tr'),body=el('tbody');
    for(const label of [d.provider==='webgoat'?'Lesson / key':'Challenge / key','Category',d.provider==='webgoat'?'Assignments':'Difficulty','State'])header.append(el('th',label));
    head.append(header);table.append(head,body);wrap.append(table);
    const render=()=>{
      const q=input.value.trim().toLowerCase();body.replaceChildren();
      for(const c of d.challenges){
        if(![c.name,c.key,c.category,c.state].some(v=>String(v||'').toLowerCase().includes(q)))continue;
        const tr=el('tr'),id=el('td'),state=el('td');id.append(el('strong',c.name),el('div',c.key,'panel-subtitle'));state.append(chip(c.state));
        tr.append(id,el('td',c.category??'—'),el('td',d.provider==='webgoat'?(c.total_assignments==null?'—':c.solved_assignments+' / '+c.total_assignments):(c.difficulty==null?'—':c.difficulty+' / 6')),state);body.append(tr);
      }
    };
    input.addEventListener('input',render);root.append(input,wrap);render();
  }
  async function loadProgress(){
    clearProgress();
    const spec=progressSpec();if(!spec)return;
    $('learning-progress-panel').hidden=false;
    const root=$('learning-progress-rows');$('learning-progress-info').textContent='Loading stored observations…';
    try{
      progress=await api(scopedPath()+'/progress/'+enc($('learning-exercise').value));
      if(progress.manifest_sha256!==scope.manifest_sha256)throw Error('Learning definition changed; refresh the dashboard.');
      const webgoat=spec.provider==='webgoat';
      $('learning-progress-heading').textContent=webgoat?'WebGoat lesson progress':'Challenge progress';
      $('learning-progress-info').textContent=progress.exercise_title+' · '+(progress.selection_mode==='assigned'?'Individual assigned objectives':progress.selection_mode==='catalogue'?'All reported objectives':progress.challenge_keys.length+' configured objective(s)');
      for(const row of progress.participants){
        const tr=el('tr'),name=el('td'),status=el('td'),summary=row.summary;
        name.append(el('strong',row.display_name),el('div',row.participant_id+' · '+(row.withdrawn?'WITHDRAWN':row.session_state),'panel-subtitle'));
        if(row.assignment_context?.revision)name.append(el('div','Configuration revision '+row.assignment_context.revision+' · '+row.assignment_context.mode,'panel-subtitle'));
        if(row.selection)name.append(el('div',row.selection.mode==='selected'?row.selection.keys.length+' assigned objectives':row.selection.mode==='all'?'All objectives':'Not assigned','panel-subtitle'));
        if(row.webgoat_user)name.append(el('div','WebGoat: '+row.webgoat_user,'panel-subtitle'));
        status.append(chip(row.status));if(row.error)status.append(el('div',row.error,'panel-subtitle'));
        if(row.status==='definition_changed')status.append(el('div','Collect with the current definition.','panel-subtitle'));
        const exceptions=summary?['missing','disabled','unknown'].filter(k=>summary[k]>0).map(k=>summary[k]+' '+k).join(' · ')||'None':'—';
        const actions=el('td');
        if(row.status==='collected')actions.append(button(webgoat?'View lessons':'View challenges',async()=>{
          const d=await api(sessionPath(row.session_id)+'/attempts/'+enc(row.attempt_id)+'/progress');
          renderChallengeDetail($('learning-progress-detail'),d,row.display_name);
        }));
        const score=el('td',summary?summary.solved+' / '+summary.available_count:'—');
        if(webgoat&&summary)score.append(el('div',summary.solved_assignments+' / '+summary.total_assignments+' assignments','panel-subtitle'));
        tr.append(name,status,score,el('td',exceptions),el('td',date(row.observed_at)),actions);
        root.append(tr);
      }
    }catch(e){progress=null;root.replaceChildren();$('learning-progress-info').textContent=e.message;}
    controls();
  }
  function renderCorrections(message){
    const root=$('learning-correction-files');root.replaceChildren();
    if(message||!corrections.length){root.append(el('p',message||'No reference files in this lab correction folder.','panel-subtitle'));controls();return;}
    for(const f of corrections){
      const label=el('label',undefined,'learning-file-row'),check=el('input');check.type='checkbox';check.checked=files.has(f.name);
      check.addEventListener('change',()=>{if(check.checked)files.add(f.name);else files.delete(f.name);controls();});
      const desc=el('span',f.name);desc.append(el('small',bytes(f.size_bytes)));label.append(check,desc);root.append(label);
    }controls();
  }
  function renderDocuments(){
    const root=$('learning-document-list');root.replaceChildren();
    for(const f of $('learning-documents').files){
      const line=el('div',undefined,'learning-result-line');
      line.append(el('strong',f.name),document.createTextNode(' · '+bytes(f.size)));
      root.append(line);
    }
    controls();
  }
  function renderDetail(){
    const root=$('learning-detail');root.replaceChildren();
    const row=scope?.sessions.find(s=>s.id===detailId);
    $('learning-detail-title').textContent=row?'Participant history — '+row.display_name:'Participant history';
    $('learning-detail-state').textContent=row?row.state:'';
    if(!detail||!row){root.append(el('p','Select a participant name to see stored work.','panel-subtitle'));return;}
    const sid=detailId;
    const snapshot=detail.workspace;
    root.append(el('h3','Latest workspace capture','learning-subhead'));
    if(!snapshot||snapshot.status==='not_collected'){
      root.append(el('p','No workspace capture yet. Select this participant and click Collect workspace.','panel-subtitle'));
    }else{
      const latest=el('div',undefined,'learning-operation');
      const status=snapshot.status==='ready'?'collected':snapshot.status;
      latest.append(chip(status),document.createTextNode(' Snapshot #'+snapshot.snapshot_number+' · '+date(snapshot.created_at)));
      if(snapshot.error)latest.append(el('p',snapshot.error,'diag-error'));
      if(snapshot.status==='empty')latest.append(el('p','The collected workspace contains no files. Verify the participant terminal and collect again.','diag-error'));
      for(const [name,info] of Object.entries(snapshot.roots||{})){
        latest.append(el('p',name+' · '+info.file_count+' file(s) · '+info.directory_count+' folder(s) · '+bytes(info.source_bytes),'learning-result-line'));
        if(info.container_id)latest.append(el('div','Container '+info.container_id.slice(0,12)+' · '+info.path,'panel-subtitle'));
        if(info.files.length){
          const listing=el('details',undefined,'learning-operation');
          listing.open=name==='workspace';
          listing.append(el('summary',info.file_count>info.files.length?'Files (first '+info.files.length+' of '+info.file_count+')':'Files ('+info.file_count+')'));
          for(const filename of info.files)listing.append(el('div',filename,'learning-result-line'));
          latest.append(listing);
        }
      }
      root.append(latest);
      if(['ready','empty'].includes(snapshot.status))root.append(button('Download latest workspace ZIP',()=>saveDownload(base+'/workspaces/export','learning-workspace-export',
        {group_id:scope.group_id,lab_id:scope.lab_id,session_ids:[sid]},'workspace-'+row.participant_id+'.zip')));
    }
    root.append(el('h3','Artifacts ('+detail.artifacts.length+') · history','learning-subhead'));
    if(!detail.artifacts.length)root.append(el('p','No stored artifacts yet.','panel-subtitle'));
    for(const a of [...detail.artifacts].sort((a,b)=>b.created_at.localeCompare(a.created_at)||b.attempt_number-a.attempt_number)){
      const line=el('div',undefined,'learning-artifact-row'),name=el('div');
      name.append(el('strong',a.name+(a.kind==='directory'?'.zip':'')),el('small',a.exercise_id+' · attempt '+a.attempt_number+' · '+(a.label||a.source)));
      const meta=el('div');meta.append(el('small',bytes(a.size_bytes)),el('small',date(a.created_at)));
      const sid=detailId;
      line.append(name,meta,button('Download',()=>saveDownload(sessionPath(sid)+'/artifacts/'+enc(a.id)+'/download',null,null,a.name+(a.kind==='directory'?'.zip':''))));root.append(line);
    }
    root.append(el('h3','Attempt history ('+detail.attempts.length+')','learning-subhead'));
    if(!detail.attempts.length)root.append(el('p','No attempts yet.','panel-subtitle'));
    for(const a of [...detail.attempts].sort((a,b)=>b.created_at.localeCompare(a.created_at)||b.number-a.number)){
      const line=el('div',undefined,'learning-operation'),summary=el('div',a.exercise_id+' · #'+a.number+' · '+date(a.created_at));
      const output=el('div'),sid=detailId;
      const inspect=button('View collection results',async()=>{
        const d=await api(sessionPath(sid)+'/attempts/'+enc(a.id));output.replaceChildren();
        const events=d.events.filter(e=>e.event_type==='collection.result');
        if(!events.length)output.append(el('p','No automatic collection recorded.','panel-subtitle'));
        for(const e of events){const p=e.payload;const r=el('div',undefined,'learning-result-line');r.append(chip(p.status),document.createTextNode(' '+p.collector_id+' · '+date(e.created_at)+' · '+p.artifact_ids.length+' artifact(s)'+(p.error?' · '+p.error:'')));output.append(r);}
        if(events.some(e=>e.payload.type==='progress'&&e.payload.status==='collected')){
          const box=el('div'); output.append(button('View stored challenge progress',async()=>{const p=await api(sessionPath(sid)+'/attempts/'+enc(a.id)+'/progress');renderChallengeDetail(box,p,row.display_name);}),box);
        }
      });
      line.append(summary,inspect,output);root.append(line);
    }
    root.append(el('h3','Correction release history','learning-subhead'));
    if(!detail.corrections.length)root.append(el('p','No releases recorded.','panel-subtitle'));
    for(const c of detail.corrections){
      const line=el('div',undefined,'learning-result-line');
      line.append(chip(c.status),document.createTextNode(' '+date(c.created_at)+' · '+c.released_by+' · '+c.files.map(f=>f.name+' ('+f.status+')').join(', ')+(c.error?' · '+c.error:'')));root.append(line);
    }
    root.append(el('h3','Document delivery history','learning-subhead'));
    if(!detail.deliveries?.length)root.append(el('p','No document deliveries recorded.','panel-subtitle'));
    for(const d of detail.deliveries||[]){
      const line=el('div',undefined,'learning-result-line');
      line.append(chip(d.status),document.createTextNode(' '+date(d.created_at)+' · '+d.files.map(f=>f.name+' ('+bytes(f.size_bytes)+')').join(', ')+(d.error?' · '+d.error:'')));
      line.append(el('div',d.target_path,'panel-subtitle'));root.append(line);
    }
    controls();
  }
  async function loadDetail(){
    detail=detailId?await api(sessionPath(detailId)):null;
    renderSessions();renderDetail();
  }
  async function loadScope(preserve=false){
    const gid=$('learning-group').value,lid=$('learning-lab').value;
    if(!preserve){selected.clear();files.clear();detailId=null;detail=null;$('learning-documents').value='';renderDocuments();}
    const old=$('learning-exercise').value;
    scope=null;corrections=[];clearProgress();metrics();renderSessions();renderExercises(old);renderCorrections();renderDetail();
    if(!gid||!lid)return;
    scope=await api(base+'/groups/'+enc(gid)+'/labs/'+enc(lid));
    selected=new Set([...selected].filter(id=>scope.sessions.some(s=>s.id===id)));
    if(!scope.sessions.some(s=>s.id===detailId)){detailId=null;detail=null;}
    metrics();renderSessions();renderExercises(old);
    try{
      const data=await api(scopedPath()+'/corrections');corrections=data.files;
      files=new Set([...files].filter(n=>corrections.some(f=>f.name===n)));renderCorrections();
    }catch(e){files.clear();renderCorrections(e.message);}
    await loadDetail();
    await loadProgress();
  }
  async function loadLabs(preserve=false){
    const old=$('learning-lab').value,gid=$('learning-group').value;group=null;labs=[];
    const select=$('learning-lab');select.replaceChildren();
    if(gid){
      group=await api('/api/v1/groups/'+enc(gid)+'?include_archived=true');
      labs=[...new Set(group.participants.flatMap(p=>[...p.sessions,...(p.withdrawn_labs||[])].map(s=>s.lab_id)))].sort();
      for(const lab of labs)option(select,lab,lab);
      if(preserve&&labs.includes(old))select.value=old;
    }
    if(!labs.length)option(select,'','No assigned lab');
    await loadScope(preserve&&old===select.value);
  }
  async function loadGroups(){
    const old=$('learning-group').value,g=$('learning-group');groups=(await api('/api/v1/groups?include_archived=true')).groups;
    g.replaceChildren();for(const r of groups)option(g,r.id,r.name+' ('+r.id+')'+(r.archived?' · Archived':''));
    if(!groups.length)option(g,'','No groups');
    if(groups.some(r=>r.id===old))g.value=old;
    else {const assigned=groups.find(r=>r.session_count>0);if(assigned)g.value=assigned.id;}
    await loadLabs(old===g.value);
  }
  async function saveDownload(url,action,data,fallback){
    const r=await response(url,action,data);
    const disposition=r.headers.get('Content-Disposition')||'';
    const utf=disposition.match(/filename\*=utf-8''([^;]+)/i), ascii=disposition.match(/filename="([^"]+)"/i);
    let name=fallback;
    try{if(utf)name=decodeURIComponent(utf[1]);else if(ascii)name=ascii[1];}catch(_){}
    const blob=await r.blob();const objectUrl=URL.createObjectURL(blob),a=el('a');
    a.href=objectUrl;a.download=name;document.body.append(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(objectUrl),30000);feedback('Download prepared: '+name);
  }
  function targetNames(){return scope.sessions.filter(s=>selected.has(s.id)).map(s=>s.display_name+' ('+s.participant_id+')').join(', ');}
  async function submit(action,url,data){
    const op=await api(url,action,data);activeOperation=op.id;busy=true;feedback('Operation queued…');controls();await refreshOperations();schedulePoll();
  }
  function renderOperations(rows){
    const root=$('learning-operations');root.replaceChildren();
    if(!rows.length)root.append(el('p','No learning operations in this dashboard process.','panel-subtitle'));
    for(const op of rows){
      const item=el('details',undefined,'learning-operation'),summary=el('summary');
      summary.append(chip(op.result?.status||op.state),document.createTextNode(' '+({LEARNING_COLLECT:'Collect exercise',LEARNING_WORKSPACE_COLLECT:'Collect workspace',LEARNING_RELEASE:'Release corrections',LEARNING_SEND_DOCUMENTS:'Send documents'}[op.kind]||op.kind)+' · '+op.target+' · '+date(op.created_at)));
      item.append(summary);if(op.id===activeOperation)item.open=true;
      if(op.error)item.append(el('p',op.error,'diag-error'));
      for(const target of op.result?.targets||[]){
        const line=el('div',undefined,'learning-result-line');line.append(chip(target.status),document.createTextNode(' '+target.participant_id+(target.error?' · '+target.error:'')));item.append(line);
        if(op.kind==='LEARNING_SEND_DOCUMENTS'&&target.status==='delivered'){
          item.append(el('div',target.target_path+' · '+(target.files||[]).map(f=>f.name).join(', '),'learning-result-line'));
        }
        for(const r of target.results||[]){
          if(r.status!=='collected')item.append(el('div',r.collector_id+' · '+r.status+(r.error?' · '+r.error:''),'learning-result-line'));
          else if(op.kind==='LEARNING_WORKSPACE_COLLECT'){
            for(const a of r.artifact_summaries||[]){
              const cid=r.metadata?.container_id;
              const line=el('div',undefined,'learning-result-line');
              line.append(chip(a.file_count?'collected':'empty'),document.createTextNode(' '+a.name+' · '+a.file_count+' file(s) · '+bytes(a.source_bytes)+(cid?' · container '+cid.slice(0,12):'')));
              item.append(line);
            }
          }
        }
        for(const r of target.files||[])if(!['published','delivered'].includes(r.status))item.append(el('div',r.name+' · '+r.status+(r.error?' · '+r.error:''),'learning-result-line'));
      }
      root.append(item);
    }
  }
  async function refreshOperations(){
    const rows=(await api('/api/v1/operations')).operations.filter(op=>op.kind.startsWith('LEARNING_'));
    renderOperations(rows);
    if(!activeOperation){const pending=rows.find(op=>op.state==='PENDING'||op.state==='RUNNING');if(pending){activeOperation=pending.id;busy=true;controls();schedulePoll();}}
  }
  function schedulePoll(){clearTimeout(pollTimer);pollTimer=setTimeout(poll,1200);}
  async function poll(){
    if(!activeOperation)return;
    try{
      const op=await api('/api/v1/operations/'+enc(activeOperation));await refreshOperations();
      if(op.state==='PENDING'||op.state==='RUNNING'){feedback('Operation running…');schedulePoll();return;}
      activeOperation=null;
      if(op.kind==='LEARNING_WORKSPACE_COLLECT'&&op.result?.targets?.length===1){
        const sid=op.result.targets[0].session_id;
        if(scope?.sessions.some(s=>s.id===sid))detailId=sid;
      }
      await loadScope(true);
      feedback('Operation '+(op.result?.status||op.state)+(op.error?': '+op.error:'. See results below.'));
    }catch(e){activeOperation=null;feedback(e.message+' — Refresh operations to reconcile the result.');}
    finally{if(!activeOperation)busy=false;controls();}
  }
  $('learning-exercise').addEventListener('change',()=>run(loadProgress));
  $('learning-progress-export').addEventListener('click',()=>run(()=>saveDownload(base+'/progress/export','learning-progress-export',{...payload(),exercise_id:progress.exercise_id,manifest_sha256:progress.manifest_sha256},'ghde-progress.json')));
  $('learning-group').addEventListener('change',()=>run(()=>loadLabs()));
  $('learning-lab').addEventListener('change',()=>run(()=>loadScope()));
  $('learning-refresh').addEventListener('click',()=>run(async()=>{feedback('');await loadGroups();await refreshOperations();}));
  $('learning-ops-refresh').addEventListener('click',()=>run(refreshOperations));
  $('learning-all').addEventListener('click',()=>{selected=new Set(scope.sessions.filter(s=>!s.withdrawn).map(s=>s.id));renderSessions();});
  $('learning-none').addEventListener('click',()=>{selected.clear();renderSessions();});
  $('learning-workspace-collect').addEventListener('click',()=>run(async()=>{
    if(!confirm('Collect the workspace and read-only resources for '+targetNames()+'?'))return;
    await submit('learning-workspace-collect',base+'/workspaces/collect',payload());
  }));
  $('learning-workspace-export').addEventListener('click',()=>run(()=>saveDownload(base+'/workspaces/export','learning-workspace-export',payload(),'ghde-workspaces.zip')));
  function webgoatCredentials(){
    const targets=scope.sessions.filter(s=>selected.has(s.id)&&s.state==='RUNNING'&&($('learning-exercise').value!=='APPSEC-WEBGOAT-ASSIGNED'||s.appsec?.profile.webgoat.mode!=='none'));
    if(!targets.length)return Promise.resolve({});
    const dialog=$('webgoat-credentials'),form=$('webgoat-credentials-form'),list=$('webgoat-password-list');list.replaceChildren();
    for(const s of targets){
      const label=el('label',s.display_name+' · '+(s.appsec?.webgoat_user||s.participant_id));
      const input=el('input');input.type='password';input.autocomplete='off';input.required=true;input.maxLength=256;input.name=s.id;
      label.append(input);list.append(label);
    }
    return new Promise(resolve=>{
      let done=false;
      const finish=value=>{if(done)return;done=true;form.reset();list.replaceChildren();if(dialog.open)dialog.close();resolve(value);};
      form.onsubmit=e=>{e.preventDefault();finish(Object.fromEntries(new FormData(form)));};
      $('webgoat-credential-cancel').onclick=()=>finish(null);
      dialog.oncancel=e=>{e.preventDefault();finish(null);};
      dialog.showModal();
    });
  }
  $('learning-collect').addEventListener('click',()=>run(async()=>{
    const exercise=$('learning-exercise').value;
    if(!confirm('Collect '+exercise+' for '+targetNames()+'? A new attempt will be created for each eligible session.'))return;
    let passwords;
    if(progressSpec()?.provider==='webgoat'){passwords=await webgoatCredentials();if(passwords===null)return;}
    await submit('learning-collect',base+'/collect',{...payload(),exercise_id:exercise,manifest_sha256:scope.manifest_sha256,...(passwords?{webgoat_passwords:passwords}:{})});
    passwords=null;
  }));
  $('learning-export').addEventListener('click',()=>run(()=>saveDownload(base+'/export','learning-export',payload(),'ghde-learning-artifacts.zip')));
  $('learning-release').addEventListener('click',()=>run(async()=>{
    if(!confirm('Publish reference files '+[...files].join(', ')+' to '+targetNames()+'? Disclosure cannot be undone.'))return;
    const hashes=Object.fromEntries(corrections.filter(f=>files.has(f.name)).map(f=>[f.name,f.sha256]));
    await submit('learning-release',base+'/corrections/release',{...payload(),files:[...files],hashes,confirmed:true});
  }));
  $('learning-documents').addEventListener('change',renderDocuments);
  const drop=$('learning-document-drop');
  drop.addEventListener('dragover',e=>{e.preventDefault();if(!$('learning-documents').disabled){e.dataTransfer.dropEffect='copy';drop.classList.add('learning-dragover');}});
  drop.addEventListener('dragleave',()=>drop.classList.remove('learning-dragover'));
  drop.addEventListener('drop',e=>{e.preventDefault();drop.classList.remove('learning-dragover');if($('learning-documents').disabled)return;if(e.dataTransfer.files.length){$('learning-documents').files=e.dataTransfer.files;renderDocuments();}});

  $('learning-send-documents').addEventListener('click',()=>run(async()=>{
    const docs=[...$('learning-documents').files];
    if(!docs.length||docs.length>20||docs.some(f=>f.size>50*1024*1024)||docs.reduce((n,f)=>n+f.size,0)>100*1024*1024)
      throw Error('Select up to 20 files, 50 MiB per file and 100 MiB total.');
    if(!confirm('Send '+docs.map(f=>f.name).join(', ')+' to '+targetNames()+'? Files will appear directly in workspace/exchange. Existing filenames are not overwritten. Non-running sessions will be reported as failed.'))return;
    const metadata=new TextEncoder().encode(JSON.stringify({...payload(),confirmed:true,files:docs.map(f=>({name:f.name,size_bytes:f.size}))}));
    if(metadata.length>65536)throw Error('Document metadata exceeds 64 KiB.');
    const length=new Uint8Array(4);new DataView(length.buffer).setUint32(0,metadata.length,false);
    const r=await fetch(base+'/documents/send',{method:'POST',credentials:'same-origin',cache:'no-store',
      headers:{'X-GHDE-Action':'learning-send-documents','Content-Type':'application/vnd.ghde.documents'},
      body:new Blob([length,metadata,...docs])});
    if(!r.ok){let msg='HTTP '+r.status;try{const j=await r.json();if(typeof j.detail==='string')msg=j.detail;}catch(_){}throw Error(msg);}
    const op=await r.json();
    $('learning-documents').value='';renderDocuments();
    activeOperation=op.id;busy=true;feedback('Document delivery queued…');controls();await refreshOperations();schedulePoll();
  }));
  run(async()=>{await loadGroups();await refreshOperations();});
})();
