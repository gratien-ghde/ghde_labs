/* Run with Node.js. Simulated DOM and transport; no browser/server required. */
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
class Element {
  constructor(tag='div'){this.tag=tag;this.children=[];this.attrs={};this.hidden=false;this.disabled=false;this.textContent='';this.value='';this.scrollTop=0;this.clientHeight=400;this.scrollHeight=400;}
  append(...children){this.children.push(...children);}
  replaceChildren(...children){this.children=children;this.scrollHeight=400+children.length*20;}
  setAttribute(name,value){this.attrs[name]=value;}
}
const nodes=new Map();
const root={querySelector(q){if(!nodes.has(q))nodes.set(q,new Element());return nodes.get(q);}};
const get=name=>root.querySelector('[data-chat-'+name+']');
const document={createElement:tag=>new Element(tag),visibilityState:'visible'};
const window={};
const file=path.join(__dirname,'../../src/ghde_labs/web/static/participant/chat.js');
vm.runInNewContext(fs.readFileSync(file,'utf8'),{window,document,URLSearchParams,Map,Date,JSON,console,setInterval:()=>1,clearInterval:()=>{}});
const {ChatPanel,parameters}=window.GHDEChat;
const message=(id,text,mine=false)=>({id,text,mine,sender_name:'Formateur',sender_role:mine?'participant':'trainer',created_at:'2026-12-18T12:00:00Z'});
let messages={private:[message(1,'<script>alert(1)</script>')],group:[message(2,'bonjour groupe')]};
let count={private:1,group:1};const calls=[];let delayed=null;
const transport=async(context,op,c,data,before)=>{
  calls.push({context,op,channel:c?.channel,data,before});
  if(op==='conversations')return {settings:{enabled:true,private:true,group:true},conversations:['private','group'].map(channel=>({channel,label:channel,preview:'',last_id:messages[channel].at(-1)?.id??null,unread:count[channel]})),unread:count.private+count.group};
  if(op==='history'){
    if(delayed){const task=delayed;delayed=null;return task;}
    return {messages:messages[c.channel],has_older:false};
  }
  if(op==='read'){count[c.channel]=0;return {read_through:data.through};}
  if(op==='send'){messages[c.channel]=[...messages[c.channel],message(3,data.text,true)];return messages[c.channel].at(-1);}
};
const tick=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
 const chat=new ChatPanel(root,transport);
 chat.connect('scope',false);await tick();
 assert(!calls.some(c=>c.op==='history'));
 assert.equal(chat.selected.channel,'private');
 chat.setOpen(true);await tick();
 assert(calls.some(c=>c.op==='read'&&c.channel==='private'));
 assert.equal(get('messages').children[0].children[1].textContent,'<script>alert(1)</script>');
 assert(!get('form').hidden);
 get('input').value='ma réponse';get('input').oninput();await chat.submit();await tick();
 assert(calls.some(c=>c.op==='send'&&c.data.text==='ma réponse'));
 assert.equal(get('input').value,'');
 assert(get('messages').children.some(m=>m.children[1]?.textContent==='ma réponse'));
 chat.select(chat.rows.find(c=>c.channel==='group'));await tick();
 assert.equal(get('messages').children[0].children[1].textContent,'bonjour groupe');
 // Closing a conversation prevents new incoming messages from being marked read.
 chat.setOpen(false);count.group=1;messages.group=[message(2,'bonjour groupe'),message(4,'new')];
 const num=calls.filter(c=>c.op==='read').length;
 await chat.refresh();assert.equal(calls.filter(c=>c.op==='read').length,num);
 // A late HTTP response from a closed/revoked conversation cannot repopulate the UI.
 let resolve;delayed=new Promise(r=>resolve=r);chat.setOpen(true);await tick();
 chat.disconnect();resolve({messages:[message(999,'late secret')],has_older:false});await tick();
 assert.equal(get('messages').children.length,0);
 assert(get('form').hidden);assert.equal(chat.context,null);
 assert.equal(parameters({channel:'private',participant_id:'p1'},25),'?channel=private&participant_id=p1&before=25');
 console.log('PASS: closed-channel unread, message rendering, sends, conversation switch, stale response invalidation');
})().catch(error=>{console.error(error);process.exitCode=1;});
