/* Exercise the evaluator selection and grading dialogs with a minimal DOM. */
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
class Element {
  constructor(tag){this.tagName=tag;this.children=[];this.parent=null;this.listeners={};this.textContent='';this.value='';this.checked=false;this.disabled=false;this.validity={valid:true};}
  append(...nodes){for(const node of nodes){node.parent=this;this.children.push(node);}}
  replaceChildren(...nodes){this.children=[];this.append(...nodes);}
  addEventListener(name,fn){(this.listeners[name]??=[]).push(fn);}
  setAttribute(){}
  showModal(){this.open=true;}
  close(){this.open=false;(this.listeners.close||[]).forEach(fn=>fn());}
  remove(){if(this.parent)this.parent.children=this.parent.children.filter(x=>x!==this);}
  reportValidity(){return true;}
  get selectedOptions(){return this.children.filter(c=>c.selected);}
  find(fn){return (fn(this)?[this]:[]).concat(...this.children.flatMap(n=>n.find(fn)));}
}
const body=new Element('body'),window={},calls=[];
let manualDraft=null;
const document={body,createElement:tag=>new Element(tag)};
const selection={token:'TOKEN',editable:true,evaluators:[
  {id:'automatic',title:'Automatic',enabled:true,default_enabled:true,evaluator:'juice_shop'},
  {id:'report',title:'Report',enabled:false,default_enabled:false,evaluator:'manual_rubric'}]};
async function fetch(url,opts){
  calls.push({url,opts});
  let result;
  if(url.endsWith('/selection')){
    if(opts.method==='POST')result={};
    else result=selection;
  }else if(url.endsWith('/workspace/coding/catalogue')){
    result={items:[{id:'a',title:'Alpha',availability:'listed'},{id:'b',title:'Beta',availability:'listed'},{id:'c',title:'Disabled',availability:'disabled'}]};
  }else if(url.endsWith('/configuration?evaluation_id=coding')){
    result=opts.method==='POST'?{}:{supported:true,editable:true,token:'CODING',source:'participant',
      capabilities:{configuration_editor:'coding_stages'},configuration:{id:'coding',title:'Coding',evaluator:'juice_shop_coding',
      default_difficulties:{find_it:3,fix_it:4},scoring:{method:'weighted_stages',weights:{find_it:40,fix_it:60}},
      passing_threshold:70,challenges:[{id:'a'}]}};
  }else if(url.includes('/workspace/')){
    const report=url.endsWith('/report');
    result={schema_version:1,title:report?'Report':'Automatic',assigned:true,source:'yaml',passing_threshold:70,
      actions:{can_configure:true,content_editor:report?null:'assignment'},
      content:{mode:'selected',source:report?'effective_rubric':'runtime_catalogue',complete:true,
        items:[{id:'one',title:report?'Criterion':'Challenge',max_points:10}]}};
  }else if(url.endsWith('/configuration?evaluation_id=report')){
    result=opts.method==='POST'?{}:{supported:true,editable:true,token:'RULE',source:'yaml',
      configuration:{title:'Manual evaluation',evaluator:'manual_rubric',passing_threshold:70,
        criteria:[{id:'one',title:'Criterion',description:'Description',max_points:10}]}};
  }else if(url.endsWith('/manual-results?evaluation_id=report')){
    if(opts.method==='POST'){
      manualDraft=JSON.parse(opts.body).scores.map(c=>({id:c.id,earned_points:c.points,comment:c.comment,artifact_ids:c.artifact_ids}));result={id:'RESULT'};
    }else result={configuration:{criteria:[{id:'one',title:'Report',description:'Description',max_points:10},{id:'two',title:'Second',description:'',max_points:10},{id:'three',title:'Third',description:'',max_points:10}]},context_token:'CTX',expected_result_id:manualDraft?'RESULT':null,draft:manualDraft,artifacts:[]};
  }else throw Error('Unexpected '+url);
  return {ok:true,json:async()=>result};
}
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../src/ghde_labs/web/static/js/evaluation.js'),'utf8'),
  {window,document,fetch,encodeURIComponent,JSON,Number,Date,Map,Set,console,confirm:()=>true});
(async()=>{
  await window.GHDEEvaluation.configure('/api/v1/evaluation/sessions/sid/configuration?evaluation_id=coding','Coding');
  const coding=body.children[0],codingChecks=coding.find(x=>x.type==='checkbox'),codingInputs=coding.find(x=>x.type==='number');
  assert.equal(codingChecks.length,3);assert(codingChecks[0].checked);assert(codingChecks[2].disabled);
  assert.equal(Number(codingInputs[0].value),3);assert.equal(Number(codingInputs[1].value),4);
  codingChecks[1].checked=true;codingChecks[1].onchange();
  codingInputs[8].value='6'; // Beta Fix It override
  const codingForm=coding.find(x=>x.tagName==='form')[0];
  await codingForm.onsubmit({preventDefault(){}});
  const codingSave=JSON.parse(calls.at(-1).opts.body);
  assert.equal(codingSave.expected_token,'CODING');
  assert.deepEqual(codingSave.settings.challenges,[{id:'a'},{id:'b',fix_it_difficulty:6}]);
  assert.deepEqual(codingSave.settings.scoring.weights,{find_it:40,fix_it:60});
  let saved=0;
  await window.GHDEEvaluation.configureSelection('sid','Participant',()=>{saved++;});
  const d=body.children[0],form=d.find(x=>x.tagName==='form')[0],checks=d.find(x=>x.type==='checkbox');
  assert.equal(checks.length,2);assert.equal(checks[0].checked,true);assert.equal(checks[1].checked,false);
  checks[0].checked=false;checks[1].checked=true;
  await form.onsubmit({preventDefault(){}});
  assert.equal(saved,1);
  assert.deepEqual(JSON.parse(calls.at(-1).opts.body),{expected_token:'TOKEN',evaluation_ids:['report']});
  assert.equal(calls.at(-1).opts.headers['X-GHDE-Action'],'evaluation-selection');
  await window.GHDEEvaluation.openManual('sid','Participant',r=>{assert.equal(r.id,'RESULT');saved++;},'report');
  const grade=body.children[0],gradeForm=grade.find(x=>x.tagName==='form')[0];
  const assessed=grade.find(x=>x.type==='checkbox'),points=grade.find(x=>x.type==='number');
  const progress=grade.find(x=>x.tagName==='progress')[0];
  assert.equal(assessed.length,3);assert(points.every(x=>x.disabled&&!x.required));assert.equal(progress.value,0);
  assessed[0].checked=true;assessed[0].onchange();
  assert(!points[0].disabled&&points[0].required);
  const previousCallCount=calls.length;
  await gradeForm.onsubmit({preventDefault(){}});
  assert.equal(calls.length,previousCallCount,'Checked criterion requires a valid score');
  points[0].value='7.5';points[0].oninput();
  assert(grade.find(x=>x.textContent.includes('Provisional score preview: 25 %')&&x.textContent.includes('7.5 / 30 points')).length);
  points[0].value='0';points[0].oninput();
  grade.find(x=>x.tagName==='textarea')[0].value='Good work';
  assert.equal(progress.value,1);
  assert(grade.find(x=>x.textContent.includes('1 / 3 criteria')).length);
  assert(grade.find(x=>x.textContent.includes('Provisional score preview')).length);
  assert(!grade.find(x=>x.textContent.includes('Exclude from this evaluation')).length);
  await gradeForm.onsubmit({preventDefault(){}});
  assert.equal(saved,2);
  assert.deepEqual(JSON.parse(calls.at(-1).opts.body),{context_token:'CTX',expected_result_id:null,scores:[{id:'one',points:0,comment:'Good work',artifact_ids:[]},{id:'two',points:null,comment:'',artifact_ids:[]},{id:'three',points:null,comment:'',artifact_ids:[]}]});
  await window.GHDEEvaluation.openManual('sid','Participant',()=>{saved++;},'report');
  const reopened=body.children[0],rechecks=reopened.find(x=>x.type==='checkbox'),repoints=reopened.find(x=>x.type==='number');
  assert.equal(rechecks[0].checked,true);assert.equal(rechecks[1].checked,false);assert.equal(Number(repoints[0].value),0);
  assert.equal(reopened.find(x=>x.tagName==='progress')[0].value,1);
  rechecks[0].checked=false;rechecks[0].onchange();
  assert.equal(repoints[0].value,'');assert(repoints[0].disabled);
  assert.equal(reopened.find(x=>x.tagName==='progress')[0].value,0);
  await reopened.find(x=>x.tagName==='form')[0].onsubmit({preventDefault(){}});
  assert.equal(saved,3);
  assert(JSON.parse(calls.at(-1).opts.body).scores.every(c=>c.points===null));
  await window.GHDEEvaluation.openManual('sid','Participant',()=>{},'report');
  const full=body.children[0],fullChecks=full.find(x=>x.type==='checkbox'),fullPoints=full.find(x=>x.type==='number');
  for(let i=0;i<fullChecks.length;i++){fullChecks[i].checked=true;fullChecks[i].onchange();fullPoints[i].value='8';fullPoints[i].oninput();}
  assert.equal(full.find(x=>x.tagName==='progress')[0].value,3);
  assert(full.find(x=>x.textContent.includes('Provisional score preview: 80 %')).length);
  assert(!full.find(x=>x.textContent.includes('Final score preview')).length);
  full.close();
  await window.GHDEEvaluation.configure('/api/v1/evaluation/sessions/sid/configuration?evaluation_id=report','Rules');
  const edit=body.children[0],editForm=edit.find(x=>x.tagName==='form')[0];
  const titleField=edit.find(x=>x.tagName==='label'&&x.textContent==='Evaluation title')[0].children[0];
  assert.equal(titleField.value,'Manual evaluation');titleField.value='Exercise review';
  editForm.onsubmit({preventDefault(){}});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(JSON.parse(calls.at(-1).opts.body).settings.title,'Exercise review');
  await window.GHDEEvaluation.consult('sid','automatic','Participant');
  let workspace=body.children[0];
  assert(workspace.find(x=>x.textContent==='Challenge').length);
  assert(workspace.find(x=>x.textContent==='10 points maximum').length);
  workspace.close();
  await window.GHDEEvaluation.consult('sid','report','Participant');
  workspace=body.children[0];assert(workspace.find(x=>x.textContent==='Criterion').length);workspace.close();
  let contentOpened=0;
  await window.GHDEEvaluation.configureWorkspace('sid','automatic','Participant',()=>{},()=>{contentOpened++;});
  workspace=body.children[0];
  assert(workspace.find(x=>x.textContent==='Configure scoring').length);
  await workspace.find(x=>x.textContent==='Configure content')[0].onclick();
  assert.equal(contentOpened,1);
  await window.GHDEEvaluation.configureWorkspace('sid','report','Participant',()=>{},()=>{throw Error('Rubric has a single editor');});
  workspace=body.children[0];
  assert(workspace.find(x=>x.textContent==='Evaluation title').length);
  workspace.close();
  console.log('PASS: independent evaluator selection, partial manual drafts, zero points, reopening, unassessing and customizable title');
})().catch(error=>{console.error(error);process.exitCode=1;});
