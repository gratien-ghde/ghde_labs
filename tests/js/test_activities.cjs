const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const base=path.join(__dirname,'../../src/ghde_labs/web/static');
class Node {
  constructor(tag){this.tag=tag;this.children=[];this.textContent='';this.handlers={};this.disabled=false;}
  append(...nodes){this.children.push(...nodes);}
  replaceChildren(...nodes){this.children=nodes;}
  addEventListener(name,fn){this.handlers[name]=fn;}
  querySelectorAll(tag){return this.children.flatMap(n=>[...(n.tag===tag?[n]:[]),...n.querySelectorAll(tag)]);}
  set innerHTML(v){throw Error('Unsafe HTML assignment');}
}
const ids=new Map(),document={getElementById(id){if(!ids.has(id))ids.set(id,new Node('div'));return ids.get(id);},createElement(tag){return new Node(tag);}};
const get=id=>document.getElementById(id);
const window={};
const a={id:'A',enabled:true,title:'<img src=x>',description:'A description',duration_minutes:20,objectives:['Goal'],prerequisites:[],instructions:['Instruction'],applications:[],resources:[],deliverables:[{id:'d',title:'Report',path:'livrable/report.pdf',required:true}],evaluations:[]};
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function response(data){return {ok:true,json:async()=>data};}
(async()=>{
  vm.runInNewContext(fs.readFileSync(path.join(base,'participant/activities.js'),'utf8'),{document,window});
  const app=window.GHDEParticipantActivities;
  await app.load('s1',async()=>({session_id:'s1',supported:true,revision:0,activities:[a]}));
  assert.equal(get('participant-activities').hidden,false);
  assert.equal(get('participant-activity-list').children[0].children[0].textContent,'<img src=x> · 20 min');
  const coding={...a,id:'APPSEC-TP03',title:'Juice Shop — Coding Challenges',requires_assigned_evaluation:true,duration_minutes:60,deliverables:[],evaluations:[{id:'appsec-coding',title:'GHDE Juice Shop Coding Challenges'}]};
  await app.load('s1',async()=>({session_id:'s1',supported:true,revision:4,activities:[a,coding]}));
  assert.equal(get('participant-activity-list').children[1].children[0].textContent,'Juice Shop — Coding Challenges · 60 min');
  assert(get('participant-activity-list').children[1].children.some(n=>n.textContent==='Évaluations associées'));
  let complete;const pending=app.load('s1',()=>new Promise(resolve=>complete=resolve));
  app.disconnect();complete({session_id:'s1',supported:true,revision:1,activities:[a]});await pending;
  assert.equal(get('participant-activities').hidden,true);assert.equal(get('participant-activity-list').children.length,0);
  const calls=[],data={session_id:'s1',supported:true,status:'ready',revision:0,source:'catalogue',pedagogy_version:'1',editable:true,expected_token:'t',activities:[a,{...coding,evaluations:['appsec-coding']}],application_choices:[],evaluation_choices:[{id:'appsec-coding',title:'GHDE Juice Shop Coding Challenges',enabled:true}]};
  const fetch=async(url,opts)=>{calls.push([url,opts]);if(url.endsWith('/history'))return response({revisions:[]});return response(data);};
  vm.runInNewContext(fs.readFileSync(path.join(base,'js/activities.js'),'utf8'),{document,window,fetch,confirm:()=>true,Date,encodeURIComponent});
  window.GHDEActivities.scope('s1');await tick();
  assert.equal(get('activity-editor').children.length,2);
  let buttons=get('activity-editor').querySelectorAll('button');
  buttons.find(b=>b.textContent==='Save activity configuration').handlers.click();await tick();await tick();
  const saved=JSON.parse(calls.find(([,opts])=>opts.method==='POST')[1].body);
  assert.equal(saved.expected_token,'t');assert.equal(saved.activities[0].title,'<img src=x>');assert.equal(saved.activities[1].requires_assigned_evaluation,true);assert.deepEqual(saved.activities[1].evaluations,['appsec-coding']);
  buttons=get('activity-editor').querySelectorAll('button');
  buttons.find(b=>b.textContent==='Restore catalogue defaults').handlers.click();await tick();await tick();
  const posts=calls.filter(([,opts])=>opts.method==='POST');assert.equal(JSON.parse(posts[1][1].body).activities,null);
  window.GHDEActivities.scope(null);assert.equal(get('activity-editor').children.length,0);
  console.log('PASS: participant activity rendering as text, disconnect, trainer scoped load/save/reset');
})().catch(e=>{console.error(e);process.exit(1);});
