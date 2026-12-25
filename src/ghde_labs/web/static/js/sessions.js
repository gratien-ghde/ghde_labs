(() => {
  'use strict';
  const ghdeError=message=>(typeof window !== 'undefined' ? window.GHDEI18n?.error(message) : undefined) ?? message;
  const ghdeStatus=value=>(typeof window !== 'undefined' ? window.GHDEI18n?.status(value) : undefined) ?? value;
  const ghdeT=(key, fallback, values=[])=>(typeof window !== 'undefined' ? window.GHDEI18n?.t(key, fallback, values) : undefined) ?? fallback.replace(/⟦(\d+)⟧/g, (_,i)=>String(values[Number(i)]));
  const $ = id => document.getElementById(id);
  const base = '/api/v1/sessions';
  const el = (tag, text, cls) => {const e=document.createElement(tag); if(text!==undefined)e.textContent=text; if(cls)e.className=cls; return e;};
  let rows=[], groups=[], selected=null, active=null, logId=null, busy=false, loading=false, timer=null;
  async function api(url, method='GET', action, data) {
    const opts={method,cache:'no-store',headers:{}};
    if(action){opts.headers['X-GHDE-Action']=action;opts.headers['Content-Type']='application/json';opts.body=JSON.stringify(data||{});}
    const r=await fetch(url,opts);const result=await r.json();if(!r.ok)throw Error(typeof result.detail==='string'?ghdeError(result.detail):`HTTP ${r.status}`);return result;
  }
  const path=id=>base+'/'+encodeURIComponent(id);
  function feedback(s){$('session-feedback').textContent=s;}
  async function run(fn){if(loading)return;loading=true;try{await fn();}catch(e){feedback(e.message);}finally{loading=false;renderActions();}}
  function option(select,value,label){const o=el('option',label);o.value=value;select.append(o);}
  function button(label,fn,disabled=false){const b=el('button',label,'action-button');b.disabled=disabled;b.addEventListener('click',()=>run(fn));return b;}
  function renderFilters(){const g=$('session-group'),s=$('session-state'),oldg=g.value,olds=s.value;g.replaceChildren();s.replaceChildren();option(g,'',ghdeT("ui.all_groups_1b492be772","All groups"));for(const group of groups)option(g,group.id,`${group.name} (${group.id})`);option(s,'',ghdeT("ui.all_states_f189411452","All states"));for(const state of [...new Set(rows.map(r=>r.state))].sort())option(s,state,ghdeStatus(state));g.value=groups.some(x=>x.id===oldg)?oldg:'';s.value=[...s.options].some(x=>x.value===olds)?olds:'';}
  function visible(){const q=$('session-search').value.toLowerCase(),g=$('session-group').value,s=$('session-state').value;return rows.filter(r=>(!g||r.group_id===g)&&(!s||r.state===s)&&[r.id,r.group_id,r.participant_id,r.lab_id].join(' ').toLowerCase().includes(q));}
  function groupNew(){return rows.filter(r=>r.group_id===$('session-group').value&&r.state==='NEW');}
  function renderList(){const list=$('session-list'),scroll=list.scrollTop,filtered=visible();list.replaceChildren();$('session-count').textContent=`${filtered.length}/${rows.length}`;for(const r of filtered){const b=el('button',undefined,'session-item');b.setAttribute('aria-pressed',String(r.id===selected));b.append(el('strong',r.participant_id),el('small',`${r.lab_id} · ${r.group_id}`),el('span',ghdeStatus(r.state)));b.addEventListener('click',()=>{selected=r.id;$('session-live').replaceChildren();renderList();renderDetail();});list.append(b);}if(!filtered.length)list.append(el('p',ghdeT("ui.no_matching_sessions_ee7bc80b93","No matching sessions."),'panel-subtitle'));list.scrollTop=scroll;renderActions();}
  function renderDetail(){const r=rows.find(x=>x.id===selected),d=$('session-detail');d.replaceChildren();if(!r){d.append(el('p',ghdeT("ui.select_a_session_5d9351d13a","Select a session."),'panel-subtitle'));renderActions();return;}const info=el('div',undefined,'session-info');for(const [k,v] of [[ghdeT("ui.participant_554f423511","Participant"),r.participant_id],[ghdeT("ui.group_34ca0e7660","Group"),r.group_id],[ghdeT("ui.lab_efdcf466b5","Lab"),`${r.lab_id} · ${r.lab_version}`],[ghdeT("ui.session_id_cb9ac5c561","Session ID"),r.id],[ghdeT("ui.persisted_state_274653ce8c","Persisted state"),ghdeStatus(r.state)],[ghdeT("ui.project_9859597853","Project"),r.project||ghdeT("ui.not_tracked_4367a6002f","Not tracked")],[ghdeT("ui.last_error_5488d837f5","Last error"),r.last_error||ghdeT("ui.none_dc937b5989","None")]]){const p=el('p');p.append(el('strong',k+': '),document.createTextNode(v));info.append(p);}d.append(info);renderActions();}
  function renderActions(){const r=rows.find(x=>x.id===selected),actions=$('session-actions');actions.replaceChildren();$('session-inspect').disabled=!r||busy||loading;for(const a of r?.allowed_actions||[]){const labels={provision:ghdeT("ui.provision_41112adcd2","Provision"),start:r.state==='RUNNING'?ghdeT("ui.start_recover_e3ed9a9099","Start / recover"):ghdeT("ui.start_e4bb9f1ece","Start"),stop:ghdeT("ui.stop_cae7d57bc0","Stop"),reset:ghdeT("ui.reset_daee7606b3","Reset"),reprovision:ghdeT("ui.recreate_environment_09834e0921","Recreate environment"),destroy:ghdeT("ui.destroy_ea9bb7ea83","Destroy")};actions.append(button(labels[a],()=>execute(r,a),busy||loading));}const count=groupNew().length;$('session-group-provision').disabled=!count||count>100||busy||loading;$('session-group-note').textContent=$('session-group').value?ghdeT("ui.0_new_session_s_in_entire_selected_gro_f8d481e070","⟦0⟧ NEW session(s) in entire selected group (ignores search/state filters).", [count]):ghdeT("ui.select_a_group_to_provision_its_new_as_e4192d38d2","Select a group to provision its new assignments.");}
  async function refresh(){const [r,g]=await Promise.all([api(base),api('/api/v1/groups')]);rows=r.sessions;groups=g.groups;renderFilters();if(selected&&!rows.some(x=>x.id===selected))selected=null;renderList();renderDetail();}
  // Read-only presentation of the diagnostic API snapshot. No Docker logic here.
  function statusChip(value, kind){
    const chip=el('span',ghdeStatus(value),'diag-status '+kind);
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
    if(percentValue!==null){const meter=el('progress',undefined,'diag-meter '+kind);meter.max=max;meter.value=Math.min(percentValue,max);meter.setAttribute('aria-label',ghdeT("ui.0_1_scale_2_b70c377f0e","⟦0⟧: ⟦1⟧% (scale ⟦2⟧%)", [label, percentValue, max]));card.append(meter);}
    card.append(el('small',detail,'diag-muted'));return card;
  }
  function renderDiagnostics(d,output){
    output.replaceChildren();
    const heading=el('div',undefined,'diag-toolbar');
    heading.append(el('span',ghdeT("ui.resource_snapshot_14108358f5","Resource snapshot"),'diag-kicker'),el('span',ghdeT("ui.received_6977283ffa","Received ")+new Date().toLocaleTimeString(window.GHDEI18n?.intlLocale),'diag-muted'));
    const badges=output.closest('.diag-container')?.querySelector('.diag-identity .diag-status-row');
    if(badges)badges.replaceChildren(statusChip(d.state||'unknown',stateKind(d.state)),statusChip(d.health||ghdeT("ui.health_not_configured_90538192b7","health not configured"),healthKind(d.health)));
    output.append(heading);
    const metrics=el('div',undefined,'diag-metrics');
    const cpu=percent(d.stats?.CPUPerc),mem=percent(d.stats?.MemPerc);
    const cpuMax=cpu===null?100:Math.max(100,Math.ceil(cpu/100)*100);
    metrics.append(metric('CPU',cpu===null?'—':d.stats.CPUPerc,cpu===null?ghdeT("ui.unavailable_ca18449697","Unavailable"):ghdeT("ui.100_one_cpu_core_scale_0_e09c3877a4","100% = one CPU core · scale ⟦0⟧%", [cpuMax]),cpu,cpuMax),
      metric(ghdeT("ui.memory_c3963aedaa","Memory"),mem===null?'—':d.stats.MemPerc,d.stats?.MemUsage||ghdeT("ui.unavailable_ca18449697","Unavailable"),mem,100,'memory'),
      metric(ghdeT("ui.processes_pids_647f486372","Processes / PIDs"),String(d.stats?.PIDs??'—'),ghdeT("ui.current_docker_pids_count_4358d7316b","Current Docker PIDs count")));
    output.append(metrics);
    if(!d.stats)output.append(el('p',d.stats_error||ghdeT("ui.resource_statistics_unavailable_contai_797c4df200","Resource statistics unavailable (container may not be running)."),'diag-muted'));
    const facts=el('div',undefined,'diag-facts');
    facts.append(el('span',ghdeT("ui.exit_code_0_10cdf7ede0","Exit code: ⟦0⟧", [d.exit_code??'unknown'])),el('span',ghdeT("ui.oom_killed_0_08ba456f46","OOM killed: ⟦0⟧", [d.oom_killed===true?'yes':d.oom_killed===false?'no':'unknown']),d.oom_killed===true?'diag-error':''));output.append(facts);
    const checks=Array.isArray(d.healthchecks)?d.healthchecks:[];
    const health=el('section',undefined,'diag-health');
    const healthHead=el('div',undefined,'diag-toolbar');healthHead.append(el('h4',ghdeT("ui.healthchecks_4358cb7689","Healthchecks")),el('span',checks.length?ghdeT("ui.0_1_passed_baea7a0462","⟦0⟧/⟦1⟧ passed", [checks.filter(h=>h.ExitCode===0).length, checks.length]):ghdeT("ui.no_samples_b5e2471498","No samples"),'diag-muted'));health.append(healthHead);
    if(checks.length){
      const timeline=el('div',undefined,'diag-timeline');
      for(const h of checks){
        const check=el('details',undefined,'diag-check');const passed=h.ExitCode===0;
        const summary=el('summary',undefined,'diag-check-summary '+(passed?'good':'bad'));
        const when=new Date(h.Start),time=h.Start&&!Number.isNaN(when.getTime())?when.toLocaleTimeString(window.GHDEI18n?.intlLocale):ghdeT("ui.unknown_time_bdda387b43","Unknown time");
        summary.append(el('span',passed?'✓':'×','diag-check-icon'),el('span',time,'diag-check-time'),el('small',ghdeT("ui.exit_0_a265343f8c","Exit ⟦0⟧", [h.ExitCode??'?'])));
        summary.title=ghdeT("ui.0_exit_1_f19e0519ec","⟦0⟧ · Exit ⟦1⟧", [h.Start||ghdeT("ui.unknown_time_bdda387b43","Unknown time"), h.ExitCode??'?']);
        check.append(summary,el('pre',h.Output||ghdeT("ui.no_output_f7e31759b2","No output"),'detail-pre diag-check-output'));timeline.append(check);
      }health.append(timeline,el('p',ghdeT("ui.last_recorded_checks_oldest_to_newest__c683175fce","Last recorded checks · oldest to newest · select a check to see its output."),'diag-muted'));
    }else health.append(el('p',ghdeT("ui.no_healthcheck_results_available_79e50da560","No healthcheck results available."),'diag-muted'));
    output.append(health);
    const logs=el('details',undefined,'diag-logs');logs.append(el('summary',ghdeT("ui.container_logs_last_100_lines_bounded_f285880cc3","Container logs · last 100 lines (bounded)")),el('pre',d.logs_error||d.logs||ghdeT("ui.no_output_f7e31759b2","No output"),'detail-pre'));output.append(logs);
  }
  async function showDiagnostics(id, service, output, refreshButton){
    if(refreshButton.disabled)return false;
    refreshButton.disabled=true;output.setAttribute('aria-busy','true');
    output.replaceChildren(el('p',ghdeT("ui.loading_diagnostics_cead149ee1","Loading diagnostics…"),'diag-muted'));
    try {
      const d=await api(path(id)+'/diagnostics/'+encodeURIComponent(service));
      if(id!==selected||!output.isConnected)return false;
      renderDiagnostics(d,output);return true;
    } catch(e){output.replaceChildren(el('p',e.message,'diag-error'));return false;}
    finally{refreshButton.disabled=false;output.removeAttribute('aria-busy');}
  }
  function diagnosticControls(id, service, output, index){
    const controls=el('div',undefined,'diag-toolbar');
    const toggle=el('button',ghdeT("ui.show_diagnostics_6329401f6f","▸ Show diagnostics"),'action-button');
    const refresh=el('button',ghdeT("ui.refresh_diagnostics_7bce98ec25","Refresh diagnostics"),'action-button');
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
      toggle.textContent=open?ghdeT("ui.hide_diagnostics_9d71eee44d","▾ Hide diagnostics"):ghdeT("ui.show_diagnostics_6329401f6f","▸ Show diagnostics");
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
    block.append(el('h3',ghdeT("ui.live_observation_bbd56aea86","Live observation")),el('p',data.observed?ghdeT("ui.observed_just_now_f5e5725d88","Observed just now."):ghdeT("ui.no_tracked_runtime_resources_2be98860ea","No tracked runtime resources."),'panel-subtitle'));
    if(data.configuration_matches===false)block.append(el('p',data.configuration_error||ghdeT("ui.compose_configuration_differs_from_the_b5a6b55437","Compose configuration differs from the deployed session. Recreate the environment to apply the current lab definition."),'diag-error'));
    if(data.observed){const o=data.observed;for(const [index,c] of (o.containers||[]).entries()){
      const section=el('section',undefined,'diag-container'),out=el('div',undefined,'diag-output');out.hidden=true;
      const header=el('div',undefined,'diag-container-header'),identity=el('div',undefined,'diag-identity'),badges=el('div',undefined,'diag-status-row');
      badges.append(statusChip(c.state||'unknown',stateKind(c.state)),statusChip(c.health||ghdeT("ui.health_not_configured_90538192b7","health not configured"),healthKind(c.health)));
      identity.append(el('h4',c.service),badges);
      const controls=diagnosticControls(id,c.service,out,index);
      header.append(identity,controls);section.append(header,out);block.append(section);
    }block.append(el('p',ghdeT("ui.networks_0_87da16f4e8","Networks: ⟦0⟧", [(o.networks||[]).map(n=>n.name).join(', ')||'none'])),el('p',ghdeT("ui.volumes_0_93a5734276","Volumes: ⟦0⟧", [(o.volumes||[]).join(', ')||'none'])));}
    for(const a of data.access||[]){let url;try{url=new URL(a.url);}catch{continue;}if(url.protocol!=='http:'||url.hostname!=='127.0.0.1'||!url.port||url.username||url.password)continue;const link=el('a',`${a.service} · ${a.container_port} → ${url.href}`,'session-access-link');link.href=url.href;link.target='_blank';link.rel='noopener noreferrer';block.append(link);}
    if(data.access?.length)block.append(el('p',ghdeT("ui.local_only_these_links_work_on_the_doc_b2d22a9a4b","LOCAL ONLY — these links work on the Docker host. Do not send as participant invitations. Ports may change."),'panel-subtitle'),button(ghdeT("ui.export_local_access_json_6c980560a9","Export local access JSON"),()=>accessSheet(id)));
    live.append(block);
  }
  async function execute(r,a){const destructive=['reset','destroy','reprovision'].includes(a);const data={};if(destructive){const impact=a==='reprovision'?ghdeT("ui.recreate_the_environment_from_the_curr_77a4cb9f45","Recreate the environment from the current lab definition. All participant lab data will be permanently deleted."):ghdeT("ui.permanently_delete_environment_data_6fa512e325","Permanently delete environment data");const answer=prompt(ghdeT("ui.0_1_for_2_type_the_session_id_to_confi_c8364f0a75","⟦0⟧: ⟦1⟧ for ⟦2⟧. Type the session ID to confirm:\n⟦3⟧", [a.toUpperCase(), impact, r.participant_id, r.id]));if(answer!==r.id){feedback(ghdeT("ui.cancelled_4b5ea033fa","Cancelled."));return;}data.confirm_session_id=answer;}else if(!confirm(`${a.toUpperCase()} ${r.participant_id} / ${r.lab_id}?`))return;const op=await api(path(r.id)+'/actions/'+a,'POST','session-'+a,data);await track(op);}
  async function provisionGroup(){const group=$('session-group').value,ids=groupNew().map(r=>r.id);if(!group||!ids.length)return;if(!confirm(ghdeT("ui.provision_0_new_session_s_in_1_sequent_d566a31dc0","Provision ⟦0⟧ NEW session(s) in ⟦1⟧? Sequential; stops on first error. Check available memory before continuing.", [ids.length, group])))return;const op=await api('/api/v1/groups/'+encodeURIComponent(group)+'/provision','POST','group-provision',{confirm_group_id:group,session_ids:ids});await track(op);}
  async function track(op){active=op.id;logId=op.id;busy=true;$('session-live').replaceChildren();feedback(ghdeT("ui.operation_accepted_0_5e9e626c31","Operation accepted: ⟦0⟧", [op.kind]));renderActions();await poll();}
  async function showLogs(id){logId=id;const result=await api('/api/v1/operations/'+encodeURIComponent(id)+'/logs');if(logId!==id)return;const out=$('session-logs');out.hidden=false;out.textContent=result.logs||ghdeT("ui.no_logs_yet_d46a2259c7","No logs yet.");}
  async function operations(){const data=await api('/api/v1/operations');const list=$('session-operations');list.replaceChildren();busy=data.operations.some(o=>['RUNNING','PENDING'].includes(o.state));const current=data.operations.find(o=>o.id===active);for(const o of data.operations.filter(o=>o.kind.startsWith('SESSION_')||o.kind==='GROUP_PROVISION')){const b=button(`${o.kind} · ${ghdeStatus(o.state)} · ${o.target}`,()=>showLogs(o.id));b.classList.add('session-item');list.append(b);}if(!list.children.length)list.append(el('p',ghdeT("ui.no_session_operations_in_this_process_0cf52cb752","No session operations in this process."),'panel-subtitle'));if(logId&&data.operations.some(o=>o.id===logId))await showLogs(logId);if(current&&!['RUNNING','PENDING'].includes(current.state)){active=null;feedback(`${current.kind}: ${ghdeStatus(current.state)}${current.error?' — '+current.error:''}`);await refresh();}renderActions();}
  async function poll(){clearTimeout(timer);try{await operations();}catch(e){feedback(ghdeT("ui.operation_status_unavailable_52ee537380","Operation status unavailable: ")+e.message);busy=true;renderActions();}finally{if(busy||active)timer=setTimeout(poll,1500);}}
  for(const id of ['session-group','session-state','session-search'])$(id).addEventListener(id==='session-search'?'input':'change',renderList);
  $('session-refresh').addEventListener('click',()=>run(async()=>{$('session-live').replaceChildren();await refresh();await poll();}));
  $('session-inspect').addEventListener('click',()=>run(inspect));$('session-group-provision').addEventListener('click',()=>run(provisionGroup));$('session-operations-refresh').addEventListener('click',()=>run(poll));
  run(async()=>{await refresh();await poll();});
})();
