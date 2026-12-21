/* Exercise the actual evaluation history renderer with a minimal simulated DOM.
   No browser, Docker or external packages required. */
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../../src/ghde_labs/web/static/js/learning.js'),'utf8');
const start=source.indexOf('  function renderEvaluationHistory('),end=source.indexOf('  async function openParticipant(',start);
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
let state='draft',failOnce=true,postedFeedback='',historyRefreshes=0;
const calls=[];
function summary(id,i){return {id,number:2-i,state:id==='latest'?state:'draft',current:true,score_percent:80,status:'complete',created_at:'2026-12-21T11:00:00Z'};}
function record(id){
  const latest=id==='latest';
  const manual=rules.evaluator==='manual_rubric';
  return {...summary(id,latest?0:1),context:{rule:{configuration:rules}},
    result:{status:'complete',score_percent:80,earned_points:4,max_points:5,passed:true,criteria:[manual?{title:'Report',id:'report',description:'Read the report',comment:'Good documentation',artifact_ids:['a1'],state:'assessed',earned_points:4,max_points:5}:{title:'Criterion',id:'criterion',difficulty:2,state:'solved',earned_points:2,max_points:2}]},
    ready_for_transition:latest&&state!=='published',
    transition_block_reason:latest?null:'A newer evaluation exists. Open the latest result.',
    feedback:latest?postedFeedback:'',evidence:manual?{kind:'manual_rubric',artifacts:[{artifact_id:'a1',name:'report.txt'}]}:{observed_at:'2026-12-21T11:00:00Z',sha256:'0123456789abcdef'}};
}
const ev={base:'/api/v1/evaluation',percent:n=>n+' %',sessionUrl:id=>id,async api(url,action,data){
  calls.push({url,action,data});
  if(action==='evaluation-validate'){assert.equal(state,'draft');state='validated';postedFeedback=data.feedback;return record('latest');}
  if(action==='evaluation-publish'){assert.equal(state,'validated');assert.equal(data.confirmed,true);state='published';return record('latest');}
  const id=url.split('/').pop();assert(ids.includes(id));
  if(failOnce&&id==='latest'){failOnce=false;throw Error('Temporary failure');}
  return record(id);
}};
const sandbox={ev,evaluationExpanded:new Map(),row,root,enc:encodeURIComponent,
  el:(tag,text,cls)=>new Element(tag,text,cls),
  date:v=>v,scoreLabel:r=>r.score_percent+' %',
  confirm:()=>true,controls:()=>{},feedback:()=>{},run:fn=>fn(),
  evaluateTargets:()=>{},evaluationButton:(label,fn)=>{const b=new Element('button',label);b.addEventListener('click',fn);return b;},
  evaluation:{participants:[]},evaluationHistory:null,
  async loadScope(preserve){assert(preserve);historyRefreshes++;render();}
};
// Use the same button helper as the production file, including its click handler.
const buttonStart=source.indexOf('  function button('),buttonEnd=source.indexOf('  function payload(',buttonStart);
vm.createContext(sandbox);
const gradeStart=source.indexOf('  function gradeButton('),gradeEnd=source.indexOf('  function showEvaluation(',gradeStart);
vm.runInContext(source.slice(buttonStart,buttonEnd)+source.slice(gradeStart,gradeEnd)+source.slice(start,end),sandbox);
function render(){
  root.replaceChildren();
  sandbox.evaluation={participants:[{session_id:row.id,latest:{id:'latest'},editable:true}]};
  sandbox.evaluationHistory={results:ids.map(summary),has_more:false};
  sandbox.renderEvaluationHistory(root,row);
}
function getButton(text,within=root){
  const found=within.all(n=>n.tagName==='button'&&n.textContent===text);
  assert(found.length,'Missing '+text);return found[0];
}
function details(){return root.all(n=>n.id==='evaluation-result-latest')[0];}
const tick=()=>new Promise(resolve=>setImmediate(resolve));

(async()=>{
  render();
  assert.equal(calls.length,0,'Details must be opened explicitly.');
  await getButton('View details').click();
  assert(details()?.isConnected);
  assert(details().scrolled);
  assert.match(details().textContent,/Unable to open evaluation: Temporary failure/);
  await getButton('Retry details',details()).click();
  assert(getButton('Validate result',details()));
  assert.equal(details().parent.all(n=>n.tagName==='button'&&n.textContent==='Hide details').length,1);
  assert.equal(getButton('Hide details').attributes['aria-expanded'],'true');
  await getButton('Hide details').click();
  assert(!details());
  await getButton('View details').click();
  // Open the older evaluation; a local reason replaces mutation buttons.
  await getButton('View details').click();
  assert(!details());
  assert.match(root.textContent,/A newer evaluation exists/);
  assert(!root.all(n=>n.tagName==='button'&&n.textContent==='Validate result').length);
  await getButton('View details').click();
  const field=details().all(n=>n.tagName==='textarea')[0];field.value='Browser feedback';
  await getButton('Validate result',details()).click();await tick();
  assert.equal(state,'validated');
  assert(getButton('Publish result',details()));
  await getButton('Publish result',details()).click();await tick();
  assert.equal(state,'published');
  assert.equal(historyRefreshes,2);
  assert.match(details().textContent,/Feedback: Browser feedback/);
  assert(!details().all(n=>n.tagName==='button'&&n.textContent==='Publish result').length);
  rules={title:'Manual grade',evaluator:'manual_rubric',passing_threshold:70};
  state='draft';sandbox.evaluationExpanded.clear();render();
  await getButton('View details').click();
  assert.match(details().textContent,/Manual rubric/);
  assert.match(details().textContent,/Good documentation/);
  assert.match(details().textContent,/report.txt/);
  assert(getButton('Validate result',details()));
  console.log('PASS: automatic and manual inline result, local error and retry, hide/show, historical reason, validation and publication refresh.');
})().catch(error=>{console.error(error);process.exitCode=1;});
