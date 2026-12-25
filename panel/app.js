/* CONTINENT TUNNEL — Panel (real API integration)
   Every action calls the backend. No mock mutations. */

const API = '';  // same origin (panel served by backend or proxy)
const $ = (s, r=document) => r.querySelector(s);
const $$ = (s, r=document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

/* ---------- i18n ---------- */
const STR = {
  en: {
    product:'CONTINENT TUNNEL', dashboard:'Dashboard', clients:'Clients', accounts:'Access & Accounts',
    configs:'Configurations', quotas:'Quotas', stats:'Statistics', settings:'Settings',
    login:'Sign in', logout:'Sign out', search:'Search…', create:'Create', edit:'Edit', delete:'Delete',
    cancel:'Cancel', save:'Save', confirm:'Confirm', renew:'Renew', suspend:'Suspend', reactivate:'Reactivate',
    username:'Username', password:'Password', role:'Role', status:'Status', expiry:'Expiry', created:'Created',
    daysLeft:'Days left', quota:'Quota', used:'Used', remaining:'Remaining', actions:'Actions',
    superAdmin:'Super Administrator', admin:'Administrator', reseller:'Reseller', subReseller:'Sub-reseller', client:'Client',
    active:'Active', suspended:'Suspended', expired:'Expired', renewalAvailable:'Renewal available',
    renewalLocked:'Renewal available in ≤ 7 days', max30:'Max 30 days', unlimited:'Unlimited (super admin)',
    configName:'Configuration', protocol:'Protocol', path:'PATH', ports:'Ports', type:'Type',
    confidential:'Confidential — only the configuration name is shown for your role',
    welcome:'Welcome back', loginHint:'Sign in with your panel credentials.', session:'Session',
    offline:'You are offline. Drafts preserved. No data lost.', maintenance:'Maintenance mode',
    notFound:'Page not found', serverError:'Server error', sessionExpired:'Session expired',
    backToDashboard:'Back to dashboard', language:'Language', theme:'Theme', dark:'Dark', light:'Light',
    profile:'Profile', saveSettings:'Settings saved', createClient:'Create client',
    selectConfig:'Select configuration (name only)', duration:'Duration', days:'days',
    mustContainAt:'Username must contain @', min6:'Password min 6 characters', required:'Required',
    confirmDelete:'Delete this item? This cannot be undone.', deleted:'Deleted', saved:'Saved', renewed:'Renewed',
    onlyCreatorCanRenew:'Only the creator (or super admin) can renew',
    adminCanOnlyCreateResellers:'Administrators can only create resellers.',
    resellerCannotCreateByDefault:'Resellers create clients only. Only the super admin grants sub-reseller rights.',
    canCreateSub:'Can create sub-resellers', grantedBySuper:'Granted by super admin only',
    hierarchy:'Branch', parent:'Creator', totalClients:'Clients', attributed:'Attributed',
    distClients:'Distributed to clients', distSubs:'Distributed to sub-resellers',
    avail:'Available', createdCount:'Accounts created', clientCount:'Clients created',
    groupedBy:'Grouped by creator', loading:'Loading…', viewCredentials:'Connection info',
    credentialsNote:'Consultation is logged. Panel passwords are never recoverable.',
    traffic:'Traffic', quotaExceeded:'Quota exhausted — new allocations blocked, existing clients kept',
    panelAddress:'Panel address (super admin)', domain:'Domain', warning:'Warning',
    antiBrute:'Anti brute-force: progressive delay, daily reset (Africa/Douala)',
    noResults:'No results', resetPass:'Reset credentials', suspendUser:'Suspend panel access',
    reactivateUser:'Reactivate panel access', editUser:'Edit account', transformRole:'Change role',
    quotaDistribution:'Quota distribution', of:'of', all:'All', expiresSoon:'Expires soon',
    operationsBlocked:'Operations blocked while offline', reconnecting:'Connection restored — syncing…',
    createReseller:'Create reseller', createAdmin:'Create administrator',
    addQuota:'Adjust quota', credentials:'Credentials', info:'Details',
  },
  fr: {
    product:'CONTINENT TUNNEL', dashboard:'Tableau de bord', clients:'Clients', accounts:'Accès et comptes',
    configs:'Configurations', quotas:'Quotas', stats:'Statistiques', settings:'Paramètres',
    login:'Se connecter', logout:'Se déconnecter', search:'Rechercher…', create:'Créer', edit:'Modifier',
    delete:'Supprimer', cancel:'Annuler', save:'Enregistrer', confirm:'Confirmer', renew:'Renouveler',
    suspend:'Suspendre', reactivate:'Réactiver', username:"Nom d'utilisateur", password:'Mot de passe',
    role:'Rôle', status:'Statut', expiry:'Expiration', created:'Créé', daysLeft:'Jours restants',
    quota:'Quota', used:'Utilisé', remaining:'Restant', actions:'Actions', superAdmin:'Super-administrateur',
    admin:'Administrateur', reseller:'Revendeur', subReseller:'Sous-revendeur', client:'Client',
    active:'Actif', suspended:'Suspendu', expired:'Expiré', renewalAvailable:'Renouvellement disponible',
    renewalLocked:'Renouvellement à ≤ 7 jours', max30:'Max 30 jours', unlimited:'Illimité (super admin)',
    configName:'Configuration', protocol:'Protocole', path:'PATH', ports:'Ports', type:'Type',
    confidential:'Confidentiel — seul le nom de la configuration est visible pour votre rôle',
    welcome:'Bon retour', loginHint:'Connectez-vous avec vos identifiants panel.', session:'Session',
    offline:'Vous êtes hors ligne. Brouillons conservés. Aucune donnée perdue.', maintenance:'Maintenance',
    notFound:'Page introuvable', serverError:'Erreur serveur', sessionExpired:'Session expirée',
    backToDashboard:'Retour au tableau de bord', language:'Langue', theme:'Thème', dark:'Sombre', light:'Clair',
    profile:'Profil', saveSettings:'Paramètres enregistrés', createClient:'Créer un client',
    selectConfig:'Sélectionnez une configuration (nom uniquement)', duration:'Durée', days:'jours',
    mustContainAt:"Le nom doit contenir @", min6:'Mot de passe : 6 caractères min', required:'Obligatoire',
    confirmDelete:'Supprimer cet élément ? Irréversible.', deleted:'Supprimé', saved:'Enregistré',
    renewed:'Renouvelé', onlyCreatorCanRenew:'Seul le créateur (ou super admin) peut renouveler',
    adminCanOnlyCreateResellers:'Les administrateurs ne créent que des revendeurs.',
    resellerCannotCreateByDefault:'Les revendeurs créent des clients. Seul le super admin accorde les droits sous-revendeur.',
    canCreateSub:'Peut créer des sous-revendeurs', grantedBySuper:'Accordé par le super admin uniquement',
    hierarchy:'Branche', parent:'Créateur', totalClients:'Clients', attributed:'Attribué',
    distClients:'Distribué aux clients', distSubs:'Distribué aux sous-revendeurs',
    avail:'Disponible', createdCount:'Comptes créés', clientCount:'Clients créés',
    groupedBy:'Groupé par créateur', loading:'Chargement…', viewCredentials:'Infos de connexion',
    credentialsNote:'Consultation journalisée. Mots de passe panel jamais récupérables.',
    traffic:'Trafic', quotaExceeded:'Quota épuisé — nouvelles allocations bloquées, clients existants conservés',
    panelAddress:'Adresse du panel (super admin)', domain:'Domaine', warning:'Attention',
    antiBrute:'Anti force brute : délai progressif, reset quotidien (Africa/Douala)',
    noResults:'Aucun résultat', resetPass:'Réinitialiser les identifiants', suspendUser:"Suspendre l'accès panel",
    reactivateUser:"Réactiver l'accès panel", editUser:'Modifier le compte', transformRole:'Changer le rôle',
    quotaDistribution:'Distribution des quotas', of:'sur', all:'Tous', expiresSoon:'Expire bientôt',
    operationsBlocked:'Opérations bloquées hors ligne', reconnecting:'Connexion rétablie — synchronisation…',
    createReseller:'Créer un revendeur', createAdmin:'Créer un administrateur',
    addQuota:'Ajuster le quota', credentials:'Identifiants', info:'Détails',
  }
};
let LANG = localStorage.getItem('ct_lang') || 'en';
const t = (k) => (STR[LANG] && STR[LANG][k]) || STR.en[k] || k;

/* ---------- Theme ---------- */
let THEME = localStorage.getItem('ct_theme') || 'dark';
function applyTheme(){ document.body.classList.toggle('light', THEME==='light'); }
applyTheme();

/* ---------- Session (JWT) ---------- */
let TOKEN = localStorage.getItem('ct_token') || '';
let ME = null;  // {id, username, role}

async function api(method, path, body){
  if(!navigator.onLine) throw new Error('offline');
  const res = await fetch(API + path, {
    method,
    headers: { 'Content-Type': 'application/json', ...(TOKEN ? { Authorization: 'Bearer ' + TOKEN } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if(res.status === 401){ logout(false); location.hash = '#/session-expired'; throw new Error('401'); }
  const data = await res.json().catch(()=>({}));
  if(!res.ok){ const e = new Error(data.error || res.statusText); e.status = res.status; throw e; }
  return data;
}

function logout(clear=true){
  if(clear) localStorage.removeItem('ct_token');
  TOKEN = ''; ME = null;
}

/* ---------- Toast / Modal ---------- */
function toast(msg, type='success'){
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.innerHTML = `<div>${esc(msg)}</div>`;
  $('#toast-root').appendChild(el);
  setTimeout(()=>{ el.classList.add('leaving'); setTimeout(()=> el.remove(), 220); }, 3600);
}
function openModal(title, bodyHTML, footerHTML){
  $('#modal-root').innerHTML = `
    <div class="modal-backdrop" id="backdrop">
      <div class="modal" role="dialog" aria-modal="true">
        <header><h2>${esc(title)}</h2><button class="btn ghost" id="modal-close">✕</button></header>
        <div class="body">${bodyHTML}</div>
        <footer>${footerHTML || `<button class="btn" id="modal-cancel">${t('cancel')}</button>`}</footer>
      </div>
    </div>`;
  $('#modal-close').onclick = closeModal;
  const c = $('#modal-cancel'); if(c) c.onclick = closeModal;
  $('#backdrop').addEventListener('click', (e)=>{ if(e.target.id==='backdrop') closeModal(); });
}
function closeModal(){ $('#modal-root').innerHTML=''; }
function confirmModal(title, message, onYes){
  openModal(title, `<p>${esc(message)}</p>`,
    `<button class="btn" id="cf-no">${t('cancel')}</button><button class="btn danger" id="cf-yes">${t('confirm')}</button>`);
  $('#cf-no').onclick = closeModal;
  $('#cf-yes').onclick = ()=>{ closeModal(); onYes(); };
}
function loadingHTML(){ return `<div style="display:flex;justify-content:center;padding:40px"><span class="spinner"></span> <span class="muted" style="margin-left:10px">${t('loading')}</span></div>`; }

/* ---------- Formatting ---------- */
const fmtBytes = (n) => {
  if(n == null) return '∞';
  let v = n;
  for(const u of ['B','KB','MB','GB','TB']){ if(v < 1024 || u==='TB') return (u==='B'? v.toFixed(0): v.toFixed(1)) + ' ' + u; v /= 1024; }
};
const fmtDate = (d) => d ? new Date(d).toLocaleDateString(LANG==='fr'?'fr-FR':'en-GB') : '—';
const daysLeft = (d) => { if(!d) return null; return Math.ceil((new Date(d) - Date.now()) / 86400000); };
const roleLabel = (r) => t({super_admin:'superAdmin',admin:'admin',reseller:'reseller',sub_reseller:'subReseller',client:'client'}[r] || r);
const statusBadge = (s) => `<span class="badge ${s==='active'?'green':s==='expired'?'red':'amber'}">${t(s)||esc(s)}</span>`;

/* ---------- Offline continuity ---------- */
function updateOffline(){
  const off = !navigator.onLine;
  const b = $('#offline-banner');
  if(b){ b.hidden = !off; b.textContent = t('offline'); }
  if(off){
    $$('.btn.primary').forEach(x => x.disabled = true);
  } else {
    $$('.btn.primary').forEach(x => x.disabled = false);
  }
}
window.addEventListener('online', ()=>{ updateOffline(); toast(t('reconnecting'), 'success'); render(); });
window.addEventListener('offline', updateOffline);

/* ---------- Router ---------- */
const routes = ['dashboard','clients','accounts','configs','quotas','stats','settings','login','404','500','maintenance','session-expired'];
function currentRoute(){
  const h = location.hash.replace('#/','').split('?')[0] || 'dashboard';
  return routes.includes(h) ? h : '404';
}
window.addEventListener('hashchange', render);

/* ---------- Layout ---------- */
function navItems(){
  const items = [
    { href:'#/dashboard', label:t('dashboard'), icon:'◈' },
    { href:'#/clients', label:t('clients'), icon:'◎' },
    { href:'#/configs', label:t('configs'), icon:'⬡' },
    { href:'#/quotas', label:t('quotas'), icon:'▦' },
    { href:'#/stats', label:t('stats'), icon:'↗' },
  ];
  if(ME && ME.role !== 'client') items.splice(2, 0, { href:'#/accounts', label:t('accounts'), icon:'♜' });
  items.push({ href:'#/settings', label:t('settings'), icon:'⚙' });
  return items;
}
function layout(contentHTML){
  const route = currentRoute();
  return `<div class="layout">
    <aside class="sidebar" id="sidebar">
      <div class="brand"><h1>${t('product')}</h1><p>${esc(ME?.username||'')} • ${roleLabel(ME?.role||'')}</p></div>
      <nav class="nav">${navItems().map(n=>`<a href="${n.href}" class="${route===n.href.replace('#/','')?'active':''}"><span>${n.icon}</span>${esc(n.label)}</a>`).join('')}</nav>
      <div class="sidebar-footer" style="position:sticky;bottom:0;background:var(--bg2,#111);padding-top:8px;border-top:1px solid var(--line,#333)">
        <button class="btn danger" id="logout-btn" style="width:100%">⏻ ${t('logout')}</button>
        <div style="text-align:center;margin-top:8px;font-size:12px;opacity:.7">🜲 PPS TECH 🜲</div>
      </div>
    </aside>
    <div class="main">
      <div class="topbar">
        <button class="btn menu-toggle" id="menu-toggle">☰</button>
        <span class="pill">${t('session')}: <strong>60:00</strong></span>
        <span class="pill">${navigator.onLine ? '● Online' : '● Offline'}</span>
        <div class="spacer"></div>
        <div class="dropdown" data-dd="lang-switch" style="min-width:110px">
          <button type="button" class="btn" data-dd-btn style="width:100%;text-align:left;display:flex;justify-content:space-between"><span>${LANG.toUpperCase()}</span><span>▾</span></button>
          <div class="dropdown-menu" hidden>
            <div class="dropdown-item" data-value="en">EN — English</div>
            <div class="dropdown-item" data-value="fr">FR — Français</div>
          </div>
          <input type="hidden" id="lang-switch" value="${LANG}">
        </div>
        <button class="btn" id="theme-toggle">${THEME==='dark' ? '☀ '+t('light') : '☾ '+t('dark')}</button>
      </div>
      <main class="content" id="content">${contentHTML}</main>
    </div>
  </div>`;
}
function bindLayout(){
  const mt = $('#menu-toggle'); if(mt) mt.onclick = ()=> $('#sidebar').classList.toggle('open');
  const tt = $('#theme-toggle'); if(tt) tt.onclick = ()=>{ THEME = THEME==='dark'?'light':'dark'; localStorage.setItem('ct_theme',THEME); applyTheme(); render(); };
  const lo = $('#logout-btn'); if(lo) lo.onclick = ()=>{ logout(); location.hash = '#/login'; };
  const ls = $('#lang-switch');
  if(ls) ls.addEventListener('change', ()=>{ LANG = ls.value; localStorage.setItem('ct_lang', LANG); document.documentElement.lang = LANG; render(); });
  initDropdowns();
  updateOffline();
}
function initDropdowns(root=document){
  $$('.dropdown', root).forEach(dd=>{
    const btn = $('[data-dd-btn]', dd), menu = $('.dropdown-menu', dd), hidden = $('input[type=hidden]', dd);
    if(!btn || !menu || !hidden) return;
    btn.addEventListener('click', (e)=>{ e.stopPropagation(); $$('.dropdown-menu').forEach(m=>{ if(m!==menu) m.hidden=true; }); menu.hidden = !menu.hidden; });
    $$('.dropdown-item', menu).forEach(item=>{
      item.addEventListener('click', ()=>{ hidden.value = item.dataset.value; $('span', btn).textContent = item.textContent; menu.hidden=true; hidden.dispatchEvent(new Event('change',{bubbles:true})); });
    });
  });
}

/* ---------- Pages (all data from API) ---------- */
let DATA = { clients:[], users:[], configs:[], quota:null, traffic:[] };
let clientFilter = { q:'', status:'', page:1, per:6 };
let accountFilter = { q:'', role:'', page:1, per:10 };

async function loadAll(){
  const [clients, users, configs, quota, traffic] = await Promise.all([
    api('GET','/api/clients/?per=100').catch(()=>({items:[]})),
    api('GET','/api/users/?per=100&group=creator').catch(()=>({items:[],groups:[]})),
    api('GET','/api/configs/').catch(()=>[]),
    api('GET','/api/quotas/me').catch(()=>null),
    api('GET','/api/stats/traffic').catch(()=>[]),
  ]);
  DATA.clients = clients.items || [];
  DATA.users = users;
  DATA.configs = Array.isArray(configs) ? configs : [];
  DATA.quota = quota;
  DATA.traffic = Array.isArray(traffic) ? traffic : [];
}

function pageDashboard(){
  const totalUsed = DATA.clients.reduce((a,c)=>a+(c.used_bytes||0),0);
  const expSoon = DATA.clients.filter(c=>{ const d=daysLeft(c.expires_at); return d!==null && d<=7 && d>=0; });
  return `<h1 style="margin:0 0 4px">${t('dashboard')}</h1>
  <p class="muted">${t('product')} — ${esc(ME?.username||'')} • ${roleLabel(ME?.role||'')}</p>
  <div class="grid cols4" style="margin-top:14px">
    <div class="card"><h3>${t('totalClients')}</h3><div class="big">${DATA.clients.length}</div><div class="muted">${t('active')}: ${DATA.clients.filter(c=>c.status==='active').length}</div></div>
    <div class="card"><h3>${t('accounts')}</h3><div class="big">${DATA.users.total ?? 0}</div><div class="muted">${t('groupedBy')}</div></div>
    <div class="card"><h3>${t('traffic')}</h3><div class="big">${fmtBytes(totalUsed)}</div><div class="muted">${t('used')} (total)</div></div>
    <div class="card" style="${expSoon.length?'border-color:var(--amber)':''}"><h3>${t('expiresSoon')}</h3><div class="big">${expSoon.length}</div><div class="muted">≤ 7 ${t('days')}</div></div>
  </div>
  <div class="card" style="margin-top:14px"><h3>${t('quotaDistribution')}</h3>
    ${DATA.quota && DATA.quota.allocated_bytes != null ? `
      <div style="display:flex;justify-content:space-between;font-size:13px"><span>${t('attributed')}</span><span>${fmtBytes(DATA.quota.allocated_bytes)}</span></div>
      <div class="bar" style="margin:8px 0"><span style="width:${Math.min(100,(DATA.quota.used_bytes||0)/(DATA.quota.allocated_bytes||1)*100)}%"></span></div>
      <div class="muted">${t('used')}: ${fmtBytes(DATA.quota.used_bytes)} • ${t('remaining')}: ${fmtBytes(DATA.quota.remaining_bytes)}</div>
      <p class="hint">${t('quotaExceeded')}</p>` : `<p class="muted">${t('unlimited')}</p>`}
  </div>`;
}

function pageClients(){
  let list = [...DATA.clients];
  const q = clientFilter.q.toLowerCase();
  if(q) list = list.filter(c => c.username.toLowerCase().includes(q) || (c.config||'').toLowerCase().includes(q) || (c.creator||'').toLowerCase().includes(q));
  if(clientFilter.status) list = list.filter(c=>c.status===clientFilter.status);
  list.sort((a,b)=> (a.expires_at||'9').localeCompare(b.expires_at||'9'));
  const totalPages = Math.max(1, Math.ceil(list.length / clientFilter.per));
  clientFilter.page = Math.min(clientFilter.page, totalPages);
  const pageItems = list.slice((clientFilter.page-1)*clientFilter.per, clientFilter.page*clientFilter.per);
  return `<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px">
    <h1 style="margin:0">${t('clients')}</h1><button class="btn primary" id="btn-create-client">+ ${t('create')}</button></div>
  <p class="muted">${t('hierarchy')}: ${esc(ME?.username||'')} • ${DATA.clients.length} ${t('totalClients')}</p>
  <div class="card" style="margin-top:12px">
    <div class="filters">
      <input class="input" id="f-q" placeholder="${t('search')} (username, config, creator)" value="${esc(clientFilter.q)}">
      <select class="input" id="f-status">
        <option value="">${t('status')}: ${t('all')}</option>
        <option value="active" ${clientFilter.status==='active'?'selected':''}>${t('active')}</option>
        <option value="suspended" ${clientFilter.status==='suspended'?'selected':''}>${t('suspended')}</option>
        <option value="expired" ${clientFilter.status==='expired'?'selected':''}>${t('expired')}</option>
      </select>
      <button class="btn" id="f-reset">${t('cancel')}</button>
    </div>
    <div class="grid cols2" style="margin-top:10px">
    ${pageItems.map(c=>{
      const d = daysLeft(c.expires_at); const warn = d!==null && d<=7 && d>=0;
      const pct = c.quota_bytes ? Math.min(100, (c.used_bytes||0)/c.quota_bytes*100) : 0;
      return `<div class="card client-card">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <strong>${esc(c.username)}</strong>${statusBadge(c.status)}
        </div>
        <div class="muted" style="margin-top:6px;font-size:13px">${esc(c.config)} • ${t('parent')}: ${esc(c.creator||'—')}</div>
        <dl class="kv" style="margin-top:8px">
          <dt>${t('quota')}</dt><dd>${fmtBytes(c.quota_bytes)}</dd>
          <dt>${t('used')}</dt><dd>${fmtBytes(c.used_bytes)}</dd>
          <dt>${t('remaining')}</dt><dd>${fmtBytes(c.remaining_bytes)}</dd>
          <dt>${t('expiry')}</dt><dd>${fmtDate(c.expires_at)} ${warn?`<span class="badge amber">⚠ ${d}j</span>`:''}</dd>
        </dl>
        <div class="bar" style="margin-top:8px"><span style="width:${pct}%"></span></div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:10px">
          <button class="btn" data-view="${c.id}">${t('info')}</button>
          <button class="btn" data-creds="${c.id}">${t('viewCredentials')}</button>
          <button class="btn ${c.status==='active'?'warning':'success'}" data-toggle="${c.id}">${c.status==='active'?t('suspend'):t('reactivate')}</button>
          <button class="btn" data-quota="${c.id}">${t('addQuota')}</button>
          <button class="btn" data-renewc="${c.id}">${t('renew')}</button>
          <button class="btn danger" data-del="${c.id}">${t('delete')}</button>
        </div>
      </div>`;
    }).join('') || `<p class="muted">${t('noResults')}</p>`}
    </div>
    <div class="pagination"><button class="btn" id="pg-prev" ${clientFilter.page<=1?'disabled':''}>‹</button>
      <span class="muted">${clientFilter.page} / ${totalPages} (${list.length})</span>
      <button class="btn" id="pg-next" ${clientFilter.page>=totalPages?'disabled':''}>›</button></div>
  </div>`;
}

function pageAccounts(){
  // "Accès et comptes": quota distribution per account, grouped by creator (real backend data)
  const groups = DATA.users.groups || [];
  let html = `<h1 style="margin:0">${t('accounts')}</h1>
    <p class="muted">${t('groupedBy')} • ${t('quotaDistribution')} (${t('attributed')} / ${t('distClients')} / ${t('distSubs')} / ${t('avail')})</p>`;
  const q = accountFilter.q.toLowerCase();
  html += `<div class="card" style="margin-top:12px"><div class="filters">
    <input class="input" id="af-q" placeholder="${t('search')}" value="${esc(accountFilter.q)}">
    <button class="btn" id="af-reset">${t('cancel')}</button></div>`;
  for(const g of groups){
    const members = g.members.filter(m=>!q || m.username.toLowerCase().includes(q));
    if(!members.length) continue;
    html += `<h3 style="margin:14px 0 6px;color:var(--accent)">${esc(g.label)}</h3>
    <div class="grid cols2">${members.map(u=>{
      const unlim = u.attributed_bytes == null;
      return `<div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <strong>${esc(u.username)}</strong>${statusBadge(u.status)}
        </div>
        <div class="muted" style="font-size:13px;margin-top:4px">${roleLabel(u.role)} ${u.can_create_sub?'• ✓ '+t('canCreateSub'):''}</div>
        <dl class="kv" style="margin-top:8px">
          <dt>${t('attributed')}</dt><dd>${unlim?t('unlimited'):fmtBytes(u.attributed_bytes)}</dd>
          <dt>${t('distClients')}</dt><dd>${fmtBytes(u.distributed_clients_bytes)} (${u.client_count} ${t('clientCount')})</dd>
          <dt>${t('distSubs')}</dt><dd>${fmtBytes(u.distributed_subs_bytes)} (${u.child_count} ${t('createdCount')})</dd>
          <dt>${t('avail')}</dt><dd><strong>${unlim?t('unlimited'):fmtBytes(u.remaining_bytes)}</strong></dd>
          <dt>${t('expiry')}</dt><dd>${fmtDate(u.expires_at)} ${u.expired?statusBadge('expired'):''}</dd>
        </dl>
        <div class="bar" style="margin-top:6px"><span style="width:${unlim?100:Math.min(100,((u.distributed_clients_bytes||0)+(u.distributed_subs_bytes||0))/(u.attributed_bytes||1)*100)}%"></span></div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:10px">
          <button class="btn" data-editu="${u.id}">${t('editUser')}</button>
          ${ME?.role==='super_admin'?`<button class="btn warning" data-resetu="${u.id}">${t('resetPass')}</button>`:''}
        </div>
      </div>`;
    }).join('')}</div>`;
  }
  html += `</div>`;
  return html;
}

function pageConfigs(){
  const superView = ME?.role === 'super_admin';
  return `<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px">
    <h1 style="margin:0">${t('configs')}</h1>${superView?`<button class="btn primary" id="btn-create-config">+ ${t('create')}</button>`:''}</div>
  <p class="muted">${superView ? '' : t('confidential')}</p>
  <div class="config-grid" style="margin-top:12px">
  ${DATA.configs.map(c=>`<div class="config-card">
    <h3>${esc(c.name)}</h3>
    ${superView ? `<dl class="kv"><dt>${t('protocol')}</dt><dd>${esc(c.protocol)}</dd><dt>${t('path')}</dt><dd>${esc(c.path||'—')}</dd><dt>${t('ports')}</dt><dd>${esc(c.ports||'—')}</dd><dt>${t('type')}</dt><dd>${esc(c.kind||'local')}</dd></dl>` : `<p class="muted">${t('confidential')}</p>`}
  </div>`).join('') || `<p class="muted">${t('noResults')}</p>`}
  </div>`;
}

function pageQuotas(){
  const q = DATA.quota;
  return `<h1 style="margin:0">${t('quotas')}</h1>
  <p class="muted">${t('quotaDistribution')} — octets entiers, allocations atomiques côté serveur</p>
  ${q && q.allocated_bytes != null ? `<div class="card" style="margin-top:12px;border-color:var(--accent)">
    <h3>${t('quota')} — ${esc(ME?.username||'')}</h3>
    <div class="big">${fmtBytes(q.remaining_bytes)} <span class="muted" style="font-size:14px">/ ${fmtBytes(q.allocated_bytes)}</span></div>
    <div class="bar"><span style="width:${Math.min(100,(q.used_bytes||0)/(q.allocated_bytes||1)*100)}%"></span></div>
    <p class="muted" style="margin-top:8px">${t('used')}: ${fmtBytes(q.used_bytes)} • ${t('remaining')}: ${fmtBytes(q.remaining_bytes)}</p>
    <p class="hint">${t('quotaExceeded')}</p>
  </div>` : `<div class="card" style="margin-top:12px"><p class="muted">${t('unlimited')}</p></div>`}
  <div class="grid cols2" style="margin-top:12px">${DATA.clients.map(c=>`
    <div class="card"><div style="display:flex;justify-content:space-between"><strong>${esc(c.username)}</strong><span class="muted">${fmtBytes(c.used_bytes)} / ${fmtBytes(c.quota_bytes)}</span></div>
    <div class="bar" style="margin:10px 0"><span style="width:${c.quota_bytes?Math.min(100,(c.used_bytes||0)/c.quota_bytes*100):0}%"></span></div>
    <div class="muted">${t('remaining')}: ${fmtBytes(c.remaining_bytes)} • ${t('status')}: ${t(c.status)}</div></div>`).join('') || `<p class="muted">${t('noResults')}</p>`}</div>`;
}

function pageStats(){
  return `<h1 style="margin:0">${t('stats')}</h1><p class="muted">${t('trafficByClient')||'Traffic by client'} — données réelles du backend</p>
  <div class="card" style="margin-top:12px"><h3>${t('traffic')}</h3>
  ${DATA.traffic.map(x=>`<div style="margin-bottom:12px"><div style="display:flex;justify-content:space-between;font-size:13px"><span>${esc(x.username)}</span><span>${fmtBytes((x.used_gb||0)*1024**3)} / ${fmtBytes((x.quota_gb||0)*1024**3)}</span></div>
  <div class="bar" style="margin-top:6px"><span style="width:${x.quota_gb?Math.min(100,x.used_gb/x.quota_gb*100):0}%"></span></div></div>`).join('') || `<p class="muted">${t('noResults')}</p>`}
  </div>`;
}

function pageSettings(){
  return `<h1 style="margin:0">${t('settings')}</h1>
  <div class="grid cols2" style="margin-top:12px">
    <div class="card"><h3>${t('profile')}</h3><dl class="kv">
      <dt>${t('username')}</dt><dd>${esc(ME?.username||'')}</dd>
      <dt>${t('role')}</dt><dd>${roleLabel(ME?.role||'')}</dd>
      <dt>Panel ID</dt><dd class="muted">hash (jamais en clair)</dd>
      <dt>VPN ID</dt><dd class="muted">${t('credentialsNote')}</dd></dl></div>
    <div class="card"><h3>${t('language')} / ${t('theme')}</h3>
      <div class="field"><label>${t('language')}</label>
        <select class="input" id="set-lang"><option value="en" ${LANG==='en'?'selected':''}>EN — English</option><option value="fr" ${LANG==='fr'?'selected':''}>FR — Français</option></select></div>
      <div class="field"><label>${t('theme')}</label>
        <select class="input" id="set-theme"><option value="dark" ${THEME==='dark'?'selected':''}>${t('dark')}</option><option value="light" ${THEME==='light'?'selected':''}>${t('light')}</option></select></div>
      <button class="btn primary" id="btn-save-settings">${t('save')}</button>
      <p class="hint">${t('antiBrute')}</p></div>
    <div class="card"><h3>${t('security')}</h3><p class="muted">${t('session')}: 60:00 • ${t('antiBrute')}</p>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button class="btn" id="sim-404">404</button><button class="btn" id="sim-500">500</button>
        <button class="btn" id="sim-maint">MAINT</button><button class="btn" id="sim-expiry">401</button></div></div>
  </div>`;
}

function pageLogin(){
  return `<div class="login-wrap"><div class="login-card">
    <h1>${t('product')}</h1><p class="muted">${t('welcome')} — ${t('loginHint')}</p>
    <div class="field"><label>${t('username')}</label><input class="input" id="login-user" placeholder="user@example" autocomplete="username"><div class="error-text" id="err-user"></div></div>
    <div class="field"><label>${t('password')}</label><input class="input" id="login-pass" type="password" placeholder="••••••" autocomplete="current-password"><div class="error-text" id="err-pass"></div></div>
    <button class="btn primary" id="btn-login" style="width:100%">${t('login')}</button>
    <p class="muted" style="text-align:center;margin-top:14px;font-size:12px">🜲 PPS TECH 🜲</p>
  </div></div>`;
}
function pageError(kind){
  const map = { '404':[t('notFound'),'404'], '500':[t('serverError'),'500'], 'maintenance':[t('maintenance'),'MAINTENANCE'], 'session-expired':[t('sessionExpired'),'401'] };
  const [title, code] = map[kind] || map['404'];
  return `<div class="card" style="text-align:center;padding:40px 20px"><h1 style="font-size:48px;margin:0">${code}</h1><h2>${title}</h2>
  <p class="muted">${t('product')}</p><a class="btn primary" href="#/dashboard">${t('backToDashboard')}</a></div>`;
}

/* ---------- Render ---------- */
let firstLoad = true;
async function render(){
  updateOffline();
  const route = currentRoute();
  document.documentElement.lang = LANG;
  if(route==='login'){ $('#app').innerHTML = pageLogin(); bindLogin(); return; }
  if(!TOKEN){ location.hash = '#/login'; return; }
  if(route==='404'||route==='500'||route==='maintenance'||route==='session-expired'){
    $('#app').innerHTML = layout(pageError(route)); bindLayout(); return;
  }
  // Loading state
  $('#app').innerHTML = layout(loadingHTML()); bindLayout();
  try{
    if(firstLoad || !DATA._loaded){ await loadAll(); DATA._loaded = true; firstLoad = false; }
  }catch(e){ /* keep cached data */ }
  const pages = { dashboard:pageDashboard, clients:pageClients, accounts:pageAccounts, configs:pageConfigs, quotas:pageQuotas, stats:pageStats, settings:pageSettings };
  const fn = pages[route] || pageDashboard;
  $('#app').innerHTML = layout(fn());
  bindLayout(); bindPage(route);
}
async function refresh(){ await loadAll().catch(()=>{}); render(); }

function bindLogin(){
  $('#btn-login').onclick = async ()=>{
    const u = $('#login-user').value.trim(), p = $('#login-pass').value;
    $('#err-user').textContent = u.includes('@') ? '' : t('mustContainAt');
    $('#err-pass').textContent = p.length >= 6 ? '' : t('min6');
    if(!u.includes('@') || p.length < 6) return;
    const btn = $('#btn-login'); btn.disabled = true; btn.textContent = t('loading');
    try{
      const r = await api('POST','/api/auth/login',{ username:u, password:p });
      TOKEN = r.access_token; localStorage.setItem('ct_token', TOKEN);
      ME = { username:r.username, role:r.role };
      DATA._loaded = false;
      toast(t('saved')); location.hash = '#/dashboard';
    }catch(e){
      toast(e.message || 'Error', 'error');
      $('#err-pass').textContent = e.message || 'Error';
    }finally{ btn.disabled = false; btn.textContent = t('login'); }
  };
  $('#login-pass').addEventListener('keydown', (e)=>{ if(e.key==='Enter') $('#btn-login').click(); });
}

function bindPage(route){
  if(route==='clients'){
    const bc = $('#btn-create-client'); if(bc) bc.onclick = openCreateClient;
    $$('[data-view]').forEach(b=> b.onclick = ()=> openViewClient(b.dataset.view));
    $$('[data-creds]').forEach(b=> b.onclick = ()=> openCredentials(b.dataset.creds));
    $$('[data-toggle]').forEach(b=> b.onclick = async ()=>{
      const c = DATA.clients.find(x=>x.id===b.dataset.toggle);
      const action = c.status==='active' ? 'suspend' : 'resume';
      try{ await api('POST',`/api/clients/${c.id}/${action}`); toast(t('saved')); await refresh(); }
      catch(e){ toast(e.message,'error'); }
    });
    $$('[data-del]').forEach(b=> b.onclick = ()=> confirmModal(t('delete'), t('confirmDelete'), async ()=>{
      try{ await api('DELETE',`/api/clients/${b.dataset.del}`); toast(t('deleted')); await refresh(); }
      catch(e){ toast(e.message,'error'); }
    }));
    $$('[data-quota]').forEach(b=> b.onclick = ()=> openQuotaEdit(b.dataset.quota));
    $$('[data-renewc]').forEach(b=> b.onclick = ()=> openRenew(b.dataset.renewc));
    const fq = $('#f-q'); if(fq) fq.addEventListener('input', ()=>{ clientFilter.q=fq.value; clientFilter.page=1; clearTimeout(fq._t); fq._t=setTimeout(render,300); });
    const fs = $('#f-status'); if(fs) fs.onchange=()=>{ clientFilter.status=fs.value; clientFilter.page=1; render(); };
    const fr = $('#f-reset'); if(fr) fr.onclick=()=>{ clientFilter={q:'',status:'',page:1,per:6}; render(); };
    const pp=$('#pg-prev'); if(pp) pp.onclick=()=>{ clientFilter.page--; render(); };
    const pn=$('#pg-next'); if(pn) pn.onclick=()=>{ clientFilter.page++; render(); };
  }
  if(route==='accounts'){
    const aq = $('#af-q'); if(aq) aq.addEventListener('input', ()=>{ accountFilter.q=aq.value; clearTimeout(aq._t); aq._t=setTimeout(render,300); });
    const ar = $('#af-reset'); if(ar) ar.onclick=()=>{ accountFilter.q=''; render(); };
    $$('[data-editu]').forEach(b=> b.onclick = ()=> openEditUser(b.dataset.editu));
    $$('[data-resetu]').forEach(b=> b.onclick = ()=> confirmModal(t('resetPass'), t('confirmDelete'), async ()=>{
      try{ const r = await api('POST',`/api/users/${b.dataset.resetu}/reset-password`,{});
        openModal(t('resetPass'), `<p>${t('saved')}</p><div class="input" style="word-break:break-all">${esc(r.temporary_password)}</div><p class="hint">${t('credentialsNote')}</p>`);
      }catch(e){ toast(e.message,'error'); }
    }));
  }
  if(route==='configs'){
    const b = $('#btn-create-config'); if(b) b.onclick = openCreateConfig;
  }
  if(route==='settings'){
    $('#btn-save-settings').onclick = ()=>{
      LANG = $('#set-lang').value; THEME = $('#set-theme').value;
      localStorage.setItem('ct_lang',LANG); localStorage.setItem('ct_theme',THEME);
      applyTheme(); toast(t('saveSettings')); render();
    };
    $('#sim-expiry').onclick = ()=>{ logout(); location.hash='#/session-expired'; };
    $('#sim-404').onclick = ()=> location.hash='#/404';
    $('#sim-500').onclick = ()=> location.hash='#/500';
    $('#sim-maint').onclick = ()=> location.hash='#/maintenance';
  }
}

/* ---------- Modals (real API calls) ---------- */
function openCreateClient(){
  if(!DATA.configs.length){ toast(t('confidential'),'error'); return; }
  const opts = DATA.configs.map(c=>({value:c.id, label:c.name}));
  openModal(t('createClient'), `
    <div class="field"><label>${t('username')}</label><input class="input" id="nc-user" placeholder="client@example"><div class="error-text" id="nc-err"></div><div class="hint">${t('mustContainAt')}</div></div>
    <div class="field"><label>${t('selectConfig')}</label><select class="input" id="nc-config">${opts.map(o=>`<option value="${esc(o.value)}">${esc(o.label)}</option>`).join('')}</select></div>
    <div class="field"><label>${t('quota')} (GB)</label><input class="input" id="nc-quota" type="number" value="50" min="1"></div>
    <div class="field"><label>${t('duration')} (${t('days')})</label><input class="input" id="nc-days" type="number" value="30" min="1" max="30"></div>
    <p class="hint">${ME?.role==='super_admin'? t('unlimited') : t('max30')}</p>`,
    `<button class="btn" id="nc-cancel">${t('cancel')}</button><button class="btn primary" id="nc-save">${t('create')}</button>`);
  $('#nc-cancel').onclick = closeModal;
  $('#nc-save').onclick = async ()=>{
    const username = $('#nc-user').value.trim();
    if(!username.includes('@')){ $('#nc-err').textContent = t('mustContainAt'); return; }
    const btn = $('#nc-save'); btn.disabled = true; btn.textContent = t('loading');
    try{
      await api('POST','/api/clients/',{
        username, config_id: $('#nc-config').value,
        days: parseInt($('#nc-days').value,10)||30,
        quota_gb: parseInt($('#nc-quota').value,10)||50,
      });
      toast(t('saved')); closeModal(); await refresh();
    }catch(e){ toast(e.message,'error'); btn.disabled=false; btn.textContent=t('create'); }
  };
}
function openQuotaEdit(id){
  const c = DATA.clients.find(x=>x.id===id);
  openModal(`${t('addQuota')} — ${c.username}`, `
    <p class="muted">${t('quota')}: ${fmtBytes(c.quota_bytes)} • ${t('used')}: ${fmtBytes(c.used_bytes)} • ${t('remaining')}: ${fmtBytes(c.remaining_bytes)}</p>
    <div class="field"><label>${t('quota')} (GB)</label><input class="input" id="qe-val" type="number" min="0" value="${Math.round((c.quota_bytes||0)/1024**3)}"></div>`,
    `<button class="btn" id="qe-cancel">${t('cancel')}</button><button class="btn primary" id="qe-save">${t('save')}</button>`);
  $('#qe-cancel').onclick = closeModal;
  $('#qe-save').onclick = async ()=>{
    try{
      await api('PATCH',`/api/clients/${id}/quota`,{ quota_gb: parseInt($('#qe-val').value,10)||0 });
      toast(t('saved')); closeModal(); await refresh();
    }catch(e){ toast(e.message,'error'); }
  };
}
function openRenew(id){
  const c = DATA.clients.find(x=>x.id===id);
  const d = daysLeft(c.expires_at);
  const canRenew = ME?.role==='super_admin' || d===null || d<=7;
  openModal(`${t('renew')} — ${c.username}`, `
    <dl class="kv"><dt>${t('expiry')}</dt><dd>${fmtDate(c.expires_at)}</dd><dt>${t('daysLeft')}</dt><dd>${d??'—'}</dd></dl>
    <div class="field"><label>${t('duration')} (${t('days')})</label><input class="input" id="rn-days" type="number" value="30" min="1" max="30"></div>
    ${canRenew?'':`<p class="hint">${t('renewalLocked')}</p>`}`,
    `<button class="btn" id="rn-cancel">${t('cancel')}</button><button class="btn primary" id="rn-save" ${canRenew?'':'disabled'}>${t('renew')}</button>`);
  $('#rn-cancel').onclick = closeModal;
  $('#rn-save').onclick = async ()=>{
    const days = parseInt($('#rn-days').value,10)||30;
    if(days>30 && ME?.role!=='super_admin'){ toast(t('max30'),'error'); return; }
    try{
      await api('POST',`/api/clients/${id}/renew?days=${days}`);
      toast(t('renewed')); closeModal(); await refresh();
    }catch(e){ toast(e.message,'error'); }
  };
}
async function openViewClient(id){
  try{
    const c = await api('GET',`/api/clients/${id}`);
    const pct = c.quota_bytes ? Math.min(100,(c.used_bytes||0)/c.quota_bytes*100) : 0;
    openModal(c.username, `
      <div class="detail-grid">
        <div class="card"><h3>${t('profile')}</h3><dl class="kv">
          <dt>${t('username')}</dt><dd>${esc(c.username)}</dd>
          <dt>${t('status')}</dt><dd>${statusBadge(c.status)}</dd>
          <dt>${t('configName')}</dt><dd>${esc(c.config)}</dd>
          <dt>${t('expiry')}</dt><dd>${fmtDate(c.expires_at)} (${daysLeft(c.expires_at)??'—'} ${t('days')})</dd></dl></div>
        <div class="card"><h3>${t('quota')}</h3><div class="big">${fmtBytes(c.used_bytes)} / ${fmtBytes(c.quota_bytes)}</div>
          <div class="bar"><span style="width:${pct}%"></span></div>
          <p class="muted">${t('remaining')}: ${fmtBytes(c.remaining_bytes)}</p></div>
      </div>`,
      `<button class="btn" id="vc-close">${t('cancel')}</button>`);
    $('#vc-close').onclick = closeModal;
  }catch(e){ toast(e.message,'error'); }
}
async function openCredentials(id){
  try{
    const r = await api('GET',`/api/clients/${id}/credentials`);
    const rows = Object.entries(r.credentials||{}).map(([k,v])=>`<dt>${esc(k)}</dt><dd style="word-break:break-all">${esc(typeof v==='object'?JSON.stringify(v):String(v??'—'))}</dd>`).join('');
    openModal(`${t('viewCredentials')} — ${r.username}`, `
      <dl class="kv">${rows}</dl>
      <p class="hint">🔒 ${t('credentialsNote')}</p>`,
      `<button class="btn" id="cr-close">${t('cancel')}</button>`);
    $('#cr-close').onclick = closeModal;
  }catch(e){ toast(e.message,'error'); }
}
function openEditUser(id){
  const u = (DATA.users.items||[]).find(x=>x.id===id) || (DATA.users.groups||[]).flatMap(g=>g.members).find(x=>x.id===id);
  if(!u) return;
  const superView = ME?.role==='super_admin';
  openModal(`${t('editUser')} — ${u.username}`, `
    <dl class="kv"><dt>${t('role')}</dt><dd>${roleLabel(u.role)}</dd><dt>${t('status')}</dt><dd>${statusBadge(u.status)}</dd>
    <dt>${t('attributed')}</dt><dd>${u.attributed_bytes==null?t('unlimited'):fmtBytes(u.attributed_bytes)}</dd>
    <dt>${t('avail')}</dt><dd>${u.remaining_bytes==null?t('unlimited'):fmtBytes(u.remaining_bytes)}</dd>
    <dt>${t('distClients')}</dt><dd>${fmtBytes(u.distributed_clients_bytes)} (${u.client_count})</dd>
    <dt>${t('distSubs')}</dt><dd>${fmtBytes(u.distributed_subs_bytes)} (${u.child_count})</dd></dl>
    ${superView?`
    <div class="field"><label>${t('transformRole')}</label><select class="input" id="eu-role">
      <option value="admin" ${u.role==='admin'?'selected':''}>${t('admin')}</option>
      <option value="reseller" ${u.role==='reseller'?'selected':''}>${t('reseller')}</option>
      <option value="sub_reseller" ${u.role==='sub_reseller'?'selected':''}>${t('subReseller')}</option>
      <option value="client" ${u.role==='client'?'selected':''}>${t('client')}</option></select></div>
    <div class="field"><label>${t('quota')} (GB)</label><input class="input" id="eu-quota" type="number" value="${u.attributed_bytes!=null?Math.round(u.attributed_bytes/1024**3):''}"></div>
    <div class="field"><label>${t('expiry')} (YYYY-MM-DD)</label><input class="input" id="eu-expiry" value="${(u.expires_at||'').slice(0,10)}"></div>
    <label style="display:flex;gap:8px;align-items:center;font-size:14px"><input type="checkbox" id="eu-sub" ${u.can_create_sub?'checked':''}> ${t('canCreateSub')} (${t('grantedBySuper')})</label>`:''}
    <div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap">
      <button class="btn ${u.status==='active'?'warning':'success'}" id="eu-toggle">${u.status==='active'?t('suspendUser'):t('reactivateUser')}</button>
    </div>`,
    `<button class="btn" id="eu-close">${t('cancel')}</button><button class="btn primary" id="eu-save">${t('save')}</button>`);
  $('#eu-close').onclick = closeModal;
  $('#eu-toggle').onclick = async ()=>{
    const st = u.status==='active' ? 'suspended' : 'active';
    try{ await api('PATCH',`/api/users/${id}`,{ status:st }); toast(t('saved')); closeModal(); await refresh(); }
    catch(e){ toast(e.message,'error'); }
  };
  $('#eu-save').onclick = async ()=>{
    if(!superView){ closeModal(); return; }
    const body = {
      role: $('#eu-role').value,
      quota_gb: $('#eu-quota').value===''? null : parseInt($('#eu-quota').value,10),
      expiry: $('#eu-expiry').value || null,
      can_create_sub: $('#eu-sub').checked,
    };
    try{ await api('PATCH',`/api/users/${id}`,body); toast(t('saved')); closeModal(); await refresh(); }
    catch(e){ toast(e.message,'error'); }
  };
}
function openCreateConfig(){
  openModal(t('create'), `
    <div class="field"><label>${t('configName')}</label><input class="input" id="cc-name" placeholder="ORANGE PREMIUM"></div>
    <div class="field"><label>${t('protocol')}</label><select class="input" id="cc-proto">
      ${['VLESS','VMess','Trojan','SOCKS','Shadowsocks','SSH','Hysteria','Hysteria2','TUIC','WireGuard','AnyTLS','ShadowTLS','Naive','Mieru','OpenVPN','UDP-Custom','SlowDNS','ZiVPN'].map(p=>`<option>${p}</option>`).join('')}</select></div>
    <div class="field"><label>Transport</label><select class="input" id="cc-transport">
      ${['raw','ws','grpc','xhttp','httpupgrade','mkcp','quic','tcp','udp'].map(p=>`<option>${p}</option>`).join('')}</select></div>
    <div class="field"><label>${t('path')} (ws/grpc/xhttp)</label><input class="input" id="cc-path" placeholder="/ws"></div>
    <div class="field"><label>${t('ports')}</label><input class="input" id="cc-ports" placeholder="443,80"></div>`,
    `<button class="btn" id="cc-cancel">${t('cancel')}</button><button class="btn primary" id="cc-save">${t('create')}</button>`);
  $('#cc-cancel').onclick = closeModal;
  $('#cc-save').onclick = async ()=>{
    try{
      await api('POST','/api/configs/',{
        name: $('#cc-name').value.trim(), protocol: $('#cc-proto').value,
        transport: $('#cc-transport').value, path: $('#cc-path').value.trim()||null,
        ports: $('#cc-ports').value.trim(), engine:'', kind:'local',
      });
      toast(t('saved')); closeModal(); await refresh();
    }catch(e){ toast(e.message,'error'); }
  };
}

/* ---------- Boot ---------- */
if(!location.hash) location.hash = TOKEN ? '#/dashboard' : '#/login';
render();
