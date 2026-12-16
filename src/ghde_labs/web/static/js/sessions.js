(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const base = '/api/v1/sessions';
  const el = (tag, text, cls) => {const e=document.createElement(tag); if(text!==undefined)e.textContent=text; if(cls)e.className=cls; return e;};
  let rows=[], groups=[], selected=null, active=null, logId=null, busy=false, loading=false, timer=null;
  async function api(url, method='GET', action, data) {
    const opts={method,cache:'no-store',headers:{}};
    if(action){opts.headers['X-GHDE-Action']=action;opts.headers['Content-Type']='application/json';opts.body=JSON.stringify(data||{});}
    const r=await fetch(url,opts);const result=await r.json();if(!r.ok)throw Error(typeof result.detail==='string'?result.detail:`HTTP ${r.status}`);return result;
  }
  const path=id=>base+'/'+encodeURIComponent(id);
  function feedback(s){$('session-feedback').textContent=s;}
  async function run(fn){if(loading)return;loading=true;try{await fn();}catch(e){feedback(e.message);}finally{loading=false;renderActions();}}
  function option(select,value,label){const o=el('option',label);o.value=value;select.append(o);}
  function button(label,fn,disabled=false){const b=el('button',label,'action-button');b.disabled=disabled;b.addEventListener('click',()=>run(fn));return b;}
  function renderFilters(){const g=$('session-group'),s=$('session-state'),oldg=g.value,olds=s.value;g.replaceChildren();s.replaceChildren();option(g,'','All groups');for(const group of groups)option(g,group.id,`${group.name} (${group.id})`);option(s,'','All states');for(const state of [...new Set(rows.map(r=>r.state))].sort())option(s,state,state);g.value=groups.some(x=>x.id===oldg)?oldg:'';s.value=[...s.options].some(x=>x.value===olds)?olds:'';}
  function visible(){const q=$('session-search').value.toLowerCase(),g=$('session-group').value,s=$('session-state').value;return rows.filter(r=>(!g||r.group_id===g)&&(!s||r.state===s)&&[r.id,r.group_id,r.participant_id,r.lab_id].join(' ').toLowerCase().includes(q));}
  function groupNew(){return rows.filter(r=>r.group_id===$('session-group').value&&r.state==='NEW');}
  function renderList(){const list=$('session-list'),scroll=list.scrollTop,filtered=visible();list.replaceChildren();$('session-count').textContent=`${filtered.length}/${rows.length}`;for(const r of filtered){const b=el('button',undefined,'session-item');b.setAttribute('aria-pressed',String(r.id===selected));b.append(el('strong',r.participant_id),el('small',`${r.lab_id} · ${r.group_id}`),el('span',r.state));b.addEventListener('click',()=>{selected=r.id;$('session-live').replaceChildren();renderList();renderDetail();});list.append(b);}if(!filtered.length)list.append(el('p','No matching sessions.','panel-subtitle'));list.scrollTop=scroll;renderActions();}
  function renderDetail(){const r=rows.find(x=>x.id===selected),d=$('session-detail');d.replaceChildren();if(!r){d.append(el('p','Select a session.','panel-subtitle'));renderActions();return;}const info=el('div',undefined,'session-info');for(const [k,v] of [['Participant',r.participant_id],['Group',r.group_id],['Lab',`${r.lab_id} · ${r.lab_version}`],['Session ID',r.id],['Persisted state',r.state],['Project',r.project||'Not tracked'],['Last error',r.last_error||'None']]){const p=el('p');p.append(el('strong',k+': '),document.createTextNode(v));info.append(p);}d.append(info);renderActions();}
  function renderActions(){const r=rows.find(x=>x.id===selected),actions=$('session-actions');actions.replaceChildren();$('session-inspect').disabled=!r||busy||loading;for(const a of r?.allowed_actions||[]){const labels={provision:'Provision',start:r.state==='RUNNING'?'Start / recover':'Start',stop:'Stop',reset:'Reset',reprovision:'Recreate environment',destroy:'Destroy'};actions.append(button(labels[a],()=>execute(r,a),busy||loading));}const count=groupNew().length;$('session-group-provision').disabled=!count||count>100||busy||loading;$('session-group-note').textContent=$('session-group').value?`${count} NEW session(s) in entire selected group (ignores search/state filters).`:'Select a group to provision its new assignments.';}
  async function refresh(){const [r,g]=await Promise.all([api(base),api('/api/v1/groups')]);rows=r.sessions;groups=g.groups;renderFilters();if(selected&&!rows.some(x=>x.id===selected))selected=null;renderList();renderDetail();}
  // Read-only presentation of the diagnostic API snapshot. No Docker logic here.
  function statusChip(value, kind){
    const chip=el('span',value,'diag-status '+kind);
    chip.prepend(el('span',undefined,'diag-dot'));return chip;
  }
  function stateKind(state){return state==='running'?'good':['dead','exited','restarting'].includes(state)?'bad':'neutral';}
  function healthKind(health){return health==='healthy'?'good':health==='unhealthy'?'bad':health==='starting'?'warn':'neutral';}
  function percent(value){
    if(typeof value!=='string'||!/^\s*\d+(?:\.\d+)?%\s*$/.test(value))return null;
    const n=Number.parseFloat(value);return Number.isFinite(n)?n:null;
  }
  function metric(label,value,detail,percentValue=null,max=100,kind='cpu'){
    const card=el('div',undefined,'diag-metric');
    card.append(el('span',label,'diag-label'),el('strong',value,'diag-value'));
    if(percentValue!==null){const meter=el('progress',undefined,'diag-meter '+kind);meter.max=max;meter.value=Math.min(percentValue,max);meter.setAttribute('aria-label',`${label}: ${percentValue}% (scale ${max}%)`);card.append(meter);}
    card.append(el('small',detail,'diag-muted'));return card;
  }
  function renderDiagnostics(d,output){
    output.replaceChildren();
    const heading=el('div',undefined,'diag-toolbar');
    heading.append(el('span','Resource snapshot','diag-kicker'),el('span','Received '+new Date().toLocaleTimeString(),'diag-muted'));
    const badges=output.closest('.diag-container')?.querySelector('.diag-identity .diag-status-row');
    if(badges)badges.replaceChildren(statusChip(d.state||'unknown',stateKind(d.state)),statusChip(d.health||'health not configured',healthKind(d.health)));
    output.append(heading);
    const metrics=el('div',undefined,'diag-metrics');
    const cpu=percent(d.stats?.CPUPerc),mem=percent(d.stats?.MemPerc);
    const cpuMax=cpu===null?100:Math.max(100,Math.ceil(cpu/100)*100);
    metrics.append(metric('CPU',cpu===null?'—':d.stats.CPUPerc,cpu===null?'Unavailable':`100% = one CPU core · scale ${cpuMax}%`,cpu,cpuMax),
      metric('Memory',mem===null?'—':d.stats.MemPerc,d.stats?.MemUsage||'Unavailable',mem,100,'memory'),
      metric('Processes / PIDs',String(d.stats?.PIDs??'—'),'Current Docker PIDs count'));
    output.append(metrics);
    if(!d.stats)output.append(el('p',d.stats_error||'Resource statistics unavailable (container may not be running).','diag-muted'));
    const facts=el('div',undefined,'diag-facts');
    facts.append(el('span',`Exit code: ${d.exit_code??'unknown'}`),el('span',`OOM killed: ${d.oom_killed===true?'yes':d.oom_killed===false?'no':'unknown'}`,d.oom_killed===true?'diag-error':''));output.append(facts);
    const checks=Array.isArray(d.healthchecks)?d.healthchecks:[];
    const health=el('section',undefined,'diag-health');
    const healthHead=el('div',undefined,'diag-toolbar');healthHead.append(el('h4','Healthchecks'),el('span',checks.length?`${checks.filter(h=>h.ExitCode===0).length}/${checks.length} passed`:'No samples','diag-muted'));health.append(healthHead);
    if(checks.length){
      const timeline=el('div',undefined,'diag-timeline');
      for(const h of checks){
        const check=el('details',undefined,'diag-check');const passed=h.ExitCode===0;
        const summary=el('summary',undefined,'diag-check-summary '+(passed?'good':'bad'));
        const when=new Date(h.Start),time=h.Start&&!Number.isNaN(when.getTime())?when.toLocaleTimeString():'Unknown time';
        summary.append(el('span',passed?'✓':'×','diag-check-icon'),el('span',time,'diag-check-time'),el('small',`Exit ${h.ExitCode??'?'}`));
        summary.title=`${h.Start||'Unknown time'} · Exit ${h.ExitCode??'?'}`;
        check.append(summary,el('pre',h.Output||'No output','detail-pre diag-check-output'));timeline.append(check);
      }health.append(timeline,el('p','Last recorded checks · oldest to newest · select a check to see its output.','diag-muted'));
    }else health.append(el('p','No healthcheck results available.','diag-muted'));
    output.append(health);
    const logs=el('details',undefined,'diag-logs');logs.append(el('summary','Container logs · last 100 lines (bounded)'),el('pre',d.logs_error||d.logs||'No output','detail-pre'));output.append(logs);
  }
  async function showDiagnostics(id, service, output, refreshButton){
    if(refreshButton.disabled)return false;
    refreshButton.disabled=true;output.setAttribute('aria-busy','true');
    output.replaceChildren(el('p','Loading diagnostics…','diag-muted'));
    try {
      const d=await api(path(id)+'/diagnostics/'+encodeURIComponent(service));
      if(id!==selected||!output.isConnected)return false;
      renderDiagnostics(d,output);return true;
    } catch(e){output.replaceChildren(el('p',e.message,'diag-error'));return false;}
    finally{refreshButton.disabled=false;output.removeAttribute('aria-busy');}
  }
  function diagnosticControls(id, service, output, index){
    const controls=el('div',undefined,'diag-toolbar');
    const toggle=el('button','▸ Show diagnostics','action-button');
    const refresh=el('button','Refresh diagnostics','action-button');
    toggle.type=refresh.type='button';
    output.id=`diag-output-${index}`;
    toggle.setAttribute('aria-controls',output.id);
    toggle.setAttribute('aria-expanded','false');
    refresh.hidden=true;
    let loaded=false;
    async function load(){if(refresh.disabled)return;loaded=await showDiagnostics(id,service,output,refresh);}
    toggle.addEventListener('click',()=>{
      const open=output.hidden;
      output.hidden=!open;refresh.hidden=!open;
      toggle.textContent=open?'▾ Hide diagnostics':'▸ Show diagnostics';
      toggle.setAttribute('aria-expanded',String(open));
      if(open&&!loaded&&!refresh.disabled)void load();
    });
    refresh.addEventListener('click',()=>{if(!output.hidden)void load();});
    controls.append(toggle,refresh);return controls;
  }
  async function accessSheet(id){
    const d=await api(path(id)+'/access-sheet'); if(id!==selected)return;
    const blob=new Blob([JSON.stringify(d,null,2)+'\n'],{type:'application/json'});
    const url=URL.createObjectURL(blob),a=el('a');a.href=url;a.download='ghde-local-access-'+id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  async function inspect(){
    const id=selected;if(!id)return;const data=await api(path(id)+'/inspect');if(id!==selected)return;
    const live=$('session-live');live.replaceChildren();const block=el('div',undefined,'session-live-block');
    block.append(el('h3','Live observation'),el('p',data.observed?'Observed just now.':'No tracked runtime resources.','panel-subtitle'));
    if(data.configuration_matches===false)block.append(el('p',data.configuration_error||'Compose configuration differs from the deployed session. Recreate the environment to apply the current lab definition.','diag-error'));
    if(data.observed){const o=data.observed;for(const [index,c] of (o.containers||[]).entries()){
      const section=el('section',undefined,'diag-container'),out=el('div',undefined,'diag-output');out.hidden=true;
      const header=el('div',undefined,'diag-container-header'),identity=el('div',undefined,'diag-identity'),badges=el('div',undefined,'diag-status-row');
      badges.append(statusChip(c.state||'unknown',stateKind(c.state)),statusChip(c.health||'health not configured',healthKind(c.health)));
      identity.append(el('h4',c.service),badges);
      const controls=diagnosticControls(id,c.service,out,index);
      header.append(identity,controls);section.append(header,out);block.append(section);
    }block.append(el('p',`Networks: ${(o.networks||[]).map(n=>n.name).join(', ')||'none'}`),el('p',`Volumes: ${(o.volumes||[]).join(', ')||'none'}`));}
    for(const a of data.access||[]){let url;try{url=new URL(a.url);}catch{continue;}if(url.protocol!=='http:'||url.hostname!=='127.0.0.1'||!url.port||url.username||url.password)continue;const link=el('a',`${a.service} · ${a.container_port} → ${url.href}`,'session-access-link');link.href=url.href;link.target='_blank';link.rel='noopener noreferrer';block.append(link);}
    if(data.access?.length)block.append(el('p','LOCAL ONLY — these links work on the Docker host. Do not send as participant invitations. Ports may change.','panel-subtitle'),button('Export local access JSON',()=>accessSheet(id)));
    live.append(block);
  }
  async function execute(r,a){const destructive=['reset','destroy','reprovision'].includes(a);const data={};if(destructive){const impact=a==='reprovision'?'Recreate the environment from the current lab definition. All participant lab data will be permanently deleted.':'Permanently delete environment data';const answer=prompt(`${a.toUpperCase()}: ${impact} for ${r.participant_id}. Type the session ID to confirm:\n${r.id}`);if(answer!==r.id){feedback('Cancelled.');return;}data.confirm_session_id=answer;}else if(!confirm(`${a.toUpperCase()} ${r.participant_id} / ${r.lab_id}?`))return;const op=await api(path(r.id)+'/actions/'+a,'POST','session-'+a,data);await track(op);}
  async function provisionGroup(){const group=$('session-group').value,ids=groupNew().map(r=>r.id);if(!group||!ids.length)return;if(!confirm(`Provision ${ids.length} NEW session(s) in ${group}? Sequential; stops on first error. Check available memory before continuing.`))return;const op=await api('/api/v1/groups/'+encodeURIComponent(group)+'/provision','POST','group-provision',{confirm_group_id:group,session_ids:ids});await track(op);}
  async function track(op){active=op.id;logId=op.id;busy=true;$('session-live').replaceChildren();feedback(`Operation accepted: ${op.kind}`);renderActions();await poll();}
  async function showLogs(id){logId=id;const result=await api('/api/v1/operations/'+encodeURIComponent(id)+'/logs');if(logId!==id)return;const out=$('session-logs');out.hidden=false;out.textContent=result.logs||'No logs yet.';}
  async function operations(){const data=await api('/api/v1/operations');const list=$('session-operations');list.replaceChildren();busy=data.operations.some(o=>['RUNNING','PENDING'].includes(o.state));const current=data.operations.find(o=>o.id===active);for(const o of data.operations.filter(o=>o.kind.startsWith('SESSION_')||o.kind==='GROUP_PROVISION')){const b=button(`${o.kind} · ${o.state} · ${o.target}`,()=>showLogs(o.id));b.classList.add('session-item');list.append(b);}if(!list.children.length)list.append(el('p','No session operations in this process.','panel-subtitle'));if(logId&&data.operations.some(o=>o.id===logId))await showLogs(logId);if(current&&!['RUNNING','PENDING'].includes(current.state)){active=null;feedback(`${current.kind}: ${current.state}${current.error?' — '+current.error:''}`);await refresh();}renderActions();}
  async function poll(){clearTimeout(timer);try{await operations();}catch(e){feedback('Operation status unavailable: '+e.message);busy=true;renderActions();}finally{if(busy||active)timer=setTimeout(poll,1500);}}
  for(const id of ['session-group','session-state','session-search'])$(id).addEventListener(id==='session-search'?'input':'change',renderList);
  $('session-refresh').addEventListener('click',()=>run(async()=>{$('session-live').replaceChildren();await refresh();await poll();}));
  $('session-inspect').addEventListener('click',()=>run(inspect));$('session-group-provision').addEventListener('click',()=>run(provisionGroup));$('session-operations-refresh').addEventListener('click',()=>run(poll));
  run(async()=>{await refresh();await poll();});
})();
