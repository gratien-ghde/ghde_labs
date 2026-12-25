/* Exercise the actual navigation controller, with no HTTP or real DOM. */
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const src=fs.readFileSync(path.join(__dirname,'../../src/ghde_labs/web/static/js/learning.js'),'utf8');
const start=src.indexOf('  const learningPages='),end=src.indexOf('  const feedback =',start);
assert(start>=0&&end>start);
class Node {
  constructor(dataset={}){this.dataset=dataset;this.attrs={};this.hidden=false;this.textContent='';}
  setAttribute(k,v){this.attrs[k]=v;}
  removeAttribute(k){delete this.attrs[k];}
  querySelectorAll(){return this.children||[];}
}
const pages=['requests','activities','progress','evaluation','artifacts','archives'];
const views=pages.map(learningView=>new Node({learningView}));
const nav=pages.map(learningNav=>new Node({learningNav}));
const art=['workspace','collected','exchange','operations'];
const artifacts=art.map(learningArtifactView=>new Node({learningArtifactView}));
const artTabs=art.map(learningArtifactTab=>new Node({learningArtifactTab}));
const reqTabs=['open','closed','all'].map(learningRequestFilter=>new Node({learningRequestFilter}));
const details=[new Node({learningDetailView:'progress'}),new Node({learningDetailView:'evaluation'}),...art.map(learningDetailArtifact=>new Node({learningDetailView:'artifacts',learningDetailArtifact}))];
const nodes=new Map();
const $=id=>{if(!nodes.has(id))nodes.set(id,new Node());return nodes.get(id);};
$('learning-detail').children=details;
const selectors={'[data-learning-nav]':nav,'[data-learning-view]':views,'[data-learning-artifact-tab]':artTabs,'[data-learning-artifact-view]':artifacts,'[data-learning-request-filter]':reqTabs};
const document={querySelectorAll:s=>selectors[s]||[]};
const chosen=new Set(['s2']);
const scope={group_id:'g',lab_id:'l',sessions:[{id:'s1',display_name:'Alice'},{id:'s2',display_name:'Bob'}]};
let activityScope=null;
const window={location:{hash:'#progress'},scrollTo(){},GHDEActivities:{scope(id){activityScope=id;}}};
let listSyncs=0;
const context=vm.createContext({document,window,$,scope,syncCollectedArtifacts:()=>{listSyncs++;},detailId:'s1',selected:chosen});
vm.runInContext(src.split('\n').filter(line=>line.includes('const ghdeT=')||line.includes('const ghdeStatus=')||line.includes('const ghdeError=')).join('\n'),context);
vm.runInContext(src.slice(start,end)+'\nfunction switchArtifact(name){artifactView=name;applyLearningView();}\nfunction switchReq(name){requestFilter=name;applyLearningView();}\napplyLearningView();',context);
function visible(list){return list.filter(n=>!n.hidden);}
assert.equal(visible(views).length,1);assert.equal(visible(views)[0].dataset.learningView,'progress');
assert.equal($('learning-scope').hidden,false);assert.equal($('learning-detail-panel').hidden,false);
assert.equal(visible(details).length,1);assert.equal(visible(details)[0].dataset.learningDetailView,'progress');
assert.match($('learning-detail-title').textContent,/Alice/);
for(const page of pages){
  context.navigateLearning(page);
  assert.equal(visible(views).length,1);assert.equal(visible(views)[0].dataset.learningView,page);
  assert.equal(nav.filter(n=>n.attrs['aria-current']==='page').length,1);
  assert.equal(nav.find(n=>n.attrs['aria-current']==='page').dataset.learningNav,page);
  assert.equal($('learning-scope').hidden,page==='requests');
  assert.equal(window.location.hash,'#'+page);
  assert.equal(activityScope,page==='activities'?'s1':null);
  assert.equal(context.detailId,'s1');assert.equal(context.scope,scope);assert.deepEqual([...chosen],['s2']);
}
context.navigateLearning('artifacts');
for(const v of art){
  context.switchArtifact(v);
  assert.equal(visible(artifacts).length,1);assert.equal(visible(artifacts)[0].dataset.learningArtifactView,v);
  assert.equal($('learning-detail-panel').hidden,v==='operations');
  assert.equal($('learning-exercise-control').hidden,v!=='collected');
  assert.equal(visible(details).length,1);assert.equal(visible(details)[0].dataset.learningDetailArtifact,v);
}
context.switchArtifact('collected');context.detailId=null;context.applyLearningView();
assert.equal($('learning-detail-panel').hidden,true);
assert.equal(visible(artifacts)[0].dataset.learningArtifactView,'collected');
assert.equal($('learning-participant-label').textContent,'Participant filter');
assert(listSyncs>0);assert.deepEqual([...chosen],['s2']);
context.detailId='s1';context.applyLearningView();
context.navigateLearning('requests');
for(const v of ['open','closed','all']){
  context.switchReq(v);
  assert.equal($('learning-review-list').hidden,v==='closed');
  assert.equal($('learning-review-closed').hidden,v==='open');
}
context.navigateLearning('evaluation');
assert.equal($('learning-evaluation-group').hidden,true);
context.detailId=null;context.applyLearningView();
assert.equal($('learning-evaluation-group').hidden,false);assert.equal($('learning-detail-panel').hidden,true);
window.location.hash='#bogus';assert.equal(vm.runInContext('pageFromHash()',context),'requests');
console.log('PASS: shared scope and targets, six navigation views, artifact subtabs, request filters, detail/group visibility and deep links');
