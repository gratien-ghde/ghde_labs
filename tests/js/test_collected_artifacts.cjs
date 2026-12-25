/* Exercise the actual metadata list renderer and its scoped HTTP/actions. */
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const src=fs.readFileSync(path.join(__dirname,'../../src/ghde_labs/web/static/js/learning.js'),'utf8');
const start=src.indexOf('  function syncCollectedArtifacts('),end=src.indexOf('  function renderDetail(',start);
assert(start>=0&&end>start);
class Node{
  constructor(tag,text,cls){this.tagName=tag;this.text=text??'';this.className=cls||'';this.children=[];this.hidden=false;}
  get textContent(){return String(this.text)+this.children.map(n=>n.textContent).join('');}
  set textContent(value){this.text=value;this.children=[];}
  append(...nodes){this.children.push(...nodes);}
  replaceChildren(){this.children=[];}
  all(fn){return (fn(this)?[this]:[]).concat(...this.children.map(n=>n.all(fn)));}
}
const nodes=new Map(),$=id=>{if(!nodes.has(id))nodes.set(id,new Node('div'));return nodes.get(id);};
const row=(id,session_id,display_name)=>({id,session_id,display_name,participant_id:session_id,name:id+'.txt',kind:'file',exercise_id:'EX1',attempt_number:1,source:'collector',size_bytes:10,created_at:'2026-12-22'});
const first=[row('a1','s1','Alice'),row('a2','s2','Bob')];
const page=(artifacts,total=artifacts.length,p=1,pages=1)=>({artifacts,total,page:p,pages});
const scope={group_id:'g',lab_id:'l',sessions:[{id:'s1',display_name:'Alice',participant_id:'s1'},{id:'s2',display_name:'Bob',participant_id:'s2'}]};
const calls=[],downloads=[],confirms=[],deferred=[];
let hold=false,fail=false,refreshes=0,confirmResult=true;
const sandbox={scope,detailId:null,selected:new Set(['s2']),collectedList:null,$,enc:encodeURIComponent,el:(...a)=>new Node(...a),controls(){},date:x=>x,bytes:x=>x+' B',feedback(){},
  scopedPath:()=>'/g/'+sandbox.scope.group_id+'/'+sandbox.scope.lab_id,sessionPath:id=>'/s/'+id,
  button:(title,fn)=>{const b=new Node('button',title);b.click=fn;return b;},
  confirm:msg=>{confirms.push(msg);return confirmResult;},
  api:async(url,action,data)=>{calls.push({url,action,data});if(action)return {};if(fail)throw Error('Temporary error');if(hold)return new Promise(resolve=>deferred.push(resolve));return url.includes('session_id=s1')?page([first[0]]):url.includes('page=2')?page([first[1]],51,2,2):page(first,51,1,2);},
  saveDownload:async(...a)=>downloads.push(a),loadScope:async(preserve)=>{assert(preserve);refreshes++;},
  openParticipant:async sid=>{sandbox.detailId=sid;await sandbox.loadCollectedArtifacts(1);}
};
vm.createContext(sandbox);vm.runInContext(src.split('\n').filter(line=>line.includes('const ghdeT=')||line.includes('const ghdeStatus=')||line.includes('const ghdeError=')).join('\n'),sandbox);
vm.runInContext(src.slice(start,end),sandbox);
const root=$('learning-artifact-list'),buttons=label=>root.all(n=>n.tagName==='button'&&n.textContent===label);
const tick=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
  sandbox.syncCollectedArtifacts();await tick();
  assert.equal(calls.at(-1).url,'/g/g/l/artifacts?page=1');
  assert.match(root.textContent,/Alice/);assert.match(root.textContent,/Bob/);
  assert.equal($('learning-artifact-list-count').textContent,'51 artifacts');
  assert.equal($('learning-artifact-pagination').hidden,false);
  assert.deepEqual([...sandbox.selected],['s2']);
  await buttons('Download')[1].click();assert.equal(downloads.at(-1)[0],'/s/s2/artifacts/a2/download');
  confirmResult=false;const n=calls.length;await buttons('Delete')[1].click();assert.equal(calls.length,n);
  confirmResult=true;await buttons('Delete')[1].click();assert.match(confirms.at(-1),/Bob/);assert.equal(calls.at(-1).url,'/s/s2/artifacts/a2/delete');assert.equal(calls.at(-1).data.confirmed,true);assert.equal(refreshes,1);
  await sandbox.loadCollectedArtifacts(2);assert.equal($('learning-artifact-page').textContent,'Page 2 of 2');assert.doesNotMatch(root.textContent,/Alice/);
  await sandbox.loadCollectedArtifacts(1);await buttons('Alice')[0].click();assert.equal(calls.at(-1).url,'/g/g/l/artifacts?page=1&session_id=s1');assert.doesNotMatch(root.textContent,/Bob/);assert.equal($('learning-artifact-show-all').hidden,false);
  sandbox.detailId=null;sandbox.syncCollectedArtifacts();await tick();assert.match(root.textContent,/Bob/);assert($('learning-artifact-show-all').hidden);
  // Slow response from previous scope/filter cannot overwrite current contents.
  hold=true;const old=sandbox.loadCollectedArtifacts();sandbox.detailId='s1';const fresh=sandbox.loadCollectedArtifacts();deferred[1](page([first[0]]));await fresh;deferred[0](page(first));await old;assert.doesNotMatch(root.textContent,/Bob/);
  hold=false;fail=true;await sandbox.loadCollectedArtifacts();assert.match($('learning-artifact-list-status').textContent,/Temporary error/);assert.equal(root.children.length,0);
  sandbox.scope=null;sandbox.syncCollectedArtifacts();assert.match($('learning-artifact-list-status').textContent,/Select a group and lab/);
  assert.deepEqual([...sandbox.selected],['s2']);console.log('PASS: all participants, shared participant filter, pages, download/delete owner, stale response, errors and independent action targets');
})().catch(err=>{console.error(err);process.exitCode=1;});
