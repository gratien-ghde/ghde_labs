const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync('src/ghde_labs/web/static/js/learning.js','utf8');
const configText=source.slice(source.indexOf('const deliveryPanels='),source.indexOf('  const archiveCategories='));
const fn=source.slice(source.indexOf('  async function sendDelivery('),source.indexOf('  for(const panel of deliveryPanels)bindDelivery(panel)'));
const makeFile=(name,content)=>Object.assign(new Blob([content]),{name});
const inputs={'learning-documents':{files:[makeFile('feedback.txt','feedback')],value:'selected'},
  'learning-correction-upload':{files:[makeFile('corrigé.txt','solution')],value:'selected'}};
const sent=[], prompts=[];
let allowed=false;
const ctx=vm.createContext({Blob,TextEncoder,Uint8Array,DataView,base:'/api/v1/learning',
  $:id=>inputs[id], payload:()=>({group_id:'g',lab_id:'l',session_ids:['p1']}),
  targetNames:()=> 'Participant 1', confirm:prompt=>{prompts.push(prompt);return allowed;},
  ghdeT:(_key,fallback,values=[])=>fallback.replace(/⟦(\d+)⟧/g,(_,i)=>values[i]),
  fetch:async(url,opts)=>{sent.push({url,opts});return {ok:true,json:async()=>({id:'op'})};},
  renderDelivery:()=>{},feedback:()=>{},controls:()=>{},refreshOperations:async()=>{},schedulePoll:()=>{},
  activeOperation:null,busy:false});
vm.runInContext(configText+fn+';globalThis.send=sendDelivery;globalThis.panels=deliveryPanels;',ctx);
(async()=>{
  await ctx.send(ctx.panels[1]);assert.equal(sent.length,0);
  assert.match(prompts[0],/\/opt\/correction/);
  assert.match(prompts[0],/Participant 1/);
  allowed=true;
  await ctx.send(ctx.panels[1]);
  assert.equal(inputs['learning-correction-upload'].value,'');
  assert.equal(inputs['learning-documents'].value,'selected');
  await ctx.send(ctx.panels[0]);
  assert.equal(sent.length,2);
  assert.match(sent[0].url,/\/corrections\/upload$/);
  assert.match(sent[1].url,/\/documents\/send$/);
  assert.equal(sent[0].opts.headers['X-GHDE-Action'],'learning-upload-corrections');
  assert.equal(sent[1].opts.headers['X-GHDE-Action'],'learning-send-documents');
  for(const [i,content] of ['solution','feedback'].entries()){
    const raw=Buffer.from(await sent[i].opts.body.arrayBuffer());
    const len=raw.readUInt32BE(0);
    const header=JSON.parse(raw.subarray(4,len+4).toString());
    assert.deepEqual(header.session_ids,['p1']);assert.equal(header.confirmed,true);
    assert.equal(raw.subarray(len+4).toString(),content);
  }
  console.log('PASS: shared upload UI, confirmation, selected recipients, separate destinations and binary content');
})().catch(e=>{console.error(e);process.exitCode=1;});
