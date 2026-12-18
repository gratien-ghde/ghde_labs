(() => {
  'use strict';
  const {ChatPanel,request,parameters,badge}=window.GHDEChat;
  const $=id=>document.getElementById(id);
  const shell=$('participant-chat'), panel=$('participant-chat-window'), toggle=$('participant-chat-toggle');
  let session=null;
  const transport=(sid,op,c,data,before)=>{
    const path='/participant/s/'+sid+'/api/chat';
    return op==='conversations'?request(path):request(path+'/'+op+parameters(c,before),op==='send'||op==='read'?'chat-'+op:undefined,data);
  };
  function visible(open){
    panel.hidden=!open;toggle.setAttribute('aria-expanded',String(open));chat.setOpen(open);
  }
  const chat=new ChatPanel(panel,transport,data=>{
    const available=data.settings.enabled&&data.conversations.length>0;
    badge($('participant-chat-unread'),data.unread);
    shell.hidden=!available;
    if(!available&&!panel.hidden)visible(false);
  },error=>{
    if(error.status===401){disconnect();document.dispatchEvent(new Event('ghde-chat-expired'));}
    if(error.status===403&&!panel.hidden)visible(false);
  });
  function disconnect(){
    chat.disconnect();session=null;shell.hidden=true;panel.hidden=true;
    toggle.setAttribute('aria-expanded','false');badge($('participant-chat-unread'),0);
  }
  toggle.onclick=()=>visible(panel.hidden);
  $('participant-chat-close').onclick=()=>{visible(false);toggle.focus();};
  window.GHDEParticipantChat={
    connect(sid){
      if(session===sid)return;
      disconnect();session=sid;chat.connect(sid,false);
    },
    disconnect
  };
})();
