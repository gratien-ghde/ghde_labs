/* Exercise the actual evaluation history renderer with a minimal simulated DOM.
   No browser, Docker or external packages required. */
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../../src/ghde_labs/web/static/js/learning.js'),'utf8');
const start=source.indexOf('  function evaluatorActionsId('),end=source.indexOf('  async function openParticipant(',start);
assert(start>=0&&end>start,'Evaluation history renderer not found');

class Element {
  constructor(tag,text,cls){
    this.tagName=tag;this.text=text===undefined?'':String(text);this.className=cls||'';
    this.children=[];this.parent=null;this.hidden=false;this.dataset={};this.attributes={};this.listeners={};
    this.root=false;this.disabled=false;this.value='';this.scrolled=false;
  }
  get textContent(){return this.text+this.children.map(n=>n.textContent).join('');}
  set textContent(value){this.text=String(value);this.replaceChildren();}
  get isConnected(){return this.root||!!this.parent?.isConnected;}
  append(...nodes){for(const node of nodes){node.remove();node.parent=this;this.children.push(node);}}
  insertBefore(node,anchor){node.remove();node.parent=this;const index=this.children.indexOf(anchor);assert(index>=0);this.children.splice(index,0,node);}
  replaceChildren(...nodes){for(const n of this.children)n.parent=null;this.children=[];this.append(...nodes);}
  remove(){if(this.parent){this.parent.children=this.parent.children.filter(n=>n!==this);this.parent=null;}}
  setAttribute(name,value){this.attributes[name]=String(value);}
  addEventListener(name,fn){this.listeners[name]=fn;}
  scrollIntoView(){this.scrolled=true;}
  click(){assert(!this.disabled);return this.listeners.click?.();}
  all(fn){return (fn(this)?[this]:[]).concat(...this.children.map(n=>n.all(fn)));}
}
const root=new Element('div');root.root=true;
const row={id:'session1',display_name:'Participant 1'};
const ids=['latest','older'];
let rules={title:'Application Security',scoring:{method:'weighted_difficulty'},passing_threshold:70};
let state='draft',failOnce=true,postedFeedback='',historyRefreshes=0,partial=false,autoInterim=false;
const calls=[],collections=[],assignments=[],configured=[];
function summary(id,i){return {id,evaluation_id:'eval',number:2-i,state:id==='latest'?state:'draft',current:true,score_percent:80,status:'complete',created_at:'2026-12-21T11:00:00Z'};}
function record(id){
  const latest=id==='latest';
  const manual=rules.evaluator==='manual_rubric';
  return {...summary(id,latest?0:1),context:{rule:{configuration:rules}},
    result:{status:'complete',score_percent:80,earned_points:4,max_points:5,passed:true,criteria:[manual?{title:'Report',id:'report',description:'Read the report',comment:'Good documentation',artifact_ids:['a1'],state:'assessed',earned_points:4,max_points:5}:{title:'Criterion',id:'criterion',difficulty:2,state:'solved',earned_points:2,max_points:2}]},
    ...(partial?{result:{status:'incomplete',score_percent:null,earned_points:null,max_points:null,passed:null,criteria:[{title:'Report',id:'report',comment:'Good documentation',artifact_ids:[],state:'assessed',earned_points:4,max_points:5},{title:'Pending',id:'pending',comment:'',artifact_ids:[],state:'not_assessed',earned_points:null,max_points:5}]},provisional:{score_percent:40,earned_points:4,max_points:10},ready_for_partial_publication:latest&&state==='draft'}:{}),
    ready_for_transition:!partial&&latest&&state!=='published',
    transition_block_reason:latest?null:'A newer evaluation exists. Open the latest result.',
    feedback:latest?postedFeedback:'',evidence:manual?{kind:'manual_rubric',artifacts:[{artifact_id:'a1',name:'report.txt'}]}:{observed_at:'2026-12-21T11:00:00Z',sha256:'0123456789abcdef'}};
}
const ev={base:'/api/v1/evaluation',percent:n=>n+' %',sessionUrl:id=>id,async api(url,action,data){
  calls.push({url,action,data});
  if(action==='evaluation-validate'){assert.equal(state,'draft');state='validated';postedFeedback=data.feedback;return record('latest');}
  if(action==='evaluation-publish-partial'){assert(partial||autoInterim);assert.equal(state,'draft');assert.equal(data.confirmed,true);state='published';postedFeedback=data.feedback;return record('latest');}
  if(action==='evaluation-publish'){assert.equal(state,'validated');assert.equal(data.confirmed,true);state='published';return record('latest');}
  const id=url.split('/').pop();assert(ids.includes(id));
  if(failOnce&&id==='latest'){failOnce=false;throw Error('Temporary failure');}
  return record(id);
}};
const cfg={mode:'instructor_led',revision:7,editable:true,configuration:{'juice-shop':{mode:'selected',keys:['one','two']}}};
const PROVIDERS={'juice-shop':{label:'Juice Shop',unit:'challenges',exercise:'APPSEC-JUICE-ASSIGNED'}};
const selectors={'learning-group':{value:'group1'},'learning-lab':{value:'GHDE-APPSEC-001'}};
let navigated;
const policyDialogs=[];
const sandbox={ev,PROVIDERS,detailId:null,evaluatorSelection:new Map(),navigateLearning:view=>{navigated=view;},$:id=>root.all(n=>n.id===id)[0]||selectors[id],scope:{group_id:'group1',lab_id:'GHDE-APPSEC-001'},pedagogy:null,challengeDetails:new WeakMap(),evaluationExpanded:new Map(),evaluationHistoryOpen:new Map(),composite:null,row,root,enc:encodeURIComponent,
  el:(tag,text,cls)=>new Element(tag,text,cls),
  date:v=>v,scoreLabel:r=>r.score_percent+' %',chip:s=>new Element('span',s),
  progressBar:(n,total)=>new Element('progress',n+'/'+total),
  completion:(target,c)=>target.append(new Element('div',c.title+' '+c.completed+'/'+c.total+' '+c.unit)),
  sessionPath:sid=>'/api/v1/learning/sessions/'+sid,
  collectAssigned:async(provider,ids)=>collections.push({provider,ids:[...ids]}),
  api:async(url,action,data)=>{
    if(action){assignments.push({url,action,data:JSON.parse(JSON.stringify(data))});return {};}
    calls.push({url});assert.match(url,/\/sessions\/session1\/attempts\/obs\/progress$/);return {challenges:[]};
  },
  renderChallengeDetail:(target)=>target.append(new Element('p','Stored challenge detail')),
  window:{GHDEAssignmentDialog:{open:async(config,title,opts,save)=>{assert.equal(config,cfg);await save({mode:'instructor_led',configuration:cfg.configuration});}},GHDEEvaluationPolicies:{open:async(sid,eid)=>{policyDialogs.push([sid,eid]);}}},

  confirm:()=>true,controls:()=>{},feedback:()=>{},run:fn=>fn(),
  evaluateTargets:()=>{},evaluationButton:(label,fn,disabled=false)=>{const b=new Element('button',label);b.disabled=disabled;b.dataset.unavailable=String(disabled);b.addEventListener('click',fn);return b;},
  evaluation:{participants:[]},evaluationHistory:null,
  async loadScope(preserve){assert(preserve);historyRefreshes++;render();}
};
// Use the same button helper as the production file, including its click handler.
const buttonStart=source.indexOf('  function button('),buttonEnd=source.indexOf('  function payload(',buttonStart);
vm.createContext(sandbox);
const gradeStart=source.indexOf('  function gradeButton('),gradeEnd=source.indexOf('  function showEvaluation(',gradeStart);
const providerStart=source.indexOf('  function renderProviderControls('),providerEnd=source.indexOf('  function renderCorrections(',providerStart);
const toggleStart=source.indexOf('  function closeChallengeDetail('),toggleEnd=source.indexOf('  function renderChallengeDetail(',toggleStart);
const collectStart=source.indexOf('  function collectButton('),collectEnd=source.indexOf('  function progressBar(',collectStart);
const progressStart=source.indexOf('  function progression('),progressEnd=source.indexOf('  function renderPedagogy(',progressStart);
vm.runInContext(source.split('\n').filter(line=>line.includes('const ghdeT=')||line.includes('const ghdeStatus=')||line.includes('const ghdeError=')).join('\n'),sandbox);
vm.runInContext(source.slice(buttonStart,buttonEnd)+source.slice(gradeStart,gradeEnd)+source.slice(start,end)+source.slice(providerStart,providerEnd)+source.slice(toggleStart,toggleEnd)+source.slice(collectStart,collectEnd)+source.slice(progressStart,progressEnd),sandbox);
function render(){
  root.replaceChildren();
  sandbox.evaluation={participants:[{session_id:row.id,evaluation_id:'eval',evaluator_kind:rules.evaluator||'juice_shop',configuration:{configuration:{evaluator:rules.evaluator||'juice_shop'}},latest:record('latest'),editable:true}]};
  sandbox.evaluationHistory={results:ids.map(summary),has_more:false};
  sandbox.renderEvaluationHistory(root,row);
}
function getButton(text,within=root){
  const found=within.all(n=>n.tagName==='button'&&n.textContent===text);
  assert(found.length,'Missing '+text);return found[0];
}
function details(){return root.all(n=>n.id==='evaluation-result-latest')[0];}
function assertReadOnlyHistory(detail){
  assert(detail?.isConnected,'History detail is visible');
  assert.equal(detail.all(n=>n.tagName==='textarea').length,0);
  for(const label of ['Publish partial result','Validate final result','Publish final result']){
    assert.equal(detail.all(n=>n.tagName==='button'&&n.textContent===label).length,0);
  }
}
function assertSingleAction(label){
  assert.equal(root.all(n=>n.tagName==='button'&&n.textContent===label).length,1);
  assert.equal(root.all(n=>n.tagName==='textarea').length,label==='Publish final result'?0:1);
}
const tick=()=>new Promise(resolve=>setImmediate(resolve));

(async()=>{
  render();
  assert.equal(calls.length,0,'Details must be opened explicitly.');
  await getButton('View details').click();
  assert(details()?.isConnected);
  assert(details().scrolled);
  assert.match(details().textContent,/Unable to open evaluation: Temporary failure/);
  await getButton('Retry details',details()).click();
  assertReadOnlyHistory(details());
  assertSingleAction('Validate final result');
  assert.equal(details().parent.all(n=>n.tagName==='button'&&n.textContent==='Hide details').length,1);
  assert.equal(getButton('Hide details').attributes['aria-expanded'],'true');
  await getButton('Hide details').click();
  assert(!details());
  await getButton('View details').click();
  // Open the older evaluation; its history remains entirely read-only.
  await getButton('View details').click();
  assert(!details());
  assertReadOnlyHistory(root.all(n=>n.id==='evaluation-result-older')[0]);
  assertSingleAction('Validate final result');
  await getButton('View details').click();
  const field=root.all(n=>n.tagName==='textarea')[0];field.value='Browser feedback';
  await getButton('Validate final result').click();await tick();
  assert.equal(state,'validated');
  assertReadOnlyHistory(details());
  assertSingleAction('Publish final result');
  await getButton('Publish final result').click();await tick();
  assert.equal(state,'published');
  assert.equal(historyRefreshes,2);
  assert.match(details().textContent,/Feedback: Browser feedback/);
  assert(!details().all(n=>n.tagName==='button'&&n.textContent==='Publish final result').length);
  rules={title:'Manual grade',evaluator:'manual_rubric',passing_threshold:70};
  state='draft';sandbox.evaluationExpanded.clear();render();
  await getButton('View details').click();
  assert.match(details().textContent,/Manual rubric/);
  assert.match(details().textContent,/Good documentation/);
  assert.match(details().textContent,/report.txt/);
  assertReadOnlyHistory(details());
  assertSingleAction('Validate final result');
  partial=true;state='draft';render();await tick();
  assertReadOnlyHistory(details());
  assertSingleAction('Publish partial result');
  assert.match(details().textContent,/4 \/ 10 points \(full rubric\)/);
  await getButton('Publish partial result').click();await tick();
  assert.equal(state,'published');assert(calls.some(c=>c.action==='evaluation-publish-partial'));
  // Current evaluator cards contain their own controls and history. Retain
  // the existing per-participant history API and partition by stable ID.
  sandbox.evaluationExpanded.clear();sandbox.evaluationHistoryOpen.clear();
  row.learning=cfg;row.state='RUNNING';
  const automatic={session_id:row.id,evaluation_id:'juice',evaluator_title:'Juice grading',configuration:{configuration:{evaluator:'juice_shop'}},enabled:true,editable:true,latest:{id:'latest',score_percent:20,status:'complete',state:'draft',ready_for_transition:true,ready_for_partial_publication:true,provisional:{score_percent:20,earned_points:1,max_points:5}},context_token:'a'};
  const manual={session_id:row.id,evaluation_id:'manual',evaluator_title:'Manual grading',configuration:{configuration:{evaluator:'manual_rubric'}},enabled:true,editable:true,context_token:'m'};
  const evaluationViews={evaluations:[{evaluator:'juice_shop',participants:[automatic]},{evaluator:'manual_rubric',participants:[manual]}]};
  sandbox.evaluation=evaluationViews;
  sandbox.pedagogy={providers:{'juice-shop':{participants:[{session_id:row.id,display_name:row.display_name,status:'collected',selection:cfg.configuration['juice-shop'],summary:{solved:1,available_count:2,missing:0,disabled:0,unknown:0},attempt_id:'obs'}]}}};
  sandbox.composite={participants:[{session_id:row.id,components:[{id:'manual',title:'Manual grading',completed:1,total:3,unit:'criteria'}]}]};
  sandbox.evaluationHistory={results:[{...summary('latest',0),evaluation_id:'juice',title:'Juice grading'},{...summary('older',1),evaluation_id:'manual',title:'Manual grading'}],has_more:true};
  const cards=()=>root.all(n=>n.className.includes('learning-evaluator-card'));
  let attachedRequests=[];
  const renderCards=()=>{root.replaceChildren();sandbox.renderEvaluationHistory(root,row,attachedRequests);};
  renderCards();
  assert.equal(cards().length,2);
  const [juice,report]=cards();
  assert.equal(juice.hidden,false);assert.equal(report.hidden,false);
  await getButton('Workflow policy',juice).click();
  await getButton('Workflow policy',report).click();
  assert.deepEqual(policyDialogs,[[row.id,'juice'],[row.id,'manual']]);
  assert.match(juice.textContent,/Automatic scoring/);
  assert.match(report.textContent,/Manual scoring/);
  const tabs=()=>root.all(n=>n.className.includes('learning-evaluator-tabs'))[0];
  await getButton('Manual grading',tabs()).click();
  assert.equal(juice.hidden,false);assert.equal(report.hidden,false);assert(report.scrolled);
  await getButton('Juice grading',tabs()).click();
  assert.equal(juice.hidden,false);assert.equal(report.hidden,false);assert(juice.scrolled);
  assert.match(root.textContent,/2 assigned evaluators/);
  assert.equal(getButton('Manual grading',tabs()).attributes['aria-controls'],report.id);

  assert(getButton('Publish partial result',juice));
  assert(getButton('Validate final result',juice));
  assert(!report.all(n=>n.textContent==='Publish partial result'&&n.tagName==='button').length);

  assert.match(juice.textContent,/1 \/ 2 challenges/);assert.match(report.textContent,/1\/3 criteria/);
  assert.equal(root.all(n=>n.textContent==='Collect Juice Shop'&&n.tagName==='button').length,1);
  assert.equal(report.all(n=>n.textContent==='Show challenges').length,0);
  assert.match(juice.textContent,/Juice grading · #2/);assert.doesNotMatch(juice.textContent,/Manual grading · #1/);
  assert.match(report.textContent,/Manual grading · #1/);assert.doesNotMatch(report.textContent,/Juice grading · #2/);
  assert.equal(juice.all(n=>n.tagName==='details')[0].open,false);
  const toggle=getButton('Show challenges',juice);await toggle.click();
  assert.match(juice.textContent,/Stored challenge detail/);assert.equal(toggle.textContent,'Hide challenges');assert.equal(toggle.attributes['aria-expanded'],'true');
  await toggle.click();assert.doesNotMatch(juice.textContent,/Stored challenge detail/);
  await getButton('Collect Juice Shop',juice).click();
  assert.deepEqual(collections.at(-1),{provider:'juice-shop',ids:['session1']});
  ev.configure=async(url,title)=>configured.push({url,title});
  await getButton('Configure evaluation',juice).click();assert.equal(configured.at(-1).title,'Juice grading — Participant 1');
  // The actual assignment dialog callback preserves the exact revision and
  // session identity rather than changing grading rules.
  const before=assignments.length;
  const previousLoad=sandbox.loadScope;sandbox.loadScope=async()=>{};
  await getButton('Configure challenges',juice).click();
  assert.equal(assignments.length,before+1);
  assert.deepEqual(assignments.at(-1).data.targets,[{session_id:row.id,revision:7}]);
  assert.equal(assignments.at(-1).action,'learning-configure');
  sandbox.loadScope=previousLoad;
  const oldAPI=ev.api;
  ev.api=async(url)=>{assert.match(url,/results\?offset=50$/);return {results:[{...summary('removed',2),evaluation_id:'removed',title:'Retired grading'}],has_more:false};};
  await getButton('Load older results (all evaluators)').click();
  assert.equal(cards().length,3);assert.match(cards()[2].textContent,/Retired grading/);assert(cards().every(card=>!card.hidden));
  ev.api=oldAPI;
  // Assigned manual evaluators must be visible even when no historical result exists.
  sandbox.evaluationHistory={results:[],has_more:false};renderCards();
  assert.equal(cards().length,2);assert(cards().every(card=>!card.hidden));
  assert(getButton('Evaluate',cards()[1]));
  assert.match(cards()[1].textContent,/No evaluation yet/);
  // A locked assignment is read-only and an absent evaluator does not hide
  // the independent objective configuration/observation.
  autoInterim=true;partial=false;state='draft';
  sandbox.evaluation=evaluationViews;renderCards();
  await getButton('Publish partial result',cards()[0]).click();await tick();
  assert.equal(state,'published');
  assert(calls.some(c=>c.action==='evaluation-publish-partial'));
  state='draft';autoInterim=false;
  sandbox.evaluation=evaluationViews;automatic.latest={...automatic.latest,state:'draft'};renderCards();
  await getButton('Validate final result',cards()[0]).click();await tick();
  assert.equal(state,'validated');
  automatic.latest={...automatic.latest,state:'validated',ready_for_partial_publication:false,ready_for_transition:true};
  sandbox.evaluation=evaluationViews;renderCards();
  await getButton('Publish final result',cards()[0]).click();await tick();
  assert.equal(state,'published');
  // A fully assessed manual draft must expose both publication modes in its card.
  state='draft';autoInterim=true;partial=false;
  manual.latest={id:'latest',status:'complete',state:'draft',current:true,ready_for_partial_publication:true,ready_for_transition:true,provisional:{score_percent:80,earned_points:80,max_points:100}};
  sandbox.evaluation=evaluationViews;renderCards();
  assert(getButton('Validate final result',cards()[1]));
  await getButton('Publish partial result',cards()[1]).click();await tick();
  assert.equal(state,'published');
  manual.latest={...manual.latest,state:'published',publication_kind:'partial',ready_for_partial_publication:false,ready_for_transition:false};
  sandbox.evaluation=evaluationViews;renderCards();
  assert(getButton('Evaluate',cards()[1]));
  // Real trainer review card and transitions, mounted next to the correct
  // evaluator. Other sessions, automatic evaluators and closed history do not
  // get attached actions. The existing grade button keeps the request context.
  const reviewStart=source.indexOf('  const reviewPath='),reviewEnd=source.indexOf('  let reviewGeneration=',reviewStart);
  vm.runInContext(source.slice(reviewStart,reviewEnd),sandbox);
  const request={id:'review1',session_id:row.id,evaluation_id:'manual',group_id:'group1',lab_id:'GHDE-APPSEC-001',title:'Manual grading',display_name:row.display_name,status:'pending',current:true,can_complete:false,criteria:[{id:'report',title:'Report criterion'}],comment:'Please assess this',artifact_id:'a1',context_token:'m'};
  const otherSession={...request,id:'review2',session_id:'other'};
  const otherEvaluator={...request,id:'review3',evaluation_id:'removed'};
  const closedRequest={...request,id:'review4',status:'completed',can_complete:false};
  attachedRequests=[request,otherSession,otherEvaluator,closedRequest];
  sandbox.scope.sessions=[row];
  manual.latest={id:'latest',status:'complete',state:'draft',current:true,ready_for_partial_publication:true,ready_for_transition:true,provisional:{score_percent:80,earned_points:80,max_points:100}};
  sandbox.evaluation=evaluationViews;state='draft';autoInterim=true;
  const savedLoad=sandbox.loadScope;
  sandbox.loadDetail=async()=>renderCards();
  let refreshed=0;sandbox.loadReviewRequests=async()=>{refreshed++;};
  let openedRequest;
  ev.openManual=async(sid,name,onSaved,eid,req)=>{
    assert.equal(sid,row.id);assert.equal(eid,'manual');assert.equal(req.id,request.id);
    openedRequest=req;await onSaved({id:'latest'});
  };
  sandbox.loadScope=async()=>{
    if(state==='published'){
      manual.latest={...manual.latest,state:'published',publication_kind:'partial',ready_for_partial_publication:false,ready_for_transition:false};
      request.can_complete=true;request.published_version=2;
    }
    renderCards();
  };
  ev.api=async(url,action,data)=>{
    if(action==='evaluation-request-review'||action==='evaluation-request-complete'){
      assert.equal(url,'/api/v1/evaluation/requests/session1/review1/'+(action.endsWith('review')?'review':'complete'));
      if(action.endsWith('review'))request.status='reviewing';
      else{assert(request.can_complete);request.status='completed';}
      return request;
    }
    return oldAPI(url,action,data);
  };
  renderCards();
  const attached=()=>root.all(n=>n.className.includes('learning-review-attached'));
  assert.equal(attached().length,1);
  assert(cards()[1].all(n=>n===attached()[0]).length);
  assert.match(attached()[0].textContent,/Report criterion/);
  assert.match(attached()[0].textContent,/Please assess this/);
  assert(getButton('Complete request',attached()[0]).disabled);
  assert.equal(getButton('Complete request',attached()[0]).dataset.unavailable,'true');
  await getButton('Manual grading · Request',tabs()).click();
  await getButton('Evaluate',cards()[1]).click();await tick();
  assert.equal(cards()[1].hidden,false);assert.equal(navigated,'evaluation');
  assert.equal(request.status,'reviewing');assert.equal(openedRequest.artifact_id,'a1');
  assert.match(attached()[0].textContent,/In review/);
  await getButton('Publish partial result',cards()[1]).click();await tick();
  assert(!getButton('Complete request',attached()[0]).disabled);
  assert(attached()[0].scrolled);
  assert.match(attached()[0].textContent,/Published evaluation #2/);
  await getButton('Complete request',attached()[0]).click();await tick();
  assert.equal(request.status,'completed');assert.equal(attached().length,0);assert.equal(refreshed,2);
  assert.match(cards()[1].textContent,/Evaluation request completed/);
  // A stale request remains visible and cancellable, never completable.
  request.status='reviewing';request.current=false;request.can_complete=false;
  renderCards();assert(getButton('Complete request',attached()[0]).disabled);
  assert.match(attached()[0].textContent,/Rubric, assignment or session changed/);
  assert(!getButton('Cancel request',attached()[0]).disabled);
  attachedRequests=[];ev.api=oldAPI;sandbox.loadScope=savedLoad;
  // Current API capability projections use the same four actions and retain
  // the last observation separately from definition consultation.
  const common={can_consult:true,can_collect:true,can_configure:true,can_evaluate:true,can_observe:true};
  automatic.actions={...common,scoring_mode:'automatic',evaluation_handler:'automatic_draft',
    collection_kind:'observation',collection_format:'json',collection_token:'juice-token'};
  manual.actions={...common,scoring_mode:'manual',evaluation_handler:'manual_rubric',
    collection_kind:'deliverables',collection_format:'zip',collection_token:'report-token'};
  ev.workspaceUrl=(sid,eid)=>'/workspace/'+sid+'/'+eid;
  ev.consult=async()=>{};ev.configureWorkspace=async()=>{};
  sandbox.saveDownload=async()=>{};
  renderCards();
  for(const card of cards().slice(0,2)){
    for(const label of ['Consult evaluation','Collect data','Configure evaluation'])assert(getButton(label,card));
    assert(!card.all(n=>n.textContent==='Collect Juice Shop'&&n.tagName==='button').length);
    assert(!card.all(n=>n.textContent==='Configure challenges'&&n.tagName==='button').length);
  }
  assert(getButton('Evaluate',cards()[0]));
  const observationReads=[];
  ev.api=async(url,action)=>{
    assert.equal(action,undefined);observationReads.push(url);
    const eid=url.split('/').at(-2);
    const report=eid==='manual';
    const latest=record('latest');
    latest.context={rule:{configuration:report?{title:'Manual grading',evaluator:'manual_rubric',passing_threshold:70}:{title:'Juice Shop',evaluator:'juice_shop',scoring:{method:'weighted_difficulty'},passing_threshold:70}}};
    latest.result.criteria=report?[{title:'Report quality',id:'quality',description:'Quality criteria',comment:'Detailed trainer feedback',artifact_ids:[],state:'assessed',earned_points:4,max_points:5}]:[{title:'Challenge status',id:'objective',difficulty:2,state:'solved',earned_points:2,max_points:2}];
    return {session_id:row.id,evaluation_id:eid,assessment:latest,observation:report?
      {kind:'deliverables',status:'collected',data:{deliverables:[{path:'livrable/rapport.pdf',required:true,status:'collected',artifact:{name:'rapport.pdf',kind:'file',source_bytes:10}}]}}:
      {kind:'challenges',status:'collected',data:{challenges:[]}}};
  };
  for(const [i,expected] of [[0,'Challenge status'],[1,'Report quality']]){
    const card=cards()[i],trigger=getButton('Show last observation',card);
    assert.equal(trigger.parent.parent.className,'learning-evaluator-summary');
    assert.equal(trigger.parent.parent.children[0].className,'learning-evaluator-scores');
    await trigger.click();
    assert.equal(trigger.textContent,'Hide last observation');
    const detail=card.all(n=>n.className.includes('learning-evaluator-observation-details'))[0];
    assert(!detail.hidden);assert.match(detail.textContent,/Latest evaluation result/);
    assert(detail.textContent.includes(expected));
    assert(!detail.all(n=>n.tagName==='button').length);
    if(i===1){assert.match(detail.textContent,/Detailed trainer feedback/);assert.match(detail.textContent,/livrable\/rapport.pdf/);}
    await trigger.click();assert(detail.hidden);assert.equal(trigger.textContent,'Show last observation');
  }
  assert.deepEqual(observationReads,['/workspace/session1/juice/observation','/workspace/session1/manual/observation']);
  ev.api=oldAPI;
  cfg.editable=false;cfg.locked=true;sandbox.evaluation=null;sandbox.evaluationHistory=null;
  renderCards();
  assert.equal(cards().length,1);assert(getButton('Configure challenges').disabled);
  assert(getButton('Collect Juice Shop'));assert.match(cards()[0].textContent,/locked after provisioning/);
  selectors['learning-evaluation-error']={textContent:'Temporary evaluation API failure'};
  renderCards();assert.match(root.textContent,/Evaluator list unavailable: Temporary evaluation API failure/);
  delete selectors['learning-evaluation-error'];
  row.withdrawn=true;renderCards();
  assert.equal(root.all(n=>n.tagName==='button'&&n.textContent==='Collect Juice Shop').length,0);
  assert(getButton('Configure challenges').disabled);
  console.log('PASS: all evaluator cards visible, direct shortcuts, per-evaluator history, shared pagination, assigned scoped controls, locked/withdrawn fallback, unchanged publication workflow, and attached review requests.');
})().catch(error=>{console.error(error);process.exitCode=1;});
