(() => {
  'use strict';
  const node=document.getElementById('messages-unread');
  if(!node||!window.GHDEChat)return;
  let busy=false;
  async function refresh(){
    if(busy)return;busy=true;
    try{
      const data=await window.GHDEChat.request('/api/v1/messages/summary');
      window.GHDEChat.badge(node,data.unread);
    }catch{node.hidden=true;}finally{busy=false;}
  }
  // The Messages page refreshes its own group selector and publishes the count.
  if(!document.getElementById('messages-page')){
    void refresh();setInterval(()=>{if(document.visibilityState!=='hidden')void refresh();},6000);
    document.addEventListener('visibilitychange',()=>{if(document.visibilityState!=='hidden')void refresh();});
  }
})();
