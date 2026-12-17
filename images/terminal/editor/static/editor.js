(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const el = (tag,text,cls) => {const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
  const textBox=$('editor'), highlight=$('highlight');
  const tabs=new Map();let active=null, folder='', creating='file', folderRequest=0, working=false;
  const MAX_TABS=10;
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
  async function api(endpoint,data){
    const options={cache:'no-store',credentials:'same-origin',headers:{'X-GHDE-Editor':'workspace-v1'}};
    if(data){options.method='POST';options.headers['Content-Type']='application/json';options.body=JSON.stringify(data);}
    const res=await fetch(endpoint,options);
    let obj;
    try{obj=await res.json();}catch(_){throw Error(res.status===401?'Accès expiré : rouvrez l’éditeur depuis le portail.':'Réponse indisponible (HTTP '+res.status+').');}
    if(!res.ok)throw Error(obj.error||obj.detail||'HTTP '+res.status);
    return obj;
  }
  const get=(name,path)=>api('/api/'+name+'?'+new URLSearchParams({path}));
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
  function controls(){
    const t=current();
    $('save').disabled=working||!t||!t.writable||!dirty(t);
    $('reload').disabled=working||!t;
    textBox.readOnly=working||!t||!t.writable;
    $('file-state').textContent=t?(!t.writable?'Lecture seule':dirty(t)?'Modifié':'Enregistré'):'';
  }
  function renderTabs(){
    const container=$('tabs');container.replaceChildren();
    for(const t of tabs.values()){
      const tab=el('div',undefined,'tab'+(active===t.path?' active':''));
      const select=el('button',leaf(t.path)+(dirty(t)?' •':''),'tab-select');
      select.type='button';select.title=t.path;select.setAttribute('aria-label','Ouvrir '+t.path);select.addEventListener('click',()=>selectTab(t.path));
      const close=el('button','×','tab-close');close.type='button';close.setAttribute('aria-label','Fermer '+t.path);
      close.addEventListener('click',()=>closeTab(t.path));
      tab.append(select,close);container.append(tab);
    }
    controls();
  }
  function stash(){
    const t=current();if(t){
      t.start=textBox.selectionStart;t.end=textBox.selectionEnd;
      t.top=textBox.scrollTop;t.left=textBox.scrollLeft;
    }
  }
  function selectTab(path){
    if(working)return;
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
  async function open(path){
    if(working)return;
    if(tabs.has(path)){selectTab(path);return;}
    if(tabs.size>=MAX_TABS){status('Dix fichiers ouverts au maximum. Fermez un onglet.',true);return;}
    try {const data=await get('read',path);if(!tabs.has(path)&&tabs.size<MAX_TABS)tabs.set(path,tabFromFile(data));selectTab(path);status('Fichier ouvert : '+path);}
    catch(e){status(e.message,true);}
  }
  async function list(path){
    const ticket=++folderRequest;
    try {
      const data=await get('list',path);
      if(ticket!==folderRequest)return;
      folder=data.path;$('folder-path').textContent='workspace'+(folder?'/'+folder:'');$('folder-path').title=$('folder-path').textContent;
      $('up').disabled=!folder;
      const root=$('files');root.replaceChildren();
      for(const item of data.entries){
        const full=join(folder,item.name),isDir=item.kind==='directory';
        const row=el('button',undefined,'file-row'+(isDir?' directory':'')+(full===active?' active':''));row.type='button';row.dataset.path=full;row.title=item.name;
        row.append(el('span',isDir?'▸':'·','file-icon'),el('span',item.name,'filename'));
        if(!isDir)row.append(el('span',formatSize(item.size),'file-size'));
        row.addEventListener('click',()=>isDir?list(full):open(full));root.append(row);
      }
      $('file-notice').textContent=(data.entries.length?data.entries.length+' élément(s)':'Dossier vide')+(data.skipped?' · '+data.skipped+' entrée(s) non éditable(s) ignorée(s)':'');
      return true;
    } catch(e){if(ticket===folderRequest)status(e.message,true);return false;}
  }
  function input(){
    const t=current();if(!t)return;
    t.content=textBox.value;renderTabs();colorize();position();
  }
  async function save(){
    const t=current();if(working||!t||!t.writable||!dirty(t))return;
    const sent=t.content, path=t.path;working=true;controls();status('Enregistrement…');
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
    working=true;controls();
    try{
      const data=await get('read',t.path);
      tabs.set(t.path,tabFromFile(data));active=null;working=false;selectTab(t.path);status('Fichier rechargé : '+t.path);
    }catch(e){status(e.message,true);}
    finally{working=false;renderTabs();}
  }
  let createFolder='';
  function create(kind){
    if(working)return;
    creating=kind;createFolder=folder;
    $('create-title').textContent=kind==='file'?'Créer un fichier':'Créer un dossier';
    $('create-location').textContent='Dans workspace'+(createFolder?'/'+createFolder:'');
    $('create-name').value='';$('create-error').textContent='';$('create-dialog').showModal();$('create-name').focus();
  }
  $('create-form').addEventListener('submit',async e=>{
    e.preventDefault();if(working)return;
    const name=$('create-name').value;if(!name||name.includes('/')||name.includes('\\')){$('create-error').textContent='Saisissez un nom simple, sans séparateur.';return;}
    working=true;controls();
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
  $('refresh').onclick=()=>list(folder);$('up').onclick=()=>list(parentOf(folder));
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
