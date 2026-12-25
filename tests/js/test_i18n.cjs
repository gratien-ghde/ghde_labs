/* Runtime tests with the actual shared translation asset, not a stub translator. */
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const base=path.join(__dirname,'../../src/ghde_labs/web/static/i18n');
const catalog=JSON.parse(fs.readFileSync(path.join(base,'messages.json'),'utf8'));
const src=fs.readFileSync(path.join(base,'locale.js'),'utf8');
function setup(lang,secure=true,accept=true){
 const select={value:'',addEventListener(event,fn){this.change=fn;}};
 const doc={documentElement:{lang,dataset:{localeCookie:'ghde_participant_locale_test',localePath:'/participant/s/test/'}},querySelectorAll(){return [select];},cookie:''};
 let reloads=0;
 const location={protocol:secure?'https:':'http:',reload(){reloads++;}};
 const window={GHDEMessages:catalog,confirm:()=>accept};
 vm.runInNewContext(src,{window,document:doc,location});
 return {api:window.GHDEI18n,select,doc,get reloads(){return reloads;}};
}
let fr=setup('fr'), en=setup('en');
const k=Object.keys(catalog).find(key=>catalog[key].en==='Consult evaluation');
assert(k);
assert.equal(fr.api.t(k,'Consult evaluation'),'Consulter l’évaluation');
assert.equal(en.api.t(k,'Consult evaluation'),'Consult evaluation');
assert.equal(fr.api.status('RUNNING'),'EN COURS');
assert.equal(en.api.status('RUNNING'),'RUNNING');
assert.equal(fr.api.status('custom_identifier'),'custom_identifier');
assert.equal(fr.api.t('missing','Hello ⟦0⟧',['<user content>']),'Hello <user content>');
assert.match(en.api.error('Le poste de travail a refusé la restauration (HTTP 500). Vérifiez le ZIP, le workspace actuel et les droits.'),/HTTP 500/);
assert.equal(en.api.error('Démarrez le laboratoire avant le transfert.'),'Start the lab before transferring files.');
assert.equal(fr.api.error('unknown technical diagnostic'),'unknown technical diagnostic');
fr.select.value='en';fr.select.change();
assert.equal(fr.reloads,1);
assert.equal(fr.doc.cookie,'ghde_participant_locale_test=en; Path=/participant/s/test/; Max-Age=31536000; SameSite=Strict; Secure');
const cancel=setup('fr',false,false);
cancel.select.value='en';cancel.select.change();assert.equal(cancel.select.value,'fr');assert.equal(cancel.reloads,0);assert.equal(cancel.doc.cookie,'');
const http=setup('en',false);
http.select.value='fr';http.select.change();assert(!http.doc.cookie.includes('Secure'));
console.log('PASS: FR/EN, interpolation, enum presentation, exact server messages, scoped cookie, secure flag, cancellation and page reload.');
// A translated status must never be used as an operational state predicate.
const learning=fs.readFileSync(path.join(base,'../js/learning.js'),'utf8');
const stateCode=learning.slice(learning.indexOf('  const statusClass ='),learning.indexOf('  function chip('));
const stateContext={};
vm.runInNewContext(stateCode+'\nthis.kind = statusClass;',stateContext);
assert.equal(stateContext.kind('RUNNING'),'good');
assert.equal(stateContext.kind('ERROR'),'bad');
for (const file of ['learning.js','sessions.js','lab_detail.js']) {
  const js=fs.readFileSync(path.join(base,'../js',file),'utf8');
  for(const match of js.matchAll(/\[([^\[\]\n]*)\]\.includes\(/g)){
    assert(!/ghdeT\([^\n]*"(?:RUNNING|ERROR|AVAILABLE|MISSING)"/.test(match[1]),file);
  }
}
