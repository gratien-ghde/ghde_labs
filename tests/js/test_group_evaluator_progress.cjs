/* The real group renderer, exercising generic cards and navigation. */
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const src=fs.readFileSync(path.join(__dirname,'../../src/ghde_labs/web/static/js/learning.js'),'utf8');
const start=src.indexOf('  function renderEvaluatorProgress(){'),end=src.indexOf('  function renderComposite(){',start);
assert(start>=0&&end>start);
class Node {
  constructor(tag,text,css){this.tag=tag;this.text=text??'';this.className=css;this.children=[];this.hidden=false;}
  append(...items){this.children.push(...items);}
  replaceChildren(){this.children=[];}
  get textContent(){return [this.text,...this.children.map(c=>c.textContent)].join(' ');}
}
const nodes=new Map(),$=id=>{if(!nodes.has(id))nodes.set(id,new Node('div'));return nodes.get(id);};
const el=(...args)=>new Node(...args);
const row=(id,assigned,completed,total,status)=>({display_name:id,session_id:id,participant_id:id,assigned,
    completed,total,percent:total?completed/total*100:null,status});
const group=(eid,title,unit,rows,aggregate)=>({evaluation_id:eid,title,unit,participants:rows,aggregate});
const report=group('report','Reporting','criteria',[row('p1',true,1,4,'ready'),row('p2',true,0,4,'not_started'),row('p3',false,null,null,'not_assigned')],
    {completed:1,total:8,percent:12.5,measured_participants:2,assigned_participants:2,observed_participants:1,complete_participants:0,status_counts:{ready:1,not_started:1}});
const juice=group('juice','Juice Shop','challenges',[row('p3',true,null,null,'unavailable')],
    {completed:null,total:null,percent:null,measured_participants:0,assigned_participants:1,observed_participants:0,complete_participants:0,status_counts:{unavailable:1}});
let opened;
const ctx=vm.createContext({$,el,composite:{evaluators:[report,juice]},ghdeT:(_,s)=>s,ghdeStatus:s=>s,
    progressPercent:n=>n+'%',progressBar:(n,d)=>el('bar',n+'/'+d),date:x=>x||'—',
    button:(name,fn)=>Object.assign(el('button',name),{click:fn}),chip:s=>el('chip',s),
    openParticipant:id=>{opened=id;}});
vm.runInContext(src.slice(start,end)+'\nrenderEvaluatorProgress();',ctx);
const panel=$('learning-evaluator-progress-panel'),root=$('learning-evaluator-progress-cards');
assert.equal(panel.hidden,false);
assert.equal(root.children.length,2);
assert.match(root.children[0].textContent,/Reporting.*1 \/ 8 criteria assessed.*12.5%/);
assert.match(root.children[0].textContent,/p2.*0 \/ 4 criteria assessed.*p3.*Not assigned/);
assert.match(root.children[1].textContent,/Juice Shop.*No measurement.*Partial coverage/);
assert.doesNotMatch(root.children[1].textContent,/0%/);
const walk=(node,tag)=>[...(node.tag===tag?[node]:[]),...node.children.flatMap(c=>walk(c,tag))];
walk(root.children[0],'button')[1].click();assert.equal(opened,'p2');
ctx.composite=null;ctx.renderEvaluatorProgress();assert.equal(panel.hidden,true);assert.equal(root.children.length,0);
console.log('PASS: generic group cards, manual & automatic progress, unknown and unassigned states, participant navigation and scope clearing');
