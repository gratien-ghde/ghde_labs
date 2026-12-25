/* Common actions are dispatched by capability, for the exact session/evaluation. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../../src/ghde_labs/web/static/js/learning.js'),'utf8');
const calls=[];
const cfg={editable:true,mode:'instructor_led',revision:7,configuration:{'juice-shop':{mode:'selected',keys:['one']}}};
const ev={
  workspaceUrl:(sid,eid)=>'/workspace/'+sid+'/'+eid,
  consult:async(...args)=>calls.push(['consult',...args]),
  configureWorkspace:async(sid,eid,name,saved,content)=>{calls.push(['configure',sid,eid,name]);if(eid==='juice')await content();},
  openManual:async(sid,name,saved,eid)=>calls.push(['manual',sid,eid])
};
const sandbox={
  ev,scope:{group_id:'g',lab_id:'lab',sessions:[{id:'s1',display_name:'P1',learning:cfg}]},
  window:{GHDEAssignmentDialog:{open:async(c,t,o,save)=>{assert.equal(c,cfg);assert.equal(o.objectivesOnly,true);await save({mode:cfg.mode,configuration:cfg.configuration});}}},
  evaluationButton:(label,fn,disabled)=>({label,fn,disabled}),
  evaluateTargets:async(ids,eid)=>calls.push(['auto',[...ids],eid]),
  confirm:()=>true,enc:encodeURIComponent,feedback:()=>{},loadScope:async()=>{},
  api:async(url,action,data)=>calls.push(['assignment',url,action,JSON.parse(JSON.stringify(data))]),
  saveDownload:async(url,action,data,name)=>calls.push(['download',url,action,JSON.parse(JSON.stringify(data)),name]),
};
vm.createContext(sandbox);
vm.runInContext(source.split('\n').filter(line=>line.includes('const ghdeT=')||line.includes('const ghdeStatus=')||line.includes('const ghdeError=')).join('\n'),sandbox);
vm.runInContext(source.slice(source.indexOf('  function gradeButton('),source.indexOf('  function showEvaluation(')),sandbox);
(async()=>{
  const items=['juice','report'].map(eid=>({evaluation_id:eid,display_name:'P1',actions:{
    scoring_mode:eid==='juice'?'automatic':'manual',
    evaluation_handler:eid==='juice'?'automatic_draft':'manual_rubric',
    collection_kind:eid==='juice'?'observation':'deliverables',
    collection_format:eid==='juice'?'json':'zip',collection_token:'token-'+eid,
    can_consult:true,can_collect:true,can_configure:true,can_evaluate:true
  }}));
  for(const row of items){
    const buttons=sandbox.workspaceButtons(row,'s1','P1');
    assert.deepEqual(Array.from(buttons,b=>b.label),['Consult evaluation','Collect data','Configure evaluation','Evaluate']);
    for(const b of buttons){assert(!b.disabled);await b.fn();}
  }
  assert(calls.some(c=>c[0]==='consult'&&c[2]==='juice'));
  assert(calls.some(c=>c[0]==='consult'&&c[2]==='report'));
  assert.deepEqual(calls.filter(c=>c[0]==='download'),[
    ['download','/workspace/s1/juice/data','evaluation-collect-data',{collection_token:'token-juice'},'evaluation-data.json'],
    ['download','/workspace/s1/report/data','evaluation-collect-data',{collection_token:'token-report'},'evaluation-data.zip']
  ]);
  const assignment=calls.find(c=>c[0]==='assignment');
  assert.deepEqual(assignment[3].targets,[{session_id:'s1',revision:7}]);
  assert.equal(assignment[3].learning.mode,cfg.mode);
  assert(calls.some(c=>c[0]==='auto'&&c[2]==='juice'));
  assert(calls.some(c=>c[0]==='manual'&&c[2]==='report'));
  const locked={...items[0],actions:{...items[0].actions,can_configure:false,can_collect:false,can_evaluate:false}};
  assert.deepEqual(Array.from(sandbox.workspaceButtons(locked,'s1','P1'),b=>b.disabled),[false,true,true,true]);
  console.log('PASS: shared evaluation actions, participant-specific data downloads, preserved assignment mode and disabled actions.');
})().catch(error=>{console.error(error);process.exitCode=1;});
