(() => {
  'use strict';
  const base='/api/v1/evaluation', enc=encodeURIComponent;
  const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);if(cls)n.className=cls;return n;};
  async function api(url,action,data){
    const opts={cache:'no-store',credentials:'same-origin'};
    if(action)Object.assign(opts,{method:'POST',headers:{'Content-Type':'application/json','X-GHDE-Action':action},body:JSON.stringify(data)});
    const r=await fetch(url,opts),v=await r.json();if(!r.ok)throw Error(typeof v.detail==='string'?v.detail:'HTTP '+r.status);return v;
  }
  const withEvaluator=(url,eid)=>eid?url+'?evaluation_id='+enc(eid):url;
  const labUrl=(lab,eid)=>withEvaluator(base+'/labs/'+enc(lab),eid);
  const sessionUrl=(sid,eid)=>withEvaluator(base+'/sessions/'+enc(sid)+'/configuration',eid);
  const percent=v=>v==null?'—':Number(v).toLocaleString(undefined,{maximumFractionDigits:2})+' %';
  const description=r=>r.configuration.title+' · '+(r.capabilities?.configuration_editor==='rubric'||r.configuration.evaluator==='manual_rubric'?'Manual rubric':(r.configuration.scoring?.method||'Configured rules').replaceAll('_',' '))+' · '+(r.configuration.passing_threshold==null?'No passing threshold':percent(r.configuration.passing_threshold)+' threshold')+' · '+r.source.replaceAll('_',' ');
  function label(name,child){const n=el('label',name,'group-search-label');n.append(child);return n;}
  function action(name,fn){const b=el('button',name,'action-button');b.type='button';b.onclick=fn;return b;}
  async function configure(url,title,onSaved=()=>{}){
    const r=await api(url);
    if(!r.supported)throw Error('No evaluation declared for this lab.');
    const editor=r.capabilities?.configuration_editor||(r.configuration.evaluator==='manual_rubric'?'rubric':'difficulty_weights');
    if(editor==='rubric')return configureRubric(r,url,title,onSaved);
    if(editor!=='difficulty_weights')throw Error('No registered configuration editor for this evaluator.');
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
  function input(type,value='',min,max,step){
    const n=el('input');n.type=type;n.value=value;
    if(min!==undefined)n.min=min;if(max!==undefined)n.max=max;if(step!==undefined)n.step=step;return n;
  }
  function dialog(title,form){
    const d=el('dialog',undefined,'panel appsec-dialog manual-rubric-dialog');
    d.setAttribute('aria-label',title);d.append(el('h2',title),form);
    document.body.append(d);d.addEventListener('close',()=>d.remove(),{once:true});d.showModal();return d;
  }
  function configureRubric(r,url,title,onSaved){
    const form=el('form',undefined,'group-form'),cfg=r.configuration,fields=el('div',undefined,'rubric-list'),rows=[];
    const evaluatorTitle=input('text',cfg.title);evaluatorTitle.maxLength=200;evaluatorTitle.required=true;evaluatorTitle.disabled=!r.editable;
    const threshold=input('number',cfg.passing_threshold??'',0,100,.01);threshold.disabled=!r.editable;
    const message=el('p',r.error||'','diag-error');
    let busy=false;
    const sum=el('p','','panel-subtitle');
    function update(){sum.textContent='Total: '+rows.reduce((n,r)=>n+(Number(r.points.value)||0),0)+' points (converted to %)';}
    function add(c){
      const block=el('section',undefined,'rubric-card');
      const id=input('text',c.id),name=input('text',c.title),description=el('textarea'),points=input('number',c.max_points,1,1000,1);
      id.required=name.required=points.required=true;id.maxLength=128;id.pattern='[A-Za-z0-9][A-Za-z0-9_.\\-]*';name.maxLength=200;description.maxLength=2000;description.rows=2;description.value=c.description||'';
      const row={id,name,description,points};rows.push(row);
      const remove=action('Remove criterion',()=>{rows.splice(rows.indexOf(row),1);block.remove();update();});remove.disabled=!r.editable;
      for(const field of [id,name,description,points])field.disabled=!r.editable;
      points.oninput=update;
      block.append(label('Criterion ID',id),label('Title',name),label('Description',description),label('Maximum points',points),remove);fields.append(block);update();
    }
    for(const c of cfg.criteria)add(c);
    const addBtn=action('Add criterion',()=>{if(rows.length>=50){message.textContent='Maximum 50 criteria';return;}add({id:'',title:'',max_points:10});});addBtn.disabled=!r.editable;
    const save=el('button','Save evaluation rules','action-button primary');save.type='submit';save.disabled=!r.editable;
    const reset=action(url.includes('/sessions/')?'Use lab defaults':'Use YAML defaults',()=>write(null));reset.disabled=!r.editable;
    const cancel=action('Close',()=>d.close());
    async function write(settings){
      if(busy||!r.editable)return;
      if(settings===null&&!confirm('Restore inherited defaults? Existing results will not change.'))return;
      busy=true;save.disabled=reset.disabled=cancel.disabled=true;
      try{await api(url,'evaluation-configure',{expected_token:r.token,settings});d.close();await onSaved();}
      catch(e){message.textContent=e.message;}finally{busy=false;save.disabled=reset.disabled=cancel.disabled=false;}
    }
    function settings(){return {title:evaluatorTitle.value.trim(),passing_threshold:threshold.value===''?null:Number(threshold.value),criteria:rows.map(r=>({id:r.id.value,title:r.name.value,description:r.description.value,max_points:Number(r.points.value)}))};}
    form.onsubmit=e=>{e.preventDefault();if(!form.reportValidity())return;if(!rows.length){message.textContent='Add at least one criterion';return;}void write(settings());};
    const exportBtn=action('Export rubric JSON',()=>{
      if(!form.reportValidity()||!rows.length)return;
      const link=el('a'),object=URL.createObjectURL(new Blob([JSON.stringify(settings(),null,2)],{type:'application/json'}));
      link.href=object;link.download='manual-rubric.json';document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(object),1000);
    });
    const importInput=el('input');importInput.type='file';importInput.accept='.json,application/json';importInput.hidden=true;importInput.disabled=!r.editable;
    const importBtn=action('Import rubric JSON',()=>importInput.click());importBtn.disabled=!r.editable;
    importInput.onchange=async()=>{
      const f=importInput.files[0];if(!f)return;
      try{
        if(f.size>65536)throw Error('Rubric file must be at most 64 KiB');
        const v=JSON.parse(await f.text());
        if(!v||!['criteria,passing_threshold','criteria,passing_threshold,title'].includes(Object.keys(v).sort().join(','))||!Array.isArray(v.criteria)||v.criteria.length<1||v.criteria.length>50)throw Error('Invalid rubric JSON');
        if('title' in v&&(typeof v.title!=='string'||!v.title.trim()||v.title.length>200))throw Error('Invalid evaluation title');
        if(v.passing_threshold!==null&&(!Number.isFinite(v.passing_threshold)||v.passing_threshold<0||v.passing_threshold>100))throw Error('Invalid threshold');
        const seen=new Set();
        for(const c of v.criteria){
          if(!c||Object.keys(c).sort().join(',')!=='description,id,max_points,title'||typeof c.id!=='string'||!/^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/.test(c.id)||seen.has(c.id)||typeof c.title!=='string'||!c.title.trim()||c.title.length>200||typeof c.description!=='string'||c.description.length>2000||!Number.isInteger(c.max_points)||c.max_points<1||c.max_points>1000)throw Error('Invalid or duplicate criterion');
          seen.add(c.id);
        }
        if(!confirm('Replace the rubric in this editor? Save evaluation rules to apply.'))return;
        rows.length=0;fields.replaceChildren();for(const c of v.criteria)add(c);threshold.value=v.passing_threshold??'';if('title' in v)evaluatorTitle.value=v.title;message.textContent='Rubric imported into editor. Save to apply.';
      }catch(e){message.textContent=e.message;}finally{importInput.value='';}
    };
    const buttons=el('div',undefined,'detail-actions');buttons.append(save,reset,cancel);
    const transfer=el('div',undefined,'detail-actions');transfer.append(exportBtn,importBtn,importInput);
    form.append(el('p',description(r),'panel-subtitle'),label('Evaluation title',evaluatorTitle),fields,addBtn,transfer,sum,label('Passing threshold (%) — empty = no threshold',threshold),el('p','Changes apply to future evaluations. Existing results keep their original rubric.','panel-subtitle'),message,buttons);
    const d=dialog(title,form);d.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
  }
  async function openManual(sid,name,onSaved,eid,request=null){
    const url=withEvaluator(base+'/sessions/'+enc(sid)+'/manual-results',eid),data=await api(request?url+(eid?'&':'?')+'request_id='+enc(request.id):url);
    if(request&&request.context_token!==data.context_token)throw Error('The requested rubric has changed. Refresh requests.');
    const requested=new Set((request?.criteria||[]).map(c=>c.id));
    const form=el('form',undefined,'group-form'),fields=el('div',undefined,'rubric-list'),rows=[];
    const feedback=el('p','','diag-error'),preview=el('strong',''),completion=el('div',undefined,'rubric-progress');
    const completionLabel=el('strong',''),meter=el('progress');meter.max=data.configuration.criteria.length;meter.setAttribute('aria-label','Criteria assessed');
    completion.setAttribute('role','status');completion.setAttribute('aria-live','polite');completion.append(completionLabel,meter,preview);
    let busy=false;
    const previous=new Map((data.draft||[]).map(c=>[c.id,c]));
    for(const c of data.configuration.criteria){
      const old=previous.get(c.id),block=el('section',undefined,'rubric-card');
      const assessed=el('input');assessed.type='checkbox';assessed.checked=old?.earned_points!=null;
      const assessedLabel=el('label',undefined,'evaluator-selection-row');assessedLabel.append(assessed,el('span','Criterion assessed'));
      const state=el('span','','diag-status neutral');
      const heading=el('div',undefined,'rubric-criterion-heading');heading.append(el('h3',c.title+(requested.has(c.id)?' · Requested':'')),state);
      const points=input('number',old?.earned_points??'',0,c.max_points,.01);points.placeholder='Not assessed';
      function sync(){
        points.disabled=!assessed.checked;points.required=assessed.checked;
        points.placeholder=assessed.checked?'Enter points (including 0)':'Not assessed';
        const valid=assessed.checked&&points.value!==''&&points.validity.valid;
        state.textContent=valid?'Assessed':assessed.checked?'Points required':'Not assessed';
        state.className='diag-status '+(valid?'good':assessed.checked?'warn':'neutral');
      }
      const comment=el('textarea');comment.rows=3;comment.maxLength=2000;comment.value=old?.comment||'';
      const evidence=el('select');evidence.multiple=true;evidence.size=Math.min(5,Math.max(2,data.artifacts.length));
      for(const a of data.artifacts){
        const option=el('option',a.name+' · '+new Date(a.created_at).toLocaleString()+' · '+a.id.slice(0,8));
        option.value=a.id;option.selected=!!old?.artifact_ids?.includes(a.id)||!!(requested.has(c.id)&&request?.artifact_id===a.id&&(old?.artifact_ids?.length||0)<10);evidence.append(option);
      }
      evidence.disabled=!data.artifacts.length;
      block.append(heading,el('p',c.description,'panel-subtitle'),assessedLabel,label('Points / '+c.max_points,points),
        label('Criterion feedback',comment),label('Collected artifacts (optional; Ctrl / Shift to select)',evidence));fields.append(block);
      rows.push({criterion:c,assessed,points,comment,evidence,sync});
      assessed.onchange=()=>{if(!assessed.checked)points.value='';sync();update();};
      points.oninput=()=>{sync();update();};sync();
    }
    function update(){
      const done=rows.filter(r=>r.assessed.checked&&r.points.value!==''&&r.points.validity.valid);
      meter.value=done.length;
      completionLabel.textContent='Criteria assessed: '+done.length+' / '+rows.length+' criteria · '+percent(rows.length?done.length*100/rows.length:0);
      if(!done.length){preview.textContent='No score yet — assess at least one criterion.';return;}
      const max=rows.reduce((n,r)=>n+r.criterion.max_points,0);
      const cents=done.reduce((n,r)=>n+Math.round(Number(r.points.value)*100),0);
      preview.textContent='Provisional score preview: '+percent(Math.round(cents*100/max)/100)+' · '+cents/100+' / '+max+' points'+(done.length===rows.length?' · All criteria assessed; publish an interim or final result separately.':' · Pending criteria earn no points yet; the full rubric remains the denominator.');
    }
    update();
    const save=el('button','Save draft','action-button primary');save.type='submit';
    const cancel=action('Cancel',()=>d.close());
    form.onsubmit=async e=>{
      e.preventDefault();if(busy)return;
      if(rows.some(r=>r.assessed.checked&&(r.points.value===''||!r.points.validity.valid))||!form.reportValidity()){
        feedback.textContent='Enter valid points for each checked criterion, or uncheck it to leave it unassessed.';return;
      }
      const scores=rows.map(({criterion,assessed,points,comment,evidence})=>({id:criterion.id,points:assessed.checked?Number(points.value):null,comment:comment.value,artifact_ids:Array.from(evidence.selectedOptions,o=>o.value)}));
      if(scores.some(c=>c.artifact_ids.length>10)){feedback.textContent='Select at most 10 artifacts per criterion.';return;}
      busy=true;save.disabled=cancel.disabled=true;feedback.textContent='';
      try{const result=await api(url,'evaluation-manual-save',{context_token:data.context_token,expected_result_id:data.expected_result_id,scores});d.close();await onSaved(result);}
      catch(e){feedback.textContent=e.message;}finally{busy=false;save.disabled=cancel.disabled=false;}
    };
    const buttons=el('div',undefined,'detail-actions');buttons.append(save,cancel);
    if(request){form.append(el('p','Review request: '+request.criteria.map(c=>c.title).join(', '),'panel-subtitle'));if(request.comment)form.append(el('p',request.comment,'rubric-card'));}
    form.append(el('p',data.draft?'Resume the latest evaluation. Saving creates a new draft revision; previously published results stay unchanged.':'Create a new draft. Publish an interim result or validate and publish the final result separately.','panel-subtitle'),
      el('p','Check only criteria already assessed. Zero is an assessed score; unchecked criteria remain pending. To change the assigned rubric, use Configure evaluation.','panel-subtitle'),fields,completion,
      el('p',data.truncated?'Showing latest 500 artifacts plus previous draft references.':'Artifacts are optional; only previously collected files for this participant are listed.','panel-subtitle'),feedback,buttons);
    const d=dialog('Manual evaluation — '+data.configuration.title+' — '+name,form);d.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
  }
  const workspaceUrl=(sid,eid)=>base+'/sessions/'+enc(sid)+'/workspace/'+enc(eid);
  async function consult(sid,eid,name){
    const w=await api(workspaceUrl(sid,eid)),form=el('div',undefined,'group-form');
    const content=w.content;
    form.append(el('p',(w.assigned?'Assigned':'Not assigned')+' · '+content.mode.replaceAll('_',' ')+' · '+w.source.replaceAll('_',' '),'panel-subtitle'));
    if(w.error)form.append(el('p',w.error,'diag-error'));
    if(!content.complete)form.append(el('p','All available objectives are assigned, but the catalogue has not been loaded. The complete list is not known yet.','diag-error'));
    if(content.source!=='effective_rubric')form.append(el('p','Catalogue source: '+content.source.replaceAll('_',' ')+'. Availability and points are confirmed by the next observation.','panel-subtitle'));
    form.append(el('p','Passing threshold: '+(w.passing_threshold==null?'None':percent(w.passing_threshold)),'panel-subtitle'));
    const list=el('div',undefined,'rubric-list');
    for(const c of content.items){
      const card=el('section',undefined,'rubric-card');
      card.append(el('strong',c.title),el('small',c.id,'panel-subtitle'));
      if(c.description)card.append(el('p',c.description,'panel-subtitle'));
      const points=c.availability==='disabled'?'Excluded (catalogue)':c.max_points==null?'Points not known yet':c.max_points+' points maximum';
      card.append(el('p',points+(c.difficulty?' · Difficulty '+c.difficulty:''),'panel-subtitle'));list.append(card);
    }
    form.append(list);
    if(w.actions.collection_kind==='deliverables'){
      form.append(el('h3','Linked deliverables','learning-subhead'));
      for(const target of w.actions.collection_targets||[]){
        form.append(el('p',target.path+' · '+(target.required?'Required':'Optional'),'panel-subtitle'));
      }
      if(w.actions.collection_error)form.append(el('p',w.actions.collection_error,'diag-error'));
      form.append(el('p','Edit the expected deliverables and evaluation references in Activities. Collect data downloads the actual files, not this rubric.','panel-subtitle'));
    }
    if(!content.items.length)form.append(el('p',content.mode==='none'?'No objectives assigned.':'No items to display yet.','panel-subtitle'));
    let d;form.append(action('Close',()=>d.close()));d=dialog('Consult evaluation — '+w.title+' — '+name,form);
  }
  async function configureWorkspace(sid,eid,name,onSaved,onContent){
    const w=await api(workspaceUrl(sid,eid));
    if(!w.actions.can_configure)throw Error('Evaluation configuration is read-only. Refresh the dashboard.');
    const title=w.title+' — '+name;
    if(!w.actions.content_editor)return configure(sessionUrl(sid,eid),title,onSaved);
    const form=el('div',undefined,'group-form'),message=el('p','','diag-error');
    let d;
    function openEditor(fn){
      return async()=>{
        try{d.close();await fn();}catch(e){window.alert(e.message);}
      };
    }
    const editors={assignment:onContent};
    const content=editors[w.actions.content_editor];
    if(typeof content!=='function')throw Error('No registered content editor for this evaluator.');
    form.append(el('p','Content and scoring use their existing independent, revisioned configurations. Save each section as needed.','panel-subtitle'),
      action('Configure content',openEditor(content)),
      action('Configure scoring',openEditor(()=>configure(sessionUrl(sid,eid),title,onSaved))),
      message,action('Close',()=>d.close()));
    d=dialog('Configure evaluation — '+title,form);
  }
  async function configureSelection(sid,name,onSaved=()=>{}){
    const url=base+'/sessions/'+enc(sid)+'/selection',data=await api(url);
    const form=el('form',undefined,'group-form'),fields=el('div',undefined,'rubric-list'),message=el('p','','diag-error'),checks=[];
    let busy=false,committed=false,changedRules=false;
    for(const c of data.evaluators){
      const card=el('section',undefined,'rubric-card'),line=el('label',undefined,'evaluator-selection-row');
      const check=el('input');check.type='checkbox';check.checked=c.enabled;check.disabled=!data.editable;check.value=c.id;
      const labelTitle=el('strong',c.title);line.append(check,labelTitle);checks.push({check,c});
      const configureBtn=action('Configure rules',async()=>{
        try{await configure(sessionUrl(sid,c.id),c.title+' — '+name,async()=>{changedRules=true;const fresh=await api(url);const updated=fresh.evaluators.find(x=>x.id===c.id);if(updated){c.title=updated.title;labelTitle.textContent=updated.title;}});}catch(e){message.textContent=e.message;}
      });
      configureBtn.disabled=!data.editable;
      card.append(line,el('p',(c.evaluator==='manual_rubric'?'Manual':'Automatic')+(c.default_enabled?' · Lab default':''),'panel-subtitle'),configureBtn);fields.append(card);
    }
    const save=el('button','Save selection','action-button primary');save.type='submit';save.disabled=!data.editable;
    const defaults=action('Select lab defaults',()=>{checks.forEach(({check,c})=>check.checked=c.default_enabled);});defaults.disabled=!data.editable;
    const close=action('Close',()=>d.close());
    form.onsubmit=async e=>{
      e.preventDefault();if(busy||!data.editable)return;
      busy=true;save.disabled=defaults.disabled=close.disabled=true;
      try{
        await api(url,'evaluation-selection',{expected_token:data.token,evaluation_ids:checks.filter(({check})=>check.checked).map(({c})=>c.id)});
        committed=true;d.close();await onSaved();
      }catch(e){message.textContent=e.message;}finally{busy=false;save.disabled=defaults.disabled=close.disabled=false;}
    };
    const actions=el('div',undefined,'detail-actions');actions.append(save,defaults,close);
    form.append(el('p',data.editable?'Select any number of evaluators. Removing an evaluator preserves all earlier results.':'Evaluation selection is read-only.','panel-subtitle'),fields,message,actions);
    const d=dialog('Assigned evaluators — '+name,form);
    d.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
    // Rules can be edited in a nested dialog; refresh the page on closing, even
    // if the assignment checkboxes were not changed.
    d.addEventListener('close',()=>{if(!committed&&changedRules)Promise.resolve(onSaved()).catch(()=>{});},{once:true});
  }
  window.GHDEEvaluation={base,api,labUrl,sessionUrl,percent,description,configure,openManual,configureSelection,workspaceUrl,consult,configureWorkspace};
})();
