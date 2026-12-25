/* Shared assignment editor: Groups and Learning use one form and the same API. */
(() => {
  'use strict';
  const ghdeError=message=>(typeof window !== 'undefined' ? window.GHDEI18n?.error(message) : undefined) ?? message;
  const ghdeT=(key, fallback, values=[])=>(typeof window !== 'undefined' ? window.GHDEI18n?.t(key, fallback, values) : undefined) ?? fallback.replace(/⟦(\d+)⟧/g, (_,i)=>String(values[Number(i)]));
  const $=id=>document.getElementById(id);
  const el=(tag,value)=>{const e=document.createElement(tag);e.textContent=value??'';return e;};
  const objectives=window.GHDEObjectives;
  async function api(url,action,data){
    const headers={};
    if(action){headers['X-GHDE-Action']=action;headers['Content-Type']='application/json';}
    const r=await fetch(url,{headers,method:action?'POST':'GET',credentials:'same-origin',cache:'no-store',body:action?JSON.stringify(data):undefined});
    const result=await r.json();
    if(!r.ok)throw Error(typeof result.detail==='string'?ghdeError(result.detail):'HTTP '+r.status);
    return result;
  }
  async function open(config,title,opts,onSave){
    const dialog=$('appsec-dialog'),save=$('appsec-save'),cancel=$('appsec-cancel'),reset=$('assignment-defaults');
    if(dialog.open)throw Error(ghdeT("ui.an_assignment_editor_is_already_open_b91b7e7d8e","An assignment editor is already open."));
    const data=await api('/api/v1/labs/'+encodeURIComponent(config.lab_id||'GHDE-APPSEC-001')+'/learning-options');
    if(!data.supported)throw Error(ghdeT("ui.this_lab_has_no_configurable_learning__961a07ef9f","This lab has no configurable learning objectives."));
    $('appsec-title').textContent=title;$('appsec-error').textContent='';
    $('assignment-metadata').hidden=false;
    const mode=$('assignment-mode'),root=$('appsec-providers');
    mode.replaceChildren();
    const guided=el('option',ghdeT("ui.instructor_led_editable_e18d172c80","Instructor-led — editable"));guided.value='instructor_led';mode.append(guided);
    if(opts.allowAutonomous||opts.objectivesOnly&&config.mode==='autonomous'){const locked=el('option',ghdeT("ui.autonomous_locks_on_provisioning_e6ba1693f6","Autonomous — locks on provisioning"));locked.value='autonomous';mode.append(locked);}
    mode.value=config.mode||'instructor_led';mode.disabled=!!opts.objectivesOnly;
    let catalogueRequest=null;
    const refreshJuice=()=>{
      if(!catalogueRequest)catalogueRequest=api('/api/v1/learning/juice-catalogue/refresh','learning-juice-catalogue',{})
        .then(result=>{data.objective_catalogue['juice-shop']=result;return result;})
        .finally(()=>{catalogueRequest=null;});
      return catalogueRequest;
    };
    let read;
    const render=v=>{read=objectives.editor(root,data.objective_catalogue,v,e=>$('appsec-error').textContent=e,{refreshJuice});};
    render(opts.fresh?data.defaults:config.configuration);
    reset.onclick=()=>{render(data.defaults);$('appsec-error').textContent='';};
    const note=()=>{
      $('assignment-policy-note').textContent=mode.value==='autonomous'?ghdeT("ui.select_explicit_juice_shop_challenges__de0be6cb3e","Select explicit Juice Shop challenges. Editing is allowed until first provisioning, then locked."):ghdeT("ui.instructor_led_objectives_can_be_adapt_b80ea9c417","Instructor-led: objectives can be adapted without restarting Docker.");
    };
    mode.onchange=note;note();
    return new Promise(resolve=>{
      let saving=false;
      cancel.onclick=()=>{if(!saving)dialog.close();};
      dialog.oncancel=e=>{if(saving)e.preventDefault();};
      dialog.onclose=()=>{
        // Detach the old editor, even if catalogue discovery is in flight.
        
        root.replaceChildren();
        save.onclick=null;cancel.onclick=null;reset.onclick=null;dialog.oncancel=null;dialog.onclose=null;
        save.disabled=false;cancel.disabled=false;mode.disabled=false;resolve();
      };
      save.onclick=async()=>{
        if(saving)return;
        saving=true;save.disabled=true;cancel.disabled=true;
        try{
          const selected=read();
          const v={mode:opts.objectivesOnly?config.mode:mode.value,configuration:opts.objectivesOnly?{...config.configuration,'juice-shop':selected['juice-shop']}:selected};
          if(mode.value==='autonomous'&&v.configuration['juice-shop'].mode!=='selected')throw Error(ghdeT("ui.autonomous_mode_requires_explicitly_se_f26d55fe44","Autonomous mode requires explicitly selected Juice Shop challenges."));
          await onSave(v);
          dialog.close();
        }catch(e){$('appsec-error').textContent=e.message;}
        finally{saving=false;save.disabled=false;cancel.disabled=false;}
      };
      dialog.showModal();
    });
  }
  window.GHDEAssignmentDialog={open};
})();
