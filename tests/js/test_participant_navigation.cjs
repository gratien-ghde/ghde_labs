/* Presentation-only navigation: five mutually exclusive views, session lifecycle. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const keys=['pathway','applications','progress','grades','files'];
function element(key){
  const attrs=new Map([['aria-controls','view-'+key]]);
  return {hidden:false,dataset:{participantView:key},attrs,handlers:{},
    setAttribute:(k,v)=>attrs.set(k,v),getAttribute:k=>attrs.get(k),removeAttribute:k=>attrs.delete(k),
    addEventListener(name,fn){this.handlers[name]=fn;},click(){this.handlers.click();}};
}
const buttons=keys.map(element),panels=keys.map(key=>({id:'view-'+key,hidden:false,state:{value:key}}));
const sidebar={hidden:false,querySelectorAll:()=>buttons};
const document={getElementById:id=>id==='participant-navigation'?sidebar:panels.find(p=>p.id===id)};
const scrolls=[],window={scrollTo:(...args)=>scrolls.push(args)};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../src/ghde_labs/web/static/participant/navigation.js'),'utf8'),{window,document});
const nav=window.GHDEParticipantNavigation;
const selected=key=>{
  assert(!sidebar.hidden);
  assert.deepEqual(panels.filter(p=>!p.hidden).map(p=>p.id),['view-'+key]);
  assert.deepEqual(buttons.filter(b=>b.attrs.get('aria-current')==='page').map(b=>b.dataset.participantView),[key]);
};
assert(sidebar.hidden);assert(panels.every(p=>p.hidden));
buttons[1].click();assert(panels.every(p=>p.hidden));
nav.connect('session-A');selected('pathway');
for(const key of keys.slice(1)){buttons[keys.indexOf(key)].click();selected(key);}
assert.equal(scrolls.length,4);
buttons[4].click();assert.equal(scrolls.length,4);
buttons[3].click();
const state=panels[3].state;state.value='unsent draft';
nav.connect('session-A');selected('grades');
buttons[0].click();selected('pathway');buttons[3].click();selected('grades');
assert.equal(panels[3].state,state);assert.equal(state.value,'unsent draft');
nav.disconnect();assert(sidebar.hidden);assert(panels.every(p=>p.hidden));assert(buttons.every(b=>!b.attrs.has('aria-current')));
buttons[1].click();assert(panels.every(p=>p.hidden));
nav.connect('session-B');selected('pathway');
buttons[2].click();selected('progress');nav.connect('session-C');selected('pathway');
console.log('PASS: persistent participant navigation, one visible view, preserved DOM state, refresh, disconnect and new session defaults.');
