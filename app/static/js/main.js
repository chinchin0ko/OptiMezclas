// Cableado: qué hace cada acción y cuándo arranca la app.
async function handleAction(action,el){
 switch(action){
 case 'gantt-zoom':state.ganttZoom=Number(el.dataset.index);render();break;
 case 'gantt-activity':case 'gantt-batch':scheduleDetail(action,Number(el.dataset.index));break;
 case 'compare-metric':state.compareMetric=el.dataset.id;render();break;
 case 'play-timeline':togglePlayback();break;
 case 'reset-timeline':stopPlayback();updatePlayback(0);break;
 case 'show-guide':help();break;

 case 'save':await save();break;
 case 'run':await startRun();break;
 case 'cancel-run':await api('/runs/'+state.active.id+'/cancel','POST',{});{const l=$('#run-overlay-label');if(l)l.textContent='Cancelando\u2026';else toast('Cancelación solicitada.');}break;
 case 'close-run-overlay':hideRunOverlay();{const t=document.querySelector('#results-top')||document.querySelector('.plan-grid');if(t)t.scrollIntoView({block:'start'});}break;
 case 'close-overlay':hideRunOverlay();break;
 case 'close-toast':hideToast();break;
 case 'refresh':await refresh();render();break;
 case 'auth-tab':authMode=el.dataset.mode;authView();break;
 case 'logout':await doLogout();break;
 case 'tab':state[el.dataset.group]=el.dataset.id;render();{const t=document.querySelector('.tabs');if(t)t.scrollIntoView({behavior:'smooth',block:'start'});}break;
 case 'plan':state.rank=Number(el.dataset.index);playbackTime=0;render();break;
 case 'toggle-config':$('#ga-config').hidden=!$('#ga-config').hidden;if(!$('#ga-config').hidden)$('#ga-config').scrollIntoView({behavior:'smooth',block:'start'});break;
 case 'random-seed':{const input=document.querySelector('[data-path="ga.seed"]');const seed=Math.floor(Math.random()*4294967296);input.value=seed;input.dispatchEvent(new Event('change',{bubbles:true}));toast('Nueva semilla aleatoria: '+seed);break;}
 case 'help':help();break;
 case 'print':window.print();break;
 case 'close':$('#modal').close();break;
 case 'modal-step':setModalStep(Number(el.dataset.index));break;
 case 'modal-next':setModalStep((editor.step||0)+1);break;
 case 'modal-prev':setModalStep((editor.step||0)-1);break;
 case 'export-scenario':download('OptiMezclas-escenario.json',state.scenario);break;
 case 'import':$('#import-file').click();break;
 case 'duplicate':state.scenario=structuredClone(state.scenario);state.scenario.name+=' · copia';state.sid=null;dirty();render();toast('Copia preparada. Guarda para conservarla.');break;
 case 'json-editor':showModal('Editor avanzado del escenario',`<p class="text-sm muted">Puedes editar todas las entradas. La estructura y las restricciones se validan al aplicar.</p><textarea class="control code-editor" id="json-editor" aria-label="Escenario JSON">${esc(JSON.stringify(state.scenario,null,2))}</textarea>`,`<button class="btn primary" data-action="apply-json">Validar y aplicar</button>`);break;
 case 'apply-json':{const s=JSON.parse($('#json-editor').value);await validateDraft(s);state.scenario=s;dirty();$('#modal').close();render();break;}
 case 'edit-activity':case 'edit-module':case 'edit-material':case 'edit-recipe':edit(action.replace('edit-',''),Number(el.dataset.index));break;
 case 'edit-order':editOrder(Number(el.dataset.index));break;
 case 'save-order':await saveOrder();break;
 case 'clear-deadline':editor.deadlineCleared=true;$('#edit-deadline').value='';clearSplitCalendar('edit-deadline');updateDeadlineHint();break;
 case 'estimate-demand':await estimateDemand();break;
 case 'use-estimate':useEstimate();break;
 case 'save-record':await commitRecord();break;
 case 'delete-record':await commitRecord(true);break;
 case 'open-run':state.run=await api('/runs/'+el.dataset.id);state.rank=el.dataset.rank?+el.dataset.rank:0;playbackTime=0;state.module='todos';if(state.run.status==='running'){state.active=state.run;poll();}location.hash='optimizar';render();break;
 case 'restore-run':{if(state.dirty&&!confirm('Hay cambios sin guardar. ¿Reemplazarlos con el escenario de este experimento?'))return;const r=await api('/runs/'+el.dataset.id);state.scenario=r.scenario;state.scenario.name+=' · recuperado';state.sid=null;dirty();location.hash='escenario';render();break;}
 case 'preset':{const s=structuredClone(state.scenario);const label={ 'no-reuse':'sin reaprovechamiento',limited:'inventario limitado',wait:'mayor espera',mixers:'dos mezcladoras',deadline:'objetivo ampliado'}[el.dataset.id];s.name+=' · '+label;if(el.dataset.id==='no-reuse')s.reuse=false;if(el.dataset.id==='limited')s.materials.forEach(m=>m.stock=Math.round(m.stock*0.4*100)/100);if(el.dataset.id==='wait')s.activities.forEach(a=>a.wait*=1.5);if(el.dataset.id==='mixers')s.mixer.count=2;if(el.dataset.id==='deadline')s.target*=1.25;state.scenario=s;state.sid=null;dirty();state.run=null;location.hash='optimizar';render();toast('Variante creada: '+label+'. Revisa y ejecuta.');break;}
 }
}
document.addEventListener('click',async e=>{const el=e.target.closest('[data-action]');if(!el)return;try{el.disabled=true;await handleAction(el.dataset.action,el);}catch(error){if($('#modal').open&&$('#modal-error'))$('#modal-error').textContent=error.message;else toast(error.message,true);}finally{el.disabled=false;}});
document.addEventListener('change',async e=>{try{const el=e.target;if(el.dataset.path){const value=el.dataset.type==='bool'?el.value==='true':el.type==='number'?Number(el.value):el.value;set(el.dataset.path,value);}if(el.id==='scenario-picker'){if(state.dirty&&!confirm('Hay cambios sin guardar. ¿Cambiar de escenario y descartarlos?')){el.value=state.sid||'';return;}const r=await api('/scenarios/'+el.value);state.scenario=r.scenario;state.sid=r.id;state.dirty=false;render();}if(el.id==='module-filter'){state.module=el.value;render();}if(el.dataset.compare){if(el.checked&&state.compare.length>=6){el.checked=false;toast('Selecciona un máximo de seis planes.',true);return;}state.compare=el.checked?[...state.compare,el.dataset.compare]:state.compare.filter(id=>id!==el.dataset.compare);render();}if(el.id==='import-file'){const file=el.files[0];if(!file)return;if(file.size>1000000)throw new Error('El archivo debe pesar menos de 1 MB.');const raw=JSON.parse(await file.text()),s=raw.scenario||raw;await validateDraft(s);if(state.dirty&&!confirm('¿Reemplazar los cambios sin guardar con el archivo importado?'))return;state.scenario=s;state.sid=null;dirty();location.hash='escenario';render();toast('Escenario importado y validado. Guarda para conservarlo.');}}catch(error){toast(error.message,true);}finally{if(e.target.id==='import-file')e.target.value='';}});
window.addEventListener('hashchange',render);
// Solo en las secciones donde se editan datos, al entrar desde el menú la vista se desliza arriba, al contenido a llenar.
document.querySelectorAll('[data-nav]').forEach(a=>a.addEventListener('click',()=>{if(a.dataset.nav==='escenario'||a.dataset.nav==='catalogo')window.scrollTo({top:0,behavior:'smooth'});}));
window.addEventListener('beforeunload',e=>{if(state.dirty){e.preventDefault();e.returnValue='';}});
init();
document.addEventListener('submit',async e=>{if(e.target.id==='edit-form'){e.preventDefault();try{if(editor.kind==='order')await saveOrder();else await commitRecord();}catch(error){$('#modal-error').textContent=error.message;}}if(e.target.id==='auth-form'){e.preventDefault();const err=$('#auth-error');err.textContent='';try{let out;if(authMode==='register'){const username=$('#auth-username').value.trim(),email=$('#auth-email').value.trim(),password=$('#auth-password').value;if(password!==$('#auth-password2').value)throw new Error('Las contraseñas no coinciden.');out=await api('/auth/register','POST',{username,email,password});}else{out=await api('/auth/login','POST',{login:$('#auth-login').value.trim(),password:$('#auth-password').value});}setUser(out.user);await init();}catch(error){err.textContent=error.message;}}});
document.addEventListener('input',e=>{if(e.target.id==='timeline-position'){stopPlayback();updatePlayback(e.target.value);}});
document.addEventListener('visibilitychange',()=>{if(document.hidden)stopPlayback();});
document.addEventListener('input',e=>{const key=e.target.dataset.timeKey;if(key&&editor?.timeValues){editor.timeValues[key]={minutes:e.target.valueAsNumber*timeUnits[$('#unit-'+key).value].factor,unit:$('#unit-'+key).value,display:e.target.value};}if(e.target.id==='edit-deadline'){editor.deadlineCleared=!e.target.value;updateDeadlineHint();}});
document.addEventListener('change',e=>{try{const el=e.target;if(el.dataset.timeUnit){const key=el.dataset.timeUnit,input=$('#edit-'+key),old=editor.timeValues[key];const minutes=old.display===input.value?old.minutes:input.value===''?null:Number(input.value)*timeUnits[old.unit].factor;input.value=minutes===null?'':Number((minutes/timeUnits[el.value].factor).toPrecision(15));editor.timeValues[key]={minutes,unit:el.value,display:input.value};refreshTimeHints();}if(el.id==='edit-kind'){refreshTimeHints();refreshGeometryVisibility();}if(el.id==='project-calendar-start'){if(el.value)state.scenario.calendar_start=new Date(el.value).toISOString();else delete state.scenario.calendar_start;dirty();refreshProjectTarget();refreshMixerCalendar();}if(el.id==='project-target'){const start=state.scenario.calendar_start,minutes=(new Date(el.value)-new Date(start))/60000;if(!el.value||!start||!Number.isFinite(minutes)||minutes<0){refreshProjectTarget();throw new Error('Selecciona una fecha objetivo igual o posterior al inicio del proyecto.');}set('target',minutes);refreshProjectTarget();}if(el.name==='predecessors'&&editor?.kind==='order')$('#order-preview').innerHTML=orderPreview(editor.index,Array.from(document.querySelectorAll('[name=predecessors]:checked'),x=>x.value));}catch(error){toast(error.message,true);}});
document.addEventListener('change',e=>{const key=e.target.dataset.mixerCalendar;if(!key)return;try{const s=state.scenario,start=s.calendar_start,minutes=(new Date(e.target.value)-new Date(start))/60000;if(!e.target.value||!start||!Number.isFinite(minutes)||minutes<0)throw new Error('Elige una fecha y hora igual o posterior al inicio del edificio.');if(minutes>1e6)throw new Error('La disponibilidad supera el límite del escenario (1 000 000 minutos desde el inicio del edificio).');if(key==='start'?minutes>=s.mixer.end:minutes<=s.mixer.start)throw new Error('El fin de disponibilidad debe ser posterior al inicio. Para mover todo el intervalo hacia adelante, ajusta primero el fin.');set('mixer.'+key,minutes);}catch(error){toast(error.message,true);}finally{refreshMixerCalendar();}});
document.addEventListener('change',e=>{const id=e.target.dataset.calendarPart;if(!id)return;const group=$('#'+id+'-parts'),day=$('#'+id+'-day').value,clock=$('#'+id+'-clock').value,period=$('#'+id+'-period').value,match=/^(0?[1-9]|1[0-2]):([0-5][0-9])$/.exec(clock);group.dataset.invalid='false';group.querySelector('.calendar-error').textContent='';if(!day||!match){group.dataset.invalid='true';group.querySelector('.calendar-error').textContent='Completa la fecha y la hora (HH:MM), y elige AM o PM.';return;}const value=day+'T'+String(Number(match[1])%12+(period==='PM'?12:0)).padStart(2,'0')+':'+match[2],hidden=$('#'+id);if(hidden.value.slice(0,16)===value)return;hidden.value=value;if(id==='edit-deadline'){editor.deadlineCleared=false;updateDeadlineHint();}hidden.dispatchEvent(new Event('change',{bubbles:true}));});
document.addEventListener('click',e=>{if(!e.target.closest('[data-action="use-wait-reference"]'))return;const r=waitReferences[$('#edit-kind').value],unit=$('#unit-wait').value;$('#edit-wait').value=r.max/timeUnits[unit].factor;$('#edit-wait').dispatchEvent(new Event('input',{bubbles:true}));});
