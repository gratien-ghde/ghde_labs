(() => {
  'use strict';
  const providers=['juice-shop','webgoat'];
  const el=(tag,value,cls)=>{const e=document.createElement(tag);e.textContent=value??'';if(cls)e.className=cls;return e;};
  const normalize=value=>String(value??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();
  const defaults=()=>Object.fromEntries(providers.map(p=>[p,{mode:'all',keys:[]}]));
  const describe=profile=>providers.map(p=>p+': '+(profile[p].mode==='selected'?profile[p].keys.length+' selected':profile[p].mode==='all'?'all':'none')).join(' · ');
  function editor(root,catalogue,profile,onError,options={}) {
    const config={profile};
    root.replaceChildren();
    const read={};
    for(const p of providers){
      const section=el('fieldset','','appsec-provider'),legend=el('legend',p==='juice-shop'?'Juice Shop challenges':'WebGoat lessons');
      let info=catalogue[p];const state=config.profile[p],keys=new Set(state.keys),mode=el('select');
      for(const [v,label] of [['all','All available objectives'],['selected','Selected objectives'],['none','Not assigned']]){const opt=el('option',label);opt.value=v;mode.append(opt);}mode.value=state.mode;
      const source=el('p','','panel-subtitle');
      const sourceText=()=>info.source==='runtime_catalogue'?`${info.items.length} objectives · observed in a running lab · ${new Date(info.observed_at).toLocaleString()}`:
        info.source==='local_image_catalogue'?`${info.items.length} challenges · local Docker image ${(info.image_id||'').slice(0,19)} · availability may vary at runtime`:
        p==='juice-shop'?'Catalogue not loaded. Load the local Docker image catalogue or use a running reference lab.':'Example list only. Collect the full catalogue in Learning from a reference session.';
      source.textContent=sourceText();
      const filter=el('input');filter.type='search';filter.placeholder='Search by name, category or key';filter.setAttribute('aria-label','Filter '+p);
      const list=el('div','','appsec-choices'),count=el('small'),actions=el('div','','detail-actions');
      const items=new Map((p==='juice-shop'&&info.source==='starter_examples'?[]:info.items).map(i=>[i.key,i]));
      for(const k of keys)if(!items.has(k))items.set(k,{key:k,name:k,category:'Previously selected; not in current catalogue'});
      const add=el('input');add.placeholder='Optional known technical key';add.setAttribute('aria-label','Add '+p+' key');
      const updateCount=()=>count.textContent=keys.size+' selected';
      const render=()=>{
        list.replaceChildren();const q=normalize(filter.value);
        for(const i of [...items.values()].sort((a,b)=>a.name.localeCompare(b.name))){
          if(!normalize(i.name+' '+i.key+' '+(i.category||'')).includes(q))continue;
          const label=el('label','','appsec-choice'),check=el('input');check.type='checkbox';check.checked=keys.has(i.key);
          check.addEventListener('change',()=>{if(check.checked)keys.add(i.key);else keys.delete(i.key);updateCount();});
          const desc=el('span',i.name);desc.append(el('small',i.key+' · '+(i.category||'—')+(i.difficulty?' · '+i.difficulty+'/6':'')+(i.availability==='disabled'?' · disabled in Docker':'')));
          label.append(check,desc);list.append(label);
        }if(!list.children.length)list.append(el('p',items.size?'No matching objectives.':'No catalogue loaded.','muted-cell'));updateCount();
      };
      const selectAll=el('button','Select visible','action-button');selectAll.type='button';selectAll.onclick=()=>{const q=normalize(filter.value);for(const i of items.values())if(normalize(i.name+' '+i.key+' '+(i.category||'')).includes(q))keys.add(i.key);render();};
      const clear=el('button','Clear','action-button');clear.type='button';clear.onclick=()=>{keys.clear();render();};
      const addButton=el('button','Add key','action-button');addButton.type='button';addButton.onclick=()=>{const k=add.value.trim();if(!/^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/.test(k)){onError('Enter a valid technical key.');return;}if(!items.has(k))items.set(k,{key:k,name:k,category:'Manual key (not verified)'});keys.add(k);add.value='';filter.value='';render();};
      const selection=el('div','','appsec-selection');actions.append(selectAll,clear,count);const addRow=el('div','','detail-actions');addRow.append(add,addButton);
      selection.append(filter,actions,list,addRow);selection.hidden=mode.value!=='selected';
      mode.addEventListener('change',()=>selection.hidden=mode.value!=='selected');filter.addEventListener('input',render);
      section.append(legend,mode,source);
      if(p==='juice-shop'&&options.refreshJuice){
        const refresh=el('button',info.source==='starter_examples'?'Load challenge catalogue':'Refresh challenge catalogue','action-button');
        refresh.type='button';
        const load=async()=>{
          if(refresh.disabled)return;
          refresh.disabled=true;source.textContent='Reading the local image or a running reference lab…';
          try{
            info=await options.refreshJuice();
            items.clear();for(const item of info.items)items.set(item.key,item);
            for(const k of keys)if(!items.has(k))items.set(k,{key:k,name:k,category:'Previously selected; not in current catalogue'});
            source.textContent=sourceText();refresh.textContent='Refresh challenge catalogue';render();
          }catch(e){source.textContent=sourceText()+' · '+e.message;}
          finally{refresh.disabled=false;}
        };
        refresh.onclick=load;section.append(refresh);
        if(info.source==='starter_examples')void load();
      }
      section.append(selection);root.append(section);render();
      read[p]=()=>({mode:mode.value,keys:mode.value==='selected'?[...keys]:[]});
    }
    return () => {
      const value=Object.fromEntries(providers.map(p=>[p,read[p]()]));
      if(providers.some(p=>value[p].mode==='selected'&&!value[p].keys.length))throw Error('Select at least one objective or choose Not assigned.');
      return value;
    };
  }
  window.GHDEObjectives={defaults,describe,editor};
})();
