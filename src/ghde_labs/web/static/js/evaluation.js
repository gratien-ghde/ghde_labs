(() => {
  'use strict';
  const base='/api/v1/evaluation', enc=encodeURIComponent;
  const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);if(cls)n.className=cls;return n;};
  async function api(url,action,data){
    const opts={cache:'no-store',credentials:'same-origin'};
    if(action)Object.assign(opts,{method:'POST',headers:{'Content-Type':'application/json','X-GHDE-Action':action},body:JSON.stringify(data)});
    const r=await fetch(url,opts),v=await r.json();if(!r.ok)throw Error(typeof v.detail==='string'?v.detail:'HTTP '+r.status);return v;
  }
  const labUrl=lab=>base+'/labs/'+enc(lab);
  const sessionUrl=sid=>base+'/sessions/'+enc(sid)+'/configuration';
  const percent=v=>v==null?'—':Number(v).toLocaleString(undefined,{maximumFractionDigits:2})+' %';
  const description=r=>r.configuration.title+' · '+r.configuration.scoring.method.replaceAll('_',' ')+' · '+(r.configuration.passing_threshold==null?'No passing threshold':percent(r.configuration.passing_threshold)+' threshold')+' · '+r.source.replaceAll('_',' ');
  function label(name,child){const n=el('label',name,'group-search-label');n.append(child);return n;}
  function action(name,fn){const b=el('button',name,'action-button');b.type='button';b.onclick=fn;return b;}
  async function configure(url,title,onSaved=()=>{}){
    const r=await api(url);
    if(!r.supported)throw Error('No evaluation declared for this lab.');
    const d=el('dialog',undefined,'panel appsec-dialog');
    d.setAttribute('aria-label','Evaluation configuration');
    const config=r.configuration,form=el('form',undefined,'group-form');
    const source=el('p',description(r),'panel-subtitle');
    const method=el('select');
    for(const [key,name] of [['weighted_difficulty','Weighted by difficulty'],['equal','Equal points'],['custom','Custom difficulty weights']]){
      const opt=el('option',name);opt.value=key;method.append(opt);
    }
    method.value=config.scoring.method;
    const weights=el('div',undefined,'evaluation-weights'),fields=[];
    for(let i=1;i<=6;i++){
      const n=el('input');n.type='number';n.min='1';n.max='1000';n.step='1';n.required=true;n.value=config.scoring.weights[String(i)];
      fields.push(n);weights.append(label('Difficulty '+i,n));
    }
    function sync(change=false){
      fields.forEach((v,i)=>{v.disabled=!r.editable||method.value!=='custom';if(method.value!=='custom')v.value=method.value==='equal'?1:i+1;});
    }
    method.onchange=()=>sync(true);sync();method.disabled=!r.editable;
    const threshold=el('input');threshold.type='number';threshold.min='0';threshold.max='100';threshold.step='0.01';threshold.placeholder='No threshold';threshold.value=config.passing_threshold??'';threshold.disabled=!r.editable;
    const message=el('p',r.error||(!r.editable?'This assignment is read-only.':''),'diag-error');message.setAttribute('role','status');
    const save=el('button','Save evaluation rules','action-button primary');save.type='submit';save.disabled=!r.editable;
    const reset=action(url.includes('/sessions/')?'Use lab defaults':'Use YAML defaults',()=>write(null));reset.disabled=!r.editable;
    const cancel=action('Close',()=>d.close());
    let busy=false;
    async function write(settings){
      if(busy||!r.editable)return;
      if(settings===null&&!confirm('Restore inherited defaults? Existing results will not be changed.'))return;
      busy=true;save.disabled=reset.disabled=cancel.disabled=true;
      try{
        await api(url,'evaluation-configure',{expected_token:r.token,settings});d.close();await onSaved();
      }catch(e){message.textContent=e.message;}
      finally{busy=false;save.disabled=reset.disabled=cancel.disabled=false;}
    }
    form.onsubmit=e=>{e.preventDefault();if(!form.reportValidity())return;
      const values=Object.fromEntries(fields.map((f,i)=>[String(i+1),Number(f.value)]));
      void write({scoring:{method:method.value,weights:values},passing_threshold:threshold.value===''?null:Number(threshold.value)});
    };
    form.append(source,label('Scoring method',method),weights,label('Passing threshold (%) — empty = no threshold',threshold),
      el('p','Selected unavailable objectives block scoring. All available explicitly excludes Docker-disabled challenges.','panel-subtitle'),
      el('p','Changes apply to future evaluations. Prior published results are preserved. Autonomous assignments require explicit participant rules before provisioning.','panel-subtitle'),
      message);
    const buttons=el('div',undefined,'detail-actions');buttons.append(save,reset,cancel);form.append(buttons);
    d.append(el('h2',title),form);document.body.append(d);
    d.addEventListener('cancel',e=>{if(busy)e.preventDefault();});d.addEventListener('close',()=>d.remove(),{once:true});
    d.showModal();
  }
  window.GHDEEvaluation={base,api,labUrl,sessionUrl,percent,description,configure};
})();
