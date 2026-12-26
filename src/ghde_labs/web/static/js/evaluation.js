(() => {
  'use strict';
  const ghdeError=message=>(typeof window !== 'undefined' ? window.GHDEI18n?.error(message) : undefined) ?? message;
  const ghdeT=(key, fallback, values=[])=>(typeof window !== 'undefined' ? window.GHDEI18n?.t(key, fallback, values) : undefined) ?? fallback.replace(/⟦(\d+)⟧/g, (_,i)=>String(values[Number(i)]));
  const base='/api/v1/evaluation', enc=encodeURIComponent;
  const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);if(cls)n.className=cls;return n;};
  async function api(url,action,data){
    const opts={cache:'no-store',credentials:'same-origin'};
    if(action)Object.assign(opts,{method:'POST',headers:{'Content-Type':'application/json','X-GHDE-Action':action},body:JSON.stringify(data)});
    const r=await fetch(url,opts),v=await r.json();if(!r.ok)throw Error(typeof v.detail==='string'?ghdeError(v.detail):'HTTP '+r.status);return v;
  }
  const withEvaluator=(url,eid)=>eid?url+'?evaluation_id='+enc(eid):url;
  const labUrl=(lab,eid)=>withEvaluator(base+'/labs/'+enc(lab),eid);
  const sessionUrl=(sid,eid)=>withEvaluator(base+'/sessions/'+enc(sid)+'/configuration',eid);
  const percent=v=>v==null?'—':Number(v).toLocaleString(window.GHDEI18n?.intlLocale,{maximumFractionDigits:2})+' %';
  const description=r=>r.configuration.title+' · '+(r.capabilities?.configuration_editor==='rubric'||r.configuration.evaluator==='manual_rubric'?ghdeT("ui.manual_rubric_f56c8e0d2b","Manual rubric"):(r.configuration.scoring?.method||ghdeT("ui.configured_rules_907fb9a9a1","Configured rules")).replaceAll('_',' '))+' · '+(r.configuration.passing_threshold==null?ghdeT("ui.no_passing_threshold_3f61b4ce1d","No passing threshold"):percent(r.configuration.passing_threshold)+ghdeT("ui.threshold_a5f4be077d"," threshold"))+' · '+r.source.replaceAll('_',' ');
  function label(name,child){const n=el('label',name,'group-search-label');n.append(child);return n;}
  function action(name,fn){const b=el('button',name,'action-button');b.type='button';b.onclick=fn;return b;}
  async function configure(url,title,onSaved=()=>{}){
    const r=await api(url);
    if(!r.supported)throw Error(ghdeT("ui.no_evaluation_declared_for_this_lab_d643ad4ab8","No evaluation declared for this lab."));
    const editor=r.capabilities?.configuration_editor||(r.configuration.evaluator==='manual_rubric'?'rubric':'difficulty_weights');
    if(editor==='coding_stages')return configureCoding(r,url,title,onSaved);
    if(editor==='rubric')return configureRubric(r,url,title,onSaved);
    if(editor!=='difficulty_weights')throw Error(ghdeT("ui.no_registered_configuration_editor_for_d80f23aa65","No registered configuration editor for this evaluator."));
    const d=el('dialog',undefined,'panel appsec-dialog');
    d.setAttribute('aria-label',ghdeT("ui.evaluation_configuration_72b3c1d484","Evaluation configuration"));
    const config=r.configuration,form=el('form',undefined,'group-form');
    const source=el('p',description(r),'panel-subtitle');
    const method=el('select');
    for(const [key,name] of [['weighted_difficulty',ghdeT("ui.weighted_by_difficulty_21787c9be6","Weighted by difficulty")],['equal',ghdeT("ui.equal_points_d4470520cc","Equal points")],['custom',ghdeT("ui.custom_difficulty_weights_7bf370f297","Custom difficulty weights")]]){
      const opt=el('option',name);opt.value=key;method.append(opt);
    }
    method.value=config.scoring.method;
    const weights=el('div',undefined,'evaluation-weights'),fields=[];
    for(let i=1;i<=6;i++){
      const n=el('input');n.type='number';n.min='1';n.max='1000';n.step='1';n.required=true;n.value=config.scoring.weights[String(i)];
      fields.push(n);weights.append(label(ghdeT("ui.difficulty_275c1b0609","Difficulty ")+i,n));
    }
    function sync(change=false){
      fields.forEach((v,i)=>{v.disabled=!r.editable||method.value!=='custom';if(method.value!=='custom')v.value=method.value==='equal'?1:i+1;});
    }
    method.onchange=()=>sync(true);sync();method.disabled=!r.editable;
    const threshold=el('input');threshold.type='number';threshold.min='0';threshold.max='100';threshold.step='0.01';threshold.placeholder=ghdeT("ui.no_threshold_ea32491892","No threshold");threshold.value=config.passing_threshold??'';threshold.disabled=!r.editable;
    const message=el('p',r.error||(!r.editable?ghdeT("ui.this_assignment_is_read_only_6bda67c7a3","This assignment is read-only."):''),'diag-error');message.setAttribute('role','status');
    const save=el('button',ghdeT("ui.save_evaluation_rules_e941a17a7b","Save evaluation rules"),'action-button primary');save.type='submit';save.disabled=!r.editable;
    const reset=action(url.includes('/sessions/')?ghdeT("ui.use_lab_defaults_07318a25ee","Use lab defaults"):ghdeT("ui.use_yaml_defaults_df978d8477","Use YAML defaults"),()=>write(null));reset.disabled=!r.editable;
    const cancel=action(ghdeT("ui.close_7d9eb7acb1","Close"),()=>d.close());
    let busy=false;
    async function write(settings){
      if(busy||!r.editable)return;
      if(settings===null&&!confirm(ghdeT("ui.restore_inherited_defaults_existing_re_bfc001f278","Restore inherited defaults? Existing results will not be changed.")))return;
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
    form.append(source,label(ghdeT("ui.scoring_method_01f18b0802","Scoring method"),method),weights,label(ghdeT("ui.passing_threshold_empty_no_threshold_8c6c849745","Passing threshold (%) — empty = no threshold"),threshold),
      el('p',ghdeT("ui.selected_unavailable_objectives_block__5050562d00","Selected unavailable objectives block scoring. All available explicitly excludes Docker-disabled challenges."),'panel-subtitle'),
      el('p',ghdeT("ui.changes_apply_to_future_evaluations_pr_3dc593591d","Changes apply to future evaluations. Prior published results are preserved. Autonomous assignments require explicit participant rules before provisioning."),'panel-subtitle'),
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
  async function configureCoding(r,url,title,onSaved){
    const cfg=r.configuration,form=el('form',undefined,'group-form'),rows=[];
    const t=(key,fallback)=>ghdeT('coding.'+key,fallback);
    const defaults=cfg.default_difficulties||{find_it:3,fix_it:4};
    const df=input('number',defaults.find_it,1,6,1),dx=input('number',defaults.fix_it,1,6,1);
    const wf=input('number',cfg.scoring.weights.find_it,1,99,1),wx=input('number',cfg.scoring.weights.fix_it,1,99,1);
    const threshold=input('number',cfg.passing_threshold??'',0,100,.01);
    for(const field of [df,dx,wf,wx]){field.required=true;field.disabled=!r.editable;}
    threshold.disabled=!r.editable;
    const fields=el('div',undefined,'rubric-list'),message=el('p','','diag-error'),count=el('p','','panel-subtitle');
    const catalog=new Map(cfg.challenges.map(c=>[c.id,{...c,availability:'unverified'}]));
    const sid=url.match(/\/sessions\/([^/]+)\/configuration/);
    try{
      if(sid){const data=await api(workspaceUrl(decodeURIComponent(sid[1]),cfg.id)+'/catalogue');
        for(const c of data.items)catalog.set(c.id,{...catalog.get(c.id),...c});}
    }catch(e){message.textContent=t('catalogue_unavailable','Catalogue unavailable; existing assignments can still be edited.')+' '+e.message;}
    const assigned=new Set(cfg.challenges.map(c=>c.id));
    const update=()=>{count.textContent=rows.filter(x=>x.check.checked).length+' / '+rows.length+' '+t('selected','selected');};
    for(const c of [...catalog.values()].sort((a,b)=>(a.title||a.id).localeCompare(b.title||b.id))){
      const card=el('section',undefined,'rubric-card'),check=input('checkbox');check.checked=assigned.has(c.id);
      check.disabled=!r.editable||(!check.checked&&c.availability!=='listed');
      const line=el('label',undefined,'evaluator-selection-row');line.append(check,el('strong',c.title||c.id));
      const a=input('number',c.find_it_difficulty??'',1,6,1),b=input('number',c.fix_it_difficulty??'',1,6,1);
      const sync=()=>{a.disabled=b.disabled=!r.editable||!check.checked;a.placeholder=df.value;b.placeholder=dx.value;};
      check.onchange=()=>{sync();update();};sync();
      card.append(line,el('small',c.id+' · '+c.availability,'panel-subtitle'),label('Find It /6',a),label('Fix It /6',b));
      rows.push({id:c.id,check,a,b,sync});fields.append(card);
    }
    df.oninput=dx.oninput=()=>rows.forEach(x=>x.sync());
    const all=action(t('select_all','Select available challenges'),()=>{rows.forEach(x=>{if(!x.check.disabled)x.check.checked=true;x.sync();});update();});
    const none=action(t('clear','Clear selection'),()=>{rows.forEach(x=>{if(!x.check.disabled)x.check.checked=false;x.sync();});update();});
    all.disabled=none.disabled=!r.editable;
    const save=el('button',ghdeT("ui.save_evaluation_rules_e941a17a7b","Save evaluation rules"),'action-button primary');save.type='submit';save.disabled=!r.editable;
    let d,busy=false;
    const close=action(ghdeT("ui.close_7d9eb7acb1","Close"),()=>{if(!busy)d.close();});
    form.onsubmit=async e=>{e.preventDefault();if(busy||!r.editable||!form.reportValidity())return;
      if(Number(wf.value)+Number(wx.value)!==100){message.textContent=t('weights_total','Weights must total 100%.');return;}
      const challenges=rows.filter(x=>x.check.checked).map(x=>({id:x.id,...(x.a.value!==''?{find_it_difficulty:Number(x.a.value)}:{}),...(x.b.value!==''?{fix_it_difficulty:Number(x.b.value)}:{})}));
      busy=true;save.disabled=true;
      try{await api(url,'evaluation-configure',{expected_token:r.token,settings:{challenges,default_difficulties:{find_it:Number(df.value),fix_it:Number(dx.value)},scoring:{method:'weighted_stages',weights:{find_it:Number(wf.value),fix_it:Number(wx.value)}},passing_threshold:threshold.value===''?null:Number(threshold.value)}});d.close();await onSaved();}
      catch(e){message.textContent=e.message;}finally{busy=false;save.disabled=!r.editable;}
    };
    update();form.append(el('p',t('defaults_help','Default difficulties apply to every selected challenge unless an override is entered.'),'panel-subtitle'),
      label(t('default_find','Default Find It (/6)'),df),label(t('default_fix','Default Fix It (/6)'),dx),label('Find It (%)',wf),label('Fix It (%)',wx),
      label(ghdeT("ui.passing_threshold_b44f8bda0e","Passing threshold: "),threshold),message,all,none,count,fields,save,close);
    d=dialog(title,form);d.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
  }
  function configureRubric(r,url,title,onSaved){
    const form=el('form',undefined,'group-form'),cfg=r.configuration,fields=el('div',undefined,'rubric-list'),rows=[];
    const evaluatorTitle=input('text',cfg.title);evaluatorTitle.maxLength=200;evaluatorTitle.required=true;evaluatorTitle.disabled=!r.editable;
    const threshold=input('number',cfg.passing_threshold??'',0,100,.01);threshold.disabled=!r.editable;
    const message=el('p',r.error||'','diag-error');
    let busy=false;
    const sum=el('p','','panel-subtitle');
    function update(){sum.textContent=ghdeT("ui.total_55cdce1000","Total: ")+rows.reduce((n,r)=>n+(Number(r.points.value)||0),0)+ghdeT("ui.points_converted_to_93707e7104"," points (converted to %)");}
    function add(c){
      const block=el('section',undefined,'rubric-card');
      const id=input('text',c.id),name=input('text',c.title),description=el('textarea'),points=input('number',c.max_points,1,1000,1);
      id.required=name.required=points.required=true;id.maxLength=128;id.pattern='[A-Za-z0-9][A-Za-z0-9_.\\-]*';name.maxLength=200;description.maxLength=2000;description.rows=2;description.value=c.description||'';
      const row={id,name,description,points};rows.push(row);
      const remove=action(ghdeT("ui.remove_criterion_5a1f9631ac","Remove criterion"),()=>{rows.splice(rows.indexOf(row),1);block.remove();update();});remove.disabled=!r.editable;
      for(const field of [id,name,description,points])field.disabled=!r.editable;
      points.oninput=update;
      block.append(label(ghdeT("ui.criterion_id_8ba2c7769c","Criterion ID"),id),label(ghdeT("ui.title_7e8cd2056d","Title"),name),label(ghdeT("ui.description_526e0087cc","Description"),description),label(ghdeT("ui.maximum_points_c8d439ba1d","Maximum points"),points),remove);fields.append(block);update();
    }
    for(const c of cfg.criteria)add(c);
    const addBtn=action(ghdeT("ui.add_criterion_1efb7935d7","Add criterion"),()=>{if(rows.length>=50){message.textContent=ghdeT("ui.maximum_50_criteria_b6987938e3","Maximum 50 criteria");return;}add({id:'',title:'',max_points:10});});addBtn.disabled=!r.editable;
    const save=el('button',ghdeT("ui.save_evaluation_rules_e941a17a7b","Save evaluation rules"),'action-button primary');save.type='submit';save.disabled=!r.editable;
    const reset=action(url.includes('/sessions/')?ghdeT("ui.use_lab_defaults_07318a25ee","Use lab defaults"):ghdeT("ui.use_yaml_defaults_df978d8477","Use YAML defaults"),()=>write(null));reset.disabled=!r.editable;
    const cancel=action(ghdeT("ui.close_7d9eb7acb1","Close"),()=>d.close());
    async function write(settings){
      if(busy||!r.editable)return;
      if(settings===null&&!confirm(ghdeT("ui.restore_inherited_defaults_existing_re_2c3b92f1c0","Restore inherited defaults? Existing results will not change.")))return;
      busy=true;save.disabled=reset.disabled=cancel.disabled=true;
      try{await api(url,'evaluation-configure',{expected_token:r.token,settings});d.close();await onSaved();}
      catch(e){message.textContent=e.message;}finally{busy=false;save.disabled=reset.disabled=cancel.disabled=false;}
    }
    function settings(){return {title:evaluatorTitle.value.trim(),passing_threshold:threshold.value===''?null:Number(threshold.value),criteria:rows.map(r=>({id:r.id.value,title:r.name.value,description:r.description.value,max_points:Number(r.points.value)}))};}
    form.onsubmit=e=>{e.preventDefault();if(!form.reportValidity())return;if(!rows.length){message.textContent=ghdeT("ui.add_at_least_one_criterion_06ac8cec01","Add at least one criterion");return;}void write(settings());};
    const exportBtn=action(ghdeT("ui.export_rubric_json_d8aa427a36","Export rubric JSON"),()=>{
      if(!form.reportValidity()||!rows.length)return;
      const link=el('a'),object=URL.createObjectURL(new Blob([JSON.stringify(settings(),null,2)],{type:'application/json'}));
      link.href=object;link.download='manual-rubric.json';document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(object),1000);
    });
    const importInput=el('input');importInput.type='file';importInput.accept='.json,application/json';importInput.hidden=true;importInput.disabled=!r.editable;
    const importBtn=action(ghdeT("ui.import_rubric_json_d0378ffad2","Import rubric JSON"),()=>importInput.click());importBtn.disabled=!r.editable;
    importInput.onchange=async()=>{
      const f=importInput.files[0];if(!f)return;
      try{
        if(f.size>65536)throw Error(ghdeT("ui.rubric_file_must_be_at_most_64_kib_75a24b7376","Rubric file must be at most 64 KiB"));
        const v=JSON.parse(await f.text());
        if(!v||!['criteria,passing_threshold','criteria,passing_threshold,title'].includes(Object.keys(v).sort().join(','))||!Array.isArray(v.criteria)||v.criteria.length<1||v.criteria.length>50)throw Error(ghdeT("ui.invalid_rubric_json_79e2e05fac","Invalid rubric JSON"));
        if('title' in v&&(typeof v.title!=='string'||!v.title.trim()||v.title.length>200))throw Error(ghdeT("ui.invalid_evaluation_title_4662a90c31","Invalid evaluation title"));
        if(v.passing_threshold!==null&&(!Number.isFinite(v.passing_threshold)||v.passing_threshold<0||v.passing_threshold>100))throw Error(ghdeT("ui.invalid_threshold_62d4069295","Invalid threshold"));
        const seen=new Set();
        for(const c of v.criteria){
          if(!c||Object.keys(c).sort().join(',')!=='description,id,max_points,title'||typeof c.id!=='string'||!/^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/.test(c.id)||seen.has(c.id)||typeof c.title!=='string'||!c.title.trim()||c.title.length>200||typeof c.description!=='string'||c.description.length>2000||!Number.isInteger(c.max_points)||c.max_points<1||c.max_points>1000)throw Error(ghdeT("ui.invalid_or_duplicate_criterion_9444b553d6","Invalid or duplicate criterion"));
          seen.add(c.id);
        }
        if(!confirm(ghdeT("ui.replace_the_rubric_in_this_editor_save_417b8f56cb","Replace the rubric in this editor? Save evaluation rules to apply.")))return;
        rows.length=0;fields.replaceChildren();for(const c of v.criteria)add(c);threshold.value=v.passing_threshold??'';if('title' in v)evaluatorTitle.value=v.title;message.textContent=ghdeT("ui.rubric_imported_into_editor_save_to_ap_f0f25d09b9","Rubric imported into editor. Save to apply.");
      }catch(e){message.textContent=e.message;}finally{importInput.value='';}
    };
    const buttons=el('div',undefined,'detail-actions');buttons.append(save,reset,cancel);
    const transfer=el('div',undefined,'detail-actions');transfer.append(exportBtn,importBtn,importInput);
    form.append(el('p',description(r),'panel-subtitle'),label(ghdeT("ui.evaluation_title_938698f167","Evaluation title"),evaluatorTitle),fields,addBtn,transfer,sum,label(ghdeT("ui.passing_threshold_empty_no_threshold_8c6c849745","Passing threshold (%) — empty = no threshold"),threshold),el('p',ghdeT("ui.changes_apply_to_future_evaluations_ex_b8d4c63622","Changes apply to future evaluations. Existing results keep their original rubric."),'panel-subtitle'),message,buttons);
    const d=dialog(title,form);d.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
  }
  async function openManual(sid,name,onSaved,eid,request=null){
    const url=withEvaluator(base+'/sessions/'+enc(sid)+'/manual-results',eid),data=await api(request?url+(eid?'&':'?')+'request_id='+enc(request.id):url);
    if(request&&request.context_token!==data.context_token)throw Error(ghdeT("ui.the_requested_rubric_has_changed_refre_52b986ca46","The requested rubric has changed. Refresh requests."));
    const requested=new Set((request?.criteria||[]).map(c=>c.id));
    const form=el('form',undefined,'group-form'),fields=el('div',undefined,'rubric-list'),rows=[];
    const feedback=el('p','','diag-error'),preview=el('strong',''),completion=el('div',undefined,'rubric-progress');
    const completionLabel=el('strong',''),meter=el('progress');meter.max=data.configuration.criteria.length;meter.setAttribute('aria-label',ghdeT("ui.criteria_assessed_713099add0","Criteria assessed"));
    completion.setAttribute('role','status');completion.setAttribute('aria-live','polite');completion.append(completionLabel,meter,preview);
    let busy=false;
    const previous=new Map((data.draft||[]).map(c=>[c.id,c]));
    for(const c of data.configuration.criteria){
      const old=previous.get(c.id),block=el('section',undefined,'rubric-card');
      const assessed=el('input');assessed.type='checkbox';assessed.checked=old?.earned_points!=null;
      const assessedLabel=el('label',undefined,'evaluator-selection-row');assessedLabel.append(assessed,el('span',ghdeT("ui.criterion_assessed_1128a71f27","Criterion assessed")));
      const state=el('span','','diag-status neutral');
      const heading=el('div',undefined,'rubric-criterion-heading');heading.append(el('h3',c.title+(requested.has(c.id)?ghdeT("ui.requested_c1dcfb6083"," · Requested"):'')),state);
      const points=input('number',old?.earned_points??'',0,c.max_points,.01);points.placeholder=ghdeT("ui.not_assessed_025761aaeb","Not assessed");
      function sync(){
        points.disabled=!assessed.checked;points.required=assessed.checked;
        points.placeholder=assessed.checked?ghdeT("ui.enter_points_including_0_5f71a257c5","Enter points (including 0)"):ghdeT("ui.not_assessed_025761aaeb","Not assessed");
        const valid=assessed.checked&&points.value!==''&&points.validity.valid;
        state.textContent=valid?ghdeT("ui.assessed_b50505c140","Assessed"):assessed.checked?ghdeT("ui.points_required_dfeaef637f","Points required"):ghdeT("ui.not_assessed_025761aaeb","Not assessed");
        state.className='diag-status '+(valid?'good':assessed.checked?'warn':'neutral');
      }
      const comment=el('textarea');comment.rows=3;comment.maxLength=2000;comment.value=old?.comment||'';
      const evidence=el('select');evidence.multiple=true;evidence.size=Math.min(5,Math.max(2,data.artifacts.length));
      for(const a of data.artifacts){
        const option=el('option',a.name+' · '+new Date(a.created_at).toLocaleString(window.GHDEI18n?.intlLocale)+' · '+a.id.slice(0,8));
        option.value=a.id;option.selected=!!old?.artifact_ids?.includes(a.id)||!!(requested.has(c.id)&&request?.artifact_id===a.id&&(old?.artifact_ids?.length||0)<10);evidence.append(option);
      }
      evidence.disabled=!data.artifacts.length;
      block.append(heading,el('p',c.description,'panel-subtitle'),assessedLabel,label(ghdeT("ui.points_8ad06d5cae","Points / ")+c.max_points,points),
        label(ghdeT("ui.criterion_feedback_b2c5bebd4d","Criterion feedback"),comment),label(ghdeT("ui.collected_artifacts_optional_ctrl_shif_eede11c7c8","Collected artifacts (optional; Ctrl / Shift to select)"),evidence));fields.append(block);
      rows.push({criterion:c,assessed,points,comment,evidence,sync});
      assessed.onchange=()=>{if(!assessed.checked)points.value='';sync();update();};
      points.oninput=()=>{sync();update();};sync();
    }
    function update(){
      const done=rows.filter(r=>r.assessed.checked&&r.points.value!==''&&r.points.validity.valid);
      meter.value=done.length;
      completionLabel.textContent=ghdeT("ui.criteria_assessed_236c3913f2","Criteria assessed: ")+done.length+' / '+rows.length+ghdeT("ui.criteria_e82aa583bd"," criteria · ")+percent(rows.length?done.length*100/rows.length:0);
      if(!done.length){preview.textContent=ghdeT("ui.no_score_yet_assess_at_least_one_crite_a88b229e90","No score yet — assess at least one criterion.");return;}
      const max=rows.reduce((n,r)=>n+r.criterion.max_points,0);
      const cents=done.reduce((n,r)=>n+Math.round(Number(r.points.value)*100),0);
      preview.textContent=ghdeT("ui.provisional_score_preview_2219e8413d","Provisional score preview: ")+percent(Math.round(cents*100/max)/100)+' · '+cents/100+' / '+max+ghdeT("ui.points_bbbc02efdd"," points")+(done.length===rows.length?ghdeT("ui.all_criteria_assessed_publish_an_inter_c434dcef35"," · All criteria assessed; publish an interim or final result separately."):ghdeT("ui.pending_criteria_earn_no_points_yet_th_25cfc5e90e"," · Pending criteria earn no points yet; the full rubric remains the denominator."));
    }
    update();
    const save=el('button',ghdeT("ui.save_draft_3de100106d","Save draft"),'action-button primary');save.type='submit';
    const cancel=action(ghdeT("ui.cancel_19766ed6cc","Cancel"),()=>d.close());
    form.onsubmit=async e=>{
      e.preventDefault();if(busy)return;
      if(rows.some(r=>r.assessed.checked&&(r.points.value===''||!r.points.validity.valid))||!form.reportValidity()){
        feedback.textContent=ghdeT("ui.enter_valid_points_for_each_checked_cr_c8094d74e6","Enter valid points for each checked criterion, or uncheck it to leave it unassessed.");return;
      }
      const scores=rows.map(({criterion,assessed,points,comment,evidence})=>({id:criterion.id,points:assessed.checked?Number(points.value):null,comment:comment.value,artifact_ids:Array.from(evidence.selectedOptions,o=>o.value)}));
      if(scores.some(c=>c.artifact_ids.length>10)){feedback.textContent=ghdeT("ui.select_at_most_10_artifacts_per_criter_5223d11e52","Select at most 10 artifacts per criterion.");return;}
      busy=true;save.disabled=cancel.disabled=true;feedback.textContent='';
      try{const result=await api(url,'evaluation-manual-save',{context_token:data.context_token,expected_result_id:data.expected_result_id,scores});d.close();await onSaved(result);}
      catch(e){feedback.textContent=e.message;}finally{busy=false;save.disabled=cancel.disabled=false;}
    };
    const buttons=el('div',undefined,'detail-actions');buttons.append(save,cancel);
    if(request){form.append(el('p',ghdeT("ui.review_request_011d948be0","Review request: ")+request.criteria.map(c=>c.title).join(', '),'panel-subtitle'));if(request.comment)form.append(el('p',request.comment,'rubric-card'));}
    form.append(el('p',data.draft?ghdeT("ui.resume_the_latest_evaluation_saving_cr_858c5796ff","Resume the latest evaluation. Saving creates a new draft revision; previously published results stay unchanged."):ghdeT("ui.create_a_new_draft_publish_an_interim__62c81163aa","Create a new draft. Publish an interim result or validate and publish the final result separately."),'panel-subtitle'),
      el('p',ghdeT("ui.check_only_criteria_already_assessed_z_120750d848","Check only criteria already assessed. Zero is an assessed score; unchecked criteria remain pending. To change the assigned rubric, use Configure evaluation."),'panel-subtitle'),fields,completion,
      el('p',data.truncated?ghdeT("ui.showing_latest_500_artifacts_plus_prev_1859e8cd5a","Showing latest 500 artifacts plus previous draft references."):ghdeT("ui.artifacts_are_optional_only_previously_799c562e72","Artifacts are optional; only previously collected files for this participant are listed."),'panel-subtitle'),feedback,buttons);
    const d=dialog(ghdeT("ui.manual_evaluation_b26deb95c7","Manual evaluation — ")+data.configuration.title+' — '+name,form);d.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
  }
  const workspaceUrl=(sid,eid)=>base+'/sessions/'+enc(sid)+'/workspace/'+enc(eid);
  async function consult(sid,eid,name){
    const w=await api(workspaceUrl(sid,eid)),form=el('div',undefined,'group-form');
    const content=w.content;
    form.append(el('p',(w.assigned?ghdeT("ui.assigned_8191888dd9","Assigned"):ghdeT("ui.not_assigned_13075c2336","Not assigned"))+' · '+content.mode.replaceAll('_',' ')+' · '+w.source.replaceAll('_',' '),'panel-subtitle'));
    if(w.error)form.append(el('p',w.error,'diag-error'));
    if(!content.complete)form.append(el('p',ghdeT("ui.all_available_objectives_are_assigned__18117e55ed","All available objectives are assigned, but the catalogue has not been loaded. The complete list is not known yet."),'diag-error'));
    if(content.source!=='effective_rubric')form.append(el('p',ghdeT("ui.catalogue_source_19a63d7f48","Catalogue source: ")+content.source.replaceAll('_',' ')+'. Availability and points are confirmed by the next observation.','panel-subtitle'));
    form.append(el('p',ghdeT("ui.passing_threshold_b44f8bda0e","Passing threshold: ")+(w.passing_threshold==null?ghdeT("ui.none_dc937b5989","None"):percent(w.passing_threshold)),'panel-subtitle'));
    const list=el('div',undefined,'rubric-list');
    for(const c of content.items){
      const card=el('section',undefined,'rubric-card');
      card.append(el('strong',c.title),el('small',c.id,'panel-subtitle'));
      if(c.description)card.append(el('p',c.description,'panel-subtitle'));
      const points=c.availability==='disabled'?ghdeT("ui.excluded_catalogue_bb126d6546","Excluded (catalogue)"):c.max_points==null?ghdeT("ui.points_not_known_yet_e665105e2d","Points not known yet"):c.max_points+ghdeT("ui.points_maximum_1736b7a625"," points maximum");
      if(c.find_it_difficulty!=null)card.append(el('p','Find It '+c.find_it_difficulty+'/6 · Fix It '+c.fix_it_difficulty+'/6','panel-subtitle'));
      card.append(el('p',points+(c.difficulty?ghdeT("ui.difficulty_f71ed492df"," · Difficulty ")+c.difficulty:''),'panel-subtitle'));list.append(card);
    }
    form.append(list);
    if(w.actions.collection_kind==='deliverables'){
      form.append(el('h3',ghdeT("ui.linked_deliverables_b638534a16","Linked deliverables"),'learning-subhead'));
      for(const target of w.actions.collection_targets||[]){
        form.append(el('p',target.path+' · '+(target.required?ghdeT("ui.required_4850b174b7","Required"):ghdeT("ui.optional_59be71333c","Optional")),'panel-subtitle'));
      }
      if(w.actions.collection_error)form.append(el('p',w.actions.collection_error,'diag-error'));
      form.append(el('p',ghdeT("ui.edit_the_expected_deliverables_and_eva_5a81ac0d62","Edit the expected deliverables and evaluation references in Activities. Collect data downloads the actual files, not this rubric."),'panel-subtitle'));
    }
    if(!content.items.length)form.append(el('p',content.mode==='none'?ghdeT("ui.no_objectives_assigned_b0e621acb0","No objectives assigned."):ghdeT("ui.no_items_to_display_yet_f4dc07a22f","No items to display yet."),'panel-subtitle'));
    let d;form.append(action(ghdeT("ui.close_7d9eb7acb1","Close"),()=>d.close()));d=dialog(ghdeT("ui.consult_evaluation_b93fd39a22","Consult evaluation — ")+w.title+' — '+name,form);
  }
  async function configureWorkspace(sid,eid,name,onSaved,onContent){
    const w=await api(workspaceUrl(sid,eid));
    if(!w.actions.can_configure)throw Error(ghdeT("ui.evaluation_configuration_is_read_only__4207a46437","Evaluation configuration is read-only. Refresh the dashboard."));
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
    if(typeof content!=='function')throw Error(ghdeT("ui.no_registered_content_editor_for_this__46dd67a2d3","No registered content editor for this evaluator."));
    form.append(el('p',ghdeT("ui.content_and_scoring_use_their_existing_607e8eec76","Content and scoring use their existing independent, revisioned configurations. Save each section as needed."),'panel-subtitle'),
      action(ghdeT("ui.configure_content_e3a9fad7c6","Configure content"),openEditor(content)),
      action(ghdeT("ui.configure_scoring_befb6c8a80","Configure scoring"),openEditor(()=>configure(sessionUrl(sid,eid),title,onSaved))),
      message,action(ghdeT("ui.close_7d9eb7acb1","Close"),()=>d.close()));
    d=dialog(ghdeT("ui.configure_evaluation_374ae95bbc","Configure evaluation — ")+title,form);
  }
  async function configureSelection(sid,name,onSaved=()=>{}){
    const url=base+'/sessions/'+enc(sid)+'/selection',data=await api(url);
    const form=el('form',undefined,'group-form'),fields=el('div',undefined,'rubric-list'),message=el('p','','diag-error'),checks=[];
    let busy=false,committed=false,changedRules=false;
    for(const c of data.evaluators){
      const card=el('section',undefined,'rubric-card'),line=el('label',undefined,'evaluator-selection-row');
      const check=el('input');check.type='checkbox';check.checked=c.enabled;check.disabled=!data.editable;check.value=c.id;
      const labelTitle=el('strong',c.title);line.append(check,labelTitle);checks.push({check,c});
      const configureBtn=action(ghdeT("ui.configure_rules_0bc0c3dbf3","Configure rules"),async()=>{
        try{await configure(sessionUrl(sid,c.id),c.title+' — '+name,async()=>{changedRules=true;const fresh=await api(url);const updated=fresh.evaluators.find(x=>x.id===c.id);if(updated){c.title=updated.title;labelTitle.textContent=updated.title;}});}catch(e){message.textContent=e.message;}
      });
      configureBtn.disabled=!data.editable;
      card.append(line,el('p',(c.evaluator==='manual_rubric'?ghdeT("ui.manual_b0b9fe24ff","Manual"):ghdeT("ui.automatic_d461a493a3","Automatic"))+(c.default_enabled?ghdeT("ui.lab_default_5d99abaed9"," · Lab default"):''),'panel-subtitle'),configureBtn);fields.append(card);
    }
    const save=el('button',ghdeT("ui.save_selection_dd183ea631","Save selection"),'action-button primary');save.type='submit';save.disabled=!data.editable;
    const defaults=action(ghdeT("ui.select_lab_defaults_eb59533d0a","Select lab defaults"),()=>{checks.forEach(({check,c})=>check.checked=c.default_enabled);});defaults.disabled=!data.editable;
    const close=action(ghdeT("ui.close_7d9eb7acb1","Close"),()=>d.close());
    form.onsubmit=async e=>{
      e.preventDefault();if(busy||!data.editable)return;
      busy=true;save.disabled=defaults.disabled=close.disabled=true;
      try{
        await api(url,'evaluation-selection',{expected_token:data.token,evaluation_ids:checks.filter(({check})=>check.checked).map(({c})=>c.id)});
        committed=true;d.close();await onSaved();
      }catch(e){message.textContent=e.message;}finally{busy=false;save.disabled=defaults.disabled=close.disabled=false;}
    };
    const actions=el('div',undefined,'detail-actions');actions.append(save,defaults,close);
    form.append(el('p',data.editable?ghdeT("ui.select_any_number_of_evaluators_removi_acf2e32c0e","Select any number of evaluators. Removing an evaluator preserves all earlier results."):ghdeT("ui.evaluation_selection_is_read_only_5724f53ff2","Evaluation selection is read-only."),'panel-subtitle'),fields,message,actions);
    const d=dialog(ghdeT("ui.assigned_evaluators_c2ad73cf12","Assigned evaluators — ")+name,form);
    d.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
    // Rules can be edited in a nested dialog; refresh the page on closing, even
    // if the assignment checkboxes were not changed.
    d.addEventListener('close',()=>{if(!committed&&changedRules)Promise.resolve(onSaved()).catch(()=>{});},{once:true});
  }
  window.GHDEEvaluation={base,api,labUrl,sessionUrl,percent,description,configure,openManual,configureSelection,workspaceUrl,consult,configureWorkspace};
})();
