(() => {
  'use strict';
  const ghdeT=(key, fallback, values=[])=>(typeof window !== 'undefined' ? window.GHDEI18n?.t(key, fallback, values) : undefined) ?? fallback.replace(/⟦(\d+)⟧/g, (_,i)=>String(values[Number(i)]));
  const providers=['juice-shop','webgoat'];
  const el=(tag,value,cls)=>{const e=document.createElement(tag);e.textContent=value??'';if(cls)e.className=cls;return e;};
  const normalize=value=>String(value??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();
  const defaults=()=>Object.fromEntries(providers.map(p=>[p,{mode:'all',keys:[]}]));
  const describe=profile=>'juice-shop: '+(profile['juice-shop'].mode==='selected'?profile['juice-shop'].keys.length+ghdeT("ui.selected_97a2e8815a"," selected"):profile['juice-shop'].mode==='all'?'all':'none');
  function editor(root,catalogue,profile,onError,options={}) {
    const config={profile};
    root.replaceChildren();
    const read={};
    for(const p of ['juice-shop']){
      const section=el('fieldset','','appsec-provider'),legend=el('legend',ghdeT("ui.juice_shop_challenges_def3474a15","Juice Shop challenges"));
      let info=catalogue[p];const state=config.profile[p],keys=new Set(state.keys),mode=el('select');
      for(const [v,label] of [['all',ghdeT("ui.all_available_objectives_5b5248c8ac","All available objectives")],['selected',ghdeT("ui.selected_objectives_810ba319cd","Selected objectives")],['none',ghdeT("ui.not_assigned_13075c2336","Not assigned")]]){const opt=el('option',label);opt.value=v;mode.append(opt);}mode.value=state.mode;
      const source=el('p','','panel-subtitle');
      const sourceText=()=>info.source==='runtime_catalogue'?ghdeT("ui.0_objectives_observed_in_a_running_lab_6203cbe6e3","⟦0⟧ objectives · observed in a running lab · ⟦1⟧", [info.items.length, new Date(info.observed_at).toLocaleString(window.GHDEI18n?.intlLocale)]):
        info.source==='local_image_catalogue'?ghdeT("ui.0_challenges_local_docker_image_1_avai_21bdbe9399","⟦0⟧ challenges · local Docker image ⟦1⟧ · availability may vary at runtime", [info.items.length, (info.image_id||'').slice(0,19)]):
        ghdeT("ui.catalogue_not_loaded_load_the_local_do_3085e288bb","Catalogue not loaded. Load the local Docker image catalogue or use a running reference lab.");
      source.textContent=sourceText();
      const filter=el('input');filter.type='search';filter.placeholder=ghdeT("ui.search_by_name_category_or_key_11e6b0c9f3","Search by name, category or key");filter.setAttribute('aria-label',ghdeT("ui.filter_167cef2f2f","Filter ")+p);
      const list=el('div','','appsec-choices'),count=el('small'),actions=el('div','','detail-actions');
      const items=new Map((info.source==='starter_examples'?[]:info.items).map(i=>[i.key,i]));
      for(const k of keys)if(!items.has(k))items.set(k,{key:k,name:k,category:ghdeT("ui.previously_selected_not_in_current_cat_148a9b57e9","Previously selected; not in current catalogue")});
      const add=el('input');add.placeholder=ghdeT("ui.optional_known_technical_key_2bc9dac699","Optional known technical key");add.setAttribute('aria-label',ghdeT("ui.add_8d89e4a829","Add ")+p+ghdeT("ui.key_0dae7394ab"," key"));
      const updateCount=()=>count.textContent=keys.size+ghdeT("ui.selected_97a2e8815a"," selected");
      const render=()=>{
        list.replaceChildren();const q=normalize(filter.value);
        for(const i of [...items.values()].sort((a,b)=>a.name.localeCompare(b.name))){
          if(!normalize(i.name+' '+i.key+' '+(i.category||'')).includes(q))continue;
          const label=el('label','','appsec-choice'),check=el('input');check.type='checkbox';check.checked=keys.has(i.key);
          check.addEventListener('change',()=>{if(check.checked)keys.add(i.key);else keys.delete(i.key);updateCount();});
          const desc=el('span',i.name);desc.append(el('small',i.key+' · '+(i.category||'—')+(i.difficulty?' · '+i.difficulty+'/6':'')+(i.availability==='disabled'?ghdeT("ui.disabled_in_docker_10c7f0318e"," · disabled in Docker"):'')));
          label.append(check,desc);list.append(label);
        }if(!list.children.length)list.append(el('p',items.size?ghdeT("ui.no_matching_objectives_bb8b4cc574","No matching objectives."):ghdeT("ui.no_catalogue_loaded_f79e94c2bf","No catalogue loaded."),'muted-cell'));updateCount();
      };
      const selectAll=el('button',ghdeT("ui.select_visible_70f58736b6","Select visible"),'action-button');selectAll.type='button';selectAll.onclick=()=>{const q=normalize(filter.value);for(const i of items.values())if(normalize(i.name+' '+i.key+' '+(i.category||'')).includes(q))keys.add(i.key);render();};
      const clear=el('button',ghdeT("ui.clear_83b12c2216","Clear"),'action-button');clear.type='button';clear.onclick=()=>{keys.clear();render();};
      const addButton=el('button',ghdeT("ui.add_key_12626d65b2","Add key"),'action-button');addButton.type='button';addButton.onclick=()=>{const k=add.value.trim();if(!/^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/.test(k)){onError(ghdeT("ui.enter_a_valid_technical_key_5b53511303","Enter a valid technical key."));return;}if(!items.has(k))items.set(k,{key:k,name:k,category:ghdeT("ui.manual_key_not_verified_37368a04a4","Manual key (not verified)")});keys.add(k);add.value='';filter.value='';render();};
      const selection=el('div','','appsec-selection');actions.append(selectAll,clear,count);const addRow=el('div','','detail-actions');addRow.append(add,addButton);
      selection.append(filter,actions,list,addRow);selection.hidden=mode.value!=='selected';
      mode.addEventListener('change',()=>selection.hidden=mode.value!=='selected');filter.addEventListener('input',render);
      section.append(legend,mode,source);
      const installCatalogue=next=>{
        info=next;items.clear();for(const item of info.items)items.set(item.key,item);
        for(const k of keys)if(!items.has(k))items.set(k,{key:k,name:k,category:ghdeT("ui.previously_selected_not_in_current_cat_148a9b57e9","Previously selected; not in current catalogue")});
        source.textContent=sourceText();render();
      };
      if(p==='juice-shop'&&options.refreshJuice){
        const refresh=el('button',info.source==='starter_examples'?ghdeT("ui.load_challenge_catalogue_eea0941d9f","Load challenge catalogue"):ghdeT("ui.refresh_challenge_catalogue_2bda1cba37","Refresh challenge catalogue"),'action-button');
        refresh.type='button';
        const load=async()=>{
          if(refresh.disabled)return;
          refresh.disabled=true;source.textContent=ghdeT("ui.reading_the_local_image_or_a_running_r_e59b374122","Reading the local image or a running reference lab…");
          try{
            installCatalogue(await options.refreshJuice());
            refresh.textContent=ghdeT("ui.refresh_challenge_catalogue_2bda1cba37","Refresh challenge catalogue");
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
      const value={'juice-shop':read['juice-shop'](),webgoat:{mode:'all',keys:[]}};
      if(value['juice-shop'].mode==='selected'&&!value['juice-shop'].keys.length)throw Error(ghdeT("ui.select_at_least_one_objective_or_choos_b247eec655","Select at least one objective or choose Not assigned."));
      return value;
    };
  }
  window.GHDEObjectives={defaults,describe,editor};
})();
