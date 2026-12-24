(() => {
  'use strict';
  const node=document.getElementById('evaluation-requests-unread');
  const child=document.getElementById('learning-nav-request-count');
  if(!node||!window.GHDEChat)return;
  function badge(node,count){if(!node)return;node.textContent=count>99?'99+':String(count);node.hidden=!(count>0);node.setAttribute('aria-label',count+' open evaluation requests');}
  let busy=false;
  async function refresh(){
    if(busy)return;busy=true;
    try{
      const data=await window.GHDEChat.request('/api/v1/evaluation/requests/summary');
      badge(node,data.pending);badge(child,data.pending);
    }catch{node.hidden=true;if(child)child.hidden=true;}finally{busy=false;}
  }
  void refresh();setInterval(()=>{if(document.visibilityState!=='hidden')void refresh();},6000);
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState!=='hidden')void refresh();});
  window.GHDEReviewBadge={refresh,badge};
})();
