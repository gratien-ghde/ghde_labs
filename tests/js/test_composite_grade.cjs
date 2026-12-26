/* Exercise the trainer's actual composite grade renderer with a simulated DOM. */
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const src=fs.readFileSync(path.join(__dirname,'../../src/ghde_labs/web/static/js/learning.js'),'utf8');
const start=src.indexOf('  const gradeStatus='),end=src.indexOf('  function evaluationButton(',start);
assert(start>=0&&end>start);
class Element {
  constructor(tag,text){this.tagName=tag;this.text=text??'';this.children=[];this.hidden=false;this.disabled=false;}
  get textContent(){return this.text+this.children.map(c=>c.textContent).join(' ');}
  append(...items){this.children.push(...items);}
  replaceChildren(...items){this.children=[...items];}
  all(fn){return (fn(this)?[this]:[]).concat(...this.children.map(c=>c.all(fn)));}
}
const el=(tag,text)=>new Element(tag,text);
const nodes=new Map();
const $=id=>{if(!nodes.has(id))nodes.set(id,el('div'));return nodes.get(id);};
const button=(text,fn,disabled=false)=>{const e=el('button',text);e.onclick=fn;e.disabled=disabled;return e;};
const selected=[];
const row={session_id:'s1',display_name:'Participant 1',supported:true,editable:true,global:{status:'partial',score_percent:null,provisional_score_percent:48,final_count:1,required_count:2},
  components:[{title:'Juice Shop',weight:60,weight_percent:60,status:'final',score_percent:80},{title:'Manual',weight:40,weight_percent:40,status:'pending',score_percent:null}]};
const ctx={el,$,button,evaluationButton:button,chip:x=>el('span',x),progressPercent:x=>x==null?'—':x+' %',
  grades:{participants:[row]},openParticipant:s=>selected.push(s),editProgressWeights:(r,k)=>selected.push([r.session_id,k])};
vm.createContext(ctx);
vm.runInContext(src.split('\n').filter(line=>line.includes('const ghdeT=')||line.includes('const ghdeStatus=')||line.includes('const ghdeError=')).join('\n'),ctx);
vm.runInContext(src.slice(start,end)+';this.renderGrades=renderGrades;this.renderGradeDetail=renderGradeDetail;',ctx);
ctx.renderGrades();
assert(!$('learning-grade-panel').hidden);
const root=$('learning-grade-rows');
assert.match(root.textContent,/48 %.*Provisional/);
root.all(x=>x.text==='Configure grade weights')[0].onclick();
assert.deepEqual(selected,[['s1','grade']]);
const detail=el('div');ctx.renderGradeDetail(detail,{id:'s1'});
assert.match(detail.textContent,/Juice Shop.*60 %.*80 %.*Final/);
assert.match(detail.textContent,/Manual.*40 %.*—.*Awaiting publication/);
row.components.push({title:'GHDE Juice Shop Coding Challenges',weight:0,weight_percent:0,status:'pending',score_percent:null});
row.weights_source='preserved_weights';
const withCoding=el('div');ctx.renderGradeDetail(withCoding,{id:'s1'});
assert.match(withCoding.textContent,/GHDE Juice Shop Coding Challenges.*0 %.*—.*Awaiting publication/);
assert.match(withCoding.textContent,/Existing grade weights are preserved/);
row.components.pop();delete row.weights_source;
row.global={status:'final',score_percent:76,provisional_score_percent:null,final_count:2,required_count:2};
row.editable=false;
ctx.renderGrades();
assert.match(root.textContent,/76 %.*Final/);
assert(root.all(x=>x.text==='Configure grade weights')[0].disabled);
ctx.grades=null;ctx.renderGrades();assert($('learning-grade-panel').hidden);
console.log('PASS: trainer composite grades, weights, provisional and final values, editability');
