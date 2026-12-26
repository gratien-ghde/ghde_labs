/* Simulate portal DOM and HTTP to verify both refresh buttons use the live API. */
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
class Element {
  constructor(tag='div'){this.tag=tag;this.children=[];this.hidden=false;this.disabled=false;this.textContent='';this.classList={toggle(){}};}
  append(...children){this.children.push(...children);}
  replaceChildren(...children){this.children=children;}
  setAttribute(){}
  addEventListener(){}
}
const nodes=new Map();
const get=id=>{if(!nodes.has(id))nodes.set(id,new Element());return nodes.get(id);};
const events={};
const document={getElementById:get,createElement:tag=>new Element(tag),
  addEventListener:(name,fn)=>{events[name]=fn;}};
const sid='12345678-1234-1234-1234-123456789abc';
const base='/participant/s/'+sid+'/';
const calls=[];
let solved=0,status='collected',pending,sessionPending,published=null,history=[],hasMore=false,multiple=[],compositeGrade=null;
async function fetch(url,options){
  calls.push({url,options});
  let result;
  if(url===base+'api/session'){if(sessionPending)await sessionPending;result={session_id:sid,display_name:'P1',group_name:'G',
    participant_id:'p1',lab_id:'GHDE-APPSEC-001',lab_version:'0.1.0-draft',state:'RUNNING',
    availability:'READY',expires_at:2000000000,access:[],appsec:{profile:{'juice-shop':{mode:'selected',keys:['not-in-pathway']}},labels:{'juice-shop':{'not-in-pathway':'Do not duplicate'}}}};}
  else if(url===base+'api/evaluation')result={session_id:sid,published,history,has_more:hasMore,composite_grade:compositeGrade,...(multiple?{published_evaluations:multiple,assigned_evaluators:[{evaluation_id:'pending',title:'Pending rubric'},{evaluation_id:'coding',title:'Coding Challenges',content:{kind:'staged_challenges',observed_at:'2026-12-20T08:00:00Z',mapping_reviewed:false,items:[{id:'a',title:'Assigned only',stages:[{id:'find_it',difficulty:3,state:'solved'},{id:'fix_it',difficulty:4,state:'unsolved'}]}]}}]}:{})};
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
const navEvents=[];let mounted=new Map();
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../src/ghde_labs/web/static/participant/portal.js'),'utf8'),
  {window:{GHDEReviewRequests:{mount:cards=>{mounted=cards;},unmount:()=>{mounted=new Map();},connect(){},refresh(){},disconnect(){mounted=new Map();}},GHDEParticipantNavigation:{connect:id=>navEvents.push(['connect',id]),disconnect:()=>navEvents.push(['disconnect'])}},document,location:{pathname:base,hash:''},fetch,Date,JSON,console});
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const count=()=>calls.filter(c=>c.url.endsWith('/composite-progress/refresh')).length;
const ratio=()=>get('progress-results').children[1].children[2].textContent.split(' challenges')[0];
(async()=>{
  await tick();assert.deepEqual(navEvents,[['connect',sid]]);assert.equal(count(),1);assert.equal(ratio(),'0 / 1');assert.equal(get('progress-results').children[0].children[0].children[1].textContent,'25 %');assert(!get('progress-results').children.some(c=>c.tag==='details'),'Progression must not render the Juice Shop challenge list');
  assert.equal(get('session-state').textContent,'RUNNING');assert(!get('session-state').hidden);
  assert.equal(get('assigned-objectives').children.length,1);
  assert.equal(get('assigned-objectives').children[0].children[0].textContent,'WebGoat');
  assert.match(get('evaluation-status').textContent,/Aucun résultat publié/);
  assert.equal(mounted.get('pending').element.children[0].textContent,'Pending rubric');
  assert.equal(mounted.get('pending').assigned,true);
  const coding=mounted.get('coding').element;
  const assigned=coding.children.find(c=>c.tag==='details');
  assert.equal(assigned.children[0].textContent,'Challenges attribués (1)');
  assert.equal(assigned.children.at(-1).children[0].children[0].children[0].textContent,'Assigned only');
  assert.equal(assigned.children.at(-1).children[0].children[0].children[1].textContent,'Find It · 3/6 · Réussi');

  multiple=null;
  published={evaluation_id:'auto',title:'Application Security',version:1,published_at:'2026-12-21T08:00:00Z',
    score_percent:50,earned_points:1,max_points:2,passing_threshold:70,passed:false,feedback:'Continuez',
    criteria:[{title:'First',excluded:false,earned_points:1,max_points:2,comment:'Critère évalué manuellement'}]};
  history=[published,{...published,version:0,feedback:'Retour précédent'}];hasMore=true;
  await get('evaluation-refresh').onclick();
  assert.match(get('evaluation-status').textContent,/Résultat publié/);
  assert.match(get('evaluation-results').children[0].children[2].children[0].children[1].textContent,/50 %/);
  assert(get('evaluation-results').children[0].children.some(c=>c.textContent==='Continuez'));
  const detail=get('evaluation-results').children[0].children.find(c=>c.children[0]?.textContent==='Détail des critères (1)');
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
  assert.equal(mounted.get('auto').element,latestCards[0]);
  assert.equal(mounted.get('manual').assigned,false);
  assert.equal(mounted.get('pending').element.children[0].textContent,'Pending rubric');
  multiple=null;published={...published,publication_kind:'partial',provisional:{score_percent:10,earned_points:10,max_points:100},score_percent:null,earned_points:null,max_points:null,passed:null,criteria:[{title:'First',state:'assessed',earned_points:10,max_points:30,excluded:false},{title:'Pending',state:'not_assessed',earned_points:null,max_points:40,excluded:false},{title:'Pending 2',state:'not_assessed',earned_points:null,max_points:30,excluded:false}]};history=[published];
  await get('evaluation-refresh').onclick();
  assert.match(get('evaluation-results').children[0].children[2].children[0].children[1].textContent,/10 %/);
  assert(get('evaluation-results').children[0].children.some(c=>c.textContent.includes('Aucune note finale')));
  assert.equal(get('evaluation-results').children[0].children[2].children[1].children[1].textContent,'10 / 100');
  assert(get('evaluation-results').children[0].children.some(c=>c.textContent==='1 / 3 critères évalués'));
  const partialDetails=get('evaluation-results').children[0].children.find(c=>c.children[0]?.textContent==='Détail des critères (3)');
  assert(partialDetails.open);
  assert.equal(partialDetails.children[1].children[0].children[1].textContent,'Évalué · 10 / 30 points');
  assert.equal(partialDetails.children[1].children[1].children[1].textContent,'Non évalué · — / 40 points');
  assert.equal(partialDetails.children[1].children[2].children[1].textContent,'Non évalué · — / 30 points');
  // A published Juice Shop snapshot is provisional even with a fully calculable score.
  published={...published,evaluator_kind:'juice_shop',publication_kind:'partial',provisional:{score_percent:33.33,earned_points:1,max_points:3},score_percent:null,earned_points:null,max_points:null,passed:null,
    criteria:[{title:'First',state:'solved',earned_points:1,max_points:1,excluded:false},{title:'Second',state:'unsolved',earned_points:0,max_points:2,excluded:false}]};history=[published];
  await get('evaluation-refresh').onclick();
  const interim=get('evaluation-results').children[0].children;
  assert.equal(interim[2].children[0].children[1].textContent,'33,33 %');
  assert(interim.some(c=>c.textContent==='1 / 2 challenges résolus'));
  assert(!interim.some(c=>c.textContent.includes('critères évalués')));
  assert(interim.some(c=>c.textContent.includes('Aucune note finale')));
  const challengeDetails=interim.find(c=>c.children[0]?.textContent==='Détail des critères (2)');
  assert.equal(challengeDetails.children[1].children[1].children[1].textContent,'Non résolu · 0 / 2 points');
  published={...published,title:'Coding Challenges',evaluator_kind:'juice_shop_coding',publication_kind:'partial',
    provisional:{score_percent:20,earned_points:20,max_points:100},score_percent:null,passed:null,
    criteria:[{title:'A — Find It',state:'solved',earned_points:20,max_points:20,excluded:false},
      {title:'A — Fix It',state:'unsolved',earned_points:0,max_points:30,excluded:false},
      {title:'B — Find It',state:'unsolved',earned_points:0,max_points:20,excluded:false},
      {title:'B — Fix It',state:'blocked',earned_points:0,max_points:30,excluded:false}]};history=[published];
  await get('evaluation-refresh').onclick();
  const stagedInterim=get('evaluation-results').children[0].children;
  assert.equal(stagedInterim[2].children[0].children[1].textContent,'20 %');
  assert(stagedInterim.some(c=>c.textContent==='1 / 4 étapes réussies'));
  const stages=stagedInterim.find(c=>c.children[0]?.textContent==='Détail des critères (4)');
  assert.equal(stages.children[1].children[3].children[1].textContent,'Bloqué · 0 / 30 points');
  assert(!stagedInterim.some(c=>c.textContent.includes('Objectif atteint')));
  published={...published,evaluator_kind:'manual_rubric',publication_kind:'partial',provisional:{score_percent:60,earned_points:60,max_points:100},score_percent:null,earned_points:null,max_points:null,passed:null,
    criteria:[{title:'First',state:'assessed',earned_points:30,max_points:40,excluded:false},{title:'Second',state:'assessed',earned_points:30,max_points:60,excluded:false}]};history=[published];
  await get('evaluation-refresh').onclick();
  const fullManual=get('evaluation-results').children[0].children;
  assert.equal(fullManual[2].children[0].children[1].textContent,'60 %');
  assert(fullManual.some(c=>c.textContent==='2 / 2 critères évalués'));
  assert(fullManual.some(c=>c.textContent.includes('Tous les critères sont évalués, mais la note reste provisoire')));
  assert(!fullManual.some(c=>c.textContent.includes('Objectif atteint')));
  compositeGrade={supported:true,global:{status:'partial',score_percent:null,provisional_score_percent:48,final_count:1,required_count:2},
    components:[{title:'Juice Shop',weight:60,weight_percent:60,status:'final',score_percent:80},
    {title:'Manual',weight:40,weight_percent:40,status:'pending',score_percent:null}]};
  await get('evaluation-refresh').onclick();
  let global=get('evaluation-results').children[0];
  assert.equal(global.children[0].textContent,'Note globale du lab');
  assert.equal(global.children[1].children[0].children[1].textContent,'48 %');
  assert.equal(global.children[3].children[1].children[1].textContent,'— · En attente');
  compositeGrade.global={status:'final',score_percent:76,provisional_score_percent:null,final_count:2,required_count:2};
  compositeGrade.components[1].status='final';compositeGrade.components[1].score_percent=70;
  await get('evaluation-refresh').onclick();
  global=get('evaluation-results').children[0];
  assert.equal(global.children[1].children[0].children[0].textContent,'Définitive');
  assert.equal(global.children[1].children[0].children[1].textContent,'76 %');
  compositeGrade.global={status:'partial',score_percent:null,provisional_score_percent:60,final_count:2,required_count:3};
  compositeGrade.components[0].weight_percent=40;compositeGrade.components[1].weight_percent=40;
  compositeGrade.components.push({title:'GHDE Juice Shop Coding Challenges',weight:20,weight_percent:20,status:'pending',score_percent:null});
  await get('evaluation-refresh').onclick();
  global=get('evaluation-results').children[0];
  let codingGrade=global.children[3].children[2];
  assert.equal(codingGrade.children[0].children[0].textContent,'GHDE Juice Shop Coding Challenges');
  assert.equal(codingGrade.children[0].children[1].textContent,'Poids : 20 %');
  assert.equal(codingGrade.children[1].textContent,'— · En attente');
  compositeGrade.components[2].status='final';compositeGrade.components[2].score_percent=50;
  compositeGrade.global={status:'final',score_percent:70,provisional_score_percent:null,final_count:3,required_count:3};
  await get('evaluation-refresh').onclick();
  global=get('evaluation-results').children[0];
  assert.equal(global.children.at(-1).children[2].children[1].textContent,'50 % · Définitive');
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
  assert.deepEqual(navEvents.at(-1),['disconnect']);
  assert(get('session-state').hidden);assert.equal(get('session-state').textContent,'');
  let releaseSession;
  sessionPending=new Promise(r=>releaseSession=r);
  const delayed=get('refresh').onclick();
  events['ghde-chat-expired']();releaseSession();await delayed;
  assert(get('session').hidden);assert(get('session-state').hidden);assert.deepEqual(navEvents.at(-1),['disconnect']);
  console.log('PASS: live progress on load and both refresh buttons, busy handling, stale response invalidation');
})().catch(error=>{console.error(error);process.exitCode=1;});
