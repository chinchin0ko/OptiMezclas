// Cuentas: entrar, crear cuenta y salir. La sesión vive en una
// cookie HttpOnly, así que el front no guarda ningún token.
let authMode='login';
function authView(){
  document.body.classList.add('auth');
  const reg=authMode==='register';
  $('#main').innerHTML=`<div class="auth-card">
    <div class="auth-brand"><span class="brandmark">O<span></span></span><span>OptiMezclas<small>PLANEACIÓN INTELIGENTE</small></span></div>
    <p class="subtitle">Tus edificios y experimentos viven en tu cuenta.</p>
    <div class="tabs" role="tablist">
      <button role="tab" class="tab ${!reg?'active':''}" data-action="auth-tab" data-mode="login" aria-selected="${!reg}">Entrar</button>
      <button role="tab" class="tab ${reg?'active':''}" data-action="auth-tab" data-mode="register" aria-selected="${reg}">Crear cuenta</button>
    </div>
    <form id="auth-form" novalidate>
      ${reg?`<div class="field"><label for="auth-username">Nombre de usuario</label><input id="auth-username" name="username" autocomplete="username" placeholder="tu_usuario" required><small>De 3 a 20 caracteres: letras, números y guion bajo.</small></div>
      <div class="field"><label for="auth-email">Correo</label><input id="auth-email" name="email" type="email" autocomplete="email" placeholder="tu@correo.mx" required></div>`
      :`<div class="field"><label for="auth-login">Usuario o correo</label><input id="auth-login" name="login" autocomplete="username" placeholder="tu usuario o tu@correo.mx" required></div>`}
      <div class="field"><label for="auth-password">Contraseña</label><input id="auth-password" name="password" type="password" autocomplete="${reg?'new-password':'current-password'}" placeholder="Mínimo 8 caracteres" required></div>
      ${reg?`<div class="field"><label for="auth-password2">Repite la contraseña</label><input id="auth-password2" name="password2" type="password" autocomplete="new-password" placeholder="La misma contraseña" required></div>`:''}
      <p class="modal-error" id="auth-error" aria-live="polite"></p>
      <button class="btn primary" type="submit">${reg?'Crear mi cuenta':'Entrar'}</button>
    </form>
    ${reg?'<p class="muted text-sm">La primera cuenta que se crea se queda con los edificios que ya existían en este equipo.</p>':''}
  </div>`;
  const first=$('#auth-form input');if(first)first.focus();
}
function setUser(user){
  state.user=user;
  document.body.classList.remove('auth');
  const avatar=$('#avatar');
  if(avatar)avatar.textContent=(user.username[0]||'?').toUpperCase();
  const chip=$('#save-chip');
  if(chip)chip.textContent='Guardado en tu cuenta';
  const out=$('#logout-btn');
  if(out)out.hidden=false;
}
async function doLogout(){
  try{await api('/auth/logout','POST',{});}catch(e){}
  state.user=null;state.scenario=null;state.scenarios=[];state.runs=[];
  const out=$('#logout-btn');if(out)out.hidden=true;
  const chip=$('#save-chip');if(chip)chip.textContent='Guardado en tu equipo';
  authView();
}
async function init(){try{await refresh();const me=await api('/auth/me');setUser(me.user);if(state.scenarios.length){const r=await api('/scenarios/'+state.scenarios[0].id);state.scenario=r.scenario;state.sid=r.id;}else{state.scenario=await api('/default');state.sid=null;state.dirty=true;}const active=state.runs.find(r=>r.status==='running');if(active){state.active=active;poll();}render();}catch(error){if(error.code==='unauthorized'){authView();return;}$('#main').innerHTML=empty('No se pudo abrir el espacio de trabajo',esc(error.message),'<button class="btn" data-action="reload">Reintentar</button>');document.querySelector('[data-action="reload"]').addEventListener('click',()=>location.reload());}}
