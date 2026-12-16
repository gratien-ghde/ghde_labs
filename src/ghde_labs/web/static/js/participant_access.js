(() => {
  'use strict';
  const $ = id => document.getElementById(id), base='/api/v1/participant-access';
  let rows=[], selected=null, busy=false;
  const el=(tag,text,cls)=>{const e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;return e;};
  const date=v=>v==null?'—':new Date(v*1000).toLocaleString();
  function feedback(t,error=false){$('access-feedback').textContent=t;$('access-feedback').className=error?'detail-error':'state-good';}
  async function api(url,action,data){const options={cache:'no-store',credentials:'same-origin'};if(action)Object.assign(options,{method:'POST',headers:{'Content-Type':'application/json','X-GHDE-Action':action},body:JSON.stringify(data)});const r=await fetch(url,options),v=await r.json();if(!r.ok)throw Error(v.detail||`HTTP ${r.status}`);return v;}
  function clear(){ $('access-url').value='';$('access-secret').hidden=true; }
  function render(){
    const group=$('access-group').value, q=$('access-search').value.toLowerCase(), list=$('access-list');
    const visible=rows.filter(r=>(!group||r.group_id===group)&&`${r.display_name} ${r.participant_id} ${r.lab_id} ${r.session_id}`.toLowerCase().includes(q));
    if(!visible.some(r=>r.session_id===selected)){selected=visible[0]?.session_id??null;clear();}
    list.replaceChildren();$('access-count').textContent=`${visible.length}/${rows.length}`;
    for(const r of visible){const b=el('button','','action-button group-list-row');b.classList.toggle('primary',selected===r.session_id);b.append(el('strong',r.display_name),el('span',`${r.lab_id} · ${r.group_id}`,'group-row-id'),el('span',r.status,'group-row-meta'));b.onclick=()=>{if(busy)return;selected=r.session_id;clear();render();};list.append(b);}
    const r=rows.find(x=>x.session_id===selected), detail=$('access-detail');detail.replaceChildren();$('access-controls').hidden=!r;
    if(!r){detail.append(el('p','No matching session.'));return;}
    for(const [k,v] of Object.entries({'Participant':r.display_name,'Group':r.group_name,'Lab':r.lab_id,'Session':r.session_id,'Runtime':r.state,'Access':r.status,'Access expires':date(r.expires_at),'Invitation expires':date(r.invite_expires_at)})){const p=el('p','');p.append(el('strong',k+': '),document.createTextNode(v));detail.append(p);}
    $('access-issue').textContent=r.status==='NOT_GENERATED'?'Generate invitation':'Renew invitation';$('access-revoke').disabled=busy||['NOT_GENERATED','REVOKED','EXPIRED'].includes(r.status);$('access-issue').disabled=busy;
  }
  async function refresh(){const old=$('access-group').value;const data=await api(base);rows=data.sessions;$('access-profile').textContent=data.scope==='LOCAL_DEMO'?'Local demonstration only: direct loopback URLs. Do not share outside this PC.':`Profile ${data.scope} · ${data.public_base_url} · application gateway · one-use invitations. Use the same deployment configuration for both servers.`;const groups=new Map(rows.map(r=>[r.group_id,r.group_name]));$('access-group').replaceChildren(new Option('All groups',''),...[...groups].map(([id,name])=>new Option(`${name} (${id})`,id)));$('access-group').value=groups.has(old)?old:'';render();}
  async function run(fn){if(busy)return;busy=true;$('access-group').disabled=true;$('access-search').disabled=true;$('access-refresh').disabled=true;render();try{await fn();}catch(e){feedback(e.message,true);}finally{busy=false;$('access-group').disabled=false;$('access-search').disabled=false;$('access-refresh').disabled=false;render();}}
  $('access-refresh').onclick=()=>run(refresh);$('access-group').onchange=render;$('access-search').oninput=render;
  $('access-issue').onclick=()=>run(async()=>{const r=rows.find(x=>x.session_id===selected);if(!r)return;const replace=r.status!=='NOT_GENERATED';if(replace&&!confirm('Renew access and invalidate the old invitation and browser session?'))return;const hours=Number($('access-hours').value);if(!Number.isInteger(hours)||hours<1||hours>720)throw Error('Choose 1–720 hours.');clear();const v=await api(`${base}/${encodeURIComponent(r.session_id)}/issue`,'access-issue',{hours,replace});if(selected===r.session_id){$('access-url').value=v.invitation_url;$('access-secret').hidden=false;}feedback('Invitation created. Copy it now.');await refresh();});
  $('access-revoke').onclick=()=>run(async()=>{const id=selected;if(!id||!confirm('Revoke participant portal access? This does not stop Docker.'))return;await api(`${base}/${encodeURIComponent(id)}/revoke`,'access-revoke',{confirm_session_id:id});clear();await refresh();feedback('Access revoked.');});
  $('access-copy').onclick=async()=>{try{await navigator.clipboard.writeText($('access-url').value);feedback('Invitation copied.');}catch(e){$('access-url').select();feedback('Select and copy the URL manually.');}};
  $('access-clear').onclick=clear;run(refresh);
})();
