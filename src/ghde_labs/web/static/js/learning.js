(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const base = '/api/v1/learning';
  const enc = encodeURIComponent;
  const el = (tag, text, cls) => {const node=document.createElement(tag);if(text!==undefined)node.textContent=String(text);if(cls)node.className=cls;return node;};
  let groups=[], group=null, labs=[], scope=null, corrections=[], selected=new Set(), files=new Set();
  let progress=null,pedagogy=null,evaluation=null,evaluationHistory=null,composite=null,grades=null;
  const ev=window.GHDEEvaluation;
  const workspaceExpanded=new Map(),attemptExpanded=new Map(),correctionExpanded=new Map(),deliveryExpanded=new Map();
  const challengeDetails=new WeakMap(),evaluationExpanded=new Map(),evaluationHistoryOpen=new Map();
  const PROVIDERS={'juice-shop':{label:'Juice Shop',unit:'challenges',exercise:'APPSEC-JUICE-ASSIGNED'}};
  let detailId=null, detail=null, busy=false, loading=false, activeOperation=null, pollTimer=null;
  // Navigation is presentation-only. The shared scope, target set, fetched
  // records and existing operation handlers stay in this single page.
  const learningPages={
    requests:['Evaluation requests','Requests for manual evaluation or re-evaluation across all groups.'],
    activities:['Activities','Describe expected practical work, independent of collection and grading.'],
    progress:['Tracked progress','Resolved challenges and assessment coverage by participant, separate from grades.'],
    evaluation:['Evaluation','Assign evaluation definitions, configure scoring, assess work and publish results.'],
    artifacts:['Artifacts','Collect, inspect and exchange participant files.'],
    archives:['Archives','Export pedagogical records or back up technical learning data.']
  };
  const pageFromHash=()=>{const name=window.location.hash.slice(1);return Object.hasOwn(learningPages,name)?name:'requests';};
  let learningView=pageFromHash(),artifactView='workspace',requestFilter='open';
  const evaluatorSelection=new Map();
  let collectedList=null;
  function applyLearningView(){
    $('learning-page-title').textContent=learningPages[learningView][0];
    $('learning-page-subtitle').textContent=learningPages[learningView][1];
    $('learning-scope').hidden=learningView==='requests';
    $('learning-exercise-control').hidden=learningView!=='progress'&&!(learningView==='artifacts'&&artifactView==='collected');
    for(const node of document.querySelectorAll('[data-learning-nav]')){
      if(node.dataset.learningNav===learningView)node.setAttribute('aria-current','page');
      else node.removeAttribute('aria-current');
    }
    for(const node of document.querySelectorAll('[data-learning-view]'))node.hidden=node.dataset.learningView!==learningView;
    for(const node of document.querySelectorAll('[data-learning-artifact-tab]'))node.setAttribute('aria-pressed',String(node.dataset.learningArtifactTab===artifactView));
    for(const node of document.querySelectorAll('[data-learning-artifact-view]'))node.hidden=node.dataset.learningArtifactView!==artifactView;
    for(const node of document.querySelectorAll('[data-learning-request-filter]'))node.setAttribute('aria-pressed',String(node.dataset.learningRequestFilter===requestFilter));
    $('learning-review-list').hidden=requestFilter==='closed';
    $('learning-review-closed').hidden=requestFilter==='open';
    $('learning-evaluation-group').hidden=!!detailId;
    $('learning-progress-empty').hidden=!!detailId||!($('learning-composite-panel').hidden&&$('learning-pedagogical-panel').hidden&&$('learning-progress-panel').hidden);
    $('learning-evaluation-empty').hidden=!($('learning-grade-panel').hidden&&$('learning-evaluation-panel').hidden&&$('learning-group-collection').hidden);
    $('learning-detail-back').hidden=!detailId;
    const collected=learningView==='artifacts'&&artifactView==='collected';
    $('learning-participant-label').textContent=collected?'Participant filter':'Participant detail';
    const detailVisible=(learningView==='progress'&&!!detailId)||(learningView==='evaluation'&&!!detailId)||(learningView==='artifacts'&&artifactView!=='operations'&&(!collected||!!detailId));
    $('learning-detail-panel').hidden=!detailVisible;
    const detailLabel=learningView==='progress'?'Participant progress':learningView==='evaluation'?'Participant evaluation':collected?'Participant collection history':'Participant files and history';
    const row=scope?.sessions.find(s=>s.id===detailId);
    $('learning-detail-title').textContent=detailLabel+(row?' — '+row.display_name:'');
    for(const node of $('learning-detail').querySelectorAll('[data-learning-detail-view]')){
      node.hidden=node.dataset.learningDetailView!==learningView||
        (learningView==='artifacts'&&node.dataset.learningDetailArtifact!==artifactView);
    }
    if(collected)syncCollectedArtifacts();
    window.GHDEActivities?.scope(learningView==='activities'&&scope?.sessions.some(s=>s.id===detailId)?detailId:null);
  }
  function navigateLearning(view){
    if(!Object.hasOwn(learningPages,view))return;
    const changed=learningView!==view;learningView=view;
    if(window.location.hash!=='#'+view)window.location.hash='#'+view;
    applyLearningView();
    if(changed)window.scrollTo?.({top:0,behavior:'auto'});
  }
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
  const archiveCategories=['workspace','resources','corrections','evaluations','artifacts','activities'];
  const archiveContents=()=>archiveCategories.filter(c=>$('learning-archive-content-'+c).checked);
  function controls(){
    const locked=loading||busy;
    const archived=scope?.sessions.some(s=>selected.has(s.id)&&s.withdrawn);
    $('learning-refresh').disabled=locked;
    $('learning-group').disabled=locked||!groups.length;
    $('learning-lab').disabled=locked||!labs.length;
    $('learning-participant').disabled=locked||!scope?.sessions.length;
    $('learning-target-current').disabled=locked||!scope?.sessions.some(s=>s.id===detailId&&!s.withdrawn);
    $('learning-detail-back').disabled=locked;
    $('learning-exercise').disabled=locked||!scope?.exercises.length;
    $('learning-all').disabled=locked||!scope?.sessions.length;
    $('learning-none').disabled=locked||!selected.size;
    $('learning-workspace-collect').disabled=locked||archived||!selected.size||selected.size>100;
    $('learning-workspace-export').disabled=locked||!selected.size||selected.size>100;
    $('learning-collect').disabled=locked||archived||!scope?.exercises.length||!selected.size||selected.size>100;
    $('learning-archive-export').disabled=locked||!selected.size||selected.size>100;
    $('learning-evaluation-history-export').disabled=$('learning-archive-export').disabled;
    $('learning-pedagogical-archive-export').disabled=locked||!selected.size||selected.size>100||!archiveContents().length;
    $('learning-archive-count').textContent=selected.size+' selected';
    $('learning-archive-group').textContent=scope?.group_id||'—';
    $('learning-archive-lab').textContent=scope?.lab_id||'—';
    $('learning-archive-summary').textContent=archiveContents().length+' content categories selected';
    $('learning-archive-file').disabled=locked||!scope;
    $('learning-archive-import').disabled=locked||!scope||!$('learning-archive-file').files.length;
    $('learning-export').disabled=locked||!selected.size||selected.size>100||!scope?.sessions.some(r=>selected.has(r.id)&&r.artifact_count>0);
    $('learning-release').disabled=locked||archived||!selected.size||selected.size>100||!files.size;
    $('learning-ops-refresh').disabled=locked;
    $('learning-progress-export').disabled=locked||!progress||!selected.size||selected.size>100;
    document.querySelectorAll('#learning-progress-panel button:not(#learning-progress-export),#learning-progress-panel input').forEach(n=>{n.disabled=locked;});
    $('learning-documents').disabled=locked||!scope;
    $('learning-send-documents').disabled=locked||archived||!selected.size||selected.size>100||!$('learning-documents').files.length;
    document.querySelectorAll('#learning-page input[type=checkbox],#learning-detail button,.learning-name,#learning-pedagogical-panel button').forEach(n=>{
      n.disabled=locked||n.dataset.unavailable==='true';
    });
    document.querySelectorAll('[data-collect-provider]').forEach(n=>{
      const ids=n.dataset.session?[n.dataset.session]:[...selected];
      n.disabled=locked||!eligible(n.dataset.collectProvider,ids).length||ids.length>100;
    });
    const targets=evaluation?.participants?.filter(r=>selected.has(r.session_id))||[];
    $('learning-evaluator-choice').disabled=locked||!evaluation?.supported;
    $('learning-evaluate').disabled=(evaluation?.capabilities?.scoring_mode|| (evaluation?.evaluator==='manual_rubric'?'manual':'automatic'))!=='automatic'||locked||!targets.length||targets.length!==selected.size||targets.length>100||targets.some(r=>r.enabled===false||r.error||!r.context_token);
    document.querySelectorAll('#learning-evaluation-rows button,#learning-composite-rows button,#learning-grade-rows button').forEach(n=>{n.disabled=locked||n.dataset.unavailable==='true';});
    $('learning-selection-count').textContent=selected.size+' selected';
    const pageData=collectedList?.data;
    const listLocked=locked||!scope||!!collectedList?.loading;
    $('learning-artifact-refresh').disabled=listLocked;
    $('learning-artifact-show-all').disabled=locked||!detailId;
    $('learning-artifact-prev').disabled=listLocked||!pageData||pageData.page<=1;
    $('learning-artifact-next').disabled=listLocked||!pageData||pageData.page>=pageData.pages;
    document.querySelectorAll('#learning-artifact-list button').forEach(n=>{n.disabled=locked;});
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
    const participant=$('learning-participant');participant.replaceChildren();
    option(participant,'','All participants');
    for(const s of scope?.sessions||[])option(participant,s.id,s.display_name+' ('+s.participant_id+')'+(s.withdrawn?' · WITHDRAWN':''));
    participant.value=scope?.sessions.some(s=>s.id===detailId)?detailId:'';
    if(!scope?.sessions.length){const tr=el('tr'),td=el('td','No sessions in this group / lab.');td.colSpan=4;tr.append(td);root.append(tr);return;}
    for(const s of scope.sessions){
      const tr=el('tr',undefined,s.id===detailId?'learning-current':'');
      const select=el('td'),check=el('input');check.type='checkbox';check.checked=selected.has(s.id);check.setAttribute('aria-label','Select '+s.display_name+' ('+s.participant_id+')');
      check.addEventListener('change',()=>{if(check.checked)selected.add(s.id);else selected.delete(s.id);controls();});select.append(check);
      const identity=el('td'),name=button(s.display_name,()=>openParticipant(s.id));name.className='learning-name';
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
    closeChallengeDetail($('learning-progress-detail'));
    $('learning-progress-rows').replaceChildren();
    $('learning-collect').textContent=progressSpec()?'Collect progress':'Run collection';
  }
  function closeChallengeDetail(root){
    const active=challengeDetails.get(root);
    if(active){
      active.button.textContent=active.showLabel;
      active.button.setAttribute('aria-expanded','false');
      challengeDetails.delete(root);
    }
    root.replaceChildren();
  }
  function challengeToggle(showLabel,hideLabel,target,load,name){
    const toggle=button(showLabel,async()=>{
      const root=target();
      if(!root)return;
      if(challengeDetails.get(root)?.button===toggle){
        closeChallengeDetail(root);
        return;
      }
      const observation=await load();
      // A shared group detail can be replaced by another participant.
      // Reset the previous owner only after successfully reading the new one.
      closeChallengeDetail(root);
      renderChallengeDetail(root,observation,name);
      challengeDetails.set(root,{button:toggle,showLabel});
      toggle.textContent=hideLabel;
      toggle.setAttribute('aria-expanded','true');
    });
    toggle.setAttribute('aria-expanded','false');
    return toggle;
  }
  function renderChallengeDetail(root,d,name){
    root.append(el('h3',name+' — '+date(d.observed_at),'learning-subhead'));
    root.append(el('p','Stored observation · '+d.provider+(d.container_id?' · container '+d.container_id.slice(0,12):''),'panel-subtitle'));
    const input=el('input');input.type='search';input.placeholder='Filter by objective, key, category or state';input.setAttribute('aria-label','Filter challenges');input.style.width='100%';
    const wrap=el('div',undefined,'learning-table-wrap'),table=el('table',undefined,'learning-table'),head=el('thead'),header=el('tr'),body=el('tbody');
    for(const label of [d.provider==='webgoat'?'Lesson / key':'Challenge / key','Category',d.provider==='webgoat'?'Assignments':'Difficulty','State'])header.append(el('th',label));
    head.append(header);table.append(head,body);wrap.append(table);
    const render=()=>{
      const q=input.value.trim().toLowerCase();body.replaceChildren();
      for(const c of d.challenges){
        if(![c.name,c.key,c.category,c.state,c.account].some(v=>String(v||'').toLowerCase().includes(q)))continue;
        const tr=el('tr'),id=el('td'),state=el('td');id.append(el('strong',c.name),el('div',c.key,'panel-subtitle'));if(c.account)id.append(el('small','Account: '+c.account,'panel-subtitle'));state.append(chip(c.state));if(c.attempts!==undefined)state.append(el('small',c.attempts+' attempts','panel-subtitle'));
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
      $('learning-progress-heading').textContent='Challenge progress';
      $('learning-progress-info').textContent=progress.exercise_title+' · '+(progress.selection_mode==='assigned'?'Individual assigned objectives':progress.selection_mode==='catalogue'?'All reported objectives':progress.challenge_keys.length+' configured objective(s)');
      for(const row of progress.participants){
        const tr=el('tr'),name=el('td'),status=el('td'),summary=row.summary;
        name.append(el('strong',row.display_name),el('div',row.participant_id+' · '+(row.withdrawn?'WITHDRAWN':row.session_state),'panel-subtitle'));
        if(row.assignment_context?.revision)name.append(el('div','Configuration revision '+row.assignment_context.revision+' · '+row.assignment_context.mode,'panel-subtitle'));
        if(row.selection)name.append(el('div',row.selection.mode==='selected'?row.selection.keys.length+' assigned objectives':row.selection.mode==='all'?'All objectives':'Not assigned','panel-subtitle'));
    
        status.append(chip(row.status));if(row.error)status.append(el('div',row.error,'panel-subtitle'));
        if(row.status==='definition_changed')status.append(el('div','Collect with the current definition.','panel-subtitle'));
        const exceptions=summary?['missing','disabled','unknown'].filter(k=>summary[k]>0).map(k=>summary[k]+' '+k).join(' · ')||'None':'—';
        const actions=el('td');
        if(row.status==='collected')actions.append(challengeToggle('Show challenges','Hide challenges',
          ()=>$('learning-progress-detail'),
          ()=>api(sessionPath(row.session_id)+'/attempts/'+enc(row.attempt_id)+'/progress'),row.display_name));
        const score=el('td',summary?summary.solved+' / '+summary.available_count:'—');
        tr.append(name,status,score,el('td',exceptions),el('td',date(row.observed_at)),actions);
        root.append(tr);
      }
    }catch(e){progress=null;root.replaceChildren();$('learning-progress-info').textContent=e.message;}
    applyLearningView();controls();
  }
  function eligible(provider,ids){
    const target=new Set(ids);
    return (scope?.sessions||[]).filter(s=>target.has(s.id)&&!s.withdrawn&&s.state==='RUNNING'&&s.appsec?.profile[provider]?.mode!=='none');
  }
  async function collectAssigned(provider,ids){
    const spec=PROVIDERS[provider],targets=eligible(provider,ids);
    if(!spec||!targets.length||targets.length>100)throw Error('Select 1–100 eligible RUNNING sessions.');
    const skipped=ids.length-targets.length;
    if(!confirm('Collect '+spec.label+' progress for '+targets.map(t=>t.display_name+' ('+t.participant_id+')').join(', ')+'?'+(skipped?' '+skipped+' ineligible selection(s) will be skipped.':'')+' A new observation will be recorded.'))return;
    await submit('learning-collect',base+'/collect',{group_id:scope.group_id,lab_id:scope.lab_id,session_ids:targets.map(t=>t.id),exercise_id:spec.exercise,manifest_sha256:scope.manifest_sha256});
  }
  function collectButton(provider,sid=null){
    const b=button('Collect '+PROVIDERS[provider].label+(sid?'':' (selected)'),()=>collectAssigned(provider,sid?[sid]:[...selected]));
    b.dataset.collectProvider=provider;if(sid)b.dataset.session=sid;
    return b;
  }
  function progressBar(solved,total){
    const p=el('progress');p.max=total||1;p.value=solved||0;p.className='learning-progress-meter';p.setAttribute('aria-label','Observed completion');
    return p;
  }
  function progression(row,provider){
    const box=el('div',undefined,'learning-progress-cell');
    if(!row){box.append(el('span','Unavailable','panel-subtitle'));return box;}
    const summary=row.summary;
    const mode=row.selection?.mode;
    box.append(el('small',mode==='all'?'All objectives':mode==='selected'?row.selection.keys.length+' selected':mode==='none'?'Not assigned':'—','panel-subtitle'));
    if(row.status==='collected'&&summary){
      box.append(el('strong',summary.solved+' / '+summary.available_count+' '+PROVIDERS[provider].unit));
      if(summary.available_count)box.append(progressBar(summary.solved,summary.available_count));
      const exceptions=['missing','disabled','unknown'].filter(k=>summary[k]>0).map(k=>summary[k]+' '+k);
      if(exceptions.length)box.append(el('small',exceptions.join(' · '),'panel-subtitle'));
    }else{
      box.append(chip(row.status));
      if(row.status==='definition_changed')box.append(el('small','Configuration changed — collect again.','panel-subtitle'));
      if(row.status==='failed'&&row.error)box.append(el('small',row.error,'diag-error'));
    }
    if(row.observed_at)box.append(el('small',date(row.observed_at),'panel-subtitle'));
    return box;
  }
  function renderPedagogy(){
    const panel=$('learning-pedagogical-panel'),cards=$('learning-pedagogical-summary'),rows=$('learning-pedagogical-rows'),actions=$('learning-pedagogical-actions');
    panel.hidden=scope?.lab_id!=='GHDE-APPSEC-001';
    cards.replaceChildren();rows.replaceChildren();actions.replaceChildren();
    $('learning-group-collection').hidden=panel.hidden||!pedagogy;
    if(panel.hidden||!pedagogy)return;
    for(const [provider,desc] of Object.entries(PROVIDERS)){
      const view=pedagogy.providers[provider],a=view.aggregate;
      const card=el('div',undefined,'learning-provider-card');card.append(el('h3',desc.label,'learning-subhead'));
      card.append(el('strong',a.observed_participants?a.solved+' / '+a.available_count+' '+desc.unit:'No current observation','learning-provider-value'));
      if(a.available_count)card.append(progressBar(a.solved,a.available_count));
      card.append(el('p',a.observed_participants+' / '+a.assigned_participants+' assigned participants observed','panel-subtitle'));
      const pending=Object.entries(a.status_counts).filter(([k,n])=>n&&k!=='collected').map(([k,n])=>n+' '+k.replaceAll('_',' '));
      const exceptions=['missing','disabled','unknown'].filter(k=>a[k]>0).map(k=>a[k]+' '+k);
      if(pending.length)card.append(el('small',pending.join(' · '),'panel-subtitle'));
      if(exceptions.length)card.append(el('small',exceptions.join(' · '),'panel-subtitle'));
      cards.append(card);actions.append(collectButton(provider));
    }
    const maps=Object.fromEntries(Object.entries(pedagogy.providers).map(([p,v])=>[p,new Map(v.participants.map(r=>[r.session_id,r]))]));
    for(const s of scope.sessions){
      const tr=el('tr',undefined,s.id===detailId?'learning-current':''),name=el('td');
      const link=button(s.display_name,()=>openParticipant(s.id));link.className='learning-name';
      name.append(link,el('small',s.participant_id+(s.withdrawn?' · WITHDRAWN':'')+' · revision '+(s.learning?.revision??0),'panel-subtitle'));
      tr.append(name);
      for(const provider of Object.keys(PROVIDERS)){const cell=el('td');cell.append(progression(maps[provider].get(s.id),provider));tr.append(cell);}
      rows.append(tr);
    }
    controls();
  }
  async function loadPedagogy(){
    pedagogy=null;$('learning-pedagogical-error').textContent='';renderPedagogy();
    if(scope?.lab_id!=='GHDE-APPSEC-001')return;
    try{
      pedagogy=await api(scopedPath()+'/pedagogical-progress');
      if(pedagogy.manifest_sha256!==scope.manifest_sha256)throw Error('Learning definition changed; refresh the dashboard.');
      const revisions=new Map(scope.sessions.map(r=>[r.id,r.learning?.revision]));
      if(Object.values(pedagogy.providers).some(v=>v.participants.some(r=>!revisions.has(r.session_id)||revisions.get(r.session_id)!==r.assignment_context?.revision)||v.participants.length!==scope.sessions.length))
        throw Error('Assignments changed while loading. Refresh the dashboard.');
      renderPedagogy();
    }catch(e){pedagogy=null;renderPedagogy();$('learning-pedagogical-error').textContent=e.message;}
  }
  function scoreLabel(record){
    if(!record)return '—';
    return record.provisional?ev.percent(record.provisional.score_percent)+' (provisional)':record.score_percent==null?record.status.replaceAll('_',' '):ev.percent(record.score_percent);
  }
  async function evaluateTargets(ids,eid=evaluation?.evaluation_id){
    const view=evaluation?.evaluations?.find(v=>v.evaluation_id===eid)||evaluation;
    const rows=view?.participants?.filter(r=>ids.includes(r.session_id))||[];
    if(!rows.length||rows.length!==ids.length||rows.some(r=>r.enabled===false||r.error||!r.context_token))throw Error('Refresh evaluation configurations first.');
    if(!confirm('Collect fresh evaluation evidence and calculate draft results for '+rows.map(r=>r.display_name).join(', ')+'?'))return;
    if(ids.length===1){detailId=ids[0];evaluatorSelection.set(detailId,view.evaluation_id);}
    await submit('evaluation-run',ev.base+'/evaluate',{group_id:scope.group_id,lab_id:scope.lab_id,evaluation_id:view.evaluation_id,
      targets:rows.map(r=>({session_id:r.session_id,context_token:r.context_token}))});
  }
  const compositeBase='/api/v1/evaluation';
  const progressPercent=v=>v==null?'—':Number(v).toLocaleString(undefined,{maximumFractionDigits:2})+' %';
  function completion(root,c){
    const line=el('div',undefined,'learning-operation learning-progress-cell');
    line.append(el('strong',c.title||'Composite tracked progress'),el('span',' · '+progressPercent(c.percent)),chip(c.status));
    if(c.percent!=null){const bar=el('progress',undefined,'learning-progress-meter');bar.max=100;bar.value=c.percent;bar.setAttribute('aria-label',c.title||'Composite tracked progress');line.append(bar);}
    if(c.title)line.append(el('small',(c.completed==null?'No measurement':c.completed+' / '+c.total+' '+(c.unit==='criteria'?'criteria assessed':c.unit==='challenges'?'challenges solved':c.unit))+' · weight '+progressPercent(c.weight_percent),'panel-subtitle'));
    root.append(line);
  }
  async function editProgressWeights(row,kind='progress'){
    const grading=kind==='grade',label=grading?'Grade':'Progress';
    const url=compositeBase+'/sessions/'+enc(row.session_id)+'/'+kind+'-weights';
    const data=await ev.api(url);
    const d=el('dialog',undefined,'panel appsec-dialog');const form=el('form');
    const fields=new Map(),msg=el('p','','diag-error');
    d.append(el('h2',label+' weights — '+row.display_name));
    form.append(el('p',grading?'Relative weights for the lab grade only (0 excludes an evaluator from the grade). Changing weights immediately recalculates the participant’s global grade; individual notes and completion remain unchanged.':'Relative weights for tracking indicators only (0 excludes an evaluator from the overall calculation). Evaluation scores are unchanged.','panel-subtitle'));
    if(data.source==='selection_changed')form.append(el('p','Evaluator selection changed. Equal weights are active.','panel-subtitle'));
    for(const c of data.evaluators){
      const field=el('label',c.title+' ','group-search-label'), input=el('input');
      input.type='number';input.min='0';input.max='1000';input.step='1';input.required=true;input.value=c.weight;field.append(input);form.append(field);fields.set(c.id,input);
    }
    const actions=el('div',undefined,'detail-actions'),save=el('button','Save weights','action-button'),reset=el('button','Equal weights','action-button'),cancel=el('button','Cancel','action-button');
    save.type='submit';reset.type=cancel.type='button';actions.append(save,reset,cancel);form.append(msg,actions);d.append(form);document.body.append(d);
    let saving=false;
    async function commit(weights){
      if(saving)return;
      if(grading&&!confirm('Apply these grade weights? The participant’s global grade will be recalculated from published results.'))return;
      saving=true;save.disabled=reset.disabled=cancel.disabled=true;
      try{await ev.api(url,kind+'-weights-configure',{expected_token:data.token,weights});d.close();await run(async()=>{await loadScope(true);feedback(label+' weights saved.');});}
      catch(e){msg.textContent=e.message;}finally{saving=false;save.disabled=reset.disabled=cancel.disabled=false;}
    }
    form.addEventListener('submit',e=>{e.preventDefault();const weights=Object.fromEntries([...fields].map(([id,input])=>[id,Number(input.value)]));if(!Object.values(weights).every(v=>Number.isInteger(v)&&v>=0&&v<=1000)||!Object.values(weights).some(v=>v>0)){msg.textContent='Use integer weights 0–1000, at least one positive.';return;}commit(weights);});
    reset.addEventListener('click',()=>commit(null));cancel.addEventListener('click',()=>d.close());
    d.addEventListener('cancel',e=>{if(saving)e.preventDefault();});d.addEventListener('close',()=>d.remove());d.showModal();
  }
  function renderComposite(){
    const panel=$('learning-composite-panel'),root=$('learning-composite-rows');
    root.replaceChildren();panel.hidden=!composite?.participants.some(r=>r.supported);
    if(panel.hidden)return;
    for(const row of composite.participants){
      const tr=el('tr'),name=el('td'),individual=el('td'),overall=el('td'),actions=el('td');
      const link=button(row.display_name,()=>openParticipant(row.session_id));link.className='learning-name';name.append(link);
      for(const c of row.components)completion(individual,c);
      if(!row.components.length)individual.append(el('p','No assigned evaluators','panel-subtitle'));
      completion(overall,row.global);
      if(row.weights_source==='selection_changed')overall.append(el('small','Selection changed — equal weights','panel-subtitle'));
      actions.append(evaluationButton('Configure weights',()=>editProgressWeights(row),row.withdrawn||!row.supported||!row.editable));
      tr.append(name,individual,overall,actions);root.append(tr);
    }
  }
  async function loadComposite(){
    try{composite=await ev.api(compositeBase+'/groups/'+enc(scope.group_id)+'/labs/'+enc(scope.lab_id)+'/composite-progress');renderComposite();}
    catch(e){composite=null;renderComposite();feedback('Composite tracked progress: '+e.message);}
  }
  function renderCompositeDetail(root,row){
    const current=composite?.participants.find(r=>r.session_id===row.id);
    if(!current?.supported)return;
    const section=el('section',undefined,'learning-artifacts-collapse');
    section.append(el('h3','Composite tracked progress','learning-subhead'));
    completion(section,current.global);
    for(const c of current.components)completion(section,c);
    section.append(evaluationButton('Configure progress weights',()=>editProgressWeights(current),current.withdrawn||!current.editable));
    root.append(section);
  }
  const gradeStatus={final:'Final',partial:'Provisional',pending:'Awaiting publication',not_assigned:'Not assigned',definition_changed:'Previous result — publish again',unavailable:'Unavailable'};
  function globalGradeLabel(g){
    return progressPercent(g.status==='final'?g.score_percent:g.provisional_score_percent);
  }
  function gradeSummary(target,current,full=false){
    const g=current.global;
    const summary=el('div',undefined,'learning-grade-summary');
    summary.append(el('strong',globalGradeLabel(g),'learning-grade-value'),chip(gradeStatus[g.status]||g.status),
      el('small',g.final_count+' / '+g.required_count+' required final results','panel-subtitle'));
    target.append(summary);
    if(current.weights_source==='selection_changed')target.append(el('p','Evaluator selection changed — equal grade weights are active.','panel-subtitle'));
    if(!full)return;
    target.append(el('p','Published results only. Provisional grades use the full assigned weight; missing evaluations remain pending. Progress weights are separate.','panel-subtitle'));
    const wrap=el('div',undefined,'learning-table-wrap'),table=el('table',undefined,'learning-table'),head=el('thead'),hr=el('tr'),body=el('tbody');
    for(const text of ['Evaluator','Grade weight','Published score','Status'])hr.append(el('th',text));
    head.append(hr);table.append(head,body);wrap.append(table);
    for(const c of current.components){
      const tr=el('tr');
      tr.append(el('td',c.title),el('td',progressPercent(c.weight_percent)),el('td',progressPercent(c.score_percent)),
        el('td',c.weight===0?'Not counted · '+(gradeStatus[c.status]||c.status):(gradeStatus[c.status]||c.status)));
      body.append(tr);
    }
    target.append(wrap);
  }
  function renderGrades(){
    const panel=$('learning-grade-panel'),root=$('learning-grade-rows');root.replaceChildren();
    panel.hidden=!grades?.participants.some(r=>r.supported);
    if(panel.hidden)return;
    for(const row of grades.participants){
      const tr=el('tr'),name=el('td'),overall=el('td'),actions=el('td');
      const link=button(row.display_name,()=>openParticipant(row.session_id));link.className='learning-name';name.append(link);
      gradeSummary(overall,row);
      actions.append(evaluationButton('Configure grade weights',()=>editProgressWeights(row,'grade'),row.withdrawn||!row.supported||!row.editable));
      tr.append(name,overall,actions);root.append(tr);
    }
  }
  async function loadGrades(){
    try{grades=await ev.api(compositeBase+'/groups/'+enc(scope.group_id)+'/labs/'+enc(scope.lab_id)+'/composite-grades');renderGrades();}
    catch(e){grades=null;renderGrades();feedback('Composite grade: '+e.message);}
  }
  function renderGradeDetail(root,row){
    const current=grades?.participants.find(r=>r.session_id===row.id);
    if(!current?.supported)return;
    const section=el('section',undefined,'learning-detail-section learning-grade-section'),header=el('div',undefined,'panel-heading');
    header.append(el('h3','Composite grade — lab grade','learning-subhead'),
      evaluationButton('Configure grade weights',()=>editProgressWeights(current,'grade'),current.withdrawn||!current.editable));
    section.append(header);gradeSummary(section,current,true);root.append(section);
  }
  function evaluationButton(label,fn,disabled=false){
    const b=button(label,fn,disabled);b.dataset.unavailable=String(disabled);return b;
  }
  function gradeButton(row,sid,reviewRequest=null){
    const handler=row.actions?.evaluation_handler||(row.configuration?.configuration?.evaluator==='manual_rubric'?'manual_rubric':'automatic_draft');
    const manual=handler==='manual_rubric';
    const label='Evaluate';
    if(!['manual_rubric','automatic_draft'].includes(handler))return evaluationButton('Evaluate',()=>{},true);
    return evaluationButton(label,()=>manual?(reviewRequest?.current?openRequest(reviewRequest):ev.openManual(sid,row.display_name,async result=>{
      detailId=sid;evaluatorSelection.set(sid,row.evaluation_id);evaluationExpanded.set(sid,result.id);await loadScope(true);feedback('Manual draft saved.');
    },row.evaluation_id)):evaluateTargets([sid],row.evaluation_id),row.actions? !row.actions.can_evaluate : row.enabled===false||!!row.error||!row.context_token);
  }
  async function configureEvaluationContent(row,sid){
    const current=scope.sessions?.find(s=>s.id===sid)||row;
    const cfg=current.learning;
    if(!cfg?.editable||current.withdrawn)throw Error('Assignment content is read-only.');
    const gid=scope.group_id,lid=scope.lab_id;
    await window.GHDEAssignmentDialog.open(cfg,'Evaluation content — '+current.display_name,{user:true,objectivesOnly:true},async v=>{
      await api('/api/v1/groups/'+enc(gid)+'/learning-configurations','learning-configure',{lab_id:lid,targets:[{session_id:sid,revision:cfg.revision}],learning:v});
      await loadScope(true);feedback('Evaluation content saved. Existing results are preserved.');
    });
  }
  function workspaceButtons(row,sid,name,reviewRequest=null){
    const a=row.actions;
    if(!a)return [gradeButton(row,sid,reviewRequest),
      evaluationButton('Configure evaluation',()=>ev.configure(ev.sessionUrl(sid,row.evaluation_id),row.evaluator_title+' — '+name,
          async()=>{await loadScope(true);feedback('Evaluation rules saved.');}),!row.editable)];
    const url=ev.workspaceUrl(sid,row.evaluation_id);
    return [
      evaluationButton('Consult evaluation',()=>ev.consult(sid,row.evaluation_id,name),!a.can_consult),
      evaluationButton('Collect data',async()=>{
        const message=a.collection_kind==='observation'?'Collect a fresh observation and download its data for '+name+'? No grade will be calculated. Previous draft evidence may become historical.':'Collect the deliverables linked to this evaluation for '+name+'? No grade will be calculated.';
        if(!confirm(message))return;
        await saveDownload(url+'/data','evaluation-collect-data',{collection_token:a.collection_token},'evaluation-data.'+a.collection_format);
        await loadScope(true);
      },!a.can_collect),
      evaluationButton('Configure evaluation',()=>ev.configureWorkspace(sid,row.evaluation_id,name,
        async()=>{await loadScope(true);feedback('Evaluation rules saved.');},()=>configureEvaluationContent(row,sid)),!a.can_configure),
      gradeButton(row,sid,reviewRequest)
    ];
  }
  function showEvaluation(){
    const panel=$('learning-evaluation-panel'),root=$('learning-evaluation-rows');
    panel.hidden=!evaluation?.supported;root.replaceChildren();
    if(panel.hidden)return;
    $('learning-evaluation-title').textContent=evaluation.title;
    const chooser=$('learning-evaluator-choice');chooser.replaceChildren();
    for(const v of evaluation.evaluations||[evaluation])option(chooser,v.evaluation_id,v.title);
    chooser.value=evaluation.evaluation_id;
    const manual=(evaluation.capabilities?.scoring_mode|| (evaluation.evaluator==='manual_rubric'?'manual':'automatic'))!=='automatic';
    $('learning-evaluate').hidden=manual;
    $('learning-evaluation-hint').textContent=manual?'Grade each participant using the rubric. Publish a partial result even when all criteria are assessed, or validate and publish the final result when closing the evaluation. Collected artifacts may be attached as evidence.':'Evaluate calculates a provisional score. Publish partial results during training; validate and publish the final result only when closing the evaluation. Live progress is not a grade.';
    for(const row of evaluation.participants){
      const tr=el('tr'),name=el('td'),latest=el('td'),published=el('td'),actions=el('td');
      const link=button(row.display_name,()=>openParticipant(row.session_id,row.evaluation_id));link.className='learning-name';
      name.append(link,el('small',row.configuration?ev.description(row.configuration):'Configuration unavailable','panel-subtitle'));
      if(row.enabled!==false&&row.actions?.collection_error)name.append(el('small',row.actions.collection_error,'panel-subtitle'));
      if(row.enabled===false)name.append(el('p','Not assigned','panel-subtitle'));
      else if(row.error)name.append(el('p',row.error,'diag-error'));
      for(const [cell,value] of [[latest,row.latest],[published,row.published]]){
        cell.append(el('strong',scoreLabel(value)));
        if(value){cell.append(el('div',value.state+' · #'+value.number+(!value.current?' · historical':''),'panel-subtitle'));
          if(value.message)cell.append(el('small',value.message,'panel-subtitle'));}
      }
      actions.append(...workspaceButtons(row,row.session_id,row.display_name),
        evaluationButton('Assign evaluators',()=>ev.configureSelection(row.session_id,row.display_name,async()=>{await loadScope(true);feedback('Evaluator selection saved.');}),!!row.withdrawn));
      if(row.latest||row.published)actions.append(button('Results',()=>openParticipant(row.session_id,row.evaluation_id)));
      tr.append(name,latest,published,actions);root.append(tr);
    }
    controls();
  }
  async function loadEvaluation(){
    const previous=$('learning-evaluator-choice').value;
    evaluation=null;showEvaluation();$('learning-evaluation-error').textContent='';
    if(!scope)return;
    try{
      const data=await ev.api(ev.base+'/groups/'+enc(scope.group_id)+'/labs/'+enc(scope.lab_id));
      evaluation=data;
      const chosen=data.evaluations?.find(v=>v.evaluation_id===previous);
      if(chosen)evaluation={...chosen,evaluations:data.evaluations};
      showEvaluation();
    }
    catch(e){$('learning-evaluation-panel').hidden=false;$('learning-evaluation-title').textContent='Evaluation unavailable';$('learning-evaluation-error').textContent=e.message;}
  }
  function evaluatorActionsId(sid,eid){return 'evaluation-actions-'+enc(JSON.stringify([sid,eid]));}
  // One read-only result renderer for latest assessment and historical records.
  function renderAssessmentDetails(target,record,expanded=false){
    const r=record.result,cfg=record.context.rule.configuration,manual=cfg.evaluator==='manual_rubric';
    target.append(el('h3',cfg.title+' · #'+record.number,'learning-subhead'),
      el('strong',scoreLabel({...r,provisional:record.provisional})+(record.provisional?' · '+record.provisional.earned_points+' / '+record.provisional.max_points+' points (full rubric)':r.score_percent==null?'':' · '+r.earned_points+' / '+r.max_points+' points')),
      el('p',record.state+(record.publication_kind?' · '+record.publication_kind+' result':'')+' · '+date(record.created_at)+(record.current?'':' · Historical configuration'),'panel-subtitle'),
      el('p','Method: '+(manual?'Manual rubric':cfg.scoring.method)+' · Threshold: '+ev.percent(cfg.passing_threshold)+' · '+(record.provisional||r.passed==null?'Not determined':r.passed?'Passed':'Not passed'),'panel-subtitle'));
    if(record.provisional)target.append(el('p',manual?(r.status==='complete'?'All criteria assessed — the score remains provisional until final publication. The participant may revise their work.':'Provisional score only — no final grade or pass/fail decision. Pending criteria are not scored yet; the full assigned rubric is the denominator.'):'Provisional score only — no final grade or pass/fail decision. Unsolved challenges count as zero; the trainer explicitly closes the evaluation.','panel-subtitle'));
    else if(r.message)target.append(el('p',r.message,'panel-subtitle'));
    if(manual)target.append(el('p',(record.evidence?.artifacts?.length||0)+' pinned artifact(s)','panel-subtitle'));
    else if(record.evidence)target.append(el('p','Evidence collected '+date(record.evidence.observed_at)+' · '+(record.evidence.sha256||'').slice(0,12)+'…','panel-subtitle'));
    if(record.feedback)target.append(el('p','Feedback: '+record.feedback));
    // Publication is managed only in the evaluator card; history is read-only.
    const details=el('details',undefined,'learning-operation');details.append(el('summary','Scoring criteria ('+r.criteria.length+')'));details.open=expanded;
    const table=el('table',undefined,'learning-table'),head=el('thead'),hr=el('tr'),body=el('tbody');
    for(const label of (manual?['Criterion','Feedback / evidence','State','Points']:['Challenge','Difficulty','State','Points']))hr.append(el('th',label));
    head.append(hr);table.append(head,body);
    for(const c of r.criteria){const tr=el('tr');if(manual){
      const criterion=el('td',c.title);if(c.description)criterion.append(el('p',c.description,'panel-subtitle'));
      const notes=el('td',c.comment||'—');
      for(const a of record.evidence?.artifacts||[])if(c.artifact_ids.includes(a.artifact_id))notes.append(el('p',a.name,'panel-subtitle'));
      tr.append(criterion,notes,el('td',c.state==='assessed'?'Assessed':'Not assessed'),el('td',(c.earned_points??'—')+' / '+c.max_points));body.append(tr);continue;
    }tr.append(el('td',c.title+' · '+c.id),el('td',c.difficulty??'—'),el('td',c.excluded?'Excluded (Docker)':c.state),el('td',c.excluded?'—':(c.earned_points??'—')+' / '+(c.max_points??'—')));body.append(tr);}
    const wrap=el('div',undefined,'learning-table-wrap');wrap.append(table);details.append(wrap);target.append(details);
  }
  function renderDeliverableObservation(root,data){
    const wrap=el('div',undefined,'learning-table-wrap'),table=el('table',undefined,'learning-table'),head=el('thead'),hr=el('tr'),body=el('tbody');
    for(const label of ['Deliverable','Required','Status','Collected artifact'])hr.append(el('th',label));
    head.append(hr);table.append(head,body);wrap.append(table);
    for(const item of data.deliverables||[]){
      const tr=el('tr'),artifact=el('td',item.artifact?.name||'—');
      if(item.artifact)artifact.append(el('small',item.artifact.kind+' · '+item.artifact.source_bytes+' B','panel-subtitle'));
      tr.append(el('td',item.path),el('td',item.required?'Yes':'No'),el('td',item.status.replaceAll('_',' ')),artifact);
      body.append(tr);
    }
    root.append(wrap);
  }
  const observationRenderers={
    challenges:(root,data,name)=>renderChallengeDetail(root,data,name),
    deliverables:renderDeliverableObservation
  };
  function renderLastObservation(root,payload,name){
    root.append(el('h3','Latest evaluation result','learning-subhead'));
    if(payload.assessment)renderAssessmentDetails(root,payload.assessment,true);
    else root.append(el('p','No evaluation result recorded yet.','panel-subtitle'));
    const observation=payload.observation;
    if(!observation)return;
    // Keep the last grade foremost; raw collected evidence is optional when
    // an assessment exists, and immediately visible when it does not.
    const section=el('details',undefined,'learning-operation');
    section.open=!payload.assessment;
    section.append(el('summary','Latest collected data — separate from the grade'));
    const labels={not_collected:'No collection recorded yet',not_recorded:'Collection attempt has no recorded result',
      collected:'Collection recorded',failed:'Latest collection failed',unavailable:'Collected evidence unavailable'};
    section.append(el('p',(labels[observation.status]||observation.status)+
      (observation.observed_at?' · '+date(observation.observed_at):'')+
      (observation.current===false?' · Historical configuration':''),'panel-subtitle'));
    if(observation.error)section.append(el('p',observation.error,'diag-error'));
    const render=observationRenderers[observation.kind];
    if(observation.data&&render)render(section,observation.data,name);
    root.append(section);
  }
  function mountLastObservation(summary,card,status,row){
    const details=el('div',undefined,'learning-evaluator-observation-details learning-operation');
    details.hidden=true;
    const trigger=evaluationButton('Show last observation',async()=>{
      if(!details.hidden){
        details.hidden=true;details.replaceChildren();trigger.textContent='Show last observation';
        trigger.setAttribute('aria-expanded','false');return;
      }
      try{
        const payload=await ev.api(ev.workspaceUrl(row.id,status.evaluation_id)+'/observation');
        if(!card.isConnected)return;
        if(payload.session_id!==row.id||payload.evaluation_id!==status.evaluation_id)throw Error('Unexpected observation scope');
        details.replaceChildren();renderLastObservation(details,payload,row.display_name);
        details.hidden=false;trigger.textContent='Hide last observation';trigger.setAttribute('aria-expanded','true');
      }catch(e){
        if(!card.isConnected)return;
        details.replaceChildren(el('p','Unable to open last observation: '+e.message,'diag-error'));
        details.hidden=false;trigger.textContent='Hide last observation';trigger.setAttribute('aria-expanded','true');
      }
    },status.actions?.can_observe===false);
    details.id='evaluation-observation-'+row.id+'-'+status.evaluation_id;
    trigger.setAttribute('aria-controls',details.id);trigger.setAttribute('aria-expanded','false');
    const controls=el('div',undefined,'detail-actions learning-evaluator-observation-action');
    controls.append(trigger);summary.append(controls);
    card.append(details);
  }
  function evaluatorCardId(sid,eid){return 'evaluation-card-'+enc(JSON.stringify([sid,String(eid)]));}
  function reviewAnchorId(req){return 'evaluation-request-'+enc(req.id);}
  function scrollToReview(req,requestFirst=false){
    const target=(requestFirst&&$(reviewAnchorId(req)))||$(evaluatorActionsId(req.session_id,req.evaluation_id));
    target?.scrollIntoView?.({block:'nearest'});
  }
  function renderEvaluationHistory(root,row,requests=[]){
    const statuses=(evaluation?.evaluations||[evaluation]).flatMap(v=>(v?.participants||[]).filter(r=>r.session_id===row.id)
      .map(r=>({...r,evaluator_kind:v.evaluator||r.configuration?.configuration?.evaluator})));
    const hasJuice=!!row.learning?.configuration?.['juice-shop'];
    const scopeError=$('learning-evaluation-error')?.textContent||'';
    if(!statuses.length&&!evaluationHistory?.results?.length&&!hasJuice&&!scopeError)return;
    const section=el('section',undefined,'learning-detail-section learning-evaluation-section');
    const header=el('div',undefined,'panel-heading');
    const assigned=statuses.filter(status=>status.enabled!==false).length;
    header.append(el('h3','Evaluation'+(statuses.length?' · '+assigned+' assigned evaluator'+(assigned===1?'':'s'):''),'learning-subhead'));
    if(statuses.length)header.append(evaluationButton('Assign evaluators',()=>ev.configureSelection(row.id,row.display_name,
      async()=>{await loadScope(true);feedback('Evaluator selection saved.');}),!!row.withdrawn));
    section.append(header);
    if(scopeError)section.append(el('p','Evaluator list unavailable: '+scopeError+' — Refresh the dashboard to retry.','diag-error'));
    const tabs=el('nav',undefined,'learning-subtabs learning-evaluator-tabs');tabs.setAttribute('aria-label','Jump to evaluator');
    const jumpLabel=el('span','Jump to evaluator:','panel-subtitle learning-evaluator-jump-label');
    tabs.append(jumpLabel);section.append(tabs);
    const cards=new Map();
    function registerCard(eid,title,card){
      card.id=evaluatorCardId(row.id,eid);
      // All evaluation cards are rendered together. These shortcuts only
      // scroll to a card; they never hide a different evaluator.
      const tab=el('button',title,'action-button');tab.type='button';
      tab.setAttribute('aria-controls',card.id);
      tab.addEventListener('click',()=>{
        evaluatorSelection.set(row.id,eid);
        card.scrollIntoView?.({block:'start',behavior:'smooth'});
      });
      tabs.append(tab);cards.set(eid,{card,tab});
    }
    function syncCards(){
      tabs.hidden=cards.size<=1;
      for(const item of cards.values())item.card.hidden=false;
    }
    const histories=new Map(),components=composite?.participants.find(r=>r.session_id===row.id)?.components||[];
    function historyFor(eid,card){
      if(histories.has(eid))return histories.get(eid);
      const history=el('details',undefined,'learning-artifacts-collapse learning-evaluator-history');
      const key=JSON.stringify([row.id,eid]);
      history.open=evaluationHistoryOpen.get(key)===true;
      history.addEventListener('toggle',()=>evaluationHistoryOpen.set(key,history.open));
      const heading=el('summary','Evaluation history','learning-subhead'),list=el('div');
      const empty=el('p',evaluationHistory?'No results in the loaded history.':'History unavailable. Refresh to retry.','panel-subtitle');
      list.append(empty);history.append(heading,list);card.append(history);
      const local={history,heading,list,empty,count:0};
      histories.set(eid,local);return local;
    }
    const resultPath=id=>ev.base+'/sessions/'+enc(row.id)+'/results/'+enc(id);
    function publicationActions(target,record,manual,reviewRequest=null){
      const partial=!!record.ready_for_partial_publication;
      const complete=record.ready_for_transition&&(record.result?.status||record.status)==='complete';
      const draft=record.state==='draft',validated=record.state==='validated';
      const actions=el('div',undefined,'learning-operation'),error=el('p',undefined,'diag-error');
      error.setAttribute('role','alert');
      let field;
      if(draft&&(partial||complete)){
        field=el('textarea');field.rows=2;field.maxLength=10000;field.placeholder='Feedback for participant (optional)';
        const label=el('label','Feedback','group-search-label');label.append(field);actions.append(label);
      }
      const buttons=el('div',undefined,'detail-actions');
      async function transition(action,data,message){
        error.textContent='';
        try{
          await ev.api(resultPath(record.id)+'/'+action,'evaluation-'+action,data);
          await loadScope(true);feedback(message);
          if(reviewRequest)scrollToReview(reviewRequest,action!=='validate');
        }catch(e){error.textContent=e.message;}
      }
      if(partial&&draft)buttons.append(button('Publish partial result',async()=>{
        if(!confirm('Publish this provisional score and feedback to '+row.display_name+'? No final result will be published.'))return;
        await transition('publish-partial',{confirmed:true,feedback:field.value},'Partial result published. Continue the evaluation later.');
      }));
      if(complete&&draft)buttons.append(button('Validate final result',async()=>{
        if(!confirm('Validate this result as the final evaluation for '+row.display_name+'? '+(manual?'Publish a partial result instead if the participant may revise the work.':'Unsolved challenges will count as zero.')))return;
        await transition('validate',{feedback:field.value},'Final result validated. Publish it when ready.');
      }));
      if(complete&&validated)buttons.append(button('Publish final result',async()=>{
        if(!confirm('Publish this final percentage and feedback to '+row.display_name+'? Previous published history is preserved.'))return;
        await transition('publish',{confirmed:true},'Final result published.');
      }));
      if(!buttons.children.length&&record.state!=='published'){
        actions.append(el('p',record.transition_block_reason||'This result cannot be validated or published. Evaluate again.','diag-error'));
      }
      if(buttons.children.length)actions.append(buttons);
      actions.append(error);target.append(actions);
    }
    let juiceMounted=false;
    for(const status of statuses){
      const card=el('section',undefined,'rubric-card learning-evaluator-card'),title=status.evaluator_title||status.configuration?.configuration?.title||'Evaluation';
      const kind=status.evaluator_kind,manual=status.actions?status.actions.scoring_mode!=='automatic':kind==='manual_rubric';
      const activeRequests=manual?requests.filter(req=>req.session_id===row.id&&req.evaluation_id===status.evaluation_id&&['pending','reviewing'].includes(req.status)):[];
      const activeRequest=activeRequests.find(req=>req.current);
      const heading=el('div',undefined,'panel-heading');
      heading.append(el('h4',title,'learning-subhead'));
      if(kind)heading.append(chip(manual?'Manual scoring':'Automatic scoring'));
      const metrics=el('div',undefined,'learning-evaluator-metrics');
      card.append(heading,metrics);
      if(kind==='juice_shop'&&hasJuice){
        renderProviderControls(card,row,'juice-shop',metrics,!!status.actions);juiceMounted=true;
      }
      const c=components.find(c=>c.id===status.evaluation_id);
      if(c&&kind!=='juice_shop')completion(metrics,c);
      const scores=el('div',undefined,'learning-evaluator-scores');
      scores.append(el('p',status.enabled===false?'Not assigned':status.latest?'Latest: '+scoreLabel(status.latest)+' · '+status.latest.state+(status.latest.current===false?' · historical':''):'Assigned — no evaluation','panel-subtitle'));
      if(status.published)scores.append(el('p','Published: '+scoreLabel(status.published)+' · '+(status.published.publication_kind==='partial'?'Partial result':'Final result')+' · '+date(status.published.published_at)+(status.published.current===false?' · historical':''),'panel-subtitle'));
      if(status.enabled!==false&&status.error)scores.append(el('p',status.error,'diag-error'));
      if(status.enabled!==false&&status.actions?.collection_error)scores.append(el('p',status.actions.collection_error,'panel-subtitle'));
      const summary=el('div',undefined,'learning-evaluator-summary');
      summary.append(scores);metrics.append(summary);
      if(status.actions)mountLastObservation(summary,card,status,row);
      const actions=el('div',undefined,'detail-actions learning-evaluator-actions');
      actions.id=evaluatorActionsId(row.id,status.evaluation_id);
      if(status.actions)actions.append(...workspaceButtons(status,row.id,row.display_name,activeRequest));
      else {
        if(status.enabled!==false)actions.append(gradeButton(status,row.id,activeRequest));
        actions.append(evaluationButton('Configure evaluation',()=>ev.configure(ev.sessionUrl(row.id,status.evaluation_id),title+' — '+row.display_name,
          async()=>{await loadScope(true);feedback('Evaluation rules saved.');}),!status.editable));
      }
      if(window.GHDEEvaluationPolicies)actions.append(evaluationButton('Workflow policy',()=>window.GHDEEvaluationPolicies.open(row.id,status.evaluation_id,title+' — '+row.display_name,
        ()=>{feedback('Workflow policy saved. Active trainer workflow unchanged.');})));
      card.append(actions);
      if(status.enabled!==false&&status.latest&&status.latest.state!=='published')
        publicationActions(card,status.latest,manual,activeRequest);
      for(const req of activeRequests)card.append(reviewCard(req,true,true));
      historyFor(status.evaluation_id,card);section.append(card);registerCard(status.evaluation_id,title+(activeRequests.length?' · Request':''),card);
    }
    // Tracking objectives must remain accessible even if evaluation is absent
    // or its API temporarily fails; do not make collection depend on grading.
    if(hasJuice&&!juiceMounted){
      const card=el('section',undefined,'rubric-card learning-evaluator-card');
      card.append(el('h4','Juice Shop','learning-subhead'),el('p','Evaluation unavailable or not declared.','panel-subtitle'));
      const metrics=el('div',undefined,'learning-evaluator-metrics');card.append(metrics);
      renderProviderControls(card,row,'juice-shop',metrics);section.append(card);registerCard(Symbol.for('juice-tracking'),'Juice Shop',card);
    }
    const detailBox=el('div',undefined,'learning-operation');
    detailBox.hidden=true;
    let offset=0,opened=null,request=0;
    function closeResult(){
      request++;
      if(opened){
        opened.trigger.textContent='View details';
        opened.trigger.setAttribute('aria-expanded','false');
      }
      opened=null;detailBox.hidden=true;detailBox.replaceChildren();
      detailBox.remove();evaluationExpanded.delete(row.id);
    }
    async function showResult(id,line,trigger,scroll=false){
      if(opened?.id===id){closeResult();return;}
      closeResult();
      opened={id,trigger};evaluationExpanded.set(row.id,id);
      const generation=++request;
      detailBox.id='evaluation-result-'+id;
      trigger.setAttribute('aria-controls',detailBox.id);
      trigger.setAttribute('aria-expanded','true');
      trigger.textContent='Hide details';
      detailBox.hidden=false;
      detailBox.replaceChildren(el('p','Loading evaluation details…','panel-subtitle'));
      line.append(detailBox);
      if(scroll)detailBox.scrollIntoView({block:'nearest',behavior:'smooth'});
      try{
        const record=await ev.api(resultPath(id));
        if(generation!==request||!detailBox.isConnected)return;
        detailBox.replaceChildren();
        renderAssessmentDetails(detailBox,record);
      }catch(e){
        if(generation!==request||!detailBox.isConnected)return;
        detailBox.replaceChildren(el('p','Unable to open evaluation: '+e.message,'diag-error'),
          button('Retry details',()=>{closeResult();return showResult(id,line,trigger,true);}));
      }finally{controls();}
    }
    function page(data){
      for(const r of data?.results||[]){
        // Removed/unknown evaluator definitions retain their own read-only
        // historical view rather than losing records from the loaded page.
        let local=histories.get(r.evaluation_id);
        if(!local){
          const card=el('section',undefined,'rubric-card learning-evaluator-card');
          card.append(el('h4',r.title||'Historical evaluation','learning-subhead'),el('p','Historical evaluator','panel-subtitle'));
          section.insertBefore(card,more);
          local=historyFor(r.evaluation_id,card);registerCard(r.evaluation_id,r.title||'Historical evaluation',card);
        }
        local.empty.remove();local.count++;
        local.heading.textContent='Evaluation history ('+local.count+(data?.has_more?' loaded':'')+')';
        const line=el('div',undefined,'learning-operation');
        const trigger=button('View details',()=>showResult(r.id,line,trigger,true));
        trigger.setAttribute('aria-expanded','false');trigger.setAttribute('aria-controls','evaluation-result-'+r.id);
        line.append(el('strong',(r.title?r.title+' · ':'')+'#'+r.number+' · '+scoreLabel(r)+' · '+r.state),
          el('small',date(r.created_at)+(!r.current?' · historical':''),'panel-subtitle'),trigger);
        local.list.append(line);
        // Keep a selected result open across Validate/Publish and refresh.
        if(evaluationExpanded.get(row.id)===r.id){local.history.open=true;void showResult(r.id,line,trigger);}
      }
      for(const local of histories.values()){
        local.heading.textContent='Evaluation history ('+local.count+(data?.has_more?' loaded':'')+')';
        if(!local.count&&data)local.empty.textContent=data.has_more?'No results in the loaded history.':'No evaluation yet.';
      }
      more.hidden=!data?.has_more;syncCards();
    }
    // The existing history endpoint is paged per participant, not per
    // evaluator. One shared continuation distributes each page by evaluator ID.
    const more=button('Load older results (all evaluators)',async()=>{
      const nextOffset=offset+50;
      const older=await ev.api(ev.base+'/sessions/'+enc(row.id)+'/results?offset='+nextOffset);
      offset=nextOffset;page(older);
    });
    section.append(more);root.append(section);
    page(evaluationHistory);
  }
  async function openParticipant(sid,eid=null){
    detailId=sid||null;
    if(sid&&eid)evaluatorSelection.set(sid,eid);
    await loadDetail();renderPedagogy();
    if(detailId&&!$('learning-detail-panel').hidden&&!(learningView==='artifacts'&&artifactView==='collected')){
      const target=learningView==='evaluation'&&eid?$(evaluatorCardId(sid,eid)):null;
      (target||$('learning-detail-title')).scrollIntoView({block:'start',behavior:'smooth'});
    }
  }
  // Objective configuration is an assignment concern, distinct from scoring.
  // Mount its existing actions inside the matching evaluator without changing
  // revision checks, collection scope or the shared assignment editor.
  function renderProviderControls(card,row,provider,metrics,metricsOnly=false){
    const cfg=row.learning,desc=PROVIDERS[provider],configured=cfg?.configuration?.[provider];
    if(!desc||!configured)return;
    const block=el('div',undefined,'learning-evaluator-provider');
    block.append(el('small',(cfg.mode==='autonomous'?'Autonomous':'Instructor-led')+' · revision '+cfg.revision+(row.withdrawn?' · Withdrawn':cfg.locked?' · Locked':''),'panel-subtitle'));
    const observation=pedagogy?.providers[provider]?.participants.find(p=>p.session_id===row.id);
    if(observation)block.append(progression(observation,provider));
    else block.append(el('p',configured.mode==='selected'?configured.keys.length+' selected':configured.mode==='all'?'All objectives':'Not assigned','panel-subtitle'),el('p','Observation unavailable','panel-subtitle'));
    if(metricsOnly){
      // Definition consultation and historical runtime observations are different.
      // Keep the prior observation readable without duplicating the common actions.
      metrics.append(block);
      return;
    }
    const actions=el('div',undefined,'detail-actions learning-evaluator-actions'),details=el('div',undefined,'learning-evaluator-challenges');
    if(observation?.status==='collected')actions.append(challengeToggle('Show '+desc.unit,'Hide '+desc.unit,
      ()=>details,()=>api(sessionPath(row.id)+'/attempts/'+enc(observation.attempt_id)+'/progress'),row.display_name));
    if(!row.withdrawn)actions.append(collectButton(provider,row.id));
    const configure=evaluationButton('Configure '+desc.unit,async()=>{
      const gid=scope.group_id,lid=scope.lab_id,sid=row.id;
      await window.GHDEAssignmentDialog.open(cfg,desc.label+' — '+row.display_name,{user:true,allowAutonomous:row.state==='NEW'},async v=>{
        await api('/api/v1/groups/'+enc(gid)+'/learning-configurations','learning-configure',{lab_id:lid,targets:[{session_id:sid,revision:cfg.revision}],learning:v});
        try{await loadScope(true);feedback('Learning configuration updated. No Docker changes. Collect again for the current revision.');}
        catch(e){feedback('Configuration saved; refresh the dashboard. '+e.message);}
      });
    },!cfg.editable||!!row.withdrawn);
    actions.append(configure);
    if(!cfg.editable||row.withdrawn)block.append(el('p',row.withdrawn?'Historical assignment is read-only.':cfg.locked?'Autonomous configuration is locked after provisioning.':'Configuration not editable in this state.','panel-subtitle'));
    metrics.append(block);card.append(actions,details);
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
  // The list is independent of Action targets. One metadata page from the
  // selected group/lab, optionally filtered by the shared participant selector.
  function syncCollectedArtifacts(){
    const sid=detailId||null;
    if(!scope){
      collectedList=null;
      renderCollectedArtifacts();
      return;
    }
    if(collectedList?.scope!==scope||collectedList.sid!==sid)void loadCollectedArtifacts(1);
    else renderCollectedArtifacts();
  }
  async function loadCollectedArtifacts(page=1){
    if(!scope){collectedList=null;renderCollectedArtifacts();return;}
    const state={scope,sid:detailId||null,loading:true,data:null,error:''};
    collectedList=state;renderCollectedArtifacts();
    const query='?page='+page+(state.sid?'&session_id='+enc(state.sid):'');
    try{
      const data=await api(scopedPath()+'/artifacts'+query);
      if(collectedList!==state||scope!==state.scope||(detailId||null)!==state.sid)return;
      state.data=data;
    }catch(e){if(collectedList!==state||scope!==state.scope||(detailId||null)!==state.sid)return;state.error=e.message;}
    finally{
      if(collectedList===state&&scope===state.scope&&(detailId||null)===state.sid){state.loading=false;renderCollectedArtifacts();}
    }
  }
  function renderCollectedArtifacts(){
    const root=$('learning-artifact-list'),status=$('learning-artifact-list-status');
    const state=collectedList,data=state?.data;
    root.replaceChildren();
    $('learning-artifact-show-all').hidden=!detailId;
    $('learning-artifact-list-count').textContent=data?data.total+' artifact'+(data.total===1?'':'s'):'—';
    $('learning-artifact-pagination').hidden=!data||data.pages<=1;
    $('learning-artifact-page').textContent=data?'Page '+data.page+' of '+data.pages:'';
    const owner=scope?.sessions.find(s=>s.id===detailId);
    const filter=owner?owner.display_name+' ('+owner.participant_id+')':'All participants';
    status.textContent=!scope?'Select a group and lab.':state?.loading?'Loading stored artifacts…':state?.error?'Unable to load artifacts: '+state.error+' — Refresh list to retry.':!data?'Select Collected artifacts to load stored files.':!data.total?filter+' · No stored artifacts.':filter+' · '+data.total+' stored artifact'+(data.total===1?'':'s')+' · Newest first';
    for(const a of data?.artifacts||[]){
      const sid=a.session_id;
      const filename=a.name+(a.kind==='directory'?'.zip':'');
      const line=el('div',undefined,'learning-artifact-row learning-artifact-list-row');
      const name=el('div');name.append(el('strong',filename),el('small',a.exercise_id+' · collection #'+a.attempt_number+' · '+(a.label||a.source)));
      const identity=el('div',undefined,'learning-artifact-owner');
      if(scope.sessions.some(s=>s.id===sid)){
        const link=button(a.display_name,()=>openParticipant(sid));link.className='learning-name';identity.append(link);
      }else identity.append(el('strong',a.display_name));
      identity.append(el('small',a.participant_id+(a.withdrawn?' · WITHDRAWN':'')));
      const meta=el('div');meta.append(el('small',bytes(a.size_bytes)),el('small',date(a.created_at)));
      const actions=el('div',undefined,'learning-artifact-actions');
      actions.append(button('Download',()=>saveDownload(sessionPath(sid)+'/artifacts/'+enc(a.id)+'/download',null,null,filename)));
      const remove=button('Delete',async()=>{
        if(!confirm('Permanently delete '+a.name+' for '+a.display_name+' ('+a.participant_id+')? Collection history will remain. Evidence pinned to an evaluation cannot be deleted.'))return;
        await api(sessionPath(sid)+'/artifacts/'+enc(a.id)+'/delete','learning-artifact-delete',{confirmed:true});
        await loadScope(true);feedback('Artifact deleted.');
      });
      remove.className='action-button learning-danger';actions.append(remove);
      line.append(name,identity,meta,actions);root.append(line);
    }
    controls();
  }
  function renderDetail(){
    const root=$('learning-detail');root.replaceChildren();
    const row=scope?.sessions.find(s=>s.id===detailId);
    $('learning-detail-state').textContent=row?row.state:'';
    if(!detail||!row){root.append(el('p','Select a participant in the shared context to inspect stored work.','panel-subtitle'));applyLearningView();return;}
    const sid=detailId;
    const progressDetail=el('div');progressDetail.dataset.learningDetailView='progress';
    renderCompositeDetail(progressDetail,row);
    if(!progressDetail.children.length)progressDetail.append(el('p','No composite progress available for this participant.','panel-subtitle'));
    root.append(progressDetail);
    const evaluationDetail=el('div');evaluationDetail.dataset.learningDetailView='evaluation';
    renderGradeDetail(evaluationDetail,row);
    const requests=detail.review_requests||[];
    renderEvaluationHistory(evaluationDetail,row,requests);
    const reviewHistory=el('details',undefined,'learning-artifacts-collapse');
    reviewHistory.append(el('summary','Evaluation request history ('+requests.length+')','learning-subhead'));
    for(const req of requests)reviewHistory.append(reviewCard(req,false));
    evaluationDetail.append(reviewHistory);root.append(evaluationDetail);
    const workspaceSection=el('details',undefined,'learning-artifacts-collapse learning-workspace-collapse');
    workspaceSection.open=workspaceExpanded.get(sid)===true;
    workspaceSection.addEventListener('toggle',()=>workspaceExpanded.set(sid,workspaceSection.open));
    workspaceSection.dataset.learningDetailView='artifacts';workspaceSection.dataset.learningDetailArtifact='workspace';
    root.append(workspaceSection);
    const snapshot=detail.workspace;
    workspaceSection.append(el('summary','Workspace files — latest capture','learning-subhead'));
    if(!snapshot||snapshot.status==='not_collected'){
      workspaceSection.append(el('p','No workspace capture yet. Select this participant and click Collect workspace.','panel-subtitle'));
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
          listing.open=false;
          listing.append(el('summary',info.file_count>info.files.length?'Files (first '+info.files.length+' of '+info.file_count+')':'Files ('+info.file_count+')'));
          for(const filename of info.files)listing.append(el('div',filename,'learning-result-line'));
          latest.append(listing);
        }
      }
      workspaceSection.append(latest);
      if(['ready','empty'].includes(snapshot.status))workspaceSection.append(button('Download latest workspace ZIP',()=>saveDownload(base+'/workspaces/export','learning-workspace-export',
        {group_id:scope.group_id,lab_id:scope.lab_id,session_ids:[sid]},'workspace-'+row.participant_id+'.zip')));
    }
    const attemptSection=el('details',undefined,'learning-artifacts-collapse learning-attempts-collapse');
    attemptSection.open=attemptExpanded.get(sid)===true;
    attemptSection.append(el('summary','Collection history ('+detail.attempts.length+')','learning-subhead'));
    attemptSection.addEventListener('toggle',()=>attemptExpanded.set(sid,attemptSection.open));
    attemptSection.dataset.learningDetailView='artifacts';attemptSection.dataset.learningDetailArtifact='collected';
    root.append(attemptSection);
    if(!detail.attempts.length)attemptSection.append(el('p','No collection records yet.','panel-subtitle'));
    for(const a of [...detail.attempts].sort((a,b)=>b.created_at.localeCompare(a.created_at)||b.number-a.number)){
      const line=el('div',undefined,'learning-operation'),summary=el('div',a.exercise_id+' · #'+a.number+' · '+date(a.created_at));
      const output=el('div'),sid=detailId;
      const inspect=button('View collection results',async()=>{
        const d=await api(sessionPath(sid)+'/attempts/'+enc(a.id));output.replaceChildren();
        const events=d.events.filter(e=>e.event_type==='collection.result');
        if(!events.length)output.append(el('p','No automatic collection recorded.','panel-subtitle'));
        for(const e of events){const p=e.payload;const r=el('div',undefined,'learning-result-line');r.append(chip(p.status),document.createTextNode(' '+p.collector_id+' · '+date(e.created_at)+' · '+p.artifact_ids.length+' artifact(s)'+(p.error?' · '+p.error:'')));output.append(r);}
        for(const e of d.events.filter(e=>e.event_type==='artifact.deleted')){
          output.append(el('p','Artifact deleted: '+e.payload.name+' · '+date(e.created_at),'panel-subtitle'));
        }
        for(const a of d.assessments||[]){
          output.append(el('p','Manual assessment: '+a.score+' / '+a.max_score+' · '+date(a.created_at)+(a.feedback?' · '+a.feedback:'')));
        }
        if(events.some(e=>e.payload.type==='progress'&&e.payload.status==='collected'&&e.payload.artifact_ids.some(id=>d.artifacts.some(a=>a.id===id)))){
          const box=el('div');
          output.append(challengeToggle('Show stored progress','Hide stored progress',()=>box,
            ()=>api(sessionPath(sid)+'/attempts/'+enc(a.id)+'/progress'),row.display_name),box);
        }
      });
      line.append(summary,inspect,output);attemptSection.append(line);
    }
    const correctionSection=el('details',undefined,'learning-artifacts-collapse learning-corrections-collapse');
    correctionSection.open=correctionExpanded.get(sid)===true;
    correctionSection.append(el('summary','Correction release history ('+detail.corrections.length+')','learning-subhead'));
    correctionSection.addEventListener('toggle',()=>correctionExpanded.set(sid,correctionSection.open));
    correctionSection.dataset.learningDetailView='artifacts';correctionSection.dataset.learningDetailArtifact='exchange';
    root.append(correctionSection);
    if(!detail.corrections.length)correctionSection.append(el('p','No releases recorded.','panel-subtitle'));
    for(const c of detail.corrections){
      const line=el('div',undefined,'learning-result-line');
      line.append(chip(c.status),document.createTextNode(' '+date(c.created_at)+' · '+c.released_by+' · '+c.files.map(f=>f.name+' ('+f.status+')').join(', ')+(c.error?' · '+c.error:'')));correctionSection.append(line);
    }
    const deliveries=detail.deliveries||[];
    const deliverySection=el('details',undefined,'learning-artifacts-collapse learning-deliveries-collapse');
    deliverySection.open=deliveryExpanded.get(sid)===true;
    deliverySection.append(el('summary','Document delivery history ('+deliveries.length+')','learning-subhead'));
    deliverySection.addEventListener('toggle',()=>deliveryExpanded.set(sid,deliverySection.open));
    deliverySection.dataset.learningDetailView='artifacts';deliverySection.dataset.learningDetailArtifact='exchange';
    root.append(deliverySection);
    if(!deliveries.length)deliverySection.append(el('p','No document deliveries recorded.','panel-subtitle'));
    for(const d of deliveries){
      const line=el('div',undefined,'learning-result-line');
      line.append(chip(d.status),document.createTextNode(' '+date(d.created_at)+' · '+d.files.map(f=>f.name+' ('+bytes(f.size_bytes)+')').join(', ')+(d.error?' · '+d.error:'')));
      line.append(el('div',d.target_path,'panel-subtitle'));deliverySection.append(line);
    }
    applyLearningView();controls();
  }
  const reviewPath=ev.base+'/requests';
  const reviewStates={pending:'Pending',reviewing:'In review',completed:'Completed',cancelled:'Cancelled'};
  async function requestAction(req,action,data={}){
    await ev.api(reviewPath+'/'+enc(req.session_id)+'/'+enc(req.id)+'/'+action,'evaluation-request-'+action,data);
    await loadReviewRequests();
    if(detailId===req.session_id)await loadDetail();
  }
  async function openRequest(req,viewOnly=false){
    // Navigate to the existing participant and evaluator before opening the rubric.
    const groupSelect=$('learning-group'),labSelect=$('learning-lab');
    if(groupSelect.value!==req.group_id){
      groupSelect.value=req.group_id;
      if(groupSelect.value!==req.group_id){await loadGroups();groupSelect.value=req.group_id;}
      await loadLabs();
    }
    if(labSelect.value!==req.lab_id){labSelect.value=req.lab_id;await loadScope();}
    if(!scope?.sessions.some(s=>s.id===req.session_id))throw Error('Participant is no longer available.');
    detailId=req.session_id;evaluatorSelection.set(req.session_id,req.evaluation_id);navigateLearning('evaluation');await loadDetail();
    if(viewOnly){scrollToReview(req);return;}
    await requestAction(req,'review');
    scrollToReview(req);
    await ev.openManual(req.session_id,req.display_name,async result=>{
      detailId=req.session_id;evaluatorSelection.set(req.session_id,req.evaluation_id);evaluationExpanded.set(req.session_id,result.id);
      await loadScope(true);
      feedback('Manual draft saved. Publish the result, then complete the review request.');
      scrollToReview(req);
    },req.evaluation_id,req);
  }
  function reviewCard(req,actions=true,attached=false,closedLink=false){
    const card=el('div',undefined,'rubric-card learning-review-card'),head=el('div',undefined,'panel-heading');
    if(attached){card.id=reviewAnchorId(req);card.className+=' learning-review-attached';}
    head.append(el('strong',attached?'Evaluation request':req.display_name+' · '+req.title),chip(reviewStates[req.status]||req.status));card.append(head);
    card.append(el('p',(attached?'Requested: ':req.group_id+' · '+req.lab_id+' · ')+date(req.created_at),'panel-subtitle'));
    card.append(el('p',req.criteria.map(c=>c.title).join(' · ')));
    if(req.comment)card.append(el('p',req.comment,'learning-review-comment'));
    const controls=el('div',undefined,'detail-actions');
    if(req.artifact_id){
      const link=el('a','Download submitted workspace','action-button');
      link.href=sessionPath(req.session_id)+'/artifacts/'+enc(req.artifact_id)+'/download';controls.append(link);
    }
    if(req.published_version!=null)card.append(el('p','Published evaluation #'+req.published_version,'panel-subtitle'));
    if(req.resolution)card.append(el('p',req.resolution,'learning-review-comment'));
    if(actions&&['pending','reviewing'].includes(req.status)){
      if(!req.current)card.append(el('p','Rubric, assignment or session changed. Cancel and ask for a new request.','diag-error'));
      if(attached&&req.current)card.append(el('p',req.can_complete?
        'A new published result covers the requested criteria. You can complete this request.':
        'Publish a new result assessing all requested criteria to complete this request.','panel-subtitle'));
      if(!attached)controls.append(evaluationButton('Open evaluation',()=>openRequest(req),!req.current));
      const error=el('p',undefined,'diag-error');error.setAttribute('role','alert');
      async function finish(action,data,message){
        error.textContent='';
        try{
          await requestAction(req,action,data);
          if(attached){
            const target=$(evaluatorActionsId(req.session_id,req.evaluation_id));
            const notice=el('span',message,'panel-subtitle');notice.setAttribute('role','status');
            target?.append(notice);scrollToReview(req);
          }
        }catch(e){if(!attached)throw e;error.textContent=e.message+' — Refresh the dashboard to reconcile this request.';}
      }
      controls.append(evaluationButton('Complete request',async()=>{
          if(!confirm('Close this request against published evaluation #'+req.published_version+'?'))return;
          await finish('complete',{},'Evaluation request completed.');
        },!req.current||!req.can_complete),
        evaluationButton('Cancel request',async()=>{
          const reason=prompt('Reason shown to the participant:');if(!reason?.trim())return;
          await finish('cancel',{reason:reason.trim()},'Evaluation request cancelled.');
        }));
      if(attached)card.append(error);
    }
    if(closedLink)controls.append(evaluationButton('View evaluation',()=>openRequest(req,true)));
    card.append(controls);return card;
  }
  let reviewGeneration=0;
  async function loadReviewRequests(){
    const generation=++reviewGeneration;
    const root=$('learning-review-list'),history=$('learning-review-history'),error=$('learning-review-error');
    try{
      const data=await ev.api(reviewPath);if(generation!==reviewGeneration)return;root.replaceChildren();history.replaceChildren();error.textContent='';
      window.GHDEReviewBadge?.badge($('learning-review-count'),data.pending);
      window.GHDEReviewBadge?.badge($('evaluation-requests-unread'),data.pending);
      window.GHDEReviewBadge?.badge($('learning-nav-request-count'),data.pending);
      const active=data.requests.filter(r=>['pending','reviewing'].includes(r.status));
      const closed=data.requests.filter(r=>!['pending','reviewing'].includes(r.status));
      if(!active.length)root.append(el('p','No pending evaluation requests.','panel-subtitle'));
      for(const req of active)root.append(reviewCard(req));
      if(data.pending>active.length)root.append(el('p','Showing the first '+active.length+' of '+data.pending+' open requests.','panel-subtitle'));
      for(const req of closed)history.append(reviewCard(req,false,false,true));
      if(!closed.length)history.append(el('p','No closed requests in the loaded list.','panel-subtitle'));
    }catch(e){if(generation!==reviewGeneration)return;root.replaceChildren();history.replaceChildren();error.textContent=e.message;}
  }
  async function loadDetail(){
    detail=detailId?await api(sessionPath(detailId)):null;
    evaluationHistory=detailId?await ev.api(ev.base+'/sessions/'+enc(detailId)+'/results').catch(()=>null):null;
    renderSessions();renderDetail();
  }
  async function loadScope(preserve=false){
    const gid=$('learning-group').value,lid=$('learning-lab').value;
    if(!preserve){$('learning-archive-file').value='';selected.clear();files.clear();evaluationExpanded.clear();evaluationHistoryOpen.clear();evaluatorSelection.clear();detailId=null;detail=null;$('learning-documents').value='';renderDocuments();}
    const old=$('learning-exercise').value;
    scope=null;corrections=[];pedagogy=null;evaluation=null;evaluationHistory=null;composite=null;grades=null;renderComposite();renderGrades();showEvaluation();renderPedagogy();clearProgress();metrics();renderSessions();renderExercises(old);renderCorrections();renderDetail();
    await loadReviewRequests();
    if(!gid||!lid)return;
    scope=await api(base+'/groups/'+enc(gid)+'/labs/'+enc(lid));
    selected=new Set([...selected].filter(id=>scope.sessions.some(s=>s.id===id)));
    if(!scope.sessions.some(s=>s.id===detailId)){detailId=null;detail=null;}
    metrics();renderSessions();renderExercises(old);
    try{
      const data=await api(scopedPath()+'/corrections');corrections=data.files;
      files=new Set([...files].filter(n=>corrections.some(f=>f.name===n)));renderCorrections();
    }catch(e){files.clear();renderCorrections(e.message);}
    await loadPedagogy();
    await loadEvaluation();
    await loadComposite();
    await loadGrades();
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
      summary.append(chip(op.result?.status||op.state),document.createTextNode(' '+({LEARNING_EVALUATE:'Evaluate',LEARNING_COLLECT:'Run collection',LEARNING_WORKSPACE_COLLECT:'Collect workspace',LEARNING_RELEASE:'Release corrections',LEARNING_SEND_DOCUMENTS:'Send documents'}[op.kind]||op.kind)+' · '+op.target+' · '+date(op.created_at)));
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
      feedback('Operation '+(op.result?.status||op.state)+(op.error?': '+op.error:'. See Artifacts → Operations.'));
    }catch(e){activeOperation=null;feedback(e.message+' — Refresh operations to reconcile the result.');}
    finally{if(!activeOperation)busy=false;controls();}
  }
  for(const node of document.querySelectorAll('[data-learning-nav]'))node.addEventListener('click',event=>{
    if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||event.button!==0)return;
    event.preventDefault();navigateLearning(node.dataset.learningNav);
  });
  window.addEventListener('ghde-activities-changed',()=>{if(scope)void run(async()=>{await loadEvaluation();renderDetail();});});
  window.addEventListener('hashchange',()=>{const next=pageFromHash();if(next===learningView)return;learningView=next;applyLearningView();window.scrollTo?.({top:0,behavior:'auto'});});
  for(const node of document.querySelectorAll('[data-learning-artifact-tab]'))node.addEventListener('click',()=>{
    artifactView=node.dataset.learningArtifactTab;applyLearningView();
  });
  for(const node of document.querySelectorAll('[data-learning-jump]'))node.addEventListener('click',()=>{
    if(node.dataset.learningJump==='collected'){artifactView='collected';navigateLearning('artifacts');}
    else navigateLearning('evaluation');
  });
  for(const node of document.querySelectorAll('[data-learning-request-filter]'))node.addEventListener('click',()=>{
    requestFilter=node.dataset.learningRequestFilter;applyLearningView();
  });
  $('learning-participant').addEventListener('change',()=>run(()=>openParticipant($('learning-participant').value)));
  $('learning-detail-back').addEventListener('click',()=>run(()=>openParticipant(null)));
  $('learning-artifact-show-all').addEventListener('click',()=>run(()=>openParticipant(null)));
  $('learning-artifact-refresh').addEventListener('click',()=>run(()=>loadCollectedArtifacts(collectedList?.data?.page||1)));
  $('learning-artifact-prev').addEventListener('click',()=>run(()=>loadCollectedArtifacts(Math.max(1,(collectedList?.data?.page||1)-1))));
  $('learning-artifact-next').addEventListener('click',()=>run(()=>loadCollectedArtifacts((collectedList?.data?.page||1)+1)));
  $('learning-target-current').addEventListener('click',()=>{
    if(loading||busy||!scope?.sessions.some(s=>s.id===detailId&&!s.withdrawn))return;
    selected=new Set([detailId]);renderSessions();
  });
  applyLearningView();
  $('learning-evaluator-choice').addEventListener('change',()=>run(async()=>{
    const chosen=evaluation?.evaluations?.find(v=>v.evaluation_id===$('learning-evaluator-choice').value);
    if(chosen){evaluation={...chosen,evaluations:evaluation.evaluations};showEvaluation();renderDetail();}
  }));
  $('learning-evaluate').addEventListener('click',()=>run(()=>evaluateTargets([...selected])));
  $('learning-exercise').addEventListener('change',()=>run(loadProgress));
  $('learning-progress-export').addEventListener('click',()=>run(()=>saveDownload(base+'/progress/export','learning-progress-export',{...payload(),exercise_id:progress.exercise_id,manifest_sha256:progress.manifest_sha256},'ghde-progress.json')));
  $('learning-group').addEventListener('change',()=>run(()=>loadLabs()));
  $('learning-lab').addEventListener('change',()=>run(()=>loadScope()));
  $('learning-refresh').addEventListener('click',()=>run(async()=>{feedback('');await loadGroups();await refreshOperations();}));
  $('learning-review-refresh').addEventListener('click',()=>run(loadReviewRequests));
  $('learning-ops-refresh').addEventListener('click',()=>run(refreshOperations));
  $('learning-all').addEventListener('click',()=>{selected=new Set(scope.sessions.filter(s=>!s.withdrawn).map(s=>s.id));renderSessions();});
  $('learning-none').addEventListener('click',()=>{selected.clear();renderSessions();});
  $('learning-workspace-collect').addEventListener('click',()=>run(async()=>{
    if(!confirm('Collect the workspace and read-only resources for '+targetNames()+'?'))return;
    await submit('learning-workspace-collect',base+'/workspaces/collect',payload());
  }));
  $('learning-workspace-export').addEventListener('click',()=>run(()=>saveDownload(base+'/workspaces/export','learning-workspace-export',payload(),'ghde-workspaces.zip')));
  $('learning-collect').addEventListener('click',()=>run(async()=>{
    const exercise=$('learning-exercise').value;
    if(!confirm('Collect '+exercise+' for '+targetNames()+'? A new collection record will be created for each eligible session.'))return;
    await submit('learning-collect',base+'/collect',{...payload(),exercise_id:exercise,manifest_sha256:scope.manifest_sha256});
  }));
  $('learning-export').addEventListener('click',()=>run(()=>saveDownload(base+'/export','learning-export',payload(),'ghde-learning-artifacts.zip')));
  // The archive endpoints are separate from latest-workspace exports.
  async function archiveAction(fn){
    const status=$('learning-archive-status');
    status.textContent='Working…';
    try{await fn();status.textContent='Completed.';}
    catch(e){status.textContent=e.message;throw e;}
  }
  for(const name of archiveCategories)$('learning-archive-content-'+name).addEventListener('change',()=>{controls();});
  $('learning-pedagogical-archive-export').addEventListener('click',()=>run(()=>archiveAction(()=>saveDownload(
    base+'/archive/pedagogical/export','learning-pedagogical-archive-export',{...payload(),contents:archiveContents()},'ghde-pedagogical-archive.zip'))));
  $('learning-archive-export').addEventListener('click',()=>run(()=>archiveAction(()=>saveDownload(base+'/archive/export','learning-archive-export',payload(),'ghde-learning-archive.zip'))));
  $('learning-evaluation-history-export').addEventListener('click',()=>run(()=>archiveAction(()=>saveDownload(base+'/archive/evaluations/export','learning-evaluation-history-export',payload(),'ghde-evaluation-history.json'))));
  $('learning-archive-file').addEventListener('change',()=>{$('learning-archive-status').textContent='';controls();});
  $('learning-archive-import').addEventListener('click',()=>run(async()=>{
    const file=$('learning-archive-file').files[0];
    if(!file||!scope)return;
    if(!confirm('Import trusted archive '+file.name+' into '+scope.group_id+' / '+scope.lab_id+'? Existing records will not be overwritten.'))return;
    await archiveAction(async()=>{
      const r=await fetch(scopedPath()+'/archive/import',{method:'POST',credentials:'same-origin',cache:'no-store',
        headers:{'X-GHDE-Action':'learning-archive-import','Content-Type':'application/zip'},body:file});
      if(!r.ok){let msg='HTTP '+r.status;try{const j=await r.json();if(typeof j.detail==='string')msg=j.detail;}catch(_){}throw Error(msg);}
      const result=await r.json();$('learning-archive-file').value='';
      const count=Object.values(result.inserted||{}).reduce((a,b)=>a+b,0);
      await loadScope(true);
      feedback('Archive imported: '+count+' new records across '+result.sessions+' session(s).');
    });
  }));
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
  window.setInterval?.(()=>{if(!loading&&!busy&&document.visibilityState!=='hidden'&&!$('learning-review-requests').contains(document.activeElement)&&!document.querySelector('dialog[open]'))void loadReviewRequests();},10000);
})();
