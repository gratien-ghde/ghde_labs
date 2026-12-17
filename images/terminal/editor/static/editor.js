(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const el = (tag,text,cls) => {const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
  const textBox=$('editor'), highlight=$('highlight');
  const tabs=new Map();let active=null, folder='', creating='file', folderRequest=0, working=false;
  const MAX_TABS=10, MAX_UPLOAD=12*1024*1024, MAX_BATCH=100*1024*1024, MAX_ITEMS=1000;
  let selection=null, clipboard=null, dragSource=null, downloadTicket=null, ticketRequest=0;
  let openRequest=0, readAbort=null, listAbort=null, preparingDrag=false;
  const isWithin=(path,base)=>!base||path===base||path.startsWith(base+'/');
  const standard=path=>['exercises','projects','exchange','livrable'].includes(path);
  const nameKey=name=>name.normalize('NFC').toLowerCase();

  const normalize=s=>s.replace(/\r\n?/g,'\n');
  const join=(parent,name)=>parent?parent+'/'+name:name;
  const parentOf=path=>path.includes('/')?path.slice(0,path.lastIndexOf('/')):'';
  const leaf=path=>path.split('/').pop();
  const dirty=t=>!!t&&t.content!==t.saved;
  const current=()=>tabs.get(active);
  const status=(message,error=false)=>{$('status').textContent=message;$('status').classList.toggle('error',error);};
  const formatSize=n=>n<1024?n+' o':(n/1024).toFixed(1)+' Kio';
  const extension=path=>leaf(path).toLowerCase().split('.').pop();
  function mode(path){
    const ext=extension(path);
    if(['c','h','cpp','hpp','cc','cxx','hh'].includes(ext))return 'C / C++';
    if(ext==='rs')return 'Rust';
    if(ext==='py')return 'Python';
    if(ext==='json')return 'JSON';
    if(['yml','yaml'].includes(ext))return 'YAML';
    if(['js','ts','jsx','tsx'].includes(ext))return 'JavaScript / TypeScript';
    if(['sh','bash'].includes(ext))return 'Shell';
    if(['java','cs','go','kt'].includes(ext))return 'Code';
    return 'Texte';
  }
  async function api(endpoint,data,signal){
    const options={cache:'no-store',credentials:'same-origin',signal,headers:{'X-GHDE-Editor':'workspace-v1'}};
    if(data){options.method='POST';options.headers['Content-Type']='application/json';options.body=JSON.stringify(data);}
    const res=await fetch(endpoint,options);
    let obj;
    try{obj=await res.json();}catch(_){throw Error(res.status===401?'Accès expiré : rouvrez l’éditeur depuis le portail.':'Réponse indisponible (HTTP '+res.status+').');}
    if(!res.ok)throw Error(obj.error||obj.detail||'HTTP '+res.status);
    return obj;
  }
  const get=(name,path,signal)=>api('/api/'+name+'?'+new URLSearchParams({path}),undefined,signal);
  function syncScroll(){highlight.scrollTop=textBox.scrollTop;highlight.scrollLeft=textBox.scrollLeft;}
  const common='if else elif for while do switch case break continue return class struct enum union namespace typedef template typename using public private protected static const constexpr consteval volatile void int char float double bool long short unsigned signed auto new delete try catch throw import from as def lambda with yield async await pass None True False true false null let mut fn impl trait pub mod use match loop move ref unsafe type where self Self super crate in is not and or assert raise finally except global nonlocal var function export interface extends package func defer select range nil include define';
  const keywords=new Set(common.split(' '));
  function colorize(){
    const t=current();if(!t)return;
    const value=textBox.value;
    const lang=mode(t.path);
    const plain=lang==='Texte'||value.length>150000;
    $('editor-shell').classList.toggle('plain',plain);
    highlight.replaceChildren();
    if(plain)return;
    // Small lexical highlighter, not a compiler or language server.
    const hash=['Python','YAML','Shell'].includes(lang);
    const pattern=hash? /#[^\n]*|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|\b(?:0x[0-9a-fA-F]+|\d+(?:\.\d+)?)\b|\b[A-Za-z_][A-Za-z0-9_]*\b/g :
      /\/\*[\s\S]*?\*\/|\/\/[^\n]*|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|\b(?:0x[0-9a-fA-F]+|\d+(?:\.\d+)?)\b|\b[A-Za-z_][A-Za-z0-9_]*\b/g;
    let last=0;
    const fragment=document.createDocumentFragment();
    for(const m of value.matchAll(pattern)){
      if(m.index>last)fragment.append(document.createTextNode(value.slice(last,m.index)));
      const v=m[0];let cls='';
      if(v.startsWith('//')||v.startsWith('/*')||(hash&&v.startsWith('#')))cls='tok-comment';
      else if(v.startsWith('"')||v.startsWith("'"))cls='tok-string';
      else if(/^\d/.test(v))cls='tok-number';
      else if(keywords.has(v))cls='tok-keyword';
      fragment.append(cls?el('span',v,cls):document.createTextNode(v));
      last=m.index+v.length;
    }
    fragment.append(document.createTextNode(value.slice(last)+'\n'));
    highlight.append(fragment);syncScroll();
  }
  function position(){
    const pos=textBox.selectionStart,before=textBox.value.slice(0,pos);
    $('position').textContent='Lg '+(before.split('\n').length)+', Col '+(pos-before.lastIndexOf('\n'));
  }
  function controls(updateManager=true){
    const t=current();
    $('save').disabled=working||!t||!t.writable||!dirty(t);
    $('reload').disabled=working||!t;
    textBox.readOnly=working||!t||!t.writable;
    $('file-state').textContent=t?(!t.writable?'Lecture seule':dirty(t)?'Modifié':'Enregistré'):'';
    if(updateManager)managerControls();
  }
  function renderTabs(updateManager=true){
    const container=$('tabs');container.replaceChildren();
    for(const t of tabs.values()){
      const tab=el('div',undefined,'tab'+(active===t.path?' active':''));
      const select=el('button',leaf(t.path)+(dirty(t)?' •':''),'tab-select');
      select.type='button';select.title=t.path;select.setAttribute('aria-label','Ouvrir '+t.path);select.addEventListener('click',()=>{cancelOpen();selectTab(t.path);});
      const close=el('button','×','tab-close');close.type='button';close.setAttribute('aria-label','Fermer '+t.path);
      close.addEventListener('click',()=>closeTab(t.path));
      tab.append(select,close);container.append(tab);
    }
    controls(updateManager);
  }
  function stash(){
    const t=current();if(t){
      t.start=textBox.selectionStart;t.end=textBox.selectionEnd;
      t.top=textBox.scrollTop;t.left=textBox.scrollLeft;
    }
  }
  function selectTab(path,force=false){
    if(working&&!force)return;
    const t=tabs.get(path);if(!t)return;
    stash();active=path;
    $('document').hidden=false;$('welcome').hidden=true;
    $('file-path').textContent='workspace/'+t.path;$('language').textContent=mode(t.path);
    $('encoding').textContent='UTF-8 · '+(t.eol==='\r\n'?'CRLF':'LF');
    textBox.value=t.content;textBox.setSelectionRange(t.start||0,t.end||0);
    textBox.scrollTop=t.top||0;textBox.scrollLeft=t.left||0;
    renderTabs();colorize();position();
    for(const row of $('files').children)row.classList.toggle('active',row.dataset.path===path);
  }
  function closeTab(path){
    if(working)return;
    if(dirty(tabs.get(path))&&!window.confirm('Fermer sans enregistrer '+path+' ?'))return;
    if(active===path){active=null;tabs.delete(path);const next=[...tabs.keys()].pop();if(next)selectTab(next);else{$('document').hidden=true;$('welcome').hidden=false;renderTabs();}}
    else{tabs.delete(path);renderTabs();}
  }
  function tabFromFile(data){
    const value=normalize(data.content);
    const crlf=data.content.includes('\r\n')&&!data.content.replace(/\r\n/g,'').includes('\n');
    return {path:data.path,content:value,saved:value,revision:data.revision,writable:data.writable,eol:crlf?'\r\n':'\n',start:0,end:0,top:0,left:0};
  }
  function cancelOpen(){++openRequest;readAbort?.abort();readAbort=null;}
  async function open(path){
    if(working)return;
    cancelOpen();const ticket=openRequest;
    if(tabs.has(path)){selectTab(path);status('Fichier ouvert : '+path);return;}
    if(tabs.size>=MAX_TABS){status('Dix fichiers ouverts au maximum. Fermez un onglet.',true);return;}
    const controller=new AbortController();readAbort=controller;
    status('Ouverture : '+path+'…');
    try {
      const data=await get('read',path,controller.signal);
      if(ticket!==openRequest||working)return;
      if(!tabs.has(path)&&tabs.size<MAX_TABS)tabs.set(path,tabFromFile(data));
      selectTab(path);status('Fichier ouvert : '+path);
    }catch(e){if(ticket===openRequest&&e.name!=='AbortError')status(e.message,true);}
    finally{if(readAbort===controller)readAbort=null;}
  }
  async function list(path){
    const ticket=++folderRequest;listAbort?.abort();const controller=new AbortController();listAbort=controller;managerControls();
    try {
      const data=await get('list',path,controller.signal);
      if(ticket!==folderRequest)return;
      if(folder!==data.path){clearSelection();}
      folder=data.path;$('folder-path').textContent='workspace'+(folder?'/'+folder:'');$('folder-path').title=$('folder-path').textContent;
      $('up').disabled=!folder;
      const root=$('files');root.replaceChildren();
      for(const item of data.entries){
        const full=join(folder,item.name),isDir=item.kind==='directory';
        const row=el('button',undefined,'file-row'+(isDir?' directory':'')+(full===active?' active':''));row.type='button';row.dataset.path=full;row.title=item.name;
        row.append(el('span',isDir?'▸':'·','file-icon'),el('span',item.name,'filename'));
        if(!isDir)row.append(el('span',formatSize(item.size),'file-size'));
        row.draggable=true;row.dataset.kind=item.kind;
        const entry={path:full,kind:item.kind};
        row.addEventListener('click',e=>{
          if(working)return;
          choose(entry);
          if(!e.shiftKey&&!e.ctrlKey&&!e.metaKey)openSelected();
        });
        row.addEventListener('contextmenu',e=>{e.preventDefault();if(!working){choose(entry);showMenu(e.clientX,e.clientY);}});
        row.addEventListener('keydown',e=>{
          if(working)return;
          if(e.key==='ContextMenu'||(e.shiftKey&&e.key==='F10')){
            e.preventDefault();choose(entry);const r=row.getBoundingClientRect();showMenu(r.left+12,r.bottom);
          }
        });
        row.addEventListener('dragstart',e=>{
          if(working){e.preventDefault();return;}
          dragSource={path:full,kind:item.kind};
          const native=selection?.path===full&&downloadTicket&&Date.now()-downloadTicket.time<290000;
          e.dataTransfer.effectAllowed=native?'copyMove':'move';
          e.dataTransfer.setData('application/x-ghde-workspace',full);
          // When preselected, the same row can be moved inside the explorer
          // or copied to the physical PC by a compatible Chromium browser.
          if(native){
            const t=downloadTicket;
            e.dataTransfer.setData('DownloadURL',t.media+':'+t.filename+':'+new URL(t.url,location.origin).href);
          }
        });
        row.addEventListener('dragend',()=>{dragSource=null;clearDrop();});
        if(isDir)dropTarget(row,()=>full);
        root.append(row);
      }
      if(selection&&!data.entries.some(item=>join(folder,item.name)===selection.path)){clearSelection();}
      managerControls();
      $('file-notice').textContent=(data.entries.length?data.entries.length+' élément(s)':'Dossier vide')+(data.skipped?' · '+data.skipped+' entrée(s) non éditable(s) ignorée(s)':'');
      return true;
    } catch(e){if(ticket===folderRequest&&e.name!=='AbortError')status(e.message,true);return false;}
    finally{if(listAbort===controller){listAbort=null;managerControls();}}
  }
  function managerControls(){
    const path=selection?.path, protectedItem=path&&standard(path), busy=working||!!listAbort;
    for(const id of ['new-file','new-folder','upload-files','upload-folder','welcome-create'])$(id).disabled=busy;
    $('refresh').disabled=working;
    $('up').disabled=working||!folder;
    for(const id of ['open-selected','copy-selected','download-selected'])$(id).disabled=busy||!selection;
    for(const id of ['rename-selected','cut-selected','delete-selected'])$(id).disabled=busy||!selection||protectedItem;
    $('paste-selected').disabled=busy||!clipboard;
    $('download-zip').disabled=busy;
    $('drag-download').disabled=busy||!selection;
    $('drag-download').draggable=!$('drag-download').disabled;
    $('drag-download').textContent=preparingDrag?'Préparation du glisser…':'⇄ Glisser vers le PC';
    $('selection-label').textContent=path?leaf(path)+(selection.kind==='directory'?' /':''):'Aucun élément sélectionné';
    $('selection-label').title=protectedItem?'Dossier pédagogique standard : contenu modifiable, dossier protégé.':(path||'');
    $('clipboard-label').textContent=clipboard?(clipboard.operation==='copy'?'Copié : ':'Coupé : ')+clipboard.path:'';
    for(const row of $('files').children){
      row.classList.toggle('selected',row.dataset.path===path);
      row.classList.toggle('cut',clipboard?.operation==='move'&&row.dataset.path===clipboard.path);
      row.setAttribute('aria-pressed',String(row.dataset.path===path));
      row.draggable=!busy;
    }
  }
  function clearSelection(){
    selection=null;downloadTicket=null;preparingDrag=false;++ticketRequest;
  }
  async function prepareDrag(){
    if(!selection||preparingDrag||(downloadTicket&&Date.now()-downloadTicket.time<240000))return;
    const request=++ticketRequest,item=selection;
    downloadTicket=null;preparingDrag=true;managerControls();
    try{
      const data=await api('/api/download-ticket',{path:item.path,archive:false});
      if(request===ticketRequest&&selection===item)downloadTicket={...data,time:Date.now()};
    }catch(e){if(request===ticketRequest)status(e.message,true);}
    finally{if(request===ticketRequest){preparingDrag=false;managerControls();}}
  }
  function choose(item){
    if(selection?.path!==item.path){clearSelection();selection=item;}
    managerControls();
  }
  function navigate(path){
    cancelOpen();clearSelection();managerControls();status('Chargement du dossier…');
    list(path).then(ok=>{if(ok)status('Dossier : workspace'+(path?'/'+path:''));});
  }
  function openSelected(){
    if(working||!selection)return;
    const item=selection;item.kind==='directory'?navigate(item.path):open(item.path);
  }
  const context=$('file-context');
  function hideMenu(){context.hidden=true;}
  function showMenu(x,y){
    context.hidden=false;
    for(const action of context.querySelectorAll('button[data-action]')){
      action.disabled=$(action.dataset.action).disabled;
    }
    const rect=context.getBoundingClientRect();
    context.style.left=Math.max(4,Math.min(x,innerWidth-rect.width-4))+'px';
    context.style.top=Math.max(4,Math.min(y,innerHeight-rect.height-4))+'px';
    context.querySelector('button:not(:disabled)')?.focus();
  }
  context.addEventListener('click',e=>{
    const action=e.target.closest('button[data-action]');
    if(!action||action.disabled)return;
    hideMenu();$(action.dataset.action).click();
  });
  document.addEventListener('pointerdown',e=>{if(!context.contains(e.target))hideMenu();});
  document.addEventListener('keydown',e=>{if(e.key==='Escape')hideMenu();});
  window.addEventListener('resize',hideMenu);
  function setClipboard(operation){
    if(working||listAbort||!selection||(operation==='move'&&standard(selection.path)))return;
    clipboard={...selection,operation};managerControls();
    status((operation==='copy'?'Copié : ':'Coupé : ')+clipboard.path+' — naviguez puis cliquez sur Coller ici.');
  }
  function affected(path){return [...tabs.values()].filter(t=>isWithin(t.path,path));}
  function remapTabs(source,destination){
    const was=active;stash();
    for(const t of affected(source)){tabs.delete(t.path);t.path=destination+t.path.slice(source.length);tabs.set(t.path,t);}
    if(was&&isWithin(was,source)){active=null;selectTab(destination+was.slice(source.length),true);}
    else renderTabs();
  }
  function removeTabs(path){
    const was=active;for(const t of affected(path))tabs.delete(t.path);
    if(was&&isWithin(was,path)){
      active=null;const next=[...tabs.keys()].pop();
      if(next)selectTab(next,true);
      else{$('document').hidden=true;$('welcome').hidden=false;renderTabs();}
    }else renderTabs();
  }
  async function transfer(source,destination,operation){
    if(working)return;
    if(operation==='copy'&&affected(source).some(dirty)&&!confirm('Copier les fichiers enregistrés ? Les modifications non enregistrées ne sont pas incluses.'))return;
    cancelOpen();working=true;controls();status(operation==='move'?'Déplacement…':'Copie…');
    try{
      await api('/api/transfer',{source,destination,operation});
      if(operation==='move'){
        remapTabs(source,destination);
        if(clipboard&&isWithin(clipboard.path,source))clipboard=null;
      }
      clearSelection();
      await list(isWithin(folder,source)&&operation==='move'?destination+folder.slice(source.length):folder);
      status((operation==='move'?'Déplacé : ':'Copié : ')+destination);
    }catch(e){status(e.message,true);}
    finally{working=false;controls();}
  }
  function paste(){if(working||listAbort||!clipboard)return;transfer(clipboard.path,join(folder,leaf(clipboard.path)),clipboard.operation);}
  function rename(){
    if(working||listAbort||!selection||standard(selection.path))return;
    const source=selection.path, name=prompt('Nouveau nom de '+leaf(source),leaf(source));
    if(name===null||name===leaf(source))return;
    if(!name||name.includes('/')||name.includes('\\')){status('Saisissez un nom simple.',true);return;}
    transfer(source,join(parentOf(source),name),'move');
  }
  async function remove(){
    if(working||listAbort||!selection||standard(selection.path))return;
    const path=selection.path;
    if(!confirm('Supprimer définitivement '+path+(selection.kind==='directory'?' et tout son contenu':'')+' ?'+(affected(path).some(dirty)?' Les modifications non enregistrées seront perdues.':'')))return;
    cancelOpen();working=true;controls();status('Suppression…');
    try{
      await api('/api/delete',{path});removeTabs(path);
      if(clipboard&&isWithin(clipboard.path,path))clipboard=null;
      clearSelection();await list(folder);
      status('Supprimé : '+path);
    }catch(e){status(e.message,true);await list(folder);}
    finally{working=false;controls();}
  }
  function validPlan(plan){
    if(!plan.length)throw Error('Aucun fichier ou dossier détecté.');
    if(plan.length>MAX_ITEMS)throw Error('Limite : 1 000 éléments par transfert.');
    let size=0;const keys=new Set();
    for(const item of plan){
      if(item.path.split('/').length>64)throw Error('Dossier trop profond.');
      const key=item.path.split('/').map(nameKey).join('/');
      if(keys.has(key))throw Error('Noms en conflit : '+item.path);
      keys.add(key);
      if(item.file){size+=item.file.size;if(item.file.size>MAX_BATCH)throw Error(item.path+' dépasse 100 Mio.');}
    }
    if(size>MAX_BATCH)throw Error('Limite : 100 Mio par dépôt.');
  }
  function filesPlan(files){
    const plan=[],dirs=new Set();
    for(const file of files){
      const path=file.webkitRelativePath||file.name, names=path.split('/');
      for(let i=1;i<names.length;i++){
        const d=names.slice(0,i).join('/');if(!dirs.has(d)){dirs.add(d);plan.push({path:d});}
      }
      plan.push({path,file});
      if(plan.length>MAX_ITEMS)throw Error('Limite : 1 000 éléments par transfert.');
    }
    return plan;
  }
  async function entryPlan(entries){
    const plan=[];
    async function visit(entry,prefix,depth){
      if(depth>64||plan.length>=MAX_ITEMS)throw Error('Dépôt trop volumineux ou trop profond.');
      const path=join(prefix,entry.name);
      if(entry.isFile){const file=await new Promise((resolve,reject)=>entry.file(resolve,reject));plan.push({path,file});}
      else if(entry.isDirectory){
        plan.push({path});const reader=entry.createReader();
        while(true){
          const batch=await new Promise((resolve,reject)=>reader.readEntries(resolve,reject));
          if(!batch.length)break;
          for(const child of batch)await visit(child,path,depth+1);
        }
      }else throw Error('Type de fichier non pris en charge.');
    }
    for(const entry of entries)await visit(entry,'',1);
    return plan;
  }
  async function sendBinary(endpoint,params,file){
    const response=await fetch(endpoint+'?'+new URLSearchParams(params),{
      method:'POST',cache:'no-store',credentials:'same-origin',
      headers:{'X-GHDE-Editor':'workspace-v1','Content-Type':'application/octet-stream'},body:file
    });
    let result;try{result=await response.json();}catch(_){throw Error('Transfert interrompu (HTTP '+response.status+').');}
    if(!response.ok)throw Error(result.error||result.detail||'HTTP '+response.status);
    return result;
  }
  async function uploadFile(path,file){
    if(file.size<=MAX_UPLOAD)return sendBinary('/api/upload',{path},file);
    const {ticket}=await api('/api/upload-begin',{path,size:file.size});
    try{
      let offset=0;
      while(offset<file.size){
        const end=Math.min(offset+MAX_UPLOAD,file.size);
        const result=await sendBinary('/api/upload-chunk',{ticket,offset},file.slice(offset,end));
        if(result.offset!==end)throw Error('Accusé de réception de bloc invalide.');
        offset=end;status('Import '+path+' : '+Math.round(offset/file.size*100)+' %');
      }
      return await api('/api/upload-finish',{ticket});
    }catch(error){try{await api('/api/upload-abort',{ticket});}catch(_){}throw error;}
  }
  async function upload(target,planFactory){
    if(working||listAbort)return;
    cancelOpen();working=true;controls();let completed=0;status('Préparation du dépôt…');
    try{
      const plan=await planFactory();validPlan(plan);
      const existing=await get('list',target);
      const existingKeys=new Set(existing.entries.map(e=>nameKey(e.name)));
      for(const root of new Set(plan.map(i=>i.path.split('/')[0])))
        if(existingKeys.has(nameKey(root)))throw Error('Un élément existe déjà : '+root+'. Aucun remplacement.');
      for(const item of plan){
        const path=join(target,item.path);
        status('Import '+(completed+1)+'/'+plan.length+' : '+item.path);
        if(item.file)await uploadFile(path,item.file);else await api('/api/create',{path,kind:'directory'});
        completed++;
      }
      status('Import terminé : '+completed+' élément(s) dans workspace/'+target);
    }catch(e){status((completed?completed+' élément(s) importé(s) avant interruption. ':'')+(e.message||'Impossible de lire ce dépôt.'),true);}
    finally{await list(folder);working=false;controls();}
  }
  function clearDrop(){document.querySelectorAll('.drop-target').forEach(e=>e.classList.remove('drop-target'));}
  function dropTarget(node,destination){
    node.addEventListener('dragover',e=>{
      if(working||listAbort||(!dragSource&&!Array.from(e.dataTransfer.types).includes('Files')))return;
      e.preventDefault();e.stopPropagation();clearDrop();node.classList.add('drop-target');
      e.dataTransfer.dropEffect=dragSource?'move':'copy';
    });
    node.addEventListener('dragleave',e=>{if(!node.contains(e.relatedTarget))node.classList.remove('drop-target');});
    node.addEventListener('drop',e=>{
      if(working||listAbort)return;
      e.preventDefault();e.stopPropagation();clearDrop();
      const target=destination();
      if(dragSource&&e.dataTransfer.getData('application/x-ghde-workspace')===dragSource.path){
        const source=dragSource.path;dragSource=null;transfer(source,join(target,leaf(source)),'move');return;
      }
      // Capture DataTransfer items synchronously; after an await the store is protected.
      const items=Array.from(e.dataTransfer.items||[]).filter(i=>i.kind==='file');
      const entries=items.map(i=>i.webkitGetAsEntry?.()).filter(Boolean);
      const files=Array.from(e.dataTransfer.files||[]);
      if(entries.length&&entries.length===items.length)upload(target,()=>entryPlan(entries));
      else if(files.length)upload(target,()=>filesPlan(files));
      else status('Aucun fichier détecté. Utilisez les boutons d’import.',true);
    });
  }
  async function download(path,archive){
    if(working)return;
    cancelOpen();working=true;controls();status('Préparation du téléchargement…');
    try{
      if(affected(path||'').some(dirty))status('Téléchargement de la version enregistrée…');
      const t=await api('/api/download-ticket',{path,archive});
      const res=await fetch(t.url,{cache:'no-store',credentials:'same-origin'});
      if(!res.ok){
        let data;try{data=await res.json();}catch(_){}
        throw Error(data?.error||data?.detail||'Téléchargement impossible (HTTP '+res.status+').');
      }
      const url=URL.createObjectURL(await res.blob());
      const a=el('a');a.href=url;a.download=t.filename;document.body.append(a);a.click();a.remove();
      window.setTimeout(()=>URL.revokeObjectURL(url),60000);
      status('Téléchargement transmis au navigateur : '+t.filename);
    }catch(e){status(e.message,true);}
    finally{working=false;controls();}
  }
  function input(){
    const t=current();if(!t)return;
    t.content=textBox.value;renderTabs(false);colorize();position();
  }
  async function save(){
    const t=current();if(working||!t||!t.writable||!dirty(t))return;
    const sent=t.content, path=t.path;cancelOpen();working=true;controls();status('Enregistrement…');
    try{
      const data=await api('/api/save',{path,content:t.eol==='\r\n'?sent.replace(/\n/g,'\r\n'):sent,revision:t.revision});
      t.saved=sent;t.revision=data.revision;
      status('Enregistré : workspace/'+path);
      await list(folder);
    }catch(e){status(e.message,true);}
    finally{working=false;renderTabs();}
  }
  async function reload(){
    const t=current();if(working||!t)return;
    if(dirty(t)&&!window.confirm('Recharger depuis le terminal et abandonner les modifications non enregistrées ?'))return;
    cancelOpen();working=true;controls();
    try{
      const data=await get('read',t.path);
      tabs.set(t.path,tabFromFile(data));active=null;working=false;selectTab(t.path);status('Fichier rechargé : '+t.path);
    }catch(e){status(e.message,true);}
    finally{working=false;renderTabs();}
  }
  let createFolder='';
  function create(kind){
    if(working||listAbort)return;
    creating=kind;createFolder=folder;
    $('create-title').textContent=kind==='file'?'Créer un fichier':'Créer un dossier';
    $('create-location').textContent='Dans workspace'+(createFolder?'/'+createFolder:'');
    $('create-name').value='';$('create-error').textContent='';$('create-dialog').showModal();$('create-name').focus();
  }
  $('create-form').addEventListener('submit',async e=>{
    e.preventDefault();if(working)return;
    const name=$('create-name').value;if(!name||name.includes('/')||name.includes('\\')){$('create-error').textContent='Saisissez un nom simple, sans séparateur.';return;}
    cancelOpen();working=true;controls();
    const path=join(createFolder,name);
    try {
      await api('/api/create',{path,kind:creating});$('create-dialog').close();
      working=false;controls();status('Créé : workspace/'+path);
      await list(creating==='directory'?path:createFolder);
      if(creating==='file')await open(path);
    }catch(e){$('create-error').textContent=e.message;status(e.message,true);}
    finally{working=false;controls();}
  });
  $('cancel-create').onclick=()=>$('create-dialog').close();
  $('refresh').onclick=()=>{if(!working)list(folder);};$('up').onclick=()=>{if(!working)navigate(parentOf(folder));};
  $('open-selected').onclick=openSelected;$('copy-selected').onclick=()=>setClipboard('copy');
  $('cut-selected').onclick=()=>setClipboard('move');$('paste-selected').onclick=paste;
  $('rename-selected').onclick=rename;$('delete-selected').onclick=remove;
  $('upload-files').onclick=()=>$('file-picker').click();$('upload-folder').onclick=()=>$('folder-picker').click();
  for(const id of ['file-picker','folder-picker'])$(id).onchange=e=>{
    const files=Array.from(e.target.files);e.target.value='';if(files.length)upload(folder,()=>filesPlan(files));
  };
  $('download-selected').onclick=()=>{if(selection)download(selection.path,false);};
  $('download-zip').onclick=()=>download(selection?.path||folder,true);
  $('drag-download').onclick=()=>{if(selection)download(selection.path,false);};
  $('drag-download').addEventListener('pointerenter',prepareDrag);
  $('drag-download').addEventListener('focus',prepareDrag);
  $('drag-download').addEventListener('dragstart',e=>{
    if(!downloadTicket||Date.now()-downloadTicket.time>290000){e.preventDefault();prepareDrag();status('Préparation du transfert : faites glisser de nouveau dans un instant.');return;}
    const t=downloadTicket;e.dataTransfer.effectAllowed='copy';
    e.dataTransfer.setData('DownloadURL',t.media+':'+t.filename+':'+new URL(t.url,location.origin).href);
    status('Déposez dans l’Explorateur Windows. Si le navigateur refuse, cliquez sur Télécharger.');
  });
  dropTarget($('drop-zone'),()=>folder);dropTarget($('files'),()=>folder);
  dropTarget($('up'),()=>parentOf(folder));
  document.addEventListener('dragover',e=>{if(Array.from(e.dataTransfer.types).includes('Files'))e.preventDefault();});
  document.addEventListener('drop',e=>{if(Array.from(e.dataTransfer.types).includes('Files'))e.preventDefault();});
  document.querySelector('aside').addEventListener('keydown',e=>{
    if(e.target.matches('input,textarea')||working)return;
    if((e.ctrlKey||e.metaKey)&&['c','x','v'].includes(e.key.toLowerCase())){
      e.preventDefault();if(e.key.toLowerCase()==='v')paste();else setClipboard(e.key.toLowerCase()==='c'?'copy':'move');
    }else if(e.key==='F2'){e.preventDefault();rename();}
    else if(e.key==='Delete'){e.preventDefault();remove();}
    else if(e.key==='Escape'){clearSelection();managerControls();}
  });
  $('new-file').onclick=$('welcome-create').onclick=()=>create('file');
  $('new-folder').onclick=()=>create('directory');
  $('save').onclick=save;$('reload').onclick=reload;
  textBox.addEventListener('input',input);textBox.addEventListener('scroll',syncScroll);
  ['click','keyup','select'].forEach(event=>textBox.addEventListener(event,position));
  textBox.addEventListener('keydown',e=>{
    if(e.key==='Tab'&&!e.shiftKey&&!e.ctrlKey&&!e.altKey&&!textBox.readOnly){
      e.preventDefault();textBox.setRangeText('    ',textBox.selectionStart,textBox.selectionEnd,'end');input();
    }
  });
  document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s'){e.preventDefault();save();}});
  window.addEventListener('beforeunload',e=>{if([...tabs.values()].some(dirty)){e.preventDefault();e.returnValue='';}});
  list('').then(ok=>{if(ok)status('Workspace prêt.');});
})();
