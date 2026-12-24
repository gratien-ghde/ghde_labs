/* Actual policy dialog in a minimal DOM, without collector or grading requests. */
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
class Node {
  constructor(tag){this.tagName=tag;this.children=[];this.listeners={};this.textContent='';this.value='';this.disabled=false;}
  append(...nodes){for(const node of nodes){node.parent=this;this.children.push(node);}}
  replaceChildren(...nodes){this.children=[];this.append(...nodes);}
  setAttribute(){}
  addEventListener(name,fn){this.listeners[name]=fn;}
  showModal(){this.open=true;}
  close(){this.open=false;this.listeners.close?.();}
  remove(){if(this.parent)this.parent.children=this.parent.children.filter(n=>n!==this);}
  find(fn){return (fn(this)?[this]:[]).concat(...this.children.flatMap(n=>n.find(fn)));}
}
const body=new Node('body'),document={body,createElement:tag=>new Node(tag)};
const DEFAULT={mode:'manual',partial_publication:'trainer',final_validation:'trainer',final_publication:'trainer'};
let r={session_id:'sid',evaluation_id:'ev',title:'Title',editable:true,supports_automatic:true,revision:0,source:'yaml',policy_version:'1',status:'ready',configured_policy:DEFAULT,catalogue_policy:DEFAULT,expected_token:'t',self_service_enabled:false};
const calls=[];
const api=async(url,action,data)=>{calls.push({url,action,data});if(url.endsWith('/history'))return {session_id:'sid',evaluation_id:'ev',revisions:[]};return r;};
const window={GHDEEvaluation:{base:'/api/v1/evaluation',api}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../src/ghde_labs/web/static/js/evaluation_policy.js'),'utf8'),{document,window,confirm:()=>true,Date,encodeURIComponent});
const app=window.GHDEEvaluationPolicies;
(async()=>{
  let saved=0;
  await app.open('sid','ev','Test',()=>{saved++;});
  let dialog=body.children[0],form=dialog.find(n=>n.tagName==='form')[0];
  let [mode,partial,validation,final]=form.find(n=>n.tagName==='select');
  assert.equal(mode.value,'manual');assert(!mode.disabled);assert(partial.disabled&&validation.disabled&&final.disabled);
  assert(dialog.find(n=>n.textContent.includes('Self-service is not enabled')).length);
  mode.value='automatic';mode.onchange();assert(!partial.disabled&&!validation.disabled&&!final.disabled);
  partial.value='automatic';final.value='participant_confirmation';final.onchange();
  assert.equal(validation.value,'automatic');
  await form.onsubmit({preventDefault(){}});
  assert.equal(saved,1);
  assert.deepEqual(JSON.parse(JSON.stringify(calls.at(-1).data)),{expected_token:'t',policy:{mode:'automatic',partial_publication:'automatic',final_validation:'automatic',final_publication:'participant_confirmation'}});
  assert.equal(calls.at(-1).action,'evaluation-policy-configure');
  assert.equal(body.children.length,0);

  r={...r,configured_policy:{mode:'automatic',partial_publication:'automatic',final_validation:'automatic',final_publication:'participant_confirmation'}};
  await app.open('sid','ev','Test');
  dialog=body.children[0];form=dialog.find(n=>n.tagName==='form')[0];
  [mode,partial,validation,final]=form.find(n=>n.tagName==='select');
  mode.value='manual';mode.onchange();
  assert(partial.disabled&&validation.disabled&&final.disabled);
  assert.equal(partial.value,'trainer');assert.equal(final.value,'trainer');
  await form.onsubmit({preventDefault(){}});
  assert.deepEqual(JSON.parse(JSON.stringify(calls.at(-1).data.policy)),DEFAULT);

  r={...r,configured_policy:DEFAULT,supports_automatic:false};
  await app.open('sid','ev','Test');
  form=body.children[0].find(n=>n.tagName==='form')[0];assert(form.find(n=>n.tagName==='select').every(n=>n.disabled));
  await form.find(n=>n.textContent==='Use catalogue policy')[0].onclick();
  assert.equal(calls.at(-1).data.policy,null);
  r={...r,editable:false};
  await app.open('sid','ev','Test');
  form=body.children[0].find(n=>n.tagName==='form')[0];
  const count=calls.length;
  await form.onsubmit({preventDefault(){}});
  assert.equal(calls.length,count);
  assert(form.find(n=>n.textContent==='Save policy')[0].disabled);
  assert(calls.filter(c=>c.action).every(c=>c.action==='evaluation-policy-configure'));
  console.log('PASS: policy intent, manual lock, final confirmation constraints, save/reset, no grading or publication calls');
})().catch(e=>{console.error(e);process.exitCode=1;});
