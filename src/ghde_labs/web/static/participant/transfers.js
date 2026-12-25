/* Session-scoped workspace transfer controls. No grading logic, no arbitrary paths. */
(() => {
  'use strict';
  const ghdeError=message=>(typeof window !== 'undefined' ? window.GHDEI18n?.error(message) : undefined) ?? message;
  const ghdeT=(key, fallback, values=[])=>(typeof window !== 'undefined' ? window.GHDEI18n?.t(key, fallback, values) : undefined) ?? fallback.replace(/⟦(\d+)⟧/g, (_,i)=>String(values[Number(i)]));
  const $=id=>document.getElementById(id);
  const file=$('workspace-import-file'), preview=$('workspace-import-preview'), confirm=$('workspace-confirm');
  const status=$('transfer-status'), importStatus=$('workspace-import-status'), exportWorkspace=$('workspace-export'), exportResources=$('resources-export'), exportCorrections=$('corrections-export'), exportAll=$('all-export');
  const analyse=$('workspace-preview'), restore=$('workspace-restore');
  let sid=null,ready=false,busy=false,revision=null,generation=0,controller=null,expired=null;
  const MAX_ARCHIVE=116*1024*1024;
  const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
  function controls(){
    file.disabled=!ready||busy;exportWorkspace.disabled=!ready||busy;exportResources.disabled=!ready||busy;if(exportCorrections)exportCorrections.disabled=!ready||busy;if(exportAll)exportAll.disabled=!ready||busy;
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
    if(!ready){controller?.abort();generation++;busy=false;resetPreview();status.textContent=ghdeT("ui.demarrez_le_laboratoire_pour_effectuer_8b9159cca9","Démarrez le laboratoire pour effectuer les transferts.");}
    else if(status.textContent==='Démarrez le laboratoire pour effectuer les transferts.')status.textContent='';
    controls();
  }
  async function perform(path,action,body,headers={},message=status,consume,allowStopped=false){
    if(!sid||(!ready&&!allowStopped)){message.textContent=ghdeT("ui.le_laboratoire_doit_etre_demarre_bf65fd0e7f","Le laboratoire doit être démarré.");return;}
    if(busy){message.textContent=ghdeT("ui.un_transfert_est_deja_en_cours_667a64992d","Un transfert est déjà en cours.");return;}
    const g=generation;busy=true;controller=new AbortController();controls();message.textContent=ghdeT("ui.transfert_en_cours_612cfcf4e6","Transfert en cours…");
    try{
      const response=await fetch(location.pathname+'api/'+path,{method:'POST',cache:'no-store',credentials:'same-origin',
         headers:{'X-GHDE-Action':action,...headers},body,signal:controller.signal});
      if(g!==generation)return;
      if(response.status===401){expired?.();return;}
      if(!response.ok){
        let detail;try{detail=(await response.json()).detail;}catch{}
        throw Error(typeof detail==='string'?ghdeError(detail):ghdeT("ui.transfert_indisponible_4206e05056","Transfert indisponible."));
      }
      const result=await consume(response,g);
      if(g===generation)message.textContent=result;
    }catch(e){if(g===generation)message.textContent=e.message||ghdeT("ui.transfert_indisponible_4206e05056","Transfert indisponible.");}
    finally{if(g===generation){busy=false;controller=null;controls();}}
  }
  async function save(response,g,name){
    const blob=await response.blob();
    if(g!==generation)return '';
    const url=URL.createObjectURL(blob),a=el('a');a.href=url;a.download=name;document.body.append(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
    return ghdeT("ui.telechargement_pret_7c464db5a8","Téléchargement prêt : ")+name;
  }
  function download(kind,name){
    return perform('files/export/'+kind,'participant-files-export','{}',{'Content-Type':'application/json'},status,
      (r,g)=>save(r,g,name));
  }
  exportWorkspace.onclick=()=>download('workspace','workspace.zip');
  exportResources.onclick=()=>download('resources','ressources.zip');
  if(exportCorrections)exportCorrections.onclick=()=>download('corrections','corrections.zip');
  if(exportAll)exportAll.onclick=()=>download('all','ghde-export-complet.zip');
  file.onchange=()=>{importStatus.textContent='';resetPreview();};
  confirm.onchange=controls;
  analyse.onclick=()=>{
    const archive=file.files[0];resetPreview();
    if(!archive||archive.size<=0||archive.size>MAX_ARCHIVE){importStatus.textContent=ghdeT("ui.taille_de_larchive_invalide_9b40e441a8","Taille de l’archive invalide.");return;}
    return perform('files/import/preview','participant-files-preview',archive,{'Content-Type':'application/zip'},importStatus,async(r,g)=>{
      const data=await r.json();if(g!==generation)return '';
      if(data.status!=='preview')throw Error(ghdeT("ui.previsualisation_invalide_0261d68673","Prévisualisation invalide."));
      revision=data;
      $('workspace-import-summary').textContent=data.files+ghdeT("ui.fichiers_6454f24d29"," fichiers · ")+Math.ceil(data.bytes/1024)+ghdeT("ui.kio_e8185d1597"," Kio · ")+data.added+ghdeT("ui.ajouts_09e9802283"," ajouts, ")+data.changed+ghdeT("ui.modifications_878c84927e"," modifications, ")+data.removed+ghdeT("ui.suppressions_fichiers_et_dossiers_38ec7d6350"," suppressions (fichiers et dossiers).");
      const diffs=$('workspace-import-differences');diffs.replaceChildren();
      for(const [kind,label] of [['added',ghdeT("ui.ajouts_a1ab793b60","Ajouts")],['changed',ghdeT("ui.modifications_8b3ba0d317","Modifications")],['removed',ghdeT("ui.suppressions_52575cc70e","Suppressions")]]){
        if(!data.examples[kind].length)continue;
        const section=el('details');section.append(el('summary',label+' ('+data[kind]+(data[kind]>30?ghdeT("ui.30_exemples_2182981512",", 30 exemples"):'')+')'));
        const list=el('ul');data.examples[kind].forEach(p=>list.append(el('li',p)));section.append(list);diffs.append(section);
      }
      preview.hidden=false;return ghdeT("ui.verifiez_les_differences_puis_confirme_dc4c3284f2","Vérifiez les différences puis confirmez la restauration.");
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
        if(data.status!=='restored')throw Error(ghdeT("ui.restauration_non_confirmee_f53e53d4fe","Restauration non confirmée."));
        file.value='';resetPreview();
        return ghdeT("ui.workspace_restaure_rouvrez_votre_edite_9b4e803566","Workspace restauré. Rouvrez votre éditeur et votre terminal.");
      });
  };
  function attachEvaluationData(target,id,format){
    if(!['json','zip'].includes(format))return;
    const section=el('div');section.className='evaluation-deliverable-transfer';
    const button=el('button',ghdeT("ui.telecharger_mes_dernieres_donnees_deva_342f614951","Télécharger mes dernières données d’évaluation")), message=el('p');
    button.type='button';message.className='muted';message.setAttribute('role','status');
    section.append(button,el('small',format==='json'?ghdeT("ui.json_observation_des_objectifs_attribu_204a8d5899"," · JSON (observation des objectifs attribués)"):ghdeT("ui.zip_livrables_associes_7d0c50fda2"," · ZIP (livrables associés)")),message);target.append(section);
    button.onclick=()=>perform('evaluation/'+encodeURIComponent(id)+'/data','participant-evaluation-data-export','{}',
      {'Content-Type':'application/json'},message,(r,g)=>save(r,g,(format==='json'?'evaluation-':'livrables-')+id+'.'+format),format==='json');
  }
  disconnect();
  window.GHDEParticipantTransfers={connect,disconnect,attachEvaluationData};
})();
