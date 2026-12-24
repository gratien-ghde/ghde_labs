const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
class El{
  constructor(tag='div'){this.tagName=tag;this.children=[];this.textContent='';this.files=[];this.checked=false;this.value='';}
  append(...x){this.children.push(...x);}
  replaceChildren(...x){this.children=x;}
  setAttribute(){}
  click(){this.clicked=true;}
  remove(){}
}
const nodes=new Map(),get=id=>nodes.has(id)?nodes.get(id):(nodes.set(id,new El()),nodes.get(id));
const document={getElementById:get,createElement:tag=>new El(tag),body:new El('body')};
const window={},calls=[];
const preview={status:'preview',archive_sha256:'a'.repeat(64),workspace_revision:'b'.repeat(64),files:1,bytes:4,added:1,changed:0,removed:0,examples:{added:['livrable/a.txt'],changed:[],removed:[]}};
let hold,failPreview=false;
async function fetch(url,args){calls.push({url,args});
  if(hold)await hold;
  if(failPreview&&url.endsWith('/preview'))return {ok:false,status:422,json:async()=>({detail:'Poste de travail occupé'})};
  return {ok:true,status:200,blob:async()=>({}),json:async()=>url.endsWith('/restore')?{status:'restored'}:preview};
}
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../src/ghde_labs/web/static/participant/transfers.js'),'utf8'),
 {document,window,fetch,AbortController,location:{pathname:'/participant/s/session/'},URL:{createObjectURL:()=> 'blob:archive',revokeObjectURL(){}},setTimeout:()=>{}});
(async()=>{
  const ui=window.GHDEParticipantTransfers;assert(get('workspace-export').disabled);
  ui.connect('session',true,()=>{});
  const file=get('workspace-import-file');file.files=[{size:42}];file.onchange();
  failPreview=true;await get('workspace-preview').onclick();
  assert(get('workspace-import-preview').hidden);assert(!get('workspace-preview').disabled);
  assert.equal(get('workspace-import-status').textContent,'Poste de travail occupé');
  failPreview=false;await get('workspace-preview').onclick();
  assert(!get('workspace-import-preview').hidden);assert(get('workspace-restore').disabled);
  get('workspace-confirm').checked=true;get('workspace-confirm').onchange();assert(!get('workspace-restore').disabled);
  await get('workspace-restore').onclick();
  assert.equal(calls.at(-1).args.headers['X-GHDE-Archive-SHA256'],preview.archive_sha256);
  assert.equal(calls.at(-1).args.headers['X-GHDE-Workspace-Revision'],preview.workspace_revision);
  assert(get('workspace-import-preview').hidden);
  await get('workspace-export').onclick();assert(calls.at(-1).url.endsWith('/files/export/workspace'));
  await get('resources-export').onclick();assert(calls.at(-1).url.endsWith('/files/export/resources'));
  const card=new El();ui.attachEvaluationData(card,'report','zip');await card.children[0].children[0].onclick();
  assert(calls.at(-1).url.endsWith('/evaluation/report/data'));
  const juice=new El();ui.attachEvaluationData(juice,'juice','json');
  assert.equal(juice.children[0].children[0].textContent,card.children[0].children[0].textContent);
  await juice.children[0].children[0].onclick();assert(calls.at(-1).url.endsWith('/evaluation/juice/data'));
  ui.connect('session',false,()=>{});await juice.children[0].children[0].onclick();
  assert(calls.at(-1).url.endsWith('/evaluation/juice/data'));
  ui.connect('session',true,()=>{});
  let release;hold=new Promise(r=>release=r);
  const inflight=get('workspace-export').onclick();ui.disconnect();release();await inflight;
  assert(get('workspace-export').disabled);assert.equal(get('transfer-status').textContent,'');assert(get('workspace-import-preview').hidden);
  console.log('PASS: file transfer UI, preview confirmation, scoped export and stale response.');
})().catch(e=>{console.error(e);process.exitCode=1;});
