(() => {
  'use strict';
  const root = document.getElementById('lab-detail');
  const id = root.dataset.labId;
  const base = '/api/v1/labs/' + encodeURIComponent(id);
  const byId = id => document.getElementById(id);
  let activeTab = 'overview', selectedOperation = null, timer = null, busy = false, submitting = false, loadingImages = false, canBuild = false, canPull = false, canPrepare = false;
  const text = (tag, value, cls) => {const e = document.createElement(tag); e.textContent = String(value ?? '—'); if (cls) e.className = cls; return e;};
  async function api(url, options = {}) {
    const response = await fetch(url, {cache:'no-store', credentials:'same-origin', ...options});
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'HTTP ' + response.status);
    return data;
  }
  function error(err) {const e = byId('detail-error'); e.hidden = false; e.textContent = err.message;}
  function clearError() {byId('detail-error').hidden = true;}
  function updateButton() {
    const locked = busy || submitting || loadingImages;
    byId('build-images').disabled = locked || !canBuild;
    byId('pull-images').disabled = locked || !canPull;
    byId('prepare-lab').disabled = locked || !canPrepare;
    for (const b of root.querySelectorAll('[data-image-action]')) b.disabled = locked || b.dataset.enabled !== 'true';
  }
  async function overview() {
    const lab = await api(base);
    byId('lab-title').textContent = lab.title;
    byId('lab-subtitle').textContent = `${lab.id} · ${lab.version} · ${lab.runtime}`;
    byId('lab-status').textContent = lab.status.toUpperCase();
    const props = byId('lab-properties'); props.replaceChildren();
    for (const [k,v] of Object.entries({'Source':lab.source,'Version':lab.version,'Runtime':lab.runtime,'Compose':lab.compose_present ? 'AVAILABLE' : 'MISSING','Path':lab.compose_relative})) props.append(text('dt',k),text('dd',v));
    byId('lab-access').replaceChildren(...lab.access.map(a => text('span',`${a.service} · ${a.port} / ${a.type} · ${a.path || "/"}`,'access-chip')));
  }
  async function manifest() {byId('manifest-content').textContent = (await api(base+'/manifest')).manifest;}
  async function images() {
    if (loadingImages) return;
    loadingImages = true; canBuild = canPull = canPrepare = false; updateButton();
    try {
      const data = await api(base+'/images');
      const list = byId('image-list'); list.replaceChildren();
      byId('image-message').textContent = data.error || (data.status === 'COMPOSE_MISSING' ? 'Compose absent : aucun déploiement possible.' : data.status);
      const available = data.images.filter(x => x.status === 'AVAILABLE').length;
      byId('image-readiness').textContent = `Image readiness: ${data.readiness} · ${available}/${data.images.length} services available`;
      for (const item of data.images) {
        const card = text('div','','image-detail');
        card.append(text('h3',`${item.service} · ${item.reference || 'No image declared'}`), text('p',`${item.status} · ${item.buildable ? 'Build context declared' : 'External image'}`, item.status === 'AVAILABLE' ? 'state-good' : 'muted-cell'));
        if (item.image_id) card.append(text('code',item.image_id),text('p',`${(item.size_bytes/1048576).toFixed(1)} Mio · ${item.observed_at}`));
        if (item.error) card.append(text('p',item.error));
        if (item.reference) {
          const action = item.buildable ? 'rebuild' : 'pull';
          const label = item.buildable ? (item.status === 'AVAILABLE' ? 'Rebuild' : 'Build image') : (item.status === 'AVAILABLE' ? 'Pull / Update' : 'Pull image');
          const btn = text('button',label,'action-button'); btn.type = 'button';
          btn.dataset.imageAction = action;
          btn.dataset.enabled = String(['AVAILABLE','MISSING'].includes(item.status));
          btn.addEventListener('click', () => submit('/images/'+encodeURIComponent(item.service)+'/'+action, action,
            `${label}: ${item.reference} ? Le tag local peut être mis à jour.`));
          card.append(btn);
        }
        list.append(card);
      }
      canBuild = data.build_available; canPull = data.pull_available && data.images.some(x => !x.buildable && x.status === 'MISSING');
      canPrepare = data.prepare_available;
    } finally {loadingImages = false; updateButton();}
  }
  async function operations() {
    const data = await api('/api/v1/operations');
    busy = data.operations.some(o => ['PENDING','RUNNING'].includes(o.state)); updateButton();
    const rows = data.operations.filter(o => o.target === id);
    const list = byId('operation-list'); list.replaceChildren();
    if (!rows.length) list.append(text('p','Aucune opération enregistrée.','muted-cell'));
    for (const o of rows) {
      const btn = text('button',`${o.kind} · ${o.state} · ${o.created_at}`,'operation-row'); btn.type = 'button';
      btn.addEventListener('click', () => {selectedOperation = o.id; readLog().catch(error);}); list.append(btn);
    }
    if (!rows.some(o => o.id === selectedOperation)) selectedOperation = rows.length ? rows[0].id : null;
    if (selectedOperation) await readLog(); else byId('operation-log').textContent = 'Sélectionne une opération.';
  }
  async function readLog() {
    const selected = selectedOperation;
    const result = await api('/api/v1/operations/'+encodeURIComponent(selected)+'/logs');
    if (selectedOperation === selected) byId('operation-log').textContent = result.logs || 'En attente…';
  }
  async function evaluation(){
    const area=byId('lab-evaluation-summary'),action=byId('lab-evaluation-configure');
    area.replaceChildren();action.disabled=true;
    const ev=window.GHDEEvaluation,data=await ev.api(ev.labUrl(id)+'/instances');
    if(!data.evaluators.length){area.append(text('p','No evaluation.yaml for this lab.','panel-subtitle'));return;}
    action.hidden=true;
    for(const instance of data.evaluators){
      const r=instance.rule,cfg=r.configuration,card=text('section','', 'rubric-card');
      card.append(text('h3',cfg.title),text('p',(instance.default_enabled?'Assigned by default':'Optional evaluator')+' · '+ev.description(r),'panel-subtitle'));
      const list=text('dl','', 'detail-properties');
      if(cfg.evaluator==='manual_rubric'){
        for(const c of cfg.criteria)list.append(text('dt',c.title+' · '+c.max_points+' points'),text('dd',c.description||'—'));
      }else for(const [k,v] of Object.entries(cfg.scoring.weights))list.append(text('dt','Difficulty '+k),text('dd',v+' points'));
      const button=text('button','Configure evaluation','action-button');button.type='button';
      button.onclick=()=>ev.configure(ev.labUrl(id,instance.id),cfg.title,evaluation).catch(error);
      card.append(list,text('p','Rule revision '+r.lab_revision+' · Historical evaluations are unchanged.','panel-subtitle'),button);area.append(card);
    }
  }
  async function select(tab) {
    activeTab = tab; clearError();
    for (const b of root.querySelectorAll('[data-tab]')) b.setAttribute('aria-selected', String(b.dataset.tab === tab));
    for (const p of root.querySelectorAll('[data-panel]')) p.hidden = p.dataset.panel !== tab;
    if (tab === 'manifest') await manifest();
    if (tab === 'evaluation') await evaluation();
    if (tab === 'images') {await operations(); await images();}
    if (tab === 'operations') await operations();
  }
  for (const b of root.querySelectorAll('[data-tab]')) b.addEventListener('click',() => select(b.dataset.tab).catch(error));
  byId('refresh-images').addEventListener('click',() => select('images').catch(error));
  byId('refresh-operations').addEventListener('click',() => operations().catch(error));
  async function submit(path, action, message) {
    if (busy || submitting || !window.confirm(message)) return;
    submitting = true; updateButton(); clearError();
    try {
      const op = await api(base+path,{method:'POST',headers:{'X-GHDE-Action':action}});
      busy = true; selectedOperation = op.id; await select('operations');
    } catch (err) {error(err);}
    finally {submitting = false; updateButton();}
  }
  byId('build-images').addEventListener('click',() => submit('/build','build','Construire toutes les images personnalisées ? Les tags locaux peuvent être mis à jour.'));
  byId('pull-images').addEventListener('click',() => submit('/pull','pull_missing','Télécharger les images externes manquantes ?'));
  byId('prepare-lab').addEventListener('click',() => submit('/prepare','prepare','Préparer uniquement les images manquantes ?'));
  async function poll() {
    try {if (!submitting && (activeTab === 'operations' || busy || activeTab === 'images')) {const wasBusy = busy; await operations(); if (wasBusy && !busy && activeTab === 'images') await images();}}
    catch (err) {error(err);}
    finally {timer = setTimeout(poll, 1800);}
  }
  window.addEventListener('pagehide',() => clearTimeout(timer));
  overview().catch(error); timer = setTimeout(poll, 1800);
})();
