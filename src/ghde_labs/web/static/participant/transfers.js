/* Session-scoped workspace transfer controls. No grading logic, no arbitrary paths. */
(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  const file=$('workspace-import-file'), preview=$('workspace-import-preview'), confirm=$('workspace-confirm');
  const status=$('transfer-status'), importStatus=$('workspace-import-status'), exportWorkspace=$('workspace-export'), exportResources=$('resources-export');
  const analyse=$('workspace-preview'), restore=$('workspace-restore');
  let sid=null,ready=false,busy=false,revision=null,generation=0,controller=null,expired=null;
  const MAX_ARCHIVE=116*1024*1024;
  const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
  function controls(){
    file.disabled=!ready||busy;exportWorkspace.disabled=!ready||busy;exportResources.disabled=!ready||busy;
    analyse.disabled=!ready||busy||!file.files.length;restore.disabled=!ready||busy||!revision||!confirm.checked;
    confirm.disabled=busy;
  }
  function resetPreview(){
    revision=null;preview.hidden=true;confirm.checked=false;$('workspace-import-summary').textContent='';
    $('workspace-import-differences').replaceChildren();controls();
  }
  function disconnect(){
    generation++;controller?.abort();controller=null;sid=null;ready=false;busy=false;expired=null;file.value='';status.textContent='';importStatus.textContent='';resetPreview();
  }
  function connect(session,available,onExpired){
    if(session!==sid)disconnect();
    sid=session;ready=available;expired=onExpired;
    if(!ready){controller?.abort();generation++;busy=false;resetPreview();status.textContent='Démarrez le laboratoire pour effectuer les transferts.';}
    else if(status.textContent==='Démarrez le laboratoire pour effectuer les transferts.')status.textContent='';
    controls();
  }
  async function perform(path,action,body,headers={},message=status,consume,allowStopped=false){
    if(!sid||(!ready&&!allowStopped)){message.textContent='Le laboratoire doit être démarré.';return;}
    if(busy){message.textContent='Un transfert est déjà en cours.';return;}
    const g=generation;busy=true;controller=new AbortController();controls();message.textContent='Transfert en cours…';
    try{
      const response=await fetch(location.pathname+'api/'+path,{method:'POST',cache:'no-store',credentials:'same-origin',
         headers:{'X-GHDE-Action':action,...headers},body,signal:controller.signal});
      if(g!==generation)return;
      if(response.status===401){expired?.();return;}
      if(!response.ok){
        let detail;try{detail=(await response.json()).detail;}catch{}
        throw Error(typeof detail==='string'?detail:'Transfert indisponible.');
      }
      const result=await consume(response,g);
      if(g===generation)message.textContent=result;
    }catch(e){if(g===generation)message.textContent=e.message||'Transfert indisponible.';}
    finally{if(g===generation){busy=false;controller=null;controls();}}
  }
  async function save(response,g,name){
    const blob=await response.blob();
    if(g!==generation)return '';
    const url=URL.createObjectURL(blob),a=el('a');a.href=url;a.download=name;document.body.append(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
    return 'Téléchargement prêt : '+name;
  }
  function download(kind,name){
    return perform('files/export/'+kind,'participant-files-export','{}',{'Content-Type':'application/json'},status,
      (r,g)=>save(r,g,name));
  }
  exportWorkspace.onclick=()=>download('workspace','workspace.zip');
  exportResources.onclick=()=>download('resources','ressources.zip');
  file.onchange=()=>{importStatus.textContent='';resetPreview();};
  confirm.onchange=controls;
  analyse.onclick=()=>{
    const archive=file.files[0];resetPreview();
    if(!archive||archive.size<=0||archive.size>MAX_ARCHIVE){importStatus.textContent='Taille de l’archive invalide.';return;}
    return perform('files/import/preview','participant-files-preview',archive,{'Content-Type':'application/zip'},importStatus,async(r,g)=>{
      const data=await r.json();if(g!==generation)return '';
      if(data.status!=='preview')throw Error('Prévisualisation invalide.');
      revision=data;
      $('workspace-import-summary').textContent=data.files+' fichiers · '+Math.ceil(data.bytes/1024)+' Kio · '+data.added+' ajouts, '+data.changed+' modifications, '+data.removed+' suppressions (fichiers et dossiers).';
      const diffs=$('workspace-import-differences');diffs.replaceChildren();
      for(const [kind,label] of [['added','Ajouts'],['changed','Modifications'],['removed','Suppressions']]){
        if(!data.examples[kind].length)continue;
        const section=el('details');section.append(el('summary',label+' ('+data[kind]+(data[kind]>30?', 30 exemples':'')+')'));
        const list=el('ul');data.examples[kind].forEach(p=>list.append(el('li',p)));section.append(list);diffs.append(section);
      }
      preview.hidden=false;return 'Vérifiez les différences puis confirmez la restauration.';
    });
  };
  restore.onclick=()=>{
    const archive=file.files[0],token=revision;
    if(!archive||!token||!confirm.checked)return;
    // Re-send the exact archive; editor revalidates hash and live workspace revision.
    resetPreview();
    return perform('files/import/restore','participant-files-restore',archive,{'Content-Type':'application/zip',
      'X-GHDE-Archive-SHA256':token.archive_sha256,'X-GHDE-Workspace-Revision':token.workspace_revision},importStatus,async(r,g)=>{
        const data=await r.json();if(g!==generation)return '';
        if(data.status!=='restored')throw Error('Restauration non confirmée.');
        file.value='';resetPreview();
        return 'Workspace restauré. Rouvrez votre éditeur et votre terminal.';
      });
  };
  function attachEvaluationData(target,id,format){
    if(!['json','zip'].includes(format))return;
    const section=el('div');section.className='evaluation-deliverable-transfer';
    const button=el('button','Télécharger mes dernières données d’évaluation'), message=el('p');
    button.type='button';message.className='muted';message.setAttribute('role','status');
    section.append(button,el('small',format==='json'?' · JSON (observation des objectifs attribués)':' · ZIP (livrables associés)'),message);target.append(section);
    button.onclick=()=>perform('evaluation/'+encodeURIComponent(id)+'/data','participant-evaluation-data-export','{}',
      {'Content-Type':'application/json'},message,(r,g)=>save(r,g,(format==='json'?'evaluation-':'livrables-')+id+'.'+format),format==='json');
  }
  disconnect();
  window.GHDEParticipantTransfers={connect,disconnect,attachEvaluationData};
})();
