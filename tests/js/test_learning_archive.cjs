/* Exercise actual archive UI handlers with a minimal DOM and mocked HTTP. */
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const nodes=new Map(),calls=[],downloads=[];
let fail=false;
class Element{
  constructor(){this.listeners={};this.files=[];this.value='';this.textContent='';this.checked=true;}
  addEventListener(event,fn){this.listeners[event]=fn;}
  append(){}
  querySelectorAll(){return [];}
  click(){if(this.download)downloads.push(this.download);}
  remove(){}
}
const document={
  getElementById(id){if(!nodes.has(id))nodes.set(id,new Element());return nodes.get(id);},
  querySelectorAll(){return [];},
  createElement(){return new Element();},
  body:new Element()
};
const file={name:'trusted.zip',size:24};
const src=fs.readFileSync(path.join(__dirname,'../../src/ghde_labs/web/static/js/learning.js'),'utf8')
  .replace('  run(async()=>{await loadGroups();await refreshOperations();});',
    "  scope={group_id:'g',lab_id:'l',sessions:[{id:'s',artifact_count:1}],exercises:[]};selected.add('s');loadScope=async()=>{};controls();");
assert.ok(src.includes("selected.add('s');loadScope"));
vm.runInNewContext(src,{window:{GHDEEvaluation:{},location:{hash:''},addEventListener(){}},document,encodeURIComponent,JSON,Number,Date,Map,Set,
  WeakMap,console,URL:{createObjectURL:()=> 'blob:test',revokeObjectURL(){}},
  setTimeout:()=>0,confirm:()=>true,fetch:async(url,opts)=>{
    calls.push({url,opts});
    return {ok:!fail,status:422,headers:{get:()=>''},blob:async()=>({}),
      json:async()=>fail?{detail:'Cannot verify artifact'}:{inserted:{evaluation_results_v1:2},sessions:1}};
  }});
const get=id=>document.getElementById(id);
(async()=>{
  assert.equal(get('learning-pedagogical-archive-export').disabled,false);
  get('learning-archive-content-artifacts').checked=false;
  get('learning-archive-content-artifacts').listeners.change();
  await get('learning-pedagogical-archive-export').listeners.click();
  assert.equal(calls.at(-1).url,'/api/v1/learning/archive/pedagogical/export');
  assert.deepEqual(JSON.parse(calls.at(-1).opts.body),{group_id:'g',lab_id:'l',session_ids:['s'],contents:['workspace','resources','corrections','evaluations','activities']});
  assert.equal(downloads.at(-1),'ghde-pedagogical-archive.zip');
  for(const name of ['workspace','resources','corrections','evaluations','artifacts','activities'])get('learning-archive-content-'+name).checked=false;
  get('learning-archive-content-workspace').listeners.change();
  assert.equal(get('learning-pedagogical-archive-export').disabled,true);
  assert.equal(get('learning-archive-export').disabled,false);
  assert.equal(get('learning-archive-import').disabled,true);
  await get('learning-archive-export').listeners.click();
  assert.equal(calls.at(-1).url,'/api/v1/learning/archive/export');
  assert.equal(calls.at(-1).opts.headers['X-GHDE-Action'],'learning-archive-export');
  assert.deepEqual(JSON.parse(calls.at(-1).opts.body),{group_id:'g',lab_id:'l',session_ids:['s']});
  assert.equal(downloads.at(-1),'ghde-learning-archive.zip');
  await get('learning-evaluation-history-export').listeners.click();
  assert.equal(calls.at(-1).url,'/api/v1/learning/archive/evaluations/export');
  assert.equal(downloads.at(-1),'ghde-evaluation-history.json');
  get('learning-archive-file').files=[file];get('learning-archive-file').listeners.change();
  assert.equal(get('learning-archive-import').disabled,false);
  await get('learning-archive-import').listeners.click();
  assert.equal(calls.at(-1).url,'/api/v1/learning/groups/g/labs/l/archive/import');
  assert.equal(calls.at(-1).opts.headers['Content-Type'],'application/zip');
  assert.equal(calls.at(-1).opts.body,file);
  fail=true;
  await get('learning-archive-export').listeners.click();
  assert.equal(get('learning-archive-status').textContent,'Cannot verify artifact');
  console.log('PASS: archive export/import and history-only download handlers');
})().catch(e=>{console.error(e);process.exitCode=1;});
