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
  }else if(url.endsWith('/configuration?evaluation_id=report')){
    result=opts.method==='POST'?{}:{supported:true,editable:true,token:'RULE',source:'yaml',
      configuration:{title:'Manual evaluation',evaluator:'manual_rubric',passing_threshold:70,
        criteria:[{id:'one',title:'Criterion',description:'Description',max_points:10}]}};
  }else if(url.endsWith('/manual-results?evaluation_id=report')){
    if(opts.method==='POST')result={id:'RESULT'};
    else result={configuration:{criteria:[{id:'one',title:'Report',description:'Description',max_points:10}]},context_token:'CTX',expected_result_id:null,draft:null,artifacts:[]};
  }else throw Error('Unexpected '+url);
  return {ok:true,json:async()=>result};
}
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../src/ghde_labs/web/static/js/evaluation.js'),'utf8'),
  {window,document,fetch,encodeURIComponent,JSON,Number,Date,Map,Set,console,confirm:()=>true});
(async()=>{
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
  grade.find(x=>x.type==='number')[0].value='7.5';
  grade.find(x=>x.tagName==='textarea')[0].value='Good work';
  await gradeForm.onsubmit({preventDefault(){}});
  assert.equal(saved,2);
  assert.deepEqual(JSON.parse(calls.at(-1).opts.body),{context_token:'CTX',expected_result_id:null,scores:[{id:'one',points:7.5,comment:'Good work',artifact_ids:[]}]});
  await window.GHDEEvaluation.configure('/api/v1/evaluation/sessions/sid/configuration?evaluation_id=report','Rules');
  const edit=body.children[0],editForm=edit.find(x=>x.tagName==='form')[0];
  const titleField=edit.find(x=>x.tagName==='label'&&x.textContent==='Evaluation title')[0].children[0];
  assert.equal(titleField.value,'Manual evaluation');titleField.value='Exercise review';
  editForm.onsubmit({preventDefault(){}});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(JSON.parse(calls.at(-1).opts.body).settings.title,'Exercise review');
  console.log('PASS: independent evaluator selection, manual grading and customizable title');
})().catch(error=>{console.error(error);process.exitCode=1;});
