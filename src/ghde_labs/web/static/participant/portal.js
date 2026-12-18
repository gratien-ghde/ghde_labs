(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  const scope=location.pathname.match(/^\/participant\/s\/([a-f0-9-]{36})\/$/);
  const sessionId=scope?scope[1]:null, base=sessionId?location.pathname+'api/':'/participant/api/';
  async function api(path,action,data){const options={cache:'no-store',credentials:'same-origin'};if(action)Object.assign(options,{method:'POST',headers:{'Content-Type':'application/json','X-GHDE-Action':action},body:JSON.stringify(data)});const r=await fetch(base+path,options),v=await r.json();if(!r.ok){const e=Error(v.detail||`HTTP ${r.status}`);e.status=r.status;throw e;}return v;}
  function signedOut(){ $('session').hidden=true;$('logout').hidden=true;$('activation').hidden=false;$('apps').replaceChildren();$('title').textContent='Votre espace de formation';$('subtitle').textContent='Accès individuel'; }
  function card(a){
    const div=document.createElement('article');div.className='app';
    const icon=document.createElement('span');icon.className='icon';icon.textContent=a.type==='terminal'?'TERMINAL':a.type==='editor'?'ESPACE DE TRAVAIL':'APPLICATION WEB';
    const title=document.createElement('h2');const path=a.path||(a.url?new URL(a.url).pathname:'/');
    title.textContent=a.type==='editor'?'Éditeur et fichiers':a.type==='terminal'?'Terminal Linux':path.split('/').filter(Boolean)[0]||a.service;
    const description=document.createElement('span');description.className='muted';description.textContent=a.type==='editor'?'Éditer, importer et télécharger les fichiers du workspace':path==='/'?a.service:path;
    let link;
    if(a.endpoint){
      link=document.createElement('button');link.type='button';link.className='open';link.textContent='Ouvrir ↗';
      link.onclick=async()=>{const tab=window.open('about:blank','_blank');if(tab)tab.opener=null;try{const v=await api('launch','gateway-launch',{endpoint:a.endpoint});if(tab)tab.location.replace(v.url);else location.assign(v.url);}catch(e){if(tab)tab.close();$('feedback').textContent=e.message;}};
    }else{
      const u=new URL(a.url);if(u.protocol!=='http:'||u.hostname!=='127.0.0.1')return null;
      link=document.createElement('a');link.href=u.href;link.className='open';link.textContent='Ouvrir ↗';link.target='_blank';link.rel='noopener noreferrer';
    }
    div.append(icon,title,description,link);return div;
  }
  function assigned(config){
    $('assigned-appsec').hidden=!config;$('assigned-objectives').replaceChildren();if(!config)return;
    for(const [provider,label] of [['juice-shop','Juice Shop']]){
      const selection=config.profile[provider],title=document.createElement('h3');title.textContent=label;
      const p=document.createElement('p');p.className='muted';p.textContent=selection.mode==='all'?'Tous les objectifs disponibles':selection.mode==='none'?'Non demandé dans ce parcours':selection.keys.length+' objectifs demandés';
      $('assigned-objectives').append(title,p);
      if(selection.mode==='selected'){const list=document.createElement('ul');for(const key of selection.keys){const item=document.createElement('li');const name=config.labels?.[provider]?.[key];item.textContent=name&&name!==key?name+' ('+key+')':key;list.append(item);}$('assigned-objectives').append(list);}
    }
    const webgoatTitle=document.createElement('h3'),webgoatNote=document.createElement('p');
    webgoatTitle.textContent='WebGoat';webgoatNote.className='muted';
    webgoatNote.textContent='Créez votre propre compte dans WebGoat. Aucun mot de passe à transmettre au formateur.';
    $('assigned-objectives').append(webgoatTitle,webgoatNote);
  }
  async function load(){try{const d=await api('session');if(d.session_id!==sessionId)throw Error('La session affichée ne correspond pas à cette invitation.');$('activation').hidden=true;$('session').hidden=false;$('logout').hidden=false;$('title').textContent=`Bienvenue, ${d.display_name}`;$('subtitle').textContent=d.group_name+' · Participant : '+d.participant_id;$('lab').textContent=`${d.lab_id} · ${d.lab_version}`;$('status').textContent=d.availability==='READY'?'Environnement disponible':`Environnement indisponible · ${d.state}`;$('status').classList.toggle('ready',d.availability==='READY');$('expiry').textContent='Accès valable jusqu’au '+new Date(d.expires_at*1000).toLocaleString();assigned(d.appsec);$('apps').replaceChildren(...d.access.map(card).filter(Boolean));$('feedback').textContent='';}catch(e){signedOut();$('feedback').textContent=e.status===401?'Une invitation valide est nécessaire.':e.message;}}
  async function start(){const token=location.hash.slice(1);if(token){history.replaceState(null,'',location.pathname);try{const activated=await api('activate','participant-activate',{token});
    const expected='/participant/s/'+activated.session_id+'/';
    if(activated.path!==expected||!/^\/participant\/s\/[a-f0-9-]{36}\/$/.test(expected)||(sessionId&&activated.session_id!==sessionId))throw Error('Invitation invalide pour cette session.');
    if(!sessionId){location.replace(expected);return;}
    }catch(e){signedOut();$('feedback').textContent=e.message;return;}}await load();}
  $('refresh').onclick=load;$('logout').onclick=async()=>{try{await api('logout','participant-logout',{});signedOut();$('feedback').textContent='Vous êtes déconnecté. Demandez une nouvelle invitation pour vous reconnecter.';}catch(e){$('feedback').textContent=e.message;}};start();
})();
