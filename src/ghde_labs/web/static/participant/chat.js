/* Shared message panel. All message content is rendered as text, never HTML. */
(() => {
  'use strict';
  function el(tag,text,cls) {
    const n=document.createElement(tag);
    if(text!==undefined)n.textContent=String(text);
    if(cls)n.className=cls;
    return n;
  }
  async function request(url, action, data) {
    const controller=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),10000);
    const options={cache:'no-store',credentials:'same-origin',signal:controller.signal};
    if(action)Object.assign(options,{method:'POST',headers:{'Content-Type':'application/json','X-GHDE-Action':action},body:JSON.stringify(data)});
    try{
      const response=await fetch(url,options), result=await response.json();
      if(!response.ok){const error=new Error(typeof result.detail==='string'?result.detail:'HTTP '+response.status);error.status=response.status;throw error;}
      return result;
    }finally{clearTimeout(timeout);}
  }
  const key=c=>c?JSON.stringify([c.channel,c.participant_id||'']):null;
  const count=n=>n>99?'99+':String(n);
  function badge(node,n){
    node.textContent=count(n);
    node.hidden=!(n>0);
    node.setAttribute('aria-label',n+' messages non lus');
  }
  function parameters(c,before) {
    const q=new URLSearchParams({channel:c.channel});
    if(c.participant_id)q.set('participant_id',c.participant_id);
    if(before!==undefined)q.set('before',before);
    return '?'+q.toString();
  }
  class ChatPanel {
    constructor(root, transport, onSummary=()=>{}, onError=()=>{}) {
      this.root=root;this.transport=transport;this.onSummary=onSummary;this.onError=onError;
      const get=name=>root.querySelector('[data-chat-'+name+']');
      for(const field of ['list','title','subtitle','older','messages','feedback','form','input','send'])this[field]=get(field);
      this.context=null;this.active=false;this.generation=0;this.selected=null;this.rows=[];this.items=[];this.hasOlder=false;this.loaded=false;this.signature=null;
      this.older.onclick=()=>void this.loadOlder();
      this.form.onsubmit=e=>{e.preventDefault();void this.submit();};
      this.input.oninput=()=>{this.send.disabled=this.sending||!this.input.value.trim();};
      this.send.disabled=true;
    }
    resetConversation(){
      this.items=[];this.hasOlder=false;this.loaded=false;this.messages.replaceChildren();this.older.hidden=true;
      this.title.textContent='Sélectionner une conversation';this.subtitle.textContent='';
      this.form.hidden=true;this.input.value='';this.send.disabled=true;this.feedback.textContent='';
      this.signature=null;
    }
    connect(context,active=true) {
      if(this.context===context){this.setOpen(active);return;}
      this.disconnect();
      this.context=context;this.active=active;
      if(context){
        this.timer=setInterval(()=>void this.refresh(),5000);
        void this.refresh();
      }
    }
    disconnect(){
      this.generation++;this.context=null;this.active=false;this.selected=null;this.rows=[];this.busy=null;this.sending=false;
      clearInterval(this.timer);this.timer=null;
      this.resetConversation();this.list.replaceChildren();
    }
    setOpen(open){
      if(this.active===open)return;
      this.active=open;this.generation++;this.busy=null;this.sending=false;
      this.send.disabled=!this.input.value.trim();
      if(open)void this.refresh();
    }
    isCurrent(g){return this.context!==null&&this.generation===g;}
    async refresh() {
      if(this.context===null||this.busy!==null&&this.busy!==undefined)return;
      const g=this.generation, context=this.context;
      this.busy=g;
      try{
        const data=await this.transport(context,'conversations');
        if(!this.isCurrent(g))return;
        this.rows=data.conversations;
        const chosen=this.rows.find(c=>key(c)===key(this.selected))||this.rows[0]||null;
        if(key(chosen)!==key(this.selected)){this.resetConversation();this.selected=chosen;}
        else this.selected=chosen;
        this.renderList();
        this.onSummary(data);
        if(!this.isCurrent(g))return;
        if(!this.selected){
          this.title.textContent='Messagerie désactivée';
          this.subtitle.textContent='Aucun canal disponible pour ce groupe.';
          return;
        }
        this.title.textContent=this.selected.label;
        this.subtitle.textContent=this.selected.channel==='group'?'Discussion de groupe':'Conversation privée';
        if(!this.active||document.visibilityState==='hidden')return;
        this.form.hidden=false;
        if(!this.loaded||this.selected.last_id!==(this.items.at(-1)?.id??null)){
          const data=await this.transport(context,'history',this.selected);
          if(!this.isCurrent(g)||!this.active)return;
          const previous=this.items, latest=data.messages;
          const atBottom=this.messages.scrollHeight-this.messages.scrollTop-this.messages.clientHeight<60;
          // If the latest page overlaps, keep already loaded older messages.
          // Otherwise reset to the latest page so that history cannot contain a silent gap.
          const keep=previous.length&&latest.some(m=>previous.some(p=>p.id===m.id));
          this.items=keep?[...new Map([...previous,...latest].map(m=>[m.id,m])).values()].sort((a,b)=>a.id-b.id):latest;
          this.hasOlder=keep?this.hasOlder:data.has_older;
          this.loaded=true;this.renderHistory(!keep||atBottom, false);
        }
        const last=this.items.at(-1);
        if(last&&this.selected.unread>0&&this.active&&document.visibilityState!=='hidden'&&this.messages.scrollHeight-this.messages.scrollTop-this.messages.clientHeight<60){
          await this.transport(context,'read',this.selected,{through:last.id});
          // Do not guess whether newly arriving messages have been read; next poll refreshes counts.
        }
        if(this.isCurrent(g)&&!this.sending)this.feedback.textContent='';
      }catch(error){if(this.isCurrent(g))this.fail(error);}
      finally{if(this.busy===g)this.busy=null;}
    }
    select(c){
      if(key(c)===key(this.selected))return;
      this.generation++;this.busy=null;this.sending=false;this.selected=c;this.resetConversation();this.renderList();void this.refresh();
    }
    renderList(){
      const signature=JSON.stringify([key(this.selected),this.rows]);
      if(this.signature===signature)return;
      this.signature=signature;this.list.replaceChildren();
      for(const c of this.rows){
        const button=el('button',undefined,'chat-list-row');button.type='button';
        button.setAttribute('aria-current',key(c)===key(this.selected)?'true':'false');
        const head=el('span',undefined,'chat-list-label'), pill=el('span',undefined,'chat-badge');
        badge(pill,c.unread);head.append(el('strong',c.label),pill);
        button.append(head,el('span',c.preview||'Aucun message','chat-preview'));
        button.onclick=()=>this.select(c);this.list.append(button);
      }
    }
    renderHistory(toBottom, prepend=false){
      const previousTop=this.messages.scrollTop, offset=this.messages.scrollHeight-previousTop;
      this.messages.replaceChildren();
      if(!this.items.length)this.messages.append(el('p','Aucun message pour le moment.','chat-muted'));
      for(const m of this.items){
        const bubble=el('article',undefined,'chat-message'+(m.mine?' mine':''));
        const meta=el('div',undefined,'chat-message-meta');
        meta.append(el('strong',m.mine?'Vous':m.sender_name),el('time',new Date(m.created_at).toLocaleString()));
        bubble.append(meta,el('p',m.text,'chat-message-text'));this.messages.append(bubble);
      }
      this.older.hidden=!this.hasOlder;
      this.messages.scrollTop=toBottom?this.messages.scrollHeight:prepend?this.messages.scrollHeight-offset:previousTop;
    }
    async loadOlder(){
      if(!this.active||!this.selected||!this.hasOlder||this.busy!==null&&this.busy!==undefined||!this.items.length)return;
      const g=this.generation, context=this.context, c=this.selected;
      this.busy=g;this.older.disabled=true;
      try{
        const data=await this.transport(context,'history',c,undefined,this.items[0].id);
        if(!this.isCurrent(g))return;
        this.items=[...data.messages,...this.items];this.hasOlder=data.has_older;
        this.renderHistory(false,true);
      }catch(error){if(this.isCurrent(g))this.fail(error);}
      finally{if(this.busy===g)this.busy=null;this.older.disabled=false;}
    }
    async submit(){
      if(!this.active||!this.selected||this.sending||!this.input.value.trim())return;
      const g=this.generation, context=this.context, c=this.selected, text=this.input.value;
      this.sending=true;this.send.disabled=true;
      let delivered=false;
      try{
        await this.transport(context,'send',c,{text});
        if(!this.isCurrent(g))return;
        if(this.input.value===text)this.input.value='';
        this.feedback.textContent='';this.messages.scrollTop=this.messages.scrollHeight;this.loaded=false;delivered=true;
      }catch(error){if(this.isCurrent(g))this.fail(error);}
      finally{
        if(this.isCurrent(g)){
          this.sending=false;this.send.disabled=!this.input.value.trim();if(delivered)void this.refresh();
        }
      }
    }
    fail(error){
      if(error.status===401||error.status===403||error.status===404){this.rows=[];this.selected=null;this.resetConversation();this.list.replaceChildren();}
      this.feedback.textContent=error.message||'Messagerie momentanément indisponible.';
      this.onError(error);
    }
  }
  window.GHDEChat={ChatPanel,request,parameters,badge};
})();
