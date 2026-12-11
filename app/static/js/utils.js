// Utilidades, estado global y llamadas a la API.
const $=s=>document.querySelector(s);
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num=(v,d=1)=>Number(v??0).toLocaleString('es-MX',{maximumFractionDigits:d});
const money=v=>Number(v??0).toLocaleString('es-MX',{style:'currency',currency:'MXN',maximumFractionDigits:2});
const fmtDate=v=>new Date(v).toLocaleString('es-MX',{dateStyle:'medium',timeStyle:'short'});
const kinds={soporte:'Soporte / cimentación',block:'Pega de block',ladrillo:'Pega de ladrillo',aplanado:'Aplanado'};
const titles={inicio:'Vista general',escenario:'Edificio y actividades',catalogo:'Catálogo de mezclas',optimizar:'Optimización',comparar:'Comparar escenarios',historial:'Experimentos'};
let state={user:null,scenario:null,sid:'base',scenarios:[],runs:[],run:null,active:null,view:'inicio',scenarioTab:'general',catalogTab:'recetas',resultTab:'cronograma',rank:0,dirty:false,compare:[],module:'todos'};
let toastTimer,pollTimer,editor;
async function api(path,method='GET',data){
  const res=await fetch('/api'+path,{method,headers:data===undefined?{}:{'Content-Type':'application/json'},body:data===undefined?undefined:JSON.stringify(data)});
  const result=await res.json();if(!res.ok){const e=new Error(result.error||'No se pudo completar la operación.');if(res.status===401)e.code='unauthorized';throw e;}return result;
}
function toast(message,error=false){clearTimeout(toastTimer);const t=$('#toast');t.innerHTML=`<span>${esc(message)}</span><button class="toast-close" aria-label="Cerrar aviso">\u00d7</button>`;t.className='visible'+(error?' error':'');toastTimer=setTimeout(()=>t.className='',6000)}
function hideToast(){clearTimeout(toastTimer);$('#toast').className='';}
function dirty(){state.dirty=true;document.querySelectorAll('.save-status').forEach(e=>e.textContent='Cambios sin guardar')}
function get(path){return path.split('.').reduce((v,k)=>v?.[k],state.scenario)}
function set(path,value){let keys=path.split('.'),last=keys.pop(),obj=keys.reduce((v,k)=>v[k],state.scenario);obj[last]=value;dirty()}
function field(label,path,type='number',help='',attrs=''){
 const v=get(path);return `<div class="field"><label for="f-${esc(path)}">${label}</label><input id="f-${esc(path)}" data-path="${esc(path)}" type="${type}" ${type==='number'?'step="any" min="0"':''} value="${esc(v)}" ${attrs}>${help?`<small>${help}</small>`:''}</div>`;
}
function metric(label,value,unit,note,icon='◈'){return `<div class="metric"><div class="metric-top">${label}<span class="metric-icon">${icon}</span></div><div class="metric-value">${value}<small>${unit}</small></div><div class="metric-note">${note}</div></div>`}
function head(title,subtitle,actions='',eyebrow='TU ESPACIO DE PLANIFICACIÓN'){return `<div class="page-heading"><div><div class="eyebrow">${eyebrow}</div><h1>${title}</h1><p class="subtitle">${subtitle}</p></div><div class="actions no-print">${actions}</div></div>`}
function saveActions(){return `<span class="save-status">${state.dirty?'Cambios sin guardar':'Escenario guardado'}</span><button class="btn" data-action="export-scenario">Descargar datos</button><button class="btn primary" data-action="save">Guardar escenario</button>`}
function tabs(items,current,group){return `<div class="tabs no-print" role="tablist">${items.map(([id,name])=>`<button role="tab" aria-selected="${current===id}" class="tab ${current===id?'active':''}" data-action="tab" data-group="${group}" data-id="${id}">${name}</button>`).join('')}</div>`}
function panel(title,sub,content,actions=''){return `<section class="panel"><div class="panel-head"><div><h2>${title}</h2>${sub?`<p>${sub}</p>`:''}</div>${actions}</div>${content}</section>`}
function empty(title,desc,action=''){return `<div class="empty"><div style="font-size:2rem;color:#9bb087">◎</div><h2>${title}</h2><p>${desc}</p>${action}</div>`}
const heroArt=`<svg class="hero-art" viewBox="0 0 300 205" fill="none" aria-hidden="true"><path d="m20 156 121-66 136 66-122 69Z" fill="#d8e5cd"/><path d="M54 136 145 87l91 45-91 50Z" fill="#afc49b"/><path d="m54 136 91 46v-63L54 73Z" fill="#7f9e6b"/><path d="m145 182 91-50V69l-91 50Z" fill="#b3c99e"/><path d="m54 73 91-49 91 45-91 50Z" fill="#e4edda" stroke="#8ba577"/><path d="m64 76 81-42 80 37-80 44Z" fill="#c6d7b5"/><path d="M54 95 145 141l91-50M54 116l91 46 91-49M99 96v22m0 21v20m91-65v21m0 20v22M77 84v22m45 22v22m-45-22v20m45-41v21m45-22v24m45-47v21m-45 24v23m45-47v21" stroke="#edf3e4" stroke-width="1.4"/><path d="m156 72 38-21 42 19-39 23Z" fill="#f2f6e9" stroke="#9eb68b"/><path d="m156 72 41 21v24l-41-21Z" fill="#89a673"/><path d="m197 93 39-23v24l-39 23Z" fill="#aec79a"/><path d="m166 60 29-16 31 15-30 17Z" fill="#d4e3c2" stroke="#9eb68b"/><path d="m166 60 30 16v12l-30-15Z" fill="#92af7e"/><path d="m196 76 30-17v13l-30 16Z" fill="#b2ca9c"/><path d="M40 170v-24m-9 16h18M252 104V80m-9 16h18" stroke="#97b47c"/><circle cx="253" cy="48" r="14" fill="#d7e8bd"/><path d="m247 48 4 4 8-8" stroke="#5d8750" stroke-width="2"/></svg>`;
function totalDemand(){return state.scenario.activities.reduce((s,a)=>s+(a.status==='terminada'?0:a.demand),0)}
