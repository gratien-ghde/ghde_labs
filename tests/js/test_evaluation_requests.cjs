/* Participant request forms mounted per evaluation ID; no cross-card actions. */
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
class Element {
  constructor(tag='div'){this.tag=tag;this.children=[];this.textContent='';this.value='';this.checked=false;this.disabled=false;this.hidden=false;}
  append(...nodes){for(const n of nodes){n.parent=this;this.children.push(n);}}
  remove(){if(this.parent)this.parent.children=this.parent.children.filter(n=>n!==this);this.parent=null;}
  setAttribute(){}
  querySelectorAll(){return this.children.flatMap(n=>[n,...n.querySelectorAll()]);}
}
const document={createElement:tag=>new Element(tag)},window={};
const file=path.join(__dirname,'../../src/ghde_labs/web/static/participant/review_requests.js');
vm.runInNewContext(fs.readFileSync(file,'utf8'),{document,window,confirm:()=>true,Date,JSON,console});
const ui=window.GHDEReviewRequests;
const calls=[];
const rubric=(id,title)=>({id,title,context_token:'rule-'+id,can_request:true,criteria:[
  {id:'one',title:'First criterion',max_points:10,assessed:true},{id:'two',title:'Second criterion',max_points:90,assessed:false}]});
const old={id:'old',evaluation_id:'removed',title:'Removed report',criteria:[{title:'Old criterion'}],current:true,status:'completed',created_at:'2026-12-22T09:00:00Z',resolution:'Historical response'};
let data={session_id:'sid',snapshot_available:true,evaluators:[rubric('rubric','Report'),rubric('second','Report')],requests:[old]};
let delayed,fail=false;
const api=async(url,action,body)=>{
  calls.push({url,action,body});
  if(action==='participant-evaluation-request'){
    assert.equal(JSON.stringify(body),JSON.stringify({evaluation_id:'rubric',context_token:'rule-rubric',criterion_ids:['two'],comment:'New report',snapshot:true}));
    data.evaluators[0].can_request=false;data.evaluators[0].reason='open';
    data.requests.push({id:'req',evaluation_id:'rubric',title:'Report',criteria:[{title:'Second criterion'}],comment:body.comment,has_snapshot:true,current:true,status:'pending',created_at:'2026-12-22T09:00:00Z'});
    return data.requests[1];
  }
  if(action==='participant-evaluation-request-cancel'){
    assert.equal(url,'evaluation-requests/req/cancel');data.requests[1].status='cancelled';return {};
  }
  if(delayed){const task=delayed;delayed=null;return task;}
  if(fail)throw Error('offline');
  return data;
};
const root=new Element(),a=new Element(),b=new Element(),juice=new Element();
root.append(a,b,juice);
const cards=new Map([['rubric',{element:a,assigned:true}],['second',{element:b,assigned:true}],['juice',{element:juice,assigned:true}]]);
const all=n=>n.querySelectorAll(),find=(n,tag)=>all(n).find(x=>x.tag===tag),has=(n,text)=>all(n).some(x=>x.textContent===text);
(async()=>{
  ui.connect('sid',api);ui.mount(cards,root);await ui.refresh();
  assert(find(a,'form'));assert(find(b,'form'));assert(!find(juice,'form'));
  const requestPanel=find(a,'details');assert(requestPanel&&!requestPanel.open,'request panel should be collapsed by default');
  assert(find(requestPanel,'summary').textContent.startsWith('Demandes d’évaluation'),'request panel should expose a clear summary');
  assert(has(juice,'Les demandes ne sont pas disponibles pour cette évaluation.'));
  assert(root.children.length===4);assert(has(root.children[3],'Historical response'));
  const form=find(a,'form'),checks=all(form).filter(n=>n.tag==='input');
  const submit=find(form,'button');assert(submit.disabled);
  checks[1].checked=true;checks[1].onchange();assert(!submit.disabled);
  checks[2].checked=true;find(form,'textarea').value='New report';
  await form.onsubmit({preventDefault(){}});
  assert(has(a,'En attente'));assert(!has(b,'En attente'));assert(find(b,'form'));
  assert(has(a,'Capture du workspace jointe (version conservée).'));assert(!find(a,'form'));
  const cancel=all(a).find(n=>n.textContent==='Annuler la demande');await cancel.onclick();
  assert(has(a,'Historique des demandes (1)'));assert(!has(b,'Historique des demandes (1)'));
  ui.mount(cards,root);await ui.refresh();assert.equal(a.children.length,1);assert.equal(root.children.length,4);
  fail=true;await ui.refresh();assert(!find(b,'form'));assert(has(b,'Demandes indisponibles. offline'));
  fail=false;await ui.refresh();assert(find(b,'form'));
  let resolve;delayed=new Promise(r=>resolve=r);const late=ui.refresh();
  ui.disconnect();resolve(data);await late;
  assert.equal(a.children.length,0);assert.equal(b.children.length,0);assert.equal(root.children.length,3);
  console.log('PASS: independent IDs (same title), pending, snapshot, cancellation, historical withdrawal, policy, errors, remount and disconnect');
})().catch(err=>{console.error(err);process.exitCode=1;});
