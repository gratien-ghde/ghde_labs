/* Simulate portal DOM and HTTP to verify both refresh buttons use the live API. */
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
class Element {
  constructor(){this.children=[];this.hidden=false;this.disabled=false;this.textContent='';this.classList={toggle(){}};}
  append(...children){this.children.push(...children);}
  replaceChildren(...children){this.children=children;}
  setAttribute(){}
  addEventListener(){}
}
const nodes=new Map();
const get=id=>{if(!nodes.has(id))nodes.set(id,new Element());return nodes.get(id);};
const events={};
const document={getElementById:get,createElement:()=>new Element(),
  addEventListener:(name,fn)=>{events[name]=fn;}};
const sid='12345678-1234-1234-1234-123456789abc';
const base='/participant/s/'+sid+'/';
const calls=[];
let solved=0,status='collected',pending,published=null,history=[],hasMore=false,multiple=null;
async function fetch(url,options){
  calls.push({url,options});
  let result;
  if(url===base+'api/session')result={session_id:sid,display_name:'P1',group_name:'G',
    participant_id:'p1',lab_id:'GHDE-APPSEC-001',lab_version:'0.1.0-draft',state:'RUNNING',
    availability:'READY',expires_at:2000000000,access:[]};
  else if(url===base+'api/evaluation')result={session_id:sid,published,history,has_more:hasMore,...(multiple?{published_evaluations:multiple,assigned_evaluators:[{evaluation_id:'pending',title:'Pending rubric'}]}:{})};
  else if(url===base+'api/evaluation?offset=2')result={session_id:sid,published,history:[{...published,version:1,feedback:'Ancien retour'}],has_more:false};
  else if(url===base+'api/composite-progress/refresh'){
    assert.equal(options.method,'POST');
    assert.equal(options.headers['X-GHDE-Action'],'participant-composite-progress-refresh');
    assert.equal(options.body,'{}');
    if(pending){await pending;}
    const observation={session_id:sid,supported:true,provider:'juice-shop',source:'live',status,
      observed_at:'2026-12-20T08:00:00Z',summary:{available_count:1,solved,unsolved:1-solved,
      requested_count:1,disabled:0,missing:0,unknown:0},challenges:[]};
    const value=status==='collected'?100*solved:null;
    result={session_id:sid,supported:true,global:{percent:value==null?null:(value+50)/2,status:value==null?'incomplete':'ready'},
      components:[{title:'Juice Shop',completed:value==null?null:solved,total:1,unit:'challenges',weight_percent:50,percent:value,status:status==='collected'?'ready':status},
      {title:'Manual rubric',completed:1,total:2,unit:'criteria',weight_percent:50,percent:50,status:'ready'}],observation};
  }else throw Error('Unexpected request '+url);
  return {ok:true,json:async()=>result};
}
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../src/ghde_labs/web/static/participant/portal.js'),'utf8'),
  {window:{},document,location:{pathname:base,hash:''},fetch,Date,JSON,console});
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const count=()=>calls.filter(c=>c.url.endsWith('/composite-progress/refresh')).length;
const ratio=()=>get('progress-results').children[1].children[2].textContent.split(' challenges')[0];
(async()=>{
  await tick();assert.equal(count(),1);assert.equal(ratio(),'0 / 1');assert.equal(get('progress-results').children[0].children[0].children[1].textContent,'25 %');
  assert.match(get('evaluation-status').textContent,/Aucun résultat publié/);
  published={title:'Application Security',version:1,published_at:'2026-12-21T08:00:00Z',
    score_percent:50,earned_points:1,max_points:2,passing_threshold:70,passed:false,feedback:'Continuez',
    criteria:[{title:'First',excluded:false,earned_points:1,max_points:2,comment:'Critère évalué manuellement'}]};
  history=[published,{...published,version:0,feedback:'Retour précédent'}];hasMore=true;
  await get('evaluation-refresh').onclick();
  assert.match(get('evaluation-status').textContent,/Résultat publié/);
  assert.match(get('evaluation-results').children[0].children[0].children[1].textContent,/50 %/);
  assert(get('evaluation-results').children.some(c=>c.textContent==='Continuez'));
  const detail=get('evaluation-results').children.find(c=>c.children[0]?.textContent==='Détail des critères (1)');
  assert(detail.children[1].children[0].children.some(c=>c.textContent==='Critère évalué manuellement'));
  const historical=get('evaluation-results').children.find(c=>c.children[0]?.textContent==='Historique des évaluations publiées');
  assert(historical);
  const items=historical.children[1],more=historical.children[2];
  assert.equal(items.children.length,1);assert(!more.hidden);
  assert(items.children[0].children.some(c=>c.textContent==='Retour précédent'));
  await more.onclick();assert.equal(items.children.length,2);assert(more.hidden);
  assert(items.children[1].children.some(c=>c.textContent==='Ancien retour'));
  multiple=[{...published,evaluation_id:'auto',assigned:true},{...published,evaluation_id:'manual',title:'Manual report',score_percent:90,assigned:false}];
  history=multiple;hasMore=false;
  await get('evaluation-refresh').onclick();
  assert.match(get('evaluation-status').textContent,/2 évaluations publiées/);
  const latestCards=get('evaluation-results').children;
  assert(latestCards.some(c=>c.children[0]?.textContent==='Manual report'));
  assert(latestCards.some(c=>c.children[0]?.textContent==='Pending rubric'));
  multiple=null;published={...published,publication_kind:'partial',provisional:{score_percent:10,earned_points:10,max_points:100},score_percent:null,earned_points:null,max_points:null,passed:null,criteria:[{title:'First',state:'assessed',earned_points:10,max_points:30,excluded:false},{title:'Pending',state:'not_assessed',earned_points:null,max_points:40,excluded:false},{title:'Pending 2',state:'not_assessed',earned_points:null,max_points:30,excluded:false}]};history=[published];
  await get('evaluation-refresh').onclick();
  assert.match(get('evaluation-results').children[0].children[0].children[1].textContent,/10 %/);
  assert(get('evaluation-results').children.some(c=>c.textContent.includes('Aucune note finale')));
  assert.equal(get('evaluation-results').children[0].children[1].children[1].textContent,'10 / 100');
  assert(get('evaluation-results').children.some(c=>c.textContent==='1 / 3 critères évalués'));
  const partialDetails=get('evaluation-results').children.find(c=>c.children[0]?.textContent==='Détail des critères (3)');
  assert(partialDetails.open);
  assert.equal(partialDetails.children[1].children[0].children[1].textContent,'Évalué · 10 / 30 points');
  assert.equal(partialDetails.children[1].children[1].children[1].textContent,'Non évalué · — / 40 points');
  assert.equal(partialDetails.children[1].children[2].children[1].textContent,'Non évalué · — / 30 points');
  solved=1;await get('progress-refresh').onclick();assert.equal(count(),2);assert.equal(ratio(),'1 / 1');
  solved=0;await get('refresh').onclick();await tick();assert.equal(count(),3);assert.equal(ratio(),'0 / 1');
  status='busy';await get('progress-refresh').onclick();
  assert.match(get('progress-status').textContent,/attente de mesures/);
  assert(!get('progress-results').hidden);assert(!get('progress-refresh').disabled);
  status='collected';let resolve;
  pending=new Promise(r=>resolve=r);
  const reading=get('progress-refresh').onclick();
  await get('refresh').onclick();assert.equal(count(),5); // no duplicate live request
  events['ghde-chat-expired']();resolve();await reading;
  assert(get('participant-evaluation').hidden);assert.equal(get('evaluation-results').children.length,0);
  assert(get('participant-progress').hidden);assert.equal(get('progress-results').children.length,0);
  console.log('PASS: live progress on load and both refresh buttons, busy handling, stale response invalidation');
})().catch(error=>{console.error(error);process.exitCode=1;});
