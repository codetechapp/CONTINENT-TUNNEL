/* CONTINENT TUNNEL — Prototype Panel (interactive, mock data)
   Purpose: validate design, i18n EN/FR, themes, hierarchy, renewal rules,
   config confidentiality BEFORE backend integration. No real API calls. */

const $ = (s, r=document) => r.querySelector(s);
const $$ = (s, r=document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

/* ---------- i18n ---------- */
const STR = {
  en: {
    product: 'CONTINENT TUNNEL', dashboard:'Dashboard', clients:'Clients', admins:'Administrators', resellers:'Resellers',
    configs:'Configurations', quotas:'Quotas', stats:'Statistics', settings:'Settings', login:'Sign in', logout:'Sign out',
    search:'Search…', create:'Create', edit:'Edit', delete:'Delete', cancel:'Cancel', save:'Save', confirm:'Confirm',
    renew:'Renew', suspend:'Suspend', reactivate:'Reactivate', assign:'Assign', unassign:'Unassign', lock:'Lock', unlock:'Unlock',
    username:'Username', password:'Password', role:'Role', status:'Status', expiry:'Expiry', created:'Created',
    daysLeft:'Days left', quota:'Quota', used:'Used', remaining:'Remaining', actions:'Actions',
    superAdmin:'Super Administrator', admin:'Administrator', reseller:'Reseller', subReseller:'Sub-reseller', client:'Client',
    active:'Active', suspended:'Suspended', expired:'Expired',
    renewalAvailable:'Renewal available', renewalLocked:'Renewal available in ≤ 7 days',
    max30:'Max 30 days per renewal', unlimited:'Unlimited (super admin)',
    configName:'Configuration name', protocol:'Protocol', path:'PATH', ports:'Ports', type:'Type', local:'Local', external:'External',
    confidential:'Confidential — protocol hidden for this role',
    welcome:'Welcome back', loginHint:'Use any username containing @ and a password of 6+ characters (prototype).',
    demoAccounts:'Demo accounts (click to fill):',
    session:'Session', offline:'You are offline. Drafts are preserved. No data will be lost.',
    maintenance:'Maintenance mode', notFound:'Page not found', serverError:'Server error', sessionExpired:'Session expired',
    backToDashboard:'Back to dashboard', language:'Language', theme:'Theme', dark:'Dark', light:'Light',
    profile:'Profile', security:'Security', saveSettings:'Settings saved',
    createClient:'Create client', createAdmin:'Create administrator', createReseller:'Create reseller',
    selectConfig:'Select a configuration (name only)', duration:'Duration', days:'days',
    mustContainAt:'Username must contain @ (e.g. client@example)', min6:'Password must be at least 6 characters',
    unique:'Username already exists', required:'This field is required',
    confirmDelete:'Are you sure you want to delete this item? This action cannot be undone.',
    deleted:'Deleted successfully', saved:'Saved successfully', renewed:'Renewed successfully',
    onlyCreatorCanRenew:'Only the creator (or super admin) can renew this account',
    adminCanOnlyCreateResellers:'Administrators can only create resellers. They cannot create administrators.',
    resellerCannotCreateByDefault:'Resellers cannot create resellers by default. Only the super admin can grant this permission.',
    canCreateSub:'Can create sub-resellers', grantedBySuper:'Granted by super admin only',
    hierarchy:'Hierarchy', parent:'Parent', branch:'Branch',
    totalClients:'Total clients', totalResellers:'Resellers', trafficToday:'Traffic today', activeSessions:'Active sessions',
    recentActivity:'Recent activity', viewAll:'View all', simulateExpiry:'Simulate session expiry', simulate404:'Show 404', simulate500:'Show 500', simulateMaintenance:'Show maintenance',
    trafficByClient:'Traffic by client', quotaOverview:'Quota overview', configAssigned:'Assigned configurations',
    lockedByPassword:'Locked by password', removePassword:'Remove password after unlock',
    assignPreview:'Preview: {n} account(s) will be affected', migrate:'Migrate client to another configuration',
    readOnlyLink:'Read-only client link', generateLink:'Generate link', revokeLink:'Revoke link',
    notifications:'Notifications', history:'History', personalSettings:'Personal settings',
    antiBrute:'Anti brute-force: progressive delay, daily reset (Africa/Douala)',
    online:'Online', offlineShort:'Offline',
  },
  fr: {
    product: 'CONTINENT TUNNEL', dashboard:'Tableau de bord', clients:'Clients', admins:'Administrateurs', resellers:'Revendeurs',
    configs:'Configurations', quotas:'Quotas', stats:'Statistiques', settings:'Paramètres', login:'Se connecter', logout:'Se déconnecter',
    search:'Rechercher…', create:'Créer', edit:'Modifier', delete:'Supprimer', cancel:'Annuler', save:'Enregistrer', confirm:'Confirmer',
    renew:'Renouveler', suspend:'Suspendre', reactivate:'Réactiver', assign:'Assigner', unassign:'Retirer', lock:'Verrouiller', unlock:'Déverrouiller',
    username:"Nom d'utilisateur", password:'Mot de passe', role:'Rôle', status:'Statut', expiry:'Expiration', created:'Créé',
    daysLeft:'Jours restants', quota:'Quota', used:'Utilisé', remaining:'Restant', actions:'Actions',
    superAdmin:'Super-administrateur', admin:'Administrateur', reseller:'Revendeur', subReseller:'Sous-revendeur', client:'Client',
    active:'Actif', suspended:'Suspendu', expired:'Expiré',
    renewalAvailable:'Renouvellement disponible', renewalLocked:'Renouvellement disponible à ≤ 7 jours',
    max30:'Max 30 jours par renouvellement', unlimited:'Illimité (super admin)',
    configName:'Nom de la configuration', protocol:'Protocole', path:'PATH', ports:'Ports', type:'Type', local:'Locale', external:'Externe',
    confidential:'Confidentiel — protocole masqué pour ce rôle',
    welcome:'Bon retour', loginHint:'Utilisez un nom contenant @ et un mot de passe de 6+ caractères (prototype).',
    demoAccounts:'Comptes de démo (cliquez pour remplir) :',
    session:'Session', offline:'Vous êtes hors ligne. Les brouillons sont conservés. Aucune donnée ne sera perdue.',
    maintenance:'Mode maintenance', notFound:'Page introuvable', serverError:'Erreur serveur', sessionExpired:'Session expirée',
    backToDashboard:'Retour au tableau de bord', language:'Langue', theme:'Thème', dark:'Sombre', light:'Clair',
    profile:'Profil', security:'Sécurité', saveSettings:'Paramètres enregistrés',
    createClient:'Créer un client', createAdmin:'Créer un administrateur', createReseller:'Créer un revendeur',
    selectConfig:'Sélectionnez une configuration (nom uniquement)', duration:'Durée', days:'jours',
    mustContainAt:"Le nom doit contenir @ (ex. client@exemple)", min6:'Le mot de passe doit comporter au moins 6 caractères',
    unique:"Ce nom d'utilisateur existe déjà", required:'Ce champ est obligatoire',
    confirmDelete:'Voulez-vous vraiment supprimer cet élément ? Cette action est irréversible.',
    deleted:'Supprimé avec succès', saved:'Enregistré avec succès', renewed:'Renouvelé avec succès',
    onlyCreatorCanRenew:'Seul le créateur (ou super admin) peut renouveler ce compte',
    adminCanOnlyCreateResellers:'Les administrateurs ne peuvent créer que des revendeurs. Ils ne peuvent pas créer d’administrateurs.',
    resellerCannotCreateByDefault:'Les revendeurs ne peuvent pas créer de revendeurs par défaut. Seul le super admin peut accorder cette permission.',
    canCreateSub:'Peut créer des sous-revendeurs', grantedBySuper:'Accordé par le super admin uniquement',
    hierarchy:'Hiérarchie', parent:'Parent', branch:'Branche',
    totalClients:'Total clients', totalResellers:'Revendeurs', trafficToday:'Trafic aujourd’hui', activeSessions:'Sessions actives',
    recentActivity:'Activité récente', viewAll:'Tout voir', simulateExpiry:'Simuler expiration session', simulate404:'Afficher 404', simulate500:'Afficher 500', simulateMaintenance:'Afficher maintenance',
    trafficByClient:'Trafic par client', quotaOverview:'Aperçu des quotas', configAssigned:'Configurations assignées',
    lockedByPassword:'Verrouillé par mot de passe', removePassword:'Retirer le mot de passe après déverrouillage',
    assignPreview:'Aperçu : {n} compte(s) seront concernés', migrate:'Migrer le client vers une autre configuration',
    readOnlyLink:'Lien client en lecture seule', generateLink:'Générer le lien', revokeLink:'Révoquer le lien',
    notifications:'Notifications', history:'Historique', personalSettings:'Paramètres personnels',
    antiBrute:'Anti force brute : délai progressif, reset quotidien (Africa/Douala)',
    online:'En ligne', offlineShort:'Hors ligne',
  }
};
let LANG = localStorage.getItem('ct_lang') || 'en';
const t = (k) => (STR[LANG] && STR[LANG][k]) || STR.en[k] || k;

/* ---------- Theme ---------- */
let THEME = localStorage.getItem('ct_theme') || 'dark';
function applyTheme(){ document.body.classList.toggle('light', THEME==='light'); }
applyTheme();

/* ---------- Mock data ---------- */
const now = new Date();
const iso = (d) => d.toISOString().slice(0,10);
const addDays = (d,n) => { const x=new Date(d); x.setDate(x.getDate()+n); return x; };

let users = [
  { id:'u1', username:'root@continent', role:'super_admin', status:'active', created: iso(addDays(now,-90)), expiry: null, parent:null, canCreateSub:true },
  { id:'u2', username:'admin@serveur', role:'admin', status:'active', created: iso(addDays(now,-60)), expiry: iso(addDays(now,25)), parent:'u1', canCreateSub:false },
  { id:'u3', username:'mouga@exemple', role:'reseller', status:'active', created: iso(addDays(now,-30)), expiry: iso(addDays(now,5)), parent:'u2', canCreateSub:false },
  { id:'u4', username:'revendeur@monservice', role:'reseller', status:'active', created: iso(addDays(now,-20)), expiry: iso(addDays(now,20)), parent:'u1', canCreateSub:true },
  { id:'u5', username:'sous@exemple', role:'sub_reseller', status:'active', created: iso(addDays(now,-10)), expiry: iso(addDays(now,6)), parent:'u4', canCreateSub:false },
];
let clients = [
  { id:'c1', username:'client1@exemple', config:'ORANGE PREMIUM', created: iso(addDays(now,-10)), expiry: iso(addDays(now,20)), status:'active', createdBy:'u3', quotaGB:50, usedGB:12.4, uuid:'22f5a909-37d9-4174-aa54-1e503ad7e523' },
  { id:'c2', username:'client2@exemple', config:'MTN UNLIMITED', created: iso(addDays(now,-25)), expiry: iso(addDays(now,5)), status:'active', createdBy:'u3', quotaGB:30, usedGB:28.1, uuid:'a1b2c3d4-e5f6-7890-abcd-ef1234567890' },
  { id:'c3', username:'client3@exemple', config:'CONFIG 03', created: iso(addDays(now,-40)), expiry: iso(addDays(now,-2)), status:'expired', createdBy:'u4', quotaGB:100, usedGB:100, uuid:'11111111-2222-3333-4444-555555555555' },
  { id:'c4', username:'client4@exemple', config:'ORANGE PREMIUM', created: iso(addDays(now,-23)), expiry: iso(addDays(now,7)), status:'active', createdBy:'u3', quotaGB:50, usedGB:5.2, uuid:'99999999-8888-7777-6666-555555555555' },
  { id:'c5', username:'client5@exemple', config:'MTN UNLIMITED', created: iso(addDays(now,-15)), expiry: iso(addDays(now,15)), status:'active', createdBy:'u4', quotaGB:20, usedGB:3.0, uuid:'abcdefab-cdef-abcd-efab-cdefabcdefab' },
];
let configs = [
  { id:'k1', name:'ORANGE PREMIUM', protocol:'VLESS', path:'/vless', ports:'443 (TLS), 80 (NTLS)', type:'local', locked:false, assignedTo:['u3','u4'] },
  { id:'k2', name:'MTN UNLIMITED', protocol:'SSH', path:'/sshws', ports:'443 (WS), 80 (Dropbear)', type:'local', locked:false, assignedTo:['u3'] },
  { id:'k3', name:'CONFIG 03', protocol:'VMess', path:'/vmess', ports:'443, 80', type:'external', locked:true, assignedTo:['u4'] },
  { id:'k4', name:'TROJAN PLUS', protocol:'Trojan', path:'/trws', ports:'443', type:'local', locked:false, assignedTo:[] },
];
let currentUserId = localStorage.getItem('ct_user') || 'u1';
const currentUser = () => users.find(u => u.id === currentUserId) || users[0];
const isSuper = () => currentUser().role === 'super_admin';
const daysLeft = (expiry) => { if(!expiry) return null; return Math.ceil((new Date(expiry) - new Date(iso(now))) / 86400000); };
const fmtDate = (d) => d ? new Date(d).toLocaleDateString(LANG==='fr'?'fr-FR':'en-GB') : '—';
const roleLabel = (r) => t({super_admin:'superAdmin',admin:'admin',reseller:'reseller',sub_reseller:'subReseller',client:'client'}[r] || r);
const statusBadge = (s) => `<span class="badge ${s==='active'?'green':s==='expired'?'red':'amber'}">${t(s)||s}</span>`;

/* Renewal rules (backend-equivalent, for prototype validation) */
function canRenew(client, actor){
  if(actor.role==='super_admin') return { ok:true, maxDays:null, reason:'' };
  if(client.createdBy !== actor.id) return { ok:false, maxDays:30, reason:t('onlyCreatorCanRenew') };
  const d = daysLeft(client.expiry);
  if(d !== null && d > 7) return { ok:false, maxDays:30, reason:t('renewalLocked') };
  return { ok:true, maxDays:30, reason:t('renewalAvailable') };
}
function validateUsername(u){
  if(!u) return t('required');
  if(!u.includes('@')) return t('mustContainAt');
  if(users.some(x=>x.username===u) || clients.some(x=>x.username===u)) return t('unique');
  return '';
}
function validatePassword(p){ return (!p || p.length < 6) ? t('min6') : ''; }

/* ---------- Toast ---------- */
function toast(msg, type='success'){
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.innerHTML = `<div>${esc(msg)}</div>`;
  $('#toast-root').appendChild(el);
  setTimeout(()=> el.remove(), 3600);
}

/* ---------- Modal ---------- */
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
  openModal(title, `<p>${esc(message)}</p>`, `<button class="btn" id="cf-no">${t('cancel')}</button><button class="btn danger" id="cf-yes">${t('confirm')}</button>`);
  $('#cf-no').onclick = closeModal;
  $('#cf-yes').onclick = ()=>{ closeModal(); onYes(); };
}

/* ---------- Custom dropdown ---------- */
function dropdownHTML(id, label, options, selected){
  const sel = options.find(o=>o.value===selected) || options[0];
  return `<div class="dropdown" data-dd="${id}">
    <label style="display:block;font-size:13px;color:var(--muted);margin-bottom:6px">${esc(label)}</label>
    <button type="button" class="input" style="text-align:left;display:flex;justify-content:space-between;align-items:center" data-dd-btn>
      <span>${esc(sel.label)}</span><span>▾</span>
    </button>
    <div class="dropdown-menu" hidden>
      ${options.map(o=>`<div class="dropdown-item" data-value="${esc(o.value)}">${esc(o.label)}</div>`).join('')}
    </div>
    <input type="hidden" id="${id}" value="${esc(sel.value)}">
  </div>`;
}
function initDropdowns(root=document){
  $$('.dropdown', root).forEach(dd=>{
    const btn = $('[data-dd-btn]', dd), menu = $('.dropdown-menu', dd), hidden = $('input[type=hidden]', dd);
    btn.addEventListener('click', (e)=>{ e.stopPropagation(); $$('.dropdown-menu').forEach(m=>{ if(m!==menu) m.hidden=true; }); menu.hidden = !menu.hidden; });
    $$('.dropdown-item', menu).forEach(item=>{
      item.addEventListener('click', ()=>{ hidden.value = item.dataset.value; $('span', btn).textContent = item.textContent; menu.hidden=true; hidden.dispatchEvent(new Event('change',{bubbles:true})); });
    });
  });
  document.addEventListener('click', ()=> $$('.dropdown-menu').forEach(m=> m.hidden=true), {once:false});
}

/* ---------- Session (1h inactivity, prototype countdown) ---------- */
let sessionLeft = 3600;
setInterval(()=>{ sessionLeft = Math.max(0, sessionLeft-1); const el=$('#session-timer'); if(el) el.textContent = `${String(Math.floor(sessionLeft/60)).padStart(2,'0')}:${String(sessionLeft%60).padStart(2,'0')}`; if(sessionLeft===0) location.hash='#/session-expired'; }, 1000);
['click','keydown','mousemove'].forEach(ev=> document.addEventListener(ev, ()=>{ sessionLeft = 3600; }, {passive:true}));

/* ---------- Offline ---------- */
function updateOffline(){
  const off = !navigator.onLine;
  $('#offline-banner').hidden = !off;
  $('#offline-banner').textContent = t('offline');
}
window.addEventListener('online', updateOffline);
window.addEventListener('offline', updateOffline);

/* ---------- Router ---------- */
const routes = ['dashboard','clients','admins','resellers','configs','quotas','stats','settings','login','404','500','maintenance','session-expired'];
function currentRoute(){
  const h = location.hash.replace('#/','').split('?')[0] || 'dashboard';
  return routes.includes(h) ? h : '404';
}
window.addEventListener('hashchange', render);

/* ---------- Layout ---------- */
function navItems(){
  const u = currentUser();
  const items = [
    { href:'#/dashboard', label:t('dashboard'), icon:'◈' },
    { href:'#/clients', label:t('clients'), icon:'◎' },
    { href:'#/configs', label:t('configs'), icon:'⬡' },
    { href:'#/quotas', label:t('quotas'), icon:'▦' },
    { href:'#/stats', label:t('stats'), icon:'↗' },
  ];
  if(u.role==='super_admin' || u.role==='admin') items.splice(2,0,{ href:'#/admins', label:t('admins'), icon:'♜' });
  if(u.role==='super_admin' || u.role==='admin' || u.role==='reseller' || u.role==='sub_reseller') items.splice(3,0,{ href:'#/resellers', label:t('resellers'), icon:'♟' });
  items.push({ href:'#/settings', label:t('settings'), icon:'⚙' });
  return items;
}
function layout(contentHTML){
  const u = currentUser();
  const route = currentRoute();
  return `<div class="layout">
    <aside class="sidebar" id="sidebar">
      <div class="brand"><h1>${t('product')}</h1><p>${esc(u.username)} • ${roleLabel(u.role)}</p></div>
      <nav class="nav">${navItems().map(n=>`<a href="${n.href}" class="${route===n.href.replace('#/','')?'active':''}"><span>${n.icon}</span>${esc(n.label)}</a>`).join('')}</nav>
      <div class="sidebar-footer"><strong>🜲 PPS_TECH 🜲</strong><div>${t('product')}</div></div>
    </aside>
    <div class="main">
      <div class="topbar">
        <button class="btn menu-toggle" id="menu-toggle">☰</button>
        <span class="pill">${t('session')}: <strong id="session-timer">60:00</strong></span>
        <span class="pill">${navigator.onLine ? t('online') : t('offlineShort')}</span>
        <div class="spacer"></div>
        <div class="dropdown" data-dd="role-switch" style="min-width:190px">
          <button type="button" class="btn" data-dd-btn style="width:100%;text-align:left;display:flex;justify-content:space-between"><span>${roleLabel(u.role)}</span><span>▾</span></button>
          <div class="dropdown-menu" hidden>
            ${users.filter(x=>x.role!=='client').map(x=>`<div class="dropdown-item" data-value="${x.id}">${esc(x.username)} — ${roleLabel(x.role)}</div>`).join('')}
          </div>
          <input type="hidden" id="role-switch" value="${u.id}">
        </div>
        <div class="dropdown" data-dd="lang-switch" style="min-width:110px">
          <button type="button" class="btn" data-dd-btn style="width:100%;text-align:left;display:flex;justify-content:space-between"><span>${LANG.toUpperCase()}</span><span>▾</span></button>
          <div class="dropdown-menu" hidden>
            <div class="dropdown-item" data-value="en">EN — English</div>
            <div class="dropdown-item" data-value="fr">FR — Français</div>
          </div>
          <input type="hidden" id="lang-switch" value="${LANG}">
        </div>
        <button class="btn" id="theme-toggle">${THEME==='dark' ? '☀ ' + t('light') : '☾ ' + t('dark')}</button>
        <button class="btn" id="logout-btn">${t('logout')}</button>
      </div>
      <main class="content" id="content">${contentHTML}</main>
    </div>
  </div>`;
}
function bindLayout(){
  const mt = $('#menu-toggle'); if(mt) mt.onclick = ()=> $('#sidebar').classList.toggle('open');
  const tt = $('#theme-toggle'); if(tt) tt.onclick = ()=>{ THEME = THEME==='dark'?'light':'dark'; localStorage.setItem('ct_theme',THEME); applyTheme(); render(); };
  const lo = $('#logout-btn'); if(lo) lo.onclick = ()=>{ location.hash='#/login'; };
  const rs = $('#role-switch'); if(rs) rs.addEventListener('change', ()=>{ currentUserId = rs.value; localStorage.setItem('ct_user', currentUserId); render(); });
  const ls = $('#lang-switch'); if(ls) ls.addEventListener('change', ()=>{ LANG = ls.value; localStorage.setItem('ct_lang', LANG); document.documentElement.lang = LANG; render(); });
  initDropdowns();
}

/* ---------- Pages ---------- */
function pageDashboard(){
  const u = currentUser();
  const myClients = isSuper() ? clients : clients.filter(c=>c.createdBy===u.id || clients.some(x=>x.id===c.id));
  const totalUsed = clients.reduce((a,c)=>a+c.usedGB,0);
  return `<h1 style="margin:0 0 4px">${t('dashboard')}</h1><p class="muted">${t('product')} — ${esc(u.username)} • ${roleLabel(u.role)} • ${t('status')}: ${t(u.status)}</p>
  <div class="grid cols4" style="margin-top:14px">
    <div class="card"><h3>${t('totalClients')}</h3><div class="big">${clients.length}</div><div class="muted">${t('active')}: ${clients.filter(c=>c.status==='active').length}</div></div>
    <div class="card"><h3>${t('totalResellers')}</h3><div class="big">${users.filter(x=>x.role==='reseller'||x.role==='sub_reseller').length}</div><div class="muted">${t('hierarchy')}: ${esc(u.username)}</div></div>
    <div class="card"><h3>${t('trafficToday')}</h3><div class="big">${totalUsed.toFixed(1)} GB</div><div class="muted">${t('used')} (total)</div></div>
    <div class="card"><h3>${t('activeSessions')}</h3><div class="big">12</div><div class="muted">${t('session')}: 60:00</div></div>
  </div>
  <div class="grid cols2" style="margin-top:14px">
    <div class="card"><h3>${t('recentActivity')}</h3>
      <table><tbody>
        <tr><td>client2@exemple</td><td>${t('renewalAvailable')}</td><td class="muted">${fmtDate(addDays(now,5))}</td></tr>
        <tr><td>mouga@exemple</td><td>${t('active')}</td><td class="muted">${fmtDate(addDays(now,5))}</td></tr>
        <tr><td>client3@exemple</td><td>${t('expired')}</td><td class="muted">${fmtDate(addDays(now,-2))}</td></tr>
      </tbody></table>
      <div style="margin-top:10px"><a href="#/stats">${t('viewAll')} →</a></div>
    </div>
    <div class="card"><h3>${t('quotaOverview')}</h3>
      ${clients.slice(0,3).map(c=>`<div style="margin-bottom:10px"><div style="display:flex;justify-content:space-between;font-size:13px"><span>${esc(c.username)}</span><span>${c.usedGB}/${c.quotaGB} GB</span></div><div class="bar" style="margin-top:6px"><span style="width:${Math.min(100,c.usedGB/c.quotaGB*100)}%"></span></div></div>`).join('')}
    </div>
  </div>`;
}
function pageClients(){
  const u = currentUser();
  const visible = isSuper() ? clients : clients.filter(c=>c.createdBy===u.id);
  return `<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px"><h1 style="margin:0">${t('clients')}</h1><button class="btn primary" id="btn-create-client">+ ${t('create')}</button></div>
  <p class="muted">${t('hierarchy')}: ${esc(u.username)} — ${roleLabel(u.role)}</p>
  <div class="card" style="margin-top:12px"><div class="table-wrap"><table>
    <thead><tr><th>${t('username')}</th><th>${t('configName')}</th><th>${t('created')}</th><th>${t('expiry')}</th><th>${t('daysLeft')}</th><th>${t('status')}</th><th>${t('actions')}</th></tr></thead>
    <tbody>${visible.map(c=>{
      const d = daysLeft(c.expiry); const r = canRenew(c,u);
      return `<tr><td><strong>${esc(c.username)}</strong><div class="muted" style="font-size:12px">${esc(c.uuid.slice(0,8))}…</div></td>
      <td>${esc(c.config)}</td><td>${fmtDate(c.created)}</td><td>${fmtDate(c.expiry)}</td><td>${d===null?'—':d}</td><td>${statusBadge(c.status)}</td>
      <td><div style="display:flex;gap:6px;flex-wrap:wrap">
        <button class="btn" data-renew="${c.id}" ${r.ok?'':'disabled title="'+esc(r.reason)+'"'}>${t('renew')}</button>
        <button class="btn" data-view="${c.id}">${t('edit')}</button>
        <button class="btn danger" data-del="${c.id}">${t('delete')}</button>
      </div><div class="muted" style="font-size:12px;margin-top:4px">${esc(r.reason)}</div></td></tr>`;
    }).join('')}</tbody></table></div></div>`;
}
function pageAdmins(){
  const u = currentUser();
  if(!(u.role==='super_admin' || u.role==='admin')) return `<div class="card"><h2>${t('admins')}</h2><p class="muted">${t('adminCanOnlyCreateResellers')}</p></div>`;
  const list = users.filter(x=>x.role==='admin');
  return `<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px"><h1 style="margin:0">${t('admins')}</h1>${u.role==='super_admin'?`<button class="btn primary" id="btn-create-admin">+ ${t('create')}</button>`:''}</div>
  <p class="muted">${t('adminCanOnlyCreateResellers')}</p>
  <div class="card" style="margin-top:12px"><div class="table-wrap"><table><thead><tr><th>${t('username')}</th><th>${t('role')}</th><th>${t('status')}</th><th>${t('expiry')}</th><th>${t('actions')}</th></tr></thead>
  <tbody>${list.map(a=>`<tr><td><strong>${esc(a.username)}</strong></td><td>${roleLabel(a.role)}</td><td>${statusBadge(a.status)}</td><td>${fmtDate(a.expiry)}</td><td><button class="btn" data-edit-user="${a.id}">${t('edit')}</button></td></tr>`).join('') || `<tr><td colspan="5" class="muted">—</td></tr>`}</tbody></table></div></div>`;
}
function pageResellers(){
  const u = currentUser();
  const list = users.filter(x=>x.role==='reseller' || x.role==='sub_reseller');
  const canCreate = u.role==='super_admin' || u.role==='admin' || (u.role==='reseller' && u.canCreateSub);
  return `<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px"><h1 style="margin:0">${t('resellers')}</h1>${canCreate?`<button class="btn primary" id="btn-create-reseller">+ ${t('create')}</button>`:''}</div>
  <p class="muted">${t('resellerCannotCreateByDefault')} • ${t('canCreateSub')}: ${u.canCreateSub ? '✓' : '—'} (${t('grantedBySuper')})</p>
  <div class="card" style="margin-top:12px"><div class="table-wrap"><table><thead><tr><th>${t('username')}</th><th>${t('role')}</th><th>${t('parent')}</th><th>${t('expiry')}</th><th>${t('daysLeft')}</th><th>${t('status')}</th><th>${t('actions')}</th></tr></thead>
  <tbody>${list.map(r=>{ const p = users.find(x=>x.id===r.parent); const d=daysLeft(r.expiry); return `<tr><td><strong>${esc(r.username)}</strong></td><td>${roleLabel(r.role)}</td><td>${p?esc(p.username):'—'}</td><td>${fmtDate(r.expiry)}</td><td>${d===null?'—':d}</td><td>${statusBadge(r.status)}</td><td><button class="btn" data-edit-user="${r.id}">${t('edit')}</button></td></tr>`; }).join('')}</tbody></table></div></div>`;
}
function pageConfigs(){
  const u = currentUser();
  const superView = isSuper();
  return `<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px"><h1 style="margin:0">${t('configs')}</h1>${superView?`<button class="btn primary" id="btn-create-config">+ ${t('create')}</button>`:''}</div>
  <p class="muted">${superView ? t('configAssigned') : t('confidential')}</p>
  <div class="config-grid" style="margin-top:12px">
  ${configs.map(c=>`<div class="config-card">
    <h3>${esc(c.name)}</h3>
    ${superView ? `<dl class="kv"><dt>${t('protocol')}</dt><dd>${esc(c.protocol)}</dd><dt>${t('path')}</dt><dd>${esc(c.path)}</dd><dt>${t('ports')}</dt><dd>${esc(c.ports)}</dd><dt>${t('type')}</dt><dd>${t(c.type)}</dd></dl>` : `<p class="muted">${t('confidential')}</p><p class="muted">${t('configAssigned')}: ${c.assignedTo.length}</p>`}
    <div class="config-actions">
      ${superView?`<button class="btn" data-edit-config="${c.id}">${t('edit')}</button>`:''}
      <button class="btn" data-lock-config="${c.id}">${c.locked ? t('unlock') : t('lock')}</button>
      ${superView?`<button class="btn" data-assign-config="${c.id}">${t('assign')}</button>`:''}
    </div>
    ${c.locked?`<div class="muted" style="margin-top:8px">${t('lockedByPassword')}</div>`:''}
  </div>`).join('')}
  </div>`;
}
function pageQuotas(){
  return `<h1 style="margin:0">${t('quotas')}</h1><p class="muted">${t('quotaOverview')} — ${t('used')} / ${t('quota')} (GB, octets entiers côté backend)</p>
  <div class="grid cols2" style="margin-top:12px">${clients.map(c=>`<div class="card"><div style="display:flex;justify-content:space-between"><strong>${esc(c.username)}</strong><span class="muted">${c.usedGB}/${c.quotaGB} GB</span></div><div class="bar" style="margin:10px 0"><span style="width:${Math.min(100,c.usedGB/c.quotaGB*100)}%"></span></div><div class="muted">${t('remaining')}: ${(c.quotaGB-c.usedGB).toFixed(1)} GB • ${t('status')}: ${t(c.status)}</div></div>`).join('')}</div>`;
}
function pageStats(){
  return `<h1 style="margin:0">${t('stats')}</h1><p class="muted">${t('trafficByClient')} — ${t('history')}</p>
  <div class="card" style="margin-top:12px"><h3>${t('trafficByClient')}</h3>
  ${clients.map(c=>`<div style="margin-bottom:12px"><div style="display:flex;justify-content:space-between;font-size:13px"><span>${esc(c.username)}</span><span>${c.usedGB} GB</span></div><div class="bar" style="margin-top:6px"><span style="width:${Math.min(100,c.usedGB)}%"></span></div></div>`).join('')}
  </div><div class="card" style="margin-top:12px"><h3>${t('recentActivity')}</h3><p class="muted">• ${fmtDate(addDays(now,-1))} — client2@exemple — ${t('renewalAvailable')}<br>• ${fmtDate(addDays(now,-2))} — mouga@exemple — ${t('active')}</p></div>`;
}
function pageSettings(){
  return `<h1 style="margin:0">${t('settings')}</h1>
  <div class="grid cols2" style="margin-top:12px">
    <div class="card"><h3>${t('profile')}</h3><dl class="kv"><dt>${t('username')}</dt><dd>${esc(currentUser().username)}</dd><dt>${t('role')}</dt><dd>${roleLabel(currentUser().role)}</dd><dt>${t('status')}</dt><dd>${t(currentUser().status)}</dd><dt>${t('expiry')}</dt><dd>${fmtDate(currentUser().expiry)}</dd></dl>
      <div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap"><button class="btn" id="btn-readonly">${t('readOnlyLink')}</button></div>
    </div>
    <div class="card"><h3>${t('language')} / ${t('theme')}</h3>
      <div class="field">${dropdownHTML('set-lang', t('language'), [{value:'en',label:'EN — English'},{value:'fr',label:'FR — Français'}], LANG)}</div>
      <div class="field">${dropdownHTML('set-theme', t('theme'), [{value:'dark',label:t('dark')},{value:'light',label:t('light')}], THEME)}</div>
      <button class="btn primary" id="btn-save-settings">${t('save')}</button>
      <p class="hint">${t('antiBrute')}</p>
    </div>
    <div class="card"><h3>${t('security')}</h3><p class="muted">${t('session')}: 60:00 • ${t('antiBrute')}</p>
      <div style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn" id="sim-expiry">${t('simulateExpiry')}</button><button class="btn" id="sim-404">${t('simulate404')}</button><button class="btn" id="sim-500">${t('simulate500')}</button><button class="btn" id="sim-maint">${t('simulateMaintenance')}</button></div>
    </div>
    <div class="card"><h3>${t('notifications')}</h3><p class="muted">• ${t('renewalAvailable')} — client2@exemple (5 ${t('days')})<br>• ${t('expired')} — client3@exemple</p></div>
  </div>`;
}
function pageLogin(){
  return `<div class="login-wrap"><div class="login-card">
    <h1>${t('product')}</h1><p class="muted">${t('welcome')} — ${t('loginHint')}</p>
    <div class="field"><label>${t('username')}</label><input class="input" id="login-user" placeholder="user@example" autocomplete="username"><div class="error-text" id="err-user"></div></div>
    <div class="field"><label>${t('password')}</label><input class="input" id="login-pass" type="password" placeholder="••••••" autocomplete="current-password"><div class="error-text" id="err-pass"></div></div>
    <button class="btn primary" id="btn-login" style="width:100%">${t('login')}</button>
    <div class="demo-box"><strong>${t('demoAccounts')}</strong><br>
      ${users.map(u=>`<button class="btn ghost" data-fill="${esc(u.username)}" style="padding:4px 8px;margin:2px">${esc(u.username)}</button>`).join('')}
    </div>
    <p class="muted" style="text-align:center;margin-top:14px">🜲 PPS_TECH 🜲</p>
  </div></div>`;
}
function pageError(kind){
  const map = { '404':[t('notFound'),'404'], '500':[t('serverError'),'500'], 'maintenance':[t('maintenance'),'MAINTENANCE'], 'session-expired':[t('sessionExpired'),'401'] };
  const [title, code] = map[kind] || map['404'];
  return `<div class="card" style="text-align:center;padding:40px 20px"><h1 style="font-size:48px;margin:0">${code}</h1><h2>${title}</h2><p class="muted">${t('product')}</p><a class="btn primary" href="#/dashboard">${t('backToDashboard')}</a></div>`;
}

/* ---------- Render ---------- */
function render(){
  updateOffline();
  const route = currentRoute();
  document.documentElement.lang = LANG;
  if(route==='login'){ $('#app').innerHTML = pageLogin(); bindLogin(); return; }
  if(route==='404' || route==='500' || route==='maintenance' || route==='session-expired'){ $('#app').innerHTML = layout(pageError(route)); bindLayout(); return; }
  const pages = { dashboard:pageDashboard, clients:pageClients, admins:pageAdmins, resellers:pageResellers, configs:pageConfigs, quotas:pageQuotas, stats:pageStats, settings:pageSettings };
  const fn = pages[route] || pageDashboard;
  $('#app').innerHTML = layout(fn());
  bindLayout(); bindPage(route);
}
function bindLogin(){
  $$('[data-fill]').forEach(b=> b.onclick = ()=>{ $('#login-user').value = b.dataset.fill; $('#login-pass').value = 'demo123'; });
  $('#btn-login').onclick = ()=>{
    const u = $('#login-user').value.trim(), p = $('#login-pass').value;
    const eu = validateUsername(u) && !users.some(x=>x.username===u) && !clients.some(x=>x.username===u) ? '' : (u.includes('@') ? '' : t('mustContainAt'));
    $('#err-user').textContent = u.includes('@') ? '' : t('mustContainAt');
    $('#err-pass').textContent = validatePassword(p);
    if(!u.includes('@') || validatePassword(p)) return;
    const found = users.find(x=>x.username===u);
    if(found) currentUserId = found.id; else { /* prototype: create ephemeral demo user */ }
    localStorage.setItem('ct_user', currentUserId);
    toast(t('saved'));
    location.hash = '#/dashboard';
  };
  $('#login-pass').addEventListener('keydown', (e)=>{ if(e.key==='Enter') $('#btn-login').click(); });
}
function bindPage(route){
  if(route==='clients'){
    const bc = $('#btn-create-client'); if(bc) bc.onclick = openCreateClient;
    $$('[data-renew]').forEach(b=> b.onclick = ()=> openRenew(b.dataset.renew));
    $$('[data-view]').forEach(b=> b.onclick = ()=> openViewClient(b.dataset.view));
    $$('[data-del]').forEach(b=> b.onclick = ()=> confirmModal(t('delete'), t('confirmDelete'), ()=>{ clients = clients.filter(c=>c.id!==b.dataset.del); toast(t('deleted')); render(); }));
  }
  if(route==='admins'){ const b=$('#btn-create-admin'); if(b) b.onclick = ()=> openCreateUser('admin'); $$('[data-edit-user]').forEach(x=> x.onclick=()=> openEditUser(x.dataset.editUser)); }
  if(route==='resellers'){ const b=$('#btn-create-reseller'); if(b) b.onclick = ()=> openCreateUser('reseller'); $$('[data-edit-user]').forEach(x=> x.onclick=()=> openEditUser(x.dataset.editUser)); }
  if(route==='configs'){
    const b=$('#btn-create-config'); if(b) b.onclick = ()=> toast(t('saved'));
    $$('[data-lock-config]').forEach(x=> x.onclick=()=>{ const c=configs.find(k=>k.id===x.dataset.lockConfig); c.locked=!c.locked; toast(t('saved')); render(); });
    $$('[data-assign-config]').forEach(x=> x.onclick=()=> toast(t('saved')));
    $$('[data-edit-config]').forEach(x=> x.onclick=()=> toast(t('saved')));
  }
  if(route==='settings'){
    $('#btn-save-settings').onclick = ()=>{ LANG = $('#set-lang').value; THEME = $('#set-theme').value; localStorage.setItem('ct_lang',LANG); localStorage.setItem('ct_theme',THEME); applyTheme(); toast(t('saveSettings')); render(); };
    $('#sim-expiry').onclick = ()=> location.hash='#/session-expired';
    $('#sim-404').onclick = ()=> location.hash='#/404';
    $('#sim-500').onclick = ()=> location.hash='#/500';
    $('#sim-maint').onclick = ()=> location.hash='#/maintenance';
    $('#btn-readonly').onclick = ()=> openModal(t('readOnlyLink'), `<p class="muted">${t('readOnlyLink')}</p><div class="input" style="word-break:break-all">https://panel.example/client/eyJhbGciOi… (hashé, révocable)</div>`, `<button class="btn" id="m-cancel">${t('cancel')}</button><button class="btn primary" id="m-gen">${t('generateLink')}</button><button class="btn danger" id="m-revoke">${t('revokeLink')}</button>`) || ( $('#m-cancel').onclick=closeModal, $('#m-gen').onclick=()=>{toast(t('saved'));closeModal();}, $('#m-revoke').onclick=()=>{toast(t('deleted'));closeModal();} );
  }
}

/* ---------- Modals: clients ---------- */
function openCreateClient(){
  const u = currentUser();
  const draft = JSON.parse(localStorage.getItem('ct_draft_client') || '{}');
  const opts = configs.filter(c=> isSuper() || c.assignedTo.includes(u.id)).map(c=>({value:c.id, label:c.name}));
  if(!opts.length){ toast(t('confidential'),'error'); return; }
  openModal(t('createClient'), `
    <div class="field"><label>${t('username')}</label><input class="input" id="nc-user" value="${esc(draft.user||'')}" placeholder="client@example"><div class="error-text" id="nc-err-user"></div><div class="hint">${t('mustContainAt')}</div></div>
    <div class="field">${dropdownHTML('nc-config', t('selectConfig'), opts, draft.config||opts[0].value)}</div>
    <div class="field">${dropdownHTML('nc-days', t('duration'), [5,10,15,20,30].map(d=>({value:String(d),label:`${d} ${t('days')}`})), draft.days||'30')}</div>
    <p class="hint">${isSuper()? t('unlimited') : t('max30')}</p>
  `, `<button class="btn" id="nc-cancel">${t('cancel')}</button><button class="btn primary" id="nc-save">${t('create')}</button>`);
  initDropdowns();
  const saveDraft = ()=> localStorage.setItem('ct_draft_client', JSON.stringify({ user:$('#nc-user').value, config:$('#nc-config').value, days:$('#nc-days').value }));
  $('#nc-user').addEventListener('input', saveDraft);
  $('#nc-cancel').onclick = ()=>{ saveDraft(); closeModal(); };
  $('#nc-save').onclick = ()=>{
    const username = $('#nc-user').value.trim();
    const err = validateUsername(username);
    $('#nc-err-user').textContent = err;
    if(err) return;
    const btn = $('#nc-save'); btn.disabled=true; btn.innerHTML='<span class="spinner" style="display:inline-block;vertical-align:middle"></span> …';
    setTimeout(()=>{
      const cfg = configs.find(c=>c.id===$('#nc-config').value);
      const days = parseInt($('#nc-days').value,10);
      clients.push({ id:'c'+Date.now(), username, config:cfg.name, created:iso(now), expiry:iso(addDays(now,days)), status:'active', createdBy:u.id, quotaGB:50, usedGB:0, uuid:crypto.randomUUID() });
      localStorage.removeItem('ct_draft_client');
      toast(t('saved')); closeModal(); render();
    }, 600);
  };
}
function openRenew(clientId){
  const c = clients.find(x=>x.id===clientId); const u = currentUser(); const r = canRenew(c,u);
  if(!r.ok){ toast(r.reason,'error'); return; }
  const opts = r.maxDays ? [5,10,15,20,30].map(d=>({value:String(d),label:`${d} ${t('days')}`})) : [30,90,365].map(d=>({value:String(d),label:`${d} ${t('days')}`}));
  openModal(`${t('renew')} — ${c.username}`, `
    <dl class="kv"><dt>${t('created')}</dt><dd>${fmtDate(c.created)}</dd><dt>${t('expiry')}</dt><dd>${fmtDate(c.expiry)}</dd><dt>${t('daysLeft')}</dt><dd>${daysLeft(c.expiry) ?? '—'}</dd><dt>${t('status')}</dt><dd>${t(c.status)}</dd></dl>
    <div class="field" style="margin-top:12px">${dropdownHTML('rn-days', t('duration'), opts, opts[0].value)}</div>
    <p class="hint">${r.maxDays ? t('max30') : t('unlimited')}</p>
  `, `<button class="btn" id="rn-cancel">${t('cancel')}</button><button class="btn primary" id="rn-save">${t('renew')}</button>`);
  initDropdowns();
  $('#rn-cancel').onclick = closeModal;
  $('#rn-save').onclick = ()=>{
    const days = parseInt($('#rn-days').value,10);
    if(r.maxDays && days > r.maxDays){ toast(t('max30'),'error'); return; }
    const base = new Date(c.expiry) > now ? new Date(c.expiry) : now;
    c.expiry = iso(addDays(base, days)); c.status='active';
    toast(t('renewed')); closeModal(); render();
  };
}
function openViewClient(clientId){
  const c = clients.find(x=>x.id===clientId);
  openModal(c.username, `<dl class="kv"><dt>${t('configName')}</dt><dd>${esc(c.config)}</dd><dt>${t('created')}</dt><dd>${fmtDate(c.created)}</dd><dt>${t('expiry')}</dt><dd>${fmtDate(c.expiry)}</dd><dt>${t('quota')}</dt><dd>${c.usedGB}/${c.quotaGB} GB</dd><dt>UUID</dt><dd style="word-break:break-all">${esc(c.uuid)}</dd></dl>
  <div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap"><button class="btn" id="vc-migrate">${t('migrate')}</button><button class="btn" id="vc-link">${t('readOnlyLink')}</button></div>`,
  `<button class="btn" id="vc-close">${t('cancel')}</button>`);
  $('#vc-close').onclick = closeModal;
  $('#vc-migrate').onclick = ()=> toast(t('saved'));
  $('#vc-link').onclick = ()=> toast(t('saved'));
}
function openCreateUser(role){
  const u = currentUser();
  if(role==='admin' && u.role!=='super_admin'){ toast(t('adminCanOnlyCreateResellers'),'error'); return; }
  if(role==='reseller' && !(u.role==='super_admin'||u.role==='admin'||u.canCreateSub)){ toast(t('resellerCannotCreateByDefault'),'error'); return; }
  openModal(role==='admin'?t('createAdmin'):t('createReseller'), `
    <div class="field"><label>${t('username')}</label><input class="input" id="nu-user" placeholder="user@example"><div class="error-text" id="nu-err"></div></div>
    <div class="field"><label>${t('password')}</label><input class="input" id="nu-pass" type="password"><div class="error-text" id="nu-errp"></div></div>
    <div class="field">${dropdownHTML('nu-days', t('duration'), [5,10,15,20,30].map(d=>({value:String(d),label:`${d} ${t('days')}`})), '30')}</div>
    ${u.role==='super_admin' ? `<label style="display:flex;gap:8px;align-items:center;font-size:14px"><input type="checkbox" id="nu-sub"> ${t('canCreateSub')} (${t('grantedBySuper')})</label>` : ''}
  `, `<button class="btn" id="nu-cancel">${t('cancel')}</button><button class="btn primary" id="nu-save">${t('create')}</button>`);
  initDropdowns();
  $('#nu-cancel').onclick = closeModal;
  $('#nu-save').onclick = ()=>{
    const username = $('#nu-user').value.trim(), pass = $('#nu-pass').value;
    const e1 = validateUsername(username), e2 = validatePassword(pass);
    $('#nu-err').textContent = e1; $('#nu-errp').textContent = e2;
    if(e1||e2) return;
    users.push({ id:'u'+Date.now(), username, role, status:'active', created:iso(now), expiry:iso(addDays(now,parseInt($('#nu-days').value,10))), parent:u.id, canCreateSub: u.role==='super_admin' ? $('#nu-sub').checked : false });
    toast(t('saved')); closeModal(); render();
  };
}
function openEditUser(userId){
  const usr = users.find(x=>x.id===userId);
  openModal(usr.username, `<dl class="kv"><dt>${t('role')}</dt><dd>${roleLabel(usr.role)}</dd><dt>${t('status')}</dt><dd>${t(usr.status)}</dd><dt>${t('expiry')}</dt><dd>${fmtDate(usr.expiry)}</dd></dl>
  <div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap"><button class="btn" id="eu-toggle">${usr.status==='active'?t('suspend'):t('reactivate')}</button></div>`,
  `<button class="btn" id="eu-close">${t('cancel')}</button>`);
  $('#eu-close').onclick = closeModal;
  $('#eu-toggle').onclick = ()=>{ usr.status = usr.status==='active'?'suspended':'active'; toast(t('saved')); closeModal(); render(); };
}

/* ---------- Boot ---------- */
if(!location.hash) location.hash = '#/dashboard';
render();
