/* Participant view navigation. Presentation only: no API, storage or URL changes.
   The invitation fragment belongs to the access flow, not to navigation. */
(() => {
  'use strict';
  const sidebar=document.getElementById('participant-navigation');
  const views=Array.from(sidebar.querySelectorAll('[data-participant-view]'),button=>({
    key:button.dataset.participantView,
    button,
    panel:document.getElementById(button.getAttribute('aria-controls'))
  }));
  let session=null,active=null;
  function select(key,scroll=false){
    if(!session||!views.some(view=>view.key===key))return;
    const changed=active!==key;
    active=key;
    for(const view of views){
      const selected=view.key===key;
      view.panel.hidden=!selected;
      if(selected)view.button.setAttribute('aria-current','page');
      else view.button.removeAttribute('aria-current');
    }
    if(changed&&scroll)window.scrollTo(0,0);
  }
  function connect(sid){
    if(!sid)return;
    if(session!==sid){session=sid;active=null;}
    sidebar.hidden=false;
    select(active||views[0].key);
  }
  function disconnect(){
    session=null;active=null;sidebar.hidden=true;
    for(const view of views){
      view.panel.hidden=true;
      view.button.removeAttribute('aria-current');
    }
  }
  for(const view of views)view.button.addEventListener('click',()=>select(view.key,true));
  disconnect();
  window.GHDEParticipantNavigation={connect,disconnect};
})();
