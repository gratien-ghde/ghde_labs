(() => {
  'use strict';
  const ghdeT=(key, fallback, values=[])=>(typeof window !== 'undefined' ? window.GHDEI18n?.t(key, fallback, values) : undefined) ?? fallback.replace(/⟦(\d+)⟧/g, (_,i)=>String(values[Number(i)]));
  const {ChatPanel,request,parameters,badge}=window.GHDEChat;
  const $=id=>document.getElementById(id);
  const base='/api/v1/messages';
  let group=null, summaryBusy=false;
  const transport=(gid,op,c,data,before)=>{
    const path=base+'/groups/'+encodeURIComponent(gid);
    return op==='conversations'?request(path):request(path+'/'+op+parameters(c,before),op==='send'||op==='read'?'chat-'+op:undefined,data);
  };
  const chat=new ChatPanel($('trainer-chat'),transport,()=>{},()=>{});
  function pick(gid){
    if(group===gid)return;
    group=gid;chat.connect(gid,true);
  }
  async function refreshGroups(){
    if(summaryBusy)return;
    summaryBusy=true;
    try{
      const data=await request(base+'/summary');
      badge($('messages-unread'),data.unread);
      const select=$('messages-group'), old=group;
      const preferred=new URLSearchParams(location.search).get('group');
      const gid=data.groups.some(g=>g.id===old)?old:data.groups.some(g=>g.id===preferred)?preferred:data.groups[0]?.id??null;
      const signature=JSON.stringify(data.groups);
      if(select.dataset.signature!==signature){
        select.replaceChildren();
        for(const g of data.groups){
          const option=document.createElement('option');
          option.value=g.id;option.textContent=g.name+(g.unread?' ('+g.unread+ghdeT("ui.non_lus_58735b2526"," non lus)"):'')+(!g.settings.enabled?ghdeT("ui.desactivee_6c2298077d"," — désactivée"):'');select.append(option);
        }
        select.dataset.signature=signature;
      }
      select.disabled=!gid;if(gid)select.value=gid;
      $('trainer-chat').hidden=!gid;
      $('messages-feedback').textContent=gid?'':ghdeT("ui.aucun_groupe_de_formation_7973fa5877","Aucun groupe de formation.");
      pick(gid);
    }catch(error){$('messages-feedback').textContent=error.message;badge($('messages-unread'),0);}
    finally{summaryBusy=false;}
  }
  $('messages-group').onchange=e=>pick(e.target.value||null);
  $('messages-refresh').onclick=()=>{void refreshGroups();void chat.refresh();};
  void refreshGroups();setInterval(()=>{if(document.visibilityState!=='hidden')void refreshGroups();},5000);
})();
