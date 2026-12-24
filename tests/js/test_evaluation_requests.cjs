/* Participant request controls, participant-only fields and stale response handling. */
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
class Element {
  constructor(tag='div'){this.tag=tag;this.children=[];this.textContent='';this.value='';this.checked=false;this.disabled=false;this.hidden=false;}
  append(...nodes){this.children.push(...nodes);}
  replaceChildren(...nodes){this.children=nodes;}
  querySelectorAll(){return this.children.flatMap(n=>[n,...n.querySelectorAll()]);}
}
const nodes=new Map();
const get=id=>{if(!nodes.has(id))nodes.set(id,new Element());return nodes.get(id);};
const document={getElementById:get,createElement:tag=>new Element(tag)};
const window={};
const file=path.join(__dirname,'../../src/ghde_labs/web/static/participant/review_requests.js');
vm.runInNewContext(fs.readFileSync(file,'utf8'),{document,window,confirm:()=>true,Date,JSON,console});
const ui=window.GHDEReviewRequests;
const calls=[];
let data={session_id:'sid',snapshot_available:true,evaluators:[{id:'rubric',title:'Report',context_token:'rule',can_request:true,
  criteria:[{id:'one',title:'First criterion',max_points:10,assessed:true},{id:'two',title:'Second criterion',max_points:90,assessed:false}]}],requests:[]};
let delayed;
const api=async(url,action,body)=>{
  calls.push({url,action,body});
  if(action==='participant-evaluation-request'){
    assert.equal(JSON.stringify(body),JSON.stringify({evaluation_id:'rubric',context_token:'rule',criterion_ids:['two'],comment:'New report',snapshot:true}));
    data.evaluators[0].can_request=false;data.evaluators[0].reason='open';
    data.requests=[{id:'req',title:'Report',criteria:[{title:'Second criterion'}],comment:body.comment,has_snapshot:true,current:true,status:'pending',created_at:'2026-12-22T09:00:00Z'}];
    return data.requests[0];
  }
  if(action==='participant-evaluation-request-cancel'){
    assert.equal(url,'evaluation-requests/req/cancel');data.requests[0].status='cancelled';return {};
  }
  if(delayed){const task=delayed;delayed=null;return task;}
  return data;
};
(async()=>{
  ui.connect('sid',api);await ui.refresh();
  const root=get('review-requests-content');assert(!get('participant-review-requests').hidden);
  const form=root.children[0],all=form.querySelectorAll(),checks=all.filter(n=>n.tag==='input');
  const submit=all.find(n=>n.tag==='button');assert(submit.disabled);
  checks[1].checked=true;checks[1].onchange();assert(!submit.disabled);
  checks[2].checked=true;all.find(n=>n.tag==='textarea').value='New report';
  await form.onsubmit({preventDefault(){}});
  assert(root.querySelectorAll().some(n=>n.textContent==='En attente'));
  assert(root.querySelectorAll().some(n=>n.textContent==='Capture du workspace jointe (version conservée).'));
  const cancel=root.querySelectorAll().find(n=>n.textContent==='Annuler la demande');await cancel.onclick();
  assert(root.querySelectorAll().some(n=>n.textContent==='Historique des demandes (1)'));
  let resolve;delayed=new Promise(r=>resolve=r);const late=ui.refresh();ui.disconnect();resolve(data);await late;
  assert(get('participant-review-requests').hidden);assert.equal(root.children.length,0);
  console.log('PASS: selected criteria, optional snapshot, submit, pending/cancelled history, session disconnect');
})().catch(err=>{console.error(err);process.exitCode=1;});
