/* ══════════════════════════════════════════════════════════════════════════
   CONTINENT TUNNEL — Panel (ocean blue identity, owner-specified)

   §10: internal navigation ONLY — no location.hash, no pushState, no ids in
   the URL. The address bar always shows the bare HTTPS domain.
   §9 : sidebar CONTINENT TUNNEL + 🜲 PPS TECH 🜲, logout fixed at the bottom,
        dashboard listing clients (filters by creator/role, multi-select +
        confirmed group actions, empty state with a create button), client
        page with real actions, sections Admins/Resellers/Sub-resellers/
        Authorized protocols/Nodes/Quotas/Stats/Bot/Settings/Security/Domain.
   Every action calls the real backend. Nothing decorative, nothing faked.
   English by default, French selectable and remembered.
   ══════════════════════════════════════════════════════════════════════════ */
'use strict';
const API = '';
const $ = (s, r=document) => r.querySelector(s);
const $$ = (s, r=document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

/* ── i18n (EN default, FR remembered) ─────────────────────────────────────── */
const STR = {
en:{
  product:'CONTINENT TUNNEL', sig:'🜲 PPS TECH 🜲',
  login:'Sign in', logout:'Sign out', welcome:'Welcome back',
  loginHint:'Sign in with your panel credentials.',
  navMain:'Main', adminSection:'Administration', systemSection:'System',
  dashboard:'Dashboard', clients:'Clients', admins:'Admins', resellers:'Resellers',
  subResellers:'Sub-resellers', grants:'Authorized protocols', nodes:'Nodes',
  configs:'Configurations', quotas:'Quotas', stats:'Statistics', bot:'Telegram bot',
  settings:'Settings', security:'Security', domainHttps:'Domain & HTTPS',
  create:'Create', cancel:'Cancel', save:'Save', confirm:'Confirm', close:'Close',
  delete:'Delete', suspend:'Suspend', reactivate:'Reactivate', renew:'Renew',
  edit:'Edit', search:'Search…', all:'All', actions:'Actions', selected:'selected',
  username:'Username', password:'Password', role:'Role', status:'Status',
  expiry:'Expiry', days:'days', quota:'Quota', used:'Used', remaining:'Remaining',
  creator:'Creator', node:'Node', protocol:'Protocol', config:'Configuration',
  transport:'Transport', path:'PATH', ports:'Ports', details:'Details',
  active:'Active', suspended:'Suspended', expired:'Expired',
  superAdmin:'Super Administrator', admin:'Administrator', reseller:'Reseller',
  subReseller:'Sub-reseller', client:'Client',
  totalClients:'Total clients', activeClients:'Active', traffic:'Traffic',
  expiresSoon:'Expire soon', myQuota:'My quota', unlimited:'Unlimited',
  emptyClients:'No clients yet', emptyClientsHint:'Create your first VPN client — it will be visible immediately in the terminal and the Telegram bot.',
  createClient:'Create client', connectionInfo:'Connection info',
  credentialsNote:'Every consultation is logged. Panel passwords are never recoverable.',
  language:'Language', saved:'Saved', save:'Save', deleted:'Deleted', error:'Error',
  confirmDelete:'Delete permanently? This action is confirmed and audited.',
  confirmBulk:(n,a)=>`${a} ${n} client(s)? Each result will be reported honestly.`,
  created:'Created', result:'Result', refunded:'Quota refunded (non-consumed only)',
  serverSays:'Server answer', offline:'You are offline — actions paused, nothing lost.',
  activeSessions:'Sessions are revoked server-side at sign-out.',
  changePassword:'Change my password', currentPassword:'Current password',
  newPassword:'New password', passwordChanged:'Password changed — sign in again.',
  auditLog:'Audit log', services:'Services', uptime:'Uptime', disk:'Disk',
  engines:'Engines on this VPS', installed:'installed', notInstalled:'not installed',
  unknown:'unknown', refresh:'Refresh', domain:'Domain', port:'Port',
  panelAddress:'Panel address', applyHonest:'Apply (executed steps are listed, nothing simulated)', settingsSavedSafe:'The panel settings were saved. Any VPS/DNS/TLS step remains manual; technical commands are not shown here.', manualVpsSteps:'Complete the remaining DNS and TLS steps on the VPS using the private installation guide.',
  done:'Done', manualSteps:'Remaining manual steps', dnsCheck:'DNS check',
  certificate:'TLS certificate', resolves:'Resolves', pointsHere:'Points to this VPS',
  valid:'Valid', daysLeft:'days left', notAvailable:'unavailable here',
  botToken:'Bot token (from @BotFather)', botAdmins:'Authorized Telegram admins',
  tgId:'Telegram ID', mappedAccount:'Panel account', addAdmin:'Add admin',
  initSecret:'Initialize / rotate service secret', start:'Start', stop:'Stop',
  restart:'Restart', testApi:'Test Telegram API', logs:'Logs', logsPrivate:'Raw service logs are available only in the VPS terminal. No technical log is displayed here.', botStatus:'Bot status',
  enabled:'Enabled', disabled:'Disabled', secretOnce:'Shown once — copy it now:',
  name:'Name', host:'Host', kind:'Kind', protocolsOnNode:'Protocols on this node',
  allProtocols:'All protocols', assignToUser:'Assign to a user', assigned:'Assigned',
  localVps:'Local VPS', external:'External', externalNote:'External nodes are registered and authorizable; provisioning on them is honestly refused in this build (documented).',
  allowedProtocols:'Protocols this user may create', explicit:'Explicit list',
  defaultAll:'All (default)', setProtocols:'Save protocol authorization',
  grantHint:'No explicit list = full access (documented default). Saving an exact list restricts server-side, everywhere.',
  attributed:'Attributed', distClients:'Distributed to clients', distSubs:'Distributed to sub-accounts',
  available:'Available', adjustQuota:'Adjust quota', resetPassword:'Reset password',
  newTempPassword:'New temporary password (shown once)', deleteUser:'Delete account',
  duration:'Duration', max30:'Max 30 days for your role', chooseProtocol:'Choose a protocol',
  chooseConfig:'Choose a configuration', noConfigForProtocol:'No configuration available for this protocol — ask the super administrator.',
  engine:'Engine', trafficHonest:'Traffic accounting', suspendEngine:'Engine',
  renewalOf:'Renew', daysShort:'d', byCreator:'Created by', filterCreator:'Creator',
  filterRole:'Creator role', bulkSuspend:'Suspend selected', bulkResume:'Reactivate selected',
  bulkDelete:'Delete selected', clear:'Clear', back:'Back', mustContainAt:'Username must contain @',
  plainUsername:'3-32 chars: lowercase letters, digits, ._- (Linux system user)',
  panelUsernameHint:'Panel account username must contain @',
  noResults:'Nothing to display', perPage:'per page', page:'Page',
  confirmTitle:'Confirmation', yes:'Yes, confirm', no:'Cancel',
  suspendedDone:'Suspended', reactivatedDone:'Reactivated',
  selectAll:'Select all', createdBy:'Created by', actionsFor:'Actions for',
  grantProtocols:'Authorize protocols', assignNodes:'Authorized nodes',
  themeName:'Ocean Blue', version:'Version',
  loginFailed:'Sign-in refused', required:'Required',
  hours:'h', accountSuspended:'Suspended', quotaGb:'Quota (GB)',
  durationDays:'Duration (days)', passwordForClient:'Client password',
  uuidAuto:'UUID is generated automatically — never typed.',
  trojanPassHint:'Leave empty to generate, or type one (4-64 chars, no spaces or :).',
  connType:'Connection type', passwordRule:'4-64 chars, no spaces, no “:”',
  connTypeHint:'direct = port 22 · payload = port 80 (HTTP injector) · ws-tls = 443 · all = the three',
  cfgSshHint:'SSH has NO transport and NO PATH — only ports. Connection type is chosen when creating the client.',
  cfgPortsHint:'This protocol only needs ports — no transport, no PATH.',
  botGuideTitle:'Setup guide — follow the order, it takes 2 minutes',
  botGuideSteps:'1) In Telegram, open @BotFather → send /newbot → copy the token.\n2) Paste the token below and press Save — THE TOKEN COMES FIRST.\n3) Press Start. The service secret was already configured by the installer (the “Initialize” button is only for rotating it).\n4) Get your numeric id from @userinfobot, then add it below in “Authorized Telegram admins” with your panel account — THE IDS COME AFTER THE TOKEN.\n5) Open your bot in Telegram → send /start. Done.',
  botTokenFirst:'Step 1 — bot token (from @BotFather). Paste it and Save first.',
  pathHint:'Optional, must start with / (ws/xhttp only)', pathConfigHint:'Provided automatically by the configuration — only the super admin can change it.', sni:'SNI (optional)',
  cfgPathHint:'ONE PATH per configuration — any custom value (/vpn, /ws, /…) or empty. Used automatically when creating clients from this configuration.',
  security:'Security', tls:'TLS (443)', none:'None (80)',
  noPathForGrpc:'gRPC has no PATH — the service name is fixed by the engine.',
  createAdmin:'Create administrator', createReseller:'Create reseller', createSubReseller:'Create sub-reseller',
  canCreateSub:'Can create sub-resellers (super admin grants)',
  hierarchyNote:'You only see your own branch — enforced server-side.',
  clientPage:'Client', backToList:'Back to clients',
  effectiveStatus:'Status', createdAt:'Created', expiresAt:'Expires',
  remainingOf:'remaining of', viewCreds:'Connection info',
  engineAnswer:'Engine answer', engineSafeDone:'Engine operation completed; technical output is available only in the VPS terminal.',
  securityInfo:'Progressive anti brute-force, daily reset (Africa/Douala). JWT sessions, server-side revocation, bcrypt-hashed panel passwords, encrypted VPN credentials, full audit log.',
},
fr:{
  product:'CONTINENT TUNNEL', sig:'🜲 PPS TECH 🜲',
  login:'Se connecter', logout:'Se déconnecter', welcome:'Bon retour',
  loginHint:'Connectez-vous avec vos identifiants panel.',
  navMain:'Principal', adminSection:'Administration', systemSection:'Système',
  dashboard:'Tableau de bord', clients:'Clients', admins:'Admins', resellers:'Revendeurs',
  subResellers:'Sous-revendeurs', grants:'Protocoles autorisés', nodes:'Nœuds',
  configs:'Configurations', quotas:'Quotas', stats:'Statistiques', bot:'Bot Telegram',
  settings:'Paramètres', security:'Sécurité', domainHttps:'Domaine & HTTPS',
  create:'Créer', cancel:'Annuler', save:'Enregistrer', confirm:'Confirmer', close:'Fermer',
  delete:'Supprimer', suspend:'Suspendre', reactivate:'Réactiver', renew:'Renouveler',
  edit:'Modifier', search:'Rechercher…', all:'Tous', actions:'Actions', selected:'sélectionné(s)',
  username:"Nom d'utilisateur", password:'Mot de passe', role:'Rôle', status:'Statut',
  expiry:'Expiration', days:'jours', quota:'Quota', used:'Utilisé', remaining:'Restant',
  creator:'Créateur', node:'Nœud', protocol:'Protocole', config:'Configuration',
  transport:'Transport', path:'PATH', ports:'Ports', details:'Détails',
  active:'Actif', suspended:'Suspendu', expired:'Expiré',
  superAdmin:'Super-administrateur', admin:'Administrateur', reseller:'Revendeur',
  subReseller:'Sous-revendeur', client:'Client',
  totalClients:'Total clients', activeClients:'Actifs', traffic:'Trafic',
  expiresSoon:'Expire bientôt', myQuota:'Mon quota', unlimited:'Illimité',
  emptyClients:'Aucun client pour le moment', emptyClientsHint:'Créez votre premier client VPN — il sera immédiatement visible dans le terminal et le bot Telegram.',
  createClient:'Créer un client', connectionInfo:'Infos de connexion',
  credentialsNote:'Chaque consultation est journalisée. Les mots de passe panel ne sont jamais récupérables.',
  language:'Langue', saved:'Enregistré', save:'Enregistrer', deleted:'Supprimé', error:'Erreur',
  confirmDelete:'Supprimer définitivement ? Action confirmée et journalisée.',
  confirmBulk:(n,a)=>`${a} ${n} client(s) ? Chaque résultat sera rapporté honnêtement.`,
  created:'Créé', result:'Résultat', refunded:'Quota restitué (non-consommé uniquement)',
  serverSays:'Réponse du serveur', offline:'Vous êtes hors ligne — actions en pause, rien n’est perdu.',
  activeSessions:'Les sessions sont révoquées côté serveur à la déconnexion.',
  changePassword:'Changer mon mot de passe', currentPassword:'Mot de passe actuel',
  newPassword:'Nouveau mot de passe', passwordChanged:'Mot de passe changé — reconnectez-vous.',
  auditLog:'Journal d’audit', services:'Services', uptime:'Uptime', disk:'Disque',
  engines:'Moteurs sur ce VPS', installed:'installé', notInstalled:'non installé',
  unknown:'inconnu', refresh:'Rafraîchir', domain:'Domaine', port:'Port',
  panelAddress:'Adresse du panel', applyHonest:'Appliquer (les étapes exécutées sont listées, rien n’est simulé)', settingsSavedSafe:'Les paramètres du panel ont été enregistrés. Les étapes VPS/DNS/TLS restent manuelles ; les commandes techniques ne sont pas affichées ici.', manualVpsSteps:'Terminez les étapes DNS et TLS sur le VPS avec le guide d’installation privé.',
  done:'Exécuté', manualSteps:'Étapes manuelles restantes', dnsCheck:'Vérification DNS',
  certificate:'Certificat TLS', resolves:'Résout', pointsHere:'Pointe vers ce VPS',
  valid:'Valide', daysLeft:'jours restants', notAvailable:'indisponible ici',
  botToken:'Token du bot (via @BotFather)', botAdmins:'Admins Telegram autorisés',
  tgId:'ID Telegram', mappedAccount:'Compte panel', addAdmin:'Ajouter un admin',
  initSecret:'Initialiser / régénérer le secret de service', start:'Démarrer', stop:'Arrêter',
  restart:'Redémarrer', testApi:"Tester l'API Telegram", logs:'Journaux', logsPrivate:'Les journaux techniques bruts sont disponibles uniquement dans le terminal du VPS. Aucun journal technique n’est affiché ici.', botStatus:'État du bot',
  enabled:'Activé', disabled:'Désactivé', secretOnce:'Affiché une seule fois — copiez-le maintenant :',
  name:'Nom', host:'Hôte', kind:'Type', protocolsOnNode:'Protocoles sur ce nœud',
  allProtocols:'Tous les protocoles', assignToUser:'Autoriser pour un utilisateur', assigned:'Autorisés',
  localVps:'VPS local', external:'Externe', externalNote:'Les nœuds externes sont enregistrables et autorisables ; le provisioning y est honnêtement refusé dans cette version (documenté).',
  allowedProtocols:'Protocoles que cet utilisateur peut créer', explicit:'Liste explicite',
  defaultAll:'Tous (défaut)', setProtocols:"Enregistrer l'autorisation",
  grantHint:'Sans liste explicite = accès complet (défaut documenté). Enregistrer une liste exacte restreint côté serveur, partout.',
  attributed:'Attribué', distClients:'Distribué aux clients', distSubs:'Distribué aux sous-comptes',
  available:'Disponible', adjustQuota:'Ajuster le quota', resetPassword:'Réinitialiser le mot de passe',
  newTempPassword:'Nouveau mot de passe temporaire (affiché une fois)', deleteUser:'Supprimer le compte',
  duration:'Durée', max30:'Max 30 jours pour votre rôle', chooseProtocol:'Choisissez un protocole',
  chooseConfig:'Choisissez une configuration', noConfigForProtocol:'Aucune configuration disponible pour ce protocole — demandez au super-administrateur.',
  engine:'Moteur', trafficHonest:'Comptabilisation du trafic', suspendEngine:'Moteur',
  renewalOf:'Renouveler', daysShort:'j', byCreator:'Créé par', filterCreator:'Créateur',
  filterRole:'Rôle du créateur', bulkSuspend:'Suspendre la sélection', bulkResume:'Réactiver la sélection',
  bulkDelete:'Supprimer la sélection', clear:'Effacer', back:'Retour', mustContainAt:"Le nom doit contenir @",
  plainUsername:'3-32 car. : minuscules, chiffres, ._- (compte système Linux)',
  panelUsernameHint:"Le nom du compte panel doit contenir @",
  noResults:'Rien à afficher', perPage:'par page', page:'Page',
  confirmTitle:'Confirmation', yes:'Oui, confirmer', no:'Annuler',
  suspendedDone:'Suspendu', reactivatedDone:'Réactivé',
  selectAll:'Tout sélectionner', createdBy:'Créé par', actionsFor:'Actions pour',
  grantProtocols:'Autoriser les protocoles', assignNodes:'Nœuds autorisés',
  themeName:'Bleu océan', version:'Version',
  loginFailed:'Connexion refusée', required:'Obligatoire',
  hours:'h', accountSuspended:'Suspendu', quotaGb:'Quota (Go)',
  durationDays:'Durée (jours)', passwordForClient:'Mot de passe du client',
  uuidAuto:"L'UUID est généré automatiquement — jamais saisi.",
  trojanPassHint:'Laissez vide pour générer, ou saisissez (4-64 car., sans espace ni :).',
  connType:'Type de connexion', passwordRule:'4-64 car., sans espace ni « : »',
  connTypeHint:'direct = port 22 · payload = port 80 (injecteur HTTP) · ws-tls = 443 · all = les trois',
  cfgSshHint:'SSH n’a NI transport NI PATH — uniquement des ports. Le type de connexion se choisit à la création du client.',
  cfgPortsHint:'Ce protocole a seulement besoin des ports — ni transport, ni PATH.',
  botGuideTitle:'Guide d’installation — suis l’ordre, c’est fait en 2 minutes',
  botGuideSteps:'1) Dans Telegram, ouvre @BotFather → envoie /newbot → copie le token.\n2) Colle le token ci-dessous et clique Enregistrer — LE TOKEN D’ABORD.\n3) Clique Démarrer. Le secret de service est DÉJÀ configuré par l’installation (le bouton « Initialiser » ne sert qu’à le changer).\n4) Récupère ton ID numérique avec @userinfobot, puis ajoute-le dans « Admins Telegram autorisés » avec ton compte panel — LES IDS VIENNENT APRÈS LE TOKEN.\n5) Ouvre ton bot dans Telegram → envoie /start. C’est fini.',
  botTokenFirst:'Étape 1 — token du bot (via @BotFather). Colle-le et enregistre d’abord.',
  pathHint:'Optionnel, doit commencer par / (ws/xhttp uniquement)', pathConfigHint:'Fourni automatiquement par la configuration — seul le super admin peut le modifier.', sni:'SNI (optionnel)',
  cfgPathHint:'UN SEUL PATH par configuration — toute valeur (/vpn, /ws, /…) ou vide. Utilisé automatiquement à la création des clients depuis cette configuration.',
  security:'Sécurité', tls:'TLS (443)', none:'Aucun (80)',
  noPathForGrpc:"gRPC n'a pas de PATH — le nom de service est fixé par le moteur.",
  createAdmin:'Créer un administrateur', createReseller:'Créer un revendeur', createSubReseller:'Créer un sous-revendeur',
  canCreateSub:'Peut créer des sous-revendeurs (accordé par le super admin)',
  hierarchyNote:'Vous ne voyez que votre propre branche — appliqué côté serveur.',
  clientPage:'Client', backToList:'Retour aux clients',
  effectiveStatus:'Statut', createdAt:'Créé le', expiresAt:'Expire le',
  remainingOf:'restant sur', viewCreds:'Infos de connexion',
  engineAnswer:'Réponse du moteur', engineSafeDone:'Opération moteur terminée ; la sortie technique est disponible uniquement dans le terminal du VPS.',
  securityInfo:'Anti force brute progressif, reset quotidien (Africa/Douala). Sessions JWT, révocation côté serveur, mots de passe panel hachés bcrypt, identifiants VPN chiffrés, journal d’audit complet.',
}};
let LANG = localStorage.getItem('ct_lang') || 'en';
const t = (k) => (STR[LANG] && STR[LANG][k]) !== undefined ? STR[LANG][k] : (STR.en[k] !== undefined ? STR.en[k] : k);

/* ── session (in-memory navigation — §10: URL stays the bare domain) ─────── */
let TOKEN = localStorage.getItem('ct_token') || '';
let ME = null;               // {username, role}
let PAGE = 'login';          // internal page state — NEVER in the URL
let PAGE_ARG = null;         // e.g. client id for the detail page
let SESSION_EXPIRED = false;

async function api(method, path, body){
  if(!navigator.onLine) throw new Error(t('offline'));
  const res = await fetch(API + path, {
    method,
    headers: { 'Content-Type':'application/json', ...(TOKEN ? { Authorization:'Bearer ' + TOKEN } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if(res.status === 401){ SESSION_EXPIRED = true; doLogoutLocal(); throw new Error(t('error') + ' 401'); }
  const data = await res.json().catch(()=>({}));
  if(!res.ok){
    const code = res.headers.get('X-Error-Code') || data.error_code;
    const inc = res.headers.get('X-Incident-Id') || data.incident_id;
    const raw = (typeof data.detail === 'string' ? data.detail : data.detail?.message) || data.error || res.statusText;
    const e = new Error(localizedError(code, raw, inc)); e.status = res.status; e.data = data; e.code = code; e.incident = inc;
    throw e;
  }
  return data;
}

// Never echo raw technical details into the panel: paths, commands, SQL,
// systemd output and tracebacks stay in the private backend logs. Known error
// categories are translated; the incident reference allows support lookup.
const ERR_LOCAL = {
  en: {
    unexpected: 'An unexpected error occurred. The operation was not completed.',
    database: 'A database error occurred. The operation was not completed. Try again.',
    protocol: 'The engine could not complete this operation. Nothing was created or changed.',
    configuration: 'The external service configuration could not be applied. No changes were kept.',
    quota: 'Not enough quota for this operation.',
    permission: 'You are not allowed to perform this operation.',
    validation: 'The provided information is invalid. Please check it and try again.',
    dns: 'DNS resolution failed. Check the domain configuration on the VPS.',
    tls: 'The TLS certificate could not be checked.',
  },
  fr: {
    unexpected: "Une erreur est survenue pendant le traitement de votre demande. L’opération n’a pas pu être terminée.",
    database: "Une erreur de base de données est survenue. L’opération n’a pas pu être terminée. Réessayez.",
    protocol: "Le service du protocole n’a pas pu effectuer l’opération. Rien n’a été créé ou modifié.",
    configuration: "La configuration du service externe n’a pas pu être appliquée. Aucune modification n’a été conservée.",
    quota: "Quota insuffisant pour effectuer cette opération.",
    permission: "Vous n’êtes pas autorisé à effectuer cette opération.",
    validation: "Les informations fournies sont invalides. Vérifiez-les et réessayez.",
    dns: "La résolution DNS a échoué. Vérifiez la configuration du domaine sur le VPS.",
    tls: "Le certificat TLS n’a pas pu être vérifié.",
  },
};
function localizedError(code, raw, inc){
  const table = ERR_LOCAL[LANG] || ERR_LOCAL.en;
  const suffix = inc ? ` (incident ${inc})` : '';
  if(code && table[code]) return table[code] + suffix;
  const s = String(raw || '');
  if(/traceback|File "|line [0-9]+, in|SQL|sqlite|\/etc\/|\/home\/|\/root\/|systemctl|journalctl|nginx:|[A-Za-z]:\\/i.test(s)) {
    return table.unexpected + suffix;
  }
  return s + suffix;
}
function safeEngineDetail(value){
  const s = String(value || '');
  if(s.startsWith('engine_warning')) return localizedError(null, s, null);
  return t('engineSafeDone');
}
function doLogoutLocal(){ TOKEN=''; ME=null; localStorage.removeItem('ct_token'); PAGE='login'; }

/* ── toast / modal ───────────────────────────────────────────────────────── */
function toast(msg, type='success'){
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.innerHTML = `<div>${esc(msg)}</div>`;
  $('#toast-root').appendChild(el);
  setTimeout(()=> el.remove(), 4200);
}
function openModal(title, bodyHTML, footerHTML){
  $('#modal-root').innerHTML = `
    <div class="modal-backdrop" id="backdrop">
      <div class="modal" role="dialog" aria-modal="true">
        <header><h2>${esc(title)}</h2><button class="btn ghost" id="modal-close">✕</button></header>
        <div class="body">${bodyHTML}</div>
        <footer>${footerHTML || `<button class="btn" id="modal-cancel">${t('close')}</button>`}</footer>
      </div>
    </div>`;
  $('#modal-close').onclick = closeModal;
  const c = $('#modal-cancel'); if(c) c.onclick = closeModal;
  $('#backdrop').addEventListener('click', e=>{ if(e.target.id==='backdrop') closeModal(); });
  document.addEventListener('keydown', modalEscapeHandler);
}
function modalEscapeHandler(e){ if(e.key==='Escape') closeModal(); }
function closeModal(){
  $('#modal-root').innerHTML='';
  document.removeEventListener('keydown', modalEscapeHandler);
}
function confirmModal(title, message, onYes){
  openModal(title, `<p>${esc(message)}</p>`,
    `<button class="btn" id="cf-no">${t('no')}</button><button class="btn danger" id="cf-yes">${t('yes')}</button>`);
  $('#cf-no').onclick = closeModal;
  $('#cf-yes').onclick = ()=>{ closeModal(); onYes(); };
}

/* ── formatting ──────────────────────────────────────────────────────────── */
const fmtBytes = (n) => {
  if(n == null) return '∞';
  let v = n;
  for(const u of ['B','KB','MB','GB','TB']){ if(v < 1024 || u==='TB') return (u==='B'? v.toFixed(0): v.toFixed(1)) + ' ' + u; v /= 1024; }
};
const fmtDate = (d) => d ? new Date(d).toLocaleDateString(LANG==='fr'?'fr-FR':'en-GB') : '—';
const daysLeft = (d) => { if(!d) return null; return Math.ceil((new Date(d) - Date.now()) / 86400000); };
const roleLabel = (r) => t({super_admin:'superAdmin',admin:'admin',reseller:'reseller',sub_reseller:'subReseller',client:'client'}[r] || r);
const statusBadge = (s) => `<span class="badge ${s==='active'?'green':s==='expired'?'red':'amber'}">${t(s)||esc(s)}</span>`;

/* ── offline banner ──────────────────────────────────────────────────────── */
function updateOffline(){
  const b = $('#offline-banner');
  const off = !navigator.onLine;
  b.hidden = !off;
  if(off) b.textContent = t('offline');
}
window.addEventListener('online', ()=>{ updateOffline(); toast(LANG==='fr'?'Connexion rétablie':'Connection restored'); render(); });
window.addEventListener('offline', updateOffline);

/* ── data cache ──────────────────────────────────────────────────────────── */
let DATA = { clients:[], users:[], configs:[], specs:null, quota:null, overview:null, audit:null,
             nodes:[], bot:null, panelSettings:null, domainCheck:null, grantsTarget:null, clientDetail:null };
let clientFilter = { q:'', status:'', creator:'', creatorRole:'', page:1, per:10 };
let SELECTED = new Set();

async function loadBase(){
  const [specs, configs, quota] = await Promise.all([
    api('GET','/api/protocols/specs').catch(()=>null),
    api('GET','/api/configs/').catch(()=>[]),
    api('GET','/api/quotas/me').catch(()=>null),
  ]);
  DATA.specs = specs; DATA.configs = Array.isArray(configs)?configs:[]; DATA.quota = quota;
}
async function loadClients(){
  const r = await api('GET','/api/clients/?per=100').catch(()=>({items:[]}));
  DATA.clients = r.items || [];
}

/* ── sidebar ─────────────────────────────────────────────────────────────── */
function navDef(){
  const r = ME?.role;
  const items = [];
  items.push({sec:t('navMain')});
  items.push({page:'dashboard', label:t('dashboard'), ico:'◈'});
  items.push({page:'clients', label:t('clients'), ico:'◎'});
  if(r !== 'client'){
    items.push({sec:t('adminSection')});
    if(r === 'super_admin') items.push({page:'admins', label:t('admins'), ico:'♜'});
    if(r === 'super_admin' || r === 'admin') items.push({page:'resellers', label:t('resellers'), ico:'♙'});
    items.push({page:'subresellers', label:t('subResellers'), ico:'♟'});
    items.push({page:'grants', label:t('grants'), ico:'✓'});
    items.push({page:'nodes', label:t('nodes'), ico:'⬡'});
    items.push({page:'configs', label:t('configs'), ico:'▤'});
    items.push({page:'quotas', label:t('quotas'), ico:'▦'});
    items.push({page:'stats', label:t('stats'), ico:'↗'});
  }
  items.push({sec:t('systemSection')});
  if(r === 'super_admin') items.push({page:'bot', label:t('bot'), ico:'✦'});
  items.push({page:'settings', label:t('settings'), ico:'⚙'});
  items.push({page:'security', label:t('security'), ico:'⛨'});
  items.push({page:'domain', label:t('domainHttps'), ico:'🌐'});
  return items;
}

function layout(contentHTML){
  const nav = navDef().map(n=>{
    if(n.sec) return `<div class="section-label">${esc(n.sec)}</div>`;
    const active = (PAGE === n.page || (PAGE==='client' && n.page==='clients')) ? 'active' : '';
    return `<a data-nav="${n.page}" class="${active}"><span class="ico">${n.ico}</span>${esc(n.label)}</a>`;
  }).join('');
  return `<div class="layout">
    <aside class="sidebar" id="sidebar">
      <div class="brand">
        <h1>${t('product')}</h1>
        <div class="sig">🜲 PPS TECH 🜲</div>
        <p>${esc(ME?.username||'')} · ${roleLabel(ME?.role||'')}</p>
      </div>
      <nav class="nav">${nav}</nav>
      <div class="sidebar-footer">
        <button class="btn danger" id="logout-btn" style="width:100%">⏻ ${t('logout')}</button>
        <div class="sig">🜲 PPS TECH 🜲</div>
      </div>
    </aside>
    <div class="main">
      <div class="topbar">
        <button class="btn menu-toggle" id="menu-toggle">☰</button>
        <span class="pill"><span class="dot ${navigator.onLine?'on':'off'}"></span>${navigator.onLine?'Online':'Offline'}</span>
        <div class="spacer"></div>
        <select class="input" id="lang-select" style="width:auto">
          <option value="en" ${LANG==='en'?'selected':''}>EN</option>
          <option value="fr" ${LANG==='fr'?'selected':''}>FR</option>
        </select>
      </div>
      <main class="content" id="content">${contentHTML}</main>
    </div>
  </div>`;
}

function bindLayout(){
  $$('[data-nav]').forEach(a=> a.onclick = ()=>{ PAGE = a.dataset.nav; PAGE_ARG = null; render(); });
  const mt = $('#menu-toggle'); if(mt) mt.onclick = ()=> $('#sidebar').classList.toggle('open');
  const lo = $('#logout-btn');
  if(lo) lo.onclick = async ()=>{
    try{ await api('POST','/api/auth/logout'); }catch(e){ /* server revocation best-effort */ }
    doLogoutLocal(); render();
  };
  const ls = $('#lang-select');
  if(ls) ls.onchange = ()=>{ LANG = ls.value; localStorage.setItem('ct_lang', LANG); document.documentElement.lang = LANG; render(); };
}

/* ── pages ───────────────────────────────────────────────────────────────── */
function pageLogin(){
  return `<div class="login-wrap"><div class="login-card">
    <h1>${t('product')}</h1>
    <div class="sig">🜲 PPS TECH 🜲</div>
    ${SESSION_EXPIRED ? `<div class="error-text" style="text-align:center">${LANG==='fr'?'Session expirée — reconnectez-vous.':'Session expired — sign in again.'}</div>`:''}
    <p class="muted" style="text-align:center">${t('welcome')} — ${t('loginHint')}</p>
    <div class="field"><label>${t('username')}</label>
      <input class="input" id="login-user" autocomplete="username" placeholder="admin@domain"></div>
    <div class="field"><label>${t('password')}</label>
      <input class="input" id="login-pass" type="password" autocomplete="current-password" placeholder="••••••"></div>
    <div class="error-text" id="login-err"></div>
    <button class="btn primary" id="btn-login" style="width:100%;margin-top:6px">${t('login')}</button>
  </div></div>`;
}

function statCard(title, big, sub, cyan){
  return `<div class="card"><h3>${esc(title)}</h3><div class="big ${cyan?'cyan':''}">${big}</div><div class="muted">${sub||''}</div></div>`;
}

function pageDashboard(){
  const cl = DATA.clients;
  const activeN = cl.filter(c=>c.status==='active').length;
  const expiredN = cl.filter(c=>c.status==='expired').length;
  const soon = cl.filter(c=>{ const d=daysLeft(c.expires_at); return d!==null && d<=7 && d>=0; }).length;
  const usedTotal = cl.reduce((a,c)=>a+(c.used_bytes||0),0);
  const creators = [...new Set(cl.map(c=>c.creator).filter(x=>x && x!=='—'))];
  const creatorRoles = [...new Set(cl.map(c=>c.creator_role).filter(Boolean))];
  const q = clientFilter.q.toLowerCase();
  let list = cl.filter(c=>{
    if(q && !(c.username.toLowerCase().includes(q) || (c.config||'').toLowerCase().includes(q) || (c.creator||'').toLowerCase().includes(q))) return false;
    if(clientFilter.status && c.status !== clientFilter.status) return false;
    if(clientFilter.creator && c.creator !== clientFilter.creator) return false;
    if(clientFilter.creatorRole && (c.creator_role||'') !== clientFilter.creatorRole) return false;
    return true;
  });
  list.sort((a,b)=> (a.expires_at||'9').localeCompare(b.expires_at||'9'));
  const totalPages = Math.max(1, Math.ceil(list.length / clientFilter.per));
  clientFilter.page = Math.min(clientFilter.page, totalPages);
  const items = list.slice((clientFilter.page-1)*clientFilter.per, clientFilter.page*clientFilter.per);
  const selectable = ME?.role !== 'client';
  const allChecked = items.length && items.every(c=>SELECTED.has(c.id));

  const quotaCard = DATA.quota && DATA.quota.allocated_bytes != null
    ? statCard(t('myQuota'), fmtBytes(DATA.quota.remaining_bytes), `${t('used')}: ${fmtBytes(DATA.quota.used_bytes)} / ${fmtBytes(DATA.quota.allocated_bytes)}`, true)
    : statCard(t('myQuota'), t('unlimited'), '');

  const emptyState = `<div class="card empty-state">
      <div class="glyph">◎</div>
      <h2>${t('emptyClients')}</h2>
      <p class="muted">${t('emptyClientsHint')}</p>
      ${selectable?`<button class="btn primary" id="empty-create">+ ${t('createClient')}</button>`:''}
    </div>`;

  return `<div class="page-head">
      <h1>${t('dashboard')}</h1>
      ${selectable?`<button class="btn primary" id="btn-create-client">+ ${t('createClient')}</button>`:''}
    </div>
    <div class="grid cols4" style="margin-top:14px">
      ${statCard(t('totalClients'), cl.length, `${t('active')}: ${activeN} · ${t('expired')}: ${expiredN}`)}
      ${statCard(t('traffic'), fmtBytes(usedTotal), t('used'))}
      ${statCard(t('expiresSoon'), soon, `≤ 7 ${t('days')}`)}
      ${quotaCard}
    </div>
    <div class="card" style="margin-top:14px">
      ${cl.length === 0 ? emptyState : `
      <div class="filters">
        <input class="input" id="f-q" placeholder="${t('search')}" value="${esc(clientFilter.q)}">
        <select class="input" id="f-status">
          <option value="">${t('status')}: ${t('all')}</option>
          <option value="active" ${clientFilter.status==='active'?'selected':''}>${t('active')}</option>
          <option value="suspended" ${clientFilter.status==='suspended'?'selected':''}>${t('suspended')}</option>
          <option value="expired" ${clientFilter.status==='expired'?'selected':''}>${t('expired')}</option>
        </select>
        <select class="input" id="f-creator">
          <option value="">${t('filterCreator')}: ${t('all')}</option>
          ${creators.map(c=>`<option value="${esc(c)}" ${clientFilter.creator===c?'selected':''}>${esc(c)}</option>`).join('')}
        </select>
        <select class="input" id="f-role">
          <option value="">${t('filterRole')}: ${t('all')}</option>
          ${creatorRoles.map(r=>`<option value="${esc(r)}" ${clientFilter.creatorRole===r?'selected':''}>${roleLabel(r)}</option>`).join('')}
        </select>
        <button class="btn" id="f-reset">${t('clear')}</button>
      </div>
      ${SELECTED.size ? `<div class="bulkbar">
          <strong>${SELECTED.size}</strong> ${t('selected')}
          <button class="btn small warning" id="bulk-suspend">${t('bulkSuspend')}</button>
          <button class="btn small success" id="bulk-resume">${t('bulkResume')}</button>
          <button class="btn small danger" id="bulk-delete">${t('bulkDelete')}</button>
          <button class="btn small ghost" id="bulk-clear">${t('clear')}</button>
        </div>` : ''}
      <div class="table-wrap"><table>
        <thead><tr>
          ${selectable?`<th style="width:34px"><input type="checkbox" class="rowcheck" id="check-all" ${allChecked?'checked':''}></th>`:''}
          <th>${t('username')}</th><th>${t('protocol')}</th><th>${t('config')}</th>
          <th>${t('creator')}</th><th>${t('node')}</th><th>${t('status')}</th>
          <th>${t('quota')}</th><th>${t('used')}</th><th>${t('expiry')}</th><th>${t('actions')}</th>
        </tr></thead>
        <tbody>
        ${items.map(c=>{
          const d = daysLeft(c.expires_at); const warn = d!==null && d<=7 && d>=0;
          return `<tr>
            ${selectable?`<td><input type="checkbox" class="rowcheck rowck" data-id="${c.id}" ${SELECTED.has(c.id)?'checked':''}></td>`:''}
            <td><a data-open-client="${c.id}" style="cursor:pointer;font-weight:600">${esc(c.username)}</a></td>
            <td><span class="badge blue">${esc(c.protocol||'—')}</span></td>
            <td>${esc(c.config)}</td>
            <td>${esc(c.creator||'—')}${c.creator_role?`<div class="muted" style="font-size:11px">${roleLabel(c.creator_role)}</div>`:''}</td>
            <td>${esc(c.node||'Local VPS')}</td>
            <td>${statusBadge(c.status)}</td>
            <td>${fmtBytes(c.quota_bytes)}</td>
            <td>${fmtBytes(c.used_bytes)}</td>
            <td>${fmtDate(c.expires_at)} ${warn?`<span class="badge amber">${d}${t('daysShort')}</span>`:''}</td>
            <td><button class="btn small" data-open-client="${c.id}">${t('details')}</button></td>
          </tr>`;
        }).join('')}
        </tbody></table></div>
      <div class="pagination">
        <button class="btn small" id="pg-prev" ${clientFilter.page<=1?'disabled':''}>‹</button>
        <span class="muted">${clientFilter.page} / ${totalPages} · ${list.length}</span>
        <button class="btn small" id="pg-next" ${clientFilter.page>=totalPages?'disabled':''}>›</button>
      </div>`}
    </div>`;
}

function pageClient(){
  const c = DATA.clientDetail;
  if(!c) return `<p class="muted">${t('noResults')}</p>`;
  const pct = c.quota_bytes ? Math.min(100,(c.used_bytes||0)/c.quota_bytes*100) : 0;
  const d = daysLeft(c.expires_at);
  return `<div class="page-head">
      <h1>${esc(c.username)}</h1>
      <button class="btn" id="back-clients">‹ ${t('backToList')}</button>
    </div>
    <div class="detail-grid" style="margin-top:12px">
      <div class="card"><h3>${t('details')}</h3><dl class="kv">
        <dt>${t('status')}</dt><dd>${statusBadge(c.status)}</dd>
        <dt>${t('protocol')}</dt><dd><span class="badge blue">${esc(c.protocol||'—')}</span></dd>
        <dt>${t('config')}</dt><dd>${esc(c.config)}</dd>
        <dt>${t('node')}</dt><dd>${esc(c.node||'Local VPS')}</dd>
        <dt>${t('creator')}</dt><dd>${esc(c.creator||'—')}</dd>
        <dt>${t('createdAt')}</dt><dd>${fmtDate(c.created_at)}</dd>
        <dt>${t('expiresAt')}</dt><dd>${fmtDate(c.expires_at)} ${d!==null?`(${d} ${t('days')})`:''}</dd>
      </dl></div>
      <div class="card"><h3>${t('quota')}</h3>
        <div class="big cyan">${fmtBytes(c.used_bytes)} <span class="muted" style="font-size:14px">/ ${fmtBytes(c.quota_bytes)}</span></div>
        <div class="bar"><span style="width:${pct}%"></span></div>
        <p class="muted" style="margin-top:8px">${fmtBytes(c.remaining_bytes)} ${t('remainingOf')} ${fmtBytes(c.quota_bytes)}</p>
      </div>
    </div>
    <div class="card" style="margin-top:14px"><h3>${t('actions')}</h3>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px">
        <button class="btn" id="cd-creds">🔑 ${t('viewCreds')}</button>
        <button class="btn ${c.status==='active'?'warning':'success'}" id="cd-toggle">${c.status==='active'?t('suspend'):t('reactivate')}</button>
        <button class="btn" id="cd-quota">${t('adjustQuota')}</button>
        <button class="btn" id="cd-renew">${t('renew')}</button>
        <button class="btn danger" id="cd-delete">${t('delete')}</button>
      </div>
      <p class="hint">${t('credentialsNote')}</p>
    </div>`;
}

function userRolePage(role, titleKey, createKey){
  const users = DATA.users.filter(u=>u.role===role);
  const canCreate =
    (role==='admin' && ME.role==='super_admin') ||
    (role==='reseller' && (ME.role==='super_admin' || ME.role==='admin')) ||
    (role==='sub_reseller' && (ME.role==='super_admin' || (ME.role==='reseller' && ME.can_create_sub)));
  return `<div class="page-head">
      <h1>${t(titleKey)}</h1>
      ${canCreate?`<button class="btn primary" id="btn-create-user">+ ${t(createKey)}</button>`:''}
    </div>
    <p class="muted">${t('hierarchyNote')}</p>
    <div class="card" style="margin-top:12px">
    ${users.length===0?`<p class="muted">${t('noResults')}</p>`:`
    <div class="table-wrap"><table>
      <thead><tr><th>${t('username')}</th><th>${t('status')}</th><th>${t('creator')}</th>
        <th>${t('quota')}</th><th>${t('available')}</th><th>${t('expiry')}</th><th>${t('actions')}</th></tr></thead>
      <tbody>${users.map(u=>`<tr>
        <td><strong>${esc(u.username)}</strong>${u.can_create_sub?` <span class="badge blue">+sub</span>`:''}</td>
        <td>${statusBadge(u.status)}</td>
        <td>${esc(u.parent||'—')}</td>
        <td>${u.attributed_bytes==null?t('unlimited'):fmtBytes(u.attributed_bytes)}</td>
        <td><strong>${u.remaining_bytes==null?t('unlimited'):fmtBytes(u.remaining_bytes)}</strong></td>
        <td>${fmtDate(u.expires_at)} ${u.expired?statusBadge('expired'):''}</td>
        <td style="display:flex;gap:6px;flex-wrap:wrap">
          <button class="btn small" data-u-quota="${u.id}">${t('adjustQuota')}</button>
          ${ME.role==='super_admin'?`<button class="btn small" data-u-reset="${u.id}">${t('resetPassword')}</button>
          <button class="btn small ${u.status==='active'?'warning':'success'}" data-u-toggle="${u.id}">${u.status==='active'?t('suspend'):t('reactivate')}</button>
          <button class="btn small" data-u-del="${u.id}">${t('delete')}</button>`:''}
        </td></tr>`).join('')}</tbody></table></div>`}
    </div>`;
}

function pageGrants(){
  const users = DATA.users.filter(u=>u.role!=='super_admin' && u.role!=='client');
  return `<div class="page-head"><h1>${t('grants')}</h1></div>
  <p class="muted">${t('grantHint')}</p>
  <div class="card" style="margin-top:12px">
    ${users.length===0?`<p class="muted">${t('noResults')}</p>`:`
    <div class="table-wrap"><table>
    <thead><tr><th>${t('username')}</th><th>${t('role')}</th><th>${t('allowedProtocols')}</th><th>${t('actions')}</th></tr></thead>
    <tbody>${users.map(u=>`<tr>
      <td><strong>${esc(u.username)}</strong></td>
      <td>${roleLabel(u.role)}</td>
      <td>${u.protocols_explicit
          ? (u.protocols||[]).map(p=>`<span class="badge blue">${esc(p)}</span>`).join(' ')
          : `<span class="badge">${t('defaultAll')}</span>`}</td>
      <td>${ME.role==='super_admin'?`<button class="btn small" data-grant="${u.id}">${t('grantProtocols')}</button>`:'—'}</td>
    </tr>`).join('')}</tbody></table></div>`}
  </div>`;
}

function pageNodes(){
  const nodes = DATA.nodes || [];
  const su = ME.role==='super_admin';
  return `<div class="page-head">
    <h1>${t('nodes')}</h1>
    ${su?`<button class="btn primary" id="btn-create-node">+ ${t('create')}</button>`:''}
  </div>
  <p class="muted">${t('externalNote')}</p>
  <div class="grid cols2" style="margin-top:12px">
  ${nodes.map(n=>`<div class="card">
    <div style="display:flex;justify-content:space-between;align-items:center">
      <strong>${esc(n.name)}</strong>
      <span class="badge ${n.kind==='local'?'blue':''}">${n.kind==='local'?t('localVps'):t('external')}</span>
    </div>
    <dl class="kv" style="margin-top:10px">
      <dt>${t('host')}</dt><dd>${esc(n.host)}</dd>
      <dt>${t('status')}</dt><dd>${statusBadge(n.status)}</dd>
      <dt>${t('protocolsOnNode')}</dt><dd>${(n.protocols&&n.protocols.length)?n.protocols.map(p=>`<span class="badge blue">${esc(p)}</span>`).join(' '):t('allProtocols')}</dd>
      ${su?`<dt>${t('assigned')}</dt><dd>${n.assigned_users??'—'}</dd>`:''}
    </dl>
    ${su && n.kind!=='local'?`<div style="display:flex;gap:6px;margin-top:10px">
      <button class="btn small" data-node-assign="${n.id}">${t('assignToUser')}</button>
      <button class="btn small danger" data-node-del="${n.id}">${t('delete')}</button>
    </div>`:''}
    ${su && n.kind==='local'?`<div style="margin-top:10px"><button class="btn small" data-node-assign="${n.id}">${t('assignToUser')}</button></div>`:''}
  </div>`).join('') || `<p class="muted">${t('noResults')}</p>`}
  </div>`;
}

function pageConfigs(){
  const su = ME.role==='super_admin';
  const cfgs = DATA.configs;
  return `<div class="page-head">
    <h1>${t('configs')}</h1>
    ${su?`<button class="btn primary" id="btn-create-config">+ ${t('create')}</button>`:''}
  </div>
  ${su?'':`<p class="muted">${LANG==='fr'?'Confidentiel — seul le nom est visible pour votre rôle.':'Confidential — only the name is shown for your role.'}</p>`}
  <div class="config-grid" style="margin-top:12px">
  ${cfgs.map(c=>`<div class="card">
    <strong>${esc(c.name)}</strong>
    ${su?`<dl class="kv" style="margin-top:10px">
      <dt>${t('protocol')}</dt><dd>${esc(c.protocol)}</dd>
      <dt>${t('transport')}</dt><dd>${esc(c.transport||'—')}</dd>
      <dt>${t('path')}</dt><dd>${esc(c.path||'—')}</dd>
      <dt>${t('ports')}</dt><dd>${esc(c.ports||'—')}</dd>
    </dl><button class="btn small" style="margin-top:10px" data-cfg-edit="${c.id}">${t('edit')}</button>`:`<p class="muted">${LANG==='fr'?'Configuration autorisée pour votre compte.':'Configuration authorized for your account.'}</p>`}
  </div>`).join('') || `<p class="muted">${t('noResults')}</p>`}
  </div>`;
}

function pageQuotas(){
  const q = DATA.quota;
  return `<div class="page-head"><h1>${t('quotas')}</h1></div>
  ${q && q.allocated_bytes != null ? `<div class="card" style="margin-top:12px">
    <h3>${t('myQuota')}</h3>
    <div class="big cyan">${fmtBytes(q.remaining_bytes)} <span class="muted" style="font-size:14px">/ ${fmtBytes(q.allocated_bytes)}</span></div>
    <div class="bar" style="margin-top:8px"><span style="width:${Math.min(100,(q.used_bytes||0)/(q.allocated_bytes||1)*100)}%"></span></div>
    <p class="muted" style="margin-top:8px">${t('used')}: ${fmtBytes(q.used_bytes)} · ${t('remaining')}: ${fmtBytes(q.remaining_bytes)}</p>
  </div>` : `<div class="card" style="margin-top:12px"><p class="muted">${t('unlimited')}</p></div>`}
  <div class="card" style="margin-top:14px"><h3>${t('clients')}</h3>
    ${DATA.clients.map(c=>`<div style="margin-bottom:12px">
      <div style="display:flex;justify-content:space-between;font-size:13px">
        <span>${esc(c.username)} <span class="badge blue">${esc(c.protocol||'')}</span></span>
        <span class="muted">${fmtBytes(c.used_bytes)} / ${fmtBytes(c.quota_bytes)}</span></div>
      <div class="bar" style="margin-top:5px"><span style="width:${c.quota_bytes?Math.min(100,(c.used_bytes||0)/c.quota_bytes*100):0}%"></span></div>
    </div>`).join('') || `<p class="muted">${t('noResults')}</p>`}
  </div>`;
}

function pageStats(){
  const cl = DATA.clients;
  const byProto = {};
  cl.forEach(c=>{ const p=c.protocol||'—'; byProto[p]=byProto[p]||{n:0,used:0}; byProto[p].n++; byProto[p].used+=c.used_bytes||0; });
  return `<div class="page-head"><h1>${t('stats')}</h1></div>
  <div class="grid cols2" style="margin-top:12px">
    <div class="card"><h3>${t('traffic')} — ${t('clients')}</h3>
    ${cl.map(c=>`<div style="margin-bottom:12px">
      <div style="display:flex;justify-content:space-between;font-size:13px">
        <span>${esc(c.username)}</span><span class="muted">${fmtBytes(c.used_bytes)} / ${fmtBytes(c.quota_bytes)}</span></div>
      <div class="bar" style="margin-top:5px"><span style="width:${c.quota_bytes?Math.min(100,(c.used_bytes||0)/c.quota_bytes*100):0}%"></span></div>
    </div>`).join('') || `<p class="muted">${t('noResults')}</p>`}</div>
    <div class="card"><h3>${t('protocol')}</h3>
    ${Object.entries(byProto).map(([p,v])=>`<div style="display:flex;justify-content:space-between;padding:7px 0;border-bottom:1px solid var(--border)">
      <span><span class="badge blue">${esc(p)}</span> × ${v.n}</span><span class="muted">${fmtBytes(v.used)}</span></div>`).join('') || `<p class="muted">${t('noResults')}</p>`}
    <p class="hint">${LANG==='fr'?'Trafic mesuré réel — jamais simulé. Limites documentées par protocole.':'Really measured traffic — never simulated. Per-protocol limits documented.'}</p>
    </div>
  </div>`;
}

function pageBot(){
  const b = DATA.bot || {};
  return `<div class="page-head"><h1>${t('bot')}</h1></div>
  <div class="card" style="margin-top:12px"><h3>${t('botGuideTitle')}</h3>
    <p class="hint" style="white-space:pre-line;line-height:1.7">${t('botGuideSteps')}</p></div>
  <div class="grid cols2" style="margin-top:12px">
    <div class="card"><h3>${t('botStatus')}</h3><dl class="kv">
      <dt>${t('status')}</dt><dd><span class="badge ${b.enabled?'green':'red'}">${b.enabled?t('enabled'):t('disabled')}</span></dd>
      <dt>Token</dt><dd>${b.has_token?'✓':'—'}</dd>
      <dt>Secret</dt><dd>${b.secret_configured?'✓':'—'}</dd>
      <dt>Service</dt><dd>${b.service_error?esc(localizedError(b.error_code,b.service_error,b.incident_id)):esc(b.service||'—')}</dd>
    </dl>
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px">
      <button class="btn small success" id="bot-start">${t('start')}</button>
      <button class="btn small warning" id="bot-stop">${t('stop')}</button>
      <button class="btn small" id="bot-restart">${t('restart')}</button>
      <button class="btn small" id="bot-test">${t('testApi')}</button>
      <button class="btn small" id="bot-logs">${t('logs')}</button>
    </div></div>
    <div class="card"><h3>${t('settings')}</h3>
      <div class="field"><label>${t('botToken')}</label><input class="input" id="bot-token" placeholder="123456:ABC-DEF…">
        <div class="hint">${t('botTokenFirst')}</div></div>
      <label class="checkbox-row"><input type="checkbox" id="bot-enabled" ${b.enabled?'checked':''}> ${t('enabled')}</label>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px">
        <button class="btn primary" id="bot-save">${t('save')}</button>
        <button class="btn" id="bot-init">${t('initSecret')}</button>
      </div>
    </div>
  </div>
  <div class="card" style="margin-top:14px"><h3>${t('botAdmins')}</h3>
    <div class="table-wrap"><table><thead><tr><th>${t('tgId')}</th><th>${t('mappedAccount')}</th><th></th></tr></thead>
    <tbody>${(b.admins||[]).map((a,i)=>`<tr><td>${a.tg_id}</td><td>${esc(a.username)}</td>
      <td><button class="btn small danger" data-botadmin-del="${i}">${t('delete')}</button></td></tr>`).join('')
      || `<tr><td colspan="3" class="muted">${t('noResults')}</td></tr>`}</tbody></table></div>
    <div class="filters" style="margin-top:12px;grid-template-columns:1fr 1fr auto">
      <input class="input" id="ba-tgid" placeholder="${t('tgId')}" type="number">
      <select class="input" id="ba-user">${DATA.users.filter(u=>u.role!=='client'&&u.status==='active').map(u=>`<option value="${u.id}">${esc(u.username)} (${roleLabel(u.role)})</option>`).join('')}</select>
      <button class="btn primary" id="ba-add">${t('addAdmin')}</button>
    </div>
  </div>`;
}

function pageSettings(){
  const o = DATA.overview || {};
  return `<div class="page-head"><h1>${t('settings')}</h1></div>
  <div class="grid cols2" style="margin-top:12px">
    <div class="card"><h3>${t('profile')}</h3><dl class="kv">
      <dt>${t('username')}</dt><dd>${esc(ME?.username||'')}</dd>
      <dt>${t('role')}</dt><dd>${roleLabel(ME?.role||'')}</dd>
      <dt>${t('version')}</dt><dd>${esc(o.version||'—')}</dd>
    </dl></div>
    <div class="card"><h3>${t('language')}</h3>
      <div class="field"><select class="input" id="set-lang">
        <option value="en" ${LANG==='en'?'selected':''}>English</option>
        <option value="fr" ${LANG==='fr'?'selected':''}>Français</option></select></div>
      <button class="btn primary" id="set-lang-save">${t('save')}</button>
      <p class="hint">${t('themeName')} — 🜲 PPS TECH 🜲</p>
    </div>
  </div>`;
}

function pageSecurity(){
  const o = DATA.overview || {};
  const svcs = o.services || [];
  const eng = o.engines || {};
  return `<div class="page-head"><h1>${t('security')}</h1></div>
  <div class="grid cols2" style="margin-top:12px">
    <div class="card"><h3>${t('changePassword')}</h3>
      <div class="field"><label>${t('currentPassword')}</label><input class="input" type="password" id="cp-cur"></div>
      <div class="field"><label>${t('newPassword')}</label><input class="input" type="password" id="cp-new"></div>
      <button class="btn primary" id="cp-save">${t('changePassword')}</button>
      <p class="hint">${t('activeSessions')}</p>
    </div>
    <div class="card"><h3>${t('security')}</h3><p class="muted">${t('securityInfo')}</p></div>
  </div>
  <div class="card" style="margin-top:14px"><h3>${t('services')}</h3>
    <div class="table-wrap"><table><thead><tr><th>${t('name')}</th><th>${t('status')}</th></tr></thead>
    <tbody>${svcs.map(s=>`<tr><td>${esc(s.name)}</td>
      <td><span class="badge ${s.status==='active'?'green':s.status==='unavailable'?'':'red'}">${esc(s.status)}</span></td></tr>`).join('')}</tbody></table></div>
    <p class="muted" style="margin-top:8px">${t('uptime')}: ${esc(o.uptime||'—')} · ${t('disk')}: ${o.disk?`${o.disk.used_gb||'?'}/${o.disk.total_gb||'?'} GB`:'—'}</p>
  </div>
  <div class="card" style="margin-top:14px"><h3>${t('engines')}</h3>
    <div style="display:flex;gap:8px;flex-wrap:wrap">
    ${Object.entries(eng).map(([p,s])=>`<span class="badge ${s==='installed'?'green':''}">${esc(p)}: ${s==='installed'?t('installed'):s==='not-installed'?t('notInstalled'):t('unknown')}</span>`).join('')}
    </div>
  </div>
  ${ME.role==='super_admin'?`<div class="card" style="margin-top:14px"><h3>${t('auditLog')}</h3>
    <div class="table-wrap"><table><thead><tr><th>Date</th><th>Action</th><th>Target</th><th>IP</th></tr></thead>
    <tbody>${((DATA.audit&&DATA.audit.items)||[]).slice(0,25).map(a=>`<tr>
      <td class="muted">${fmtDate(a.created_at)}</td><td>${esc(a.action)}</td>
      <td class="muted">${esc(a.target_type||'')} ${esc((a.target_id||'').slice(0,8))}</td>
      <td class="muted">${esc(a.ip||'')}</td></tr>`).join('') || `<tr><td colspan="4" class="muted">${t('noResults')}</td></tr>`}</tbody></table></div>
  </div>`:''}`;
}

function pageDomain(){
  const ps = DATA.panelSettings || {};
  const dc = DATA.domainCheck || {};
  return `<div class="page-head"><h1>${t('domainHttps')}</h1></div>
  <div class="grid cols2" style="margin-top:12px">
    <div class="card"><h3>${t('panelAddress')}</h3><dl class="kv">
      <dt>${t('domain')}</dt><dd>${esc(ps.domain||'—')}</dd>
      <dt>${t('port')}</dt><dd>${esc(ps.port||'—')}</dd>
    </dl>
    ${ME.role==='super_admin'?`
      <div class="field" style="margin-top:12px"><label>${t('domain')}</label><input class="input" id="pd-domain" value="${esc(ps.domain||'')}"></div>
      <div class="field"><label>${t('port')}</label><input class="input" id="pd-port" type="number" value="${esc(ps.port||443)}"></div>
      <button class="btn primary" id="pd-save">${t('applyHonest')}</button>
      <div id="pd-result"></div>`:''}
    </div>
    <div class="card"><h3>${t('dnsCheck')} · ${t('certificate')}</h3>
      <button class="btn" id="dc-run">${t('refresh')}</button>
      <div id="dc-result" style="margin-top:12px">
      ${dc.dns?`<dl class="kv">
        <dt>${t('resolves')}</dt><dd>${dc.dns.resolves?dc.dns.addresses.map(esc).join(', '):`<span class="badge red">${esc(dc.dns.error?localizedError(dc.dns.error_code,dc.dns.error,dc.dns.incident_id):t('noResults'))}</span>`}</dd>
        <dt>${t('pointsHere')}</dt><dd>${dc.dns.points_here===true?'✓':dc.dns.points_here===false?'✗ ('+esc(dc.dns.server_ip||'?')+')':'—'}</dd>
        <dt>${t('certificate')}</dt><dd>${dc.certificate&&dc.certificate.valid?`${t('valid')} — ${dc.certificate.days_left} ${t('daysLeft')}`:`<span class="badge red">${esc(dc.certificate&&dc.certificate.error?localizedError(dc.certificate.error_code,dc.certificate.error,dc.certificate.incident_id):t('notAvailable'))}</span>`}</dd>
      </dl>`:`<p class="muted">—</p>`}
      <p class="hint">${LANG==='fr'?'Vérifications réelles exécutées maintenant — un échec est rapporté, jamais simulé.':'Real checks executed now — a failure is reported, never simulated.'}</p>
      </div>
    </div>
  </div>`;
}

/* ── main render ─────────────────────────────────────────────────────────── */
async function render(){
  updateOffline();
  document.documentElement.lang = LANG;
  if(!TOKEN){ $('#app').innerHTML = pageLogin(); bindLogin(); return; }
  if(!ME){
    try{
      const me = await api('GET','/api/auth/me');
      ME = { username: me.username, role: me.role, can_create_sub: me.can_create_sub };
    }catch(e){ doLogoutLocal(); $('#app').innerHTML = pageLogin(); bindLogin(); return; }
  }
  $('#app').innerHTML = layout(`<div style="display:flex;justify-content:center;padding:40px"><span class="spinner"></span></div>`);
  bindLayout();
  try{ await loadBase(); }catch(e){ /* cached */ }
  let html = '';
  try{
    switch(PAGE){
      case 'dashboard': await loadClients(); html = pageDashboard(); break;
      case 'clients': await loadClients(); html = pageDashboard(); break;
      case 'client': html = pageClient(); break;
      case 'admins': case 'resellers': case 'subresellers':
        await loadUsers();
        html = PAGE==='admins' ? userRolePage('admin','admins','createAdmin')
             : PAGE==='resellers' ? userRolePage('reseller','resellers','createReseller')
             : userRolePage('sub_reseller','subResellers','createSubReseller');
        break;
      case 'grants': await loadUsers(); html = pageGrants(); break;
      case 'nodes': await loadNodes(); html = pageNodes(); break;
      case 'configs': html = pageConfigs(); break;
      case 'quotas': await loadClients(); html = pageQuotas(); break;
      case 'stats': await loadClients(); html = pageStats(); break;
      case 'bot': await loadBot(); html = pageBot(); break;
      case 'settings': DATA.overview = await api('GET','/api/system/overview').catch(()=>({})); html = pageSettings(); break;
      case 'security':
        DATA.overview = await api('GET','/api/system/overview').catch(()=>({}));
        if(ME.role==='super_admin') DATA.audit = await api('GET','/api/audit/?per=25').catch(()=>null);
        html = pageSecurity(); break;
      case 'domain':
        DATA.panelSettings = await api('GET','/api/settings/panel').catch(()=>({}));
        html = pageDomain(); break;
      default: html = pageDashboard();
    }
  }catch(e){ html = `<div class="card"><p class="muted">${t('error')}: ${esc(e.message)}</p></div>`; }
  $('#app').innerHTML = layout(html);
  bindLayout(); bindPage();
}

function parseJwt(tok){
  try{
    const p = JSON.parse(atob(tok.split('.')[1].replace(/-/g,'+').replace(/_/g,'/')));
    return { sub:p.sub, role:p.role, username:p.username };
  }catch(e){ return {}; }
}

async function loadUsers(){
  const r = await api('GET','/api/users/?per=100').catch(()=>({items:[]}));
  DATA.users = r.items || [];
}
async function loadNodes(){
  DATA.nodes = await api('GET','/api/nodes/').catch(()=>[]);
}
async function loadBot(){
  const [st, us] = await Promise.all([
    api('GET','/api/bot/status').catch(()=>({})),
    api('GET','/api/users/?per=100').catch(()=>({items:[]})),
  ]);
  DATA.bot = st; DATA.users = us.items || [];
}

/* ── bindings ────────────────────────────────────────────────────────────── */
function bindLogin(){
  const btn = $('#btn-login');
  const go = async ()=>{
    const u = $('#login-user').value.trim(), p = $('#login-pass').value;
    const err = $('#login-err'); err.textContent='';
    if(!u || !p){ err.textContent = t('required'); return; }
    btn.disabled = true;
    try{
      const r = await api('POST','/api/auth/login',{ username:u, password:p });
      TOKEN = r.access_token; localStorage.setItem('ct_token', TOKEN);
      ME = { username:r.username, role:r.role }; SESSION_EXPIRED=false;
      PAGE='dashboard'; PAGE_ARG=null;
      render();
    }catch(e){ err.textContent = e.message || t('loginFailed'); }
    finally{ btn.disabled=false; }
  };
  btn.onclick = go;
  $('#login-pass').addEventListener('keydown', e=>{ if(e.key==='Enter') go(); });
  $('#login-user').addEventListener('keydown', e=>{ if(e.key==='Enter') $('#login-pass').focus(); });
}

function bindPage(){
  // dashboard + clients list
  const bc = $('#btn-create-client'); if(bc) bc.onclick = openCreateClient;
  const ec = $('#empty-create'); if(ec) ec.onclick = openCreateClient;
  $$('[data-open-client]').forEach(b=> b.onclick = async ()=>{
    PAGE_ARG = b.dataset.openClient;
    DATA.clientDetail = await api('GET',`/api/clients/${PAGE_ARG}`).catch(()=>null);
    PAGE='client'; render();
  });
  const fq = $('#f-q'); if(fq) fq.addEventListener('input', ()=>{ clientFilter.q=fq.value; clientFilter.page=1; clearTimeout(fq._t); fq._t=setTimeout(render,300); });
  const fs = $('#f-status'); if(fs) fs.onchange=()=>{ clientFilter.status=fs.value; clientFilter.page=1; render(); };
  const fc = $('#f-creator'); if(fc) fc.onchange=()=>{ clientFilter.creator=fc.value; clientFilter.page=1; render(); };
  const fr2 = $('#f-role'); if(fr2) fr2.onchange=()=>{ clientFilter.creatorRole=fr2.value; clientFilter.page=1; render(); };
  const fr = $('#f-reset'); if(fr) fr.onclick=()=>{ clientFilter={q:'',status:'',creator:'',creatorRole:'',page:1,per:10}; render(); };
  const pp = $('#pg-prev'); if(pp) pp.onclick=()=>{ clientFilter.page--; render(); };
  const pn = $('#pg-next'); if(pn) pn.onclick=()=>{ clientFilter.page++; render(); };
  const ca = $('#check-all'); if(ca) ca.onchange=()=>{
    $$('.rowck').forEach(x=>{ x.checked = ca.checked; if(ca.checked) SELECTED.add(x.dataset.id); else SELECTED.delete(x.dataset.id); });
    render();
  };
  $$('.rowck').forEach(x=> x.onchange=()=>{ if(x.checked) SELECTED.add(x.dataset.id); else SELECTED.delete(x.dataset.id); render(); });
  const bcl = $('#bulk-clear'); if(bcl) bcl.onclick=()=>{ SELECTED.clear(); render(); };
  const bs = $('#bulk-suspend'); if(bs) bs.onclick=()=> runBulk('suspend', t('suspend'));
  const br = $('#bulk-resume'); if(br) br.onclick=()=> runBulk('resume', t('reactivate'));
  const bd = $('#bulk-delete'); if(bd) bd.onclick=()=> runBulk('delete', t('delete'));

  // client page
  const back = $('#back-clients'); if(back) back.onclick=()=>{ PAGE='clients'; PAGE_ARG=null; render(); };
  const c = DATA.clientDetail;
  if(PAGE==='client' && c){
    $('#cd-creds').onclick = ()=> openCredentials(c.id);
    $('#cd-toggle').onclick = async ()=>{
      const act = c.status==='active' ? 'suspend' : 'resume';
      try{
        const r = await api('POST',`/api/clients/${c.id}/${act}`);
        toast(`${act==='suspend'?t('suspendedDone'):t('reactivatedDone')}${r.engine?` — ${safeEngineDetail(r.engine)}`:''}`);
        DATA.clientDetail = await api('GET',`/api/clients/${c.id}`); render();
      }catch(e){ toast(e.message,'error'); }
    };
    $('#cd-quota').onclick = ()=> openQuotaEdit(c);
    $('#cd-renew').onclick = ()=> openRenew(c);
    $('#cd-delete').onclick = ()=> confirmModal(t('delete'), t('confirmDelete'), async ()=>{
      try{
        const r = await api('DELETE',`/api/clients/${c.id}`);
        toast(t('deleted') + (r.refunded_bytes ? ` — ${t('refunded')}: ${fmtBytes(r.refunded_bytes)}` : ''));
        PAGE='clients'; DATA.clientDetail=null; render();
      }catch(e){ toast(e.message,'error'); }
    });
  }

  // users pages
  const bcu = $('#btn-create-user');
  if(bcu) bcu.onclick = ()=>{
    const role = PAGE==='admins'?'admin':PAGE==='resellers'?'reseller':'sub_reseller';
    openCreateUser(role);
  };
  $$('[data-u-quota]').forEach(b=> b.onclick=()=>{
    const u = DATA.users.find(x=>x.id===b.dataset.uQuota); if(u) openUserQuota(u);
  });
  $$('[data-u-reset]').forEach(b=> b.onclick=()=> confirmModal(t('resetPassword'), t('confirmDelete'), async ()=>{
    try{
      const r = await api('POST',`/api/users/${b.dataset.uReset}/reset-password`,{});
      openModal(t('newTempPassword'), `<pre class="conn">${esc(r.temporary_password)}</pre><p class="hint">${t('credentialsNote')}</p>`);
    }catch(e){ toast(e.message,'error'); }
  }));
  $$('[data-u-toggle]').forEach(b=> b.onclick=async ()=>{
    const u = DATA.users.find(x=>x.id===b.dataset.uToggle); if(!u) return;
    try{ await api('PATCH',`/api/users/${u.id}`,{status: u.status==='active'?'suspended':'active'}); toast(t('saved')); render(); }
    catch(e){ toast(e.message,'error'); }
  });
  $$('[data-u-del]').forEach(b=> b.onclick=()=> confirmModal(t('deleteUser'), t('confirmDelete'), async ()=>{
    try{ await api('DELETE',`/api/users/${b.dataset.uDel}`); toast(t('deleted')); render(); }
    catch(e){ toast(e.message,'error'); }
  }));

  // grants
  $$('[data-grant]').forEach(b=> b.onclick=()=>{
    const u = DATA.users.find(x=>x.id===b.dataset.grant); if(u) openGrantsModal(u);
  });

  // nodes
  const bcn = $('#btn-create-node'); if(bcn) bcn.onclick = openCreateNode;
  $$('[data-node-assign]').forEach(b=> b.onclick=()=> openNodeAssign(b.dataset.nodeAssign));
  $$('[data-node-del]').forEach(b=> b.onclick=()=> confirmModal(t('delete'), t('confirmDelete'), async ()=>{
    try{ await api('DELETE',`/api/nodes/${b.dataset.nodeDel}`); toast(t('deleted')); render(); }
    catch(e){ toast(e.message,'error'); }
  }));

  // configs
  const bcc = $('#btn-create-config'); if(bcc) bcc.onclick = openCreateConfig;
  $$('[data-cfg-edit]').forEach(b=> b.onclick=()=> openEditConfig(b.dataset.cfgEdit));

  // bot
  if(PAGE==='bot') bindBot();

  // settings
  const sls = $('#set-lang-save');
  if(sls) sls.onclick = ()=>{ LANG = $('#set-lang').value; localStorage.setItem('ct_lang',LANG); toast(t('saved')); render(); };

  // security
  const cps = $('#cp-save');
  if(cps) cps.onclick = async ()=>{
    try{
      await api('POST','/api/auth/change-password',{current_password:$('#cp-cur').value,new_password:$('#cp-new').value});
      toast(t('passwordChanged')); doLogoutLocal(); render();
    }catch(e){ toast(e.message,'error'); }
  };

  // domain
  const pds = $('#pd-save');
  if(pds) pds.onclick = async ()=>{
    try{
      const r = await api('PUT','/api/settings/panel',{domain:$('#pd-domain').value.trim(),port:parseInt($('#pd-port').value,10)||443,path:'/'});
      $('#pd-result').innerHTML = `
        <p class="hint" style="color:var(--green)">${t('settingsSavedSafe')}</p>
        <p class="hint">${t('manualVpsSteps')}</p>`;
    }catch(e){ toast(e.message,'error'); }
  };
  const dcr = $('#dc-run');
  if(dcr) dcr.onclick = async ()=>{
    dcr.disabled=true;
    try{ DATA.domainCheck = await api('GET','/api/system/domain-check'); render(); }
    catch(e){ toast(e.message,'error'); dcr.disabled=false; }
  };
}

async function runBulk(action, label){
  const ids = [...SELECTED];
  confirmModal(t('confirmTitle'), t('confirmBulk')(ids.length, label), async ()=>{
    try{
      const r = await api('POST','/api/clients/bulk',{action, ids});
      const fails = r.results.filter(x=>!x.ok);
      toast(`${label}: ${r.done}/${r.total}` + (fails.length?` — ${fails.map(f=>localizedError(f.error_code,f.error,f.incident_id)).join(' · ')}`:''));
      SELECTED.clear(); render();
    }catch(e){ toast(e.message,'error'); }
  });
}

/* ── create client (dynamic, per-protocol, owner-validated fields) ───────── */
async function openCreateClient(){
  if(!DATA.specs){ toast(t('error'),'error'); return; }
  const specs = DATA.specs;
  if(!specs.creation_wired.length){ toast(t('noConfigForProtocol'),'error'); return; }
  const protoOpts = specs.creation_wired.map(p=>`<option value="${p}">${p}</option>`).join('');
  const nodeOpts = (specs.nodes||[]).map(n=>`<option value="${n.id}">${esc(n.name)}${n.kind!=='local'?' ('+t('external')+')':''}</option>`).join('');
  openModal(t('createClient'), `
    <div class="field"><label>${t('protocol')}</label>
      <select class="input" id="nc-proto">${protoOpts}</select></div>
    <div class="field"><label>${t('config')}</label>
      <select class="input" id="nc-config"></select>
      <div class="hint" id="nc-config-hint"></div></div>
    <div class="field"><label>${t('node')}</label>
      <select class="input" id="nc-node">${nodeOpts}</select></div>
    <div class="field"><label>${t('username')}</label>
      <input class="input" id="nc-user" autocomplete="off">
      <div class="hint" id="nc-user-hint"></div></div>
    <div id="nc-dynfields"></div>
    <div class="field"><label>${t('quotaGb')}</label><input class="input" id="nc-quota" type="number" value="10" min="0"></div>
    <div class="field"><label>${t('durationDays')}</label><input class="input" id="nc-days" type="number" value="30" min="1"></div>
    <div class="hint">${ME?.role==='super_admin'?t('unlimited'):t('max30')}</div>
    <div class="error-text" id="nc-err"></div>`,
    `<button class="btn" id="nc-cancel">${t('cancel')}</button><button class="btn primary" id="nc-save">${t('create')}</button>`);
  $('#nc-cancel').onclick = closeModal;
  const protoSel = $('#nc-proto');
  const refreshProtoUI = ()=>{
    const proto = protoSel.value;
    // configs of this protocol visible to me
    const cfgs = (specs.configs||[]).filter(c=>c.protocol===proto);
    $('#nc-config').innerHTML = cfgs.map(c=>`<option value="${c.id}">${esc(c.name)}</option>`).join('');
    $('#nc-config-hint').textContent = cfgs.length ? '' : t('noConfigForProtocol');
    const syncPath = ()=>{
      const c = cfgs.find(x=>String(x.id)===String($('#nc-config').value));
      const inp = $('#dyn-path'); if(inp) inp.value = c ? (c.path||'') : '';
    };
    // username hint per protocol
    $('#nc-user-hint').textContent = (proto==='SSH'||proto==='UDP-Custom') ? t('plainUsername') : '';
    // dynamic fields from the single source of truth (PROTOCOL_FIELDS)
    $('#nc-config').onchange = syncPath;
    const fields = specs.fields[proto] || [];
    let html = '';
    for(const f of fields){
      if(f.name==='username' || f.name==='days' || f.name==='quota_gb') continue; // rendered once, above/below
      if(f.name==='transport'){
        html += `<div class="field"><label>${t('transport')}</label><select class="input dyn" id="dyn-transport">
          ${(f.options||[]).map(o=>`<option value="${o}">${o}</option>`).join('')}</select></div>`;
      } else if(f.name==='connection_type'){
        html += `<div class="field"><label>${t('connType')}</label><select class="input dyn" id="dyn-connection_type">
          <option value="all">all</option><option value="direct">direct (22)</option>
          <option value="payload">payload (80)</option><option value="ws-tls">ws-tls (443)</option></select>
          <div class="hint">${t('connTypeHint')}</div></div>`;
      } else if(f.name==='password'){
        const hint = proto==='Trojan' ? t('trojanPassHint') : t('passwordRule');
        html += `<div class="field"><label>${t('passwordForClient')}</label>
          <input class="input dyn" id="dyn-password" autocomplete="off"><div class="hint">${hint}</div></div>`;
      } else if(f.name==='security'){
        html += `<div class="field"><label>${t('security')}</label><select class="input dyn" id="dyn-security">
          <option value="tls">${t('tls')}</option><option value="none">${t('none')}</option></select></div>`;
      } else if(f.name==='path'){
        // §5.2/5.3 — the PATH belongs to the CONFIGURATION (super admin only)
        // and is fetched automatically: read-only here, never personalized.
        html += `<div class="field"><label>${t('path')}</label>
          <input class="input" id="dyn-path" readonly tabindex="-1"><div class="hint">${t('pathConfigHint')}</div></div>`;
      } else if(f.name==='sni'){
        html += `<div class="field"><label>${t('sni')}</label><input class="input dyn" id="dyn-sni"></div>`;
      }
    }
    if(proto==='VLESS'||proto==='VMess') html += `<p class="hint">${t('uuidAuto')}</p>`;
    $('#nc-dynfields').innerHTML = html;
    syncPath();
    const tr = $('#dyn-transport');
    if(tr) tr.onchange = ()=>{
      const showPath = tr.value==='ws' || tr.value==='xhttp';
      const showSecurity = tr.value==='ws';
      const pf = $('#dyn-path'); if(pf) pf.closest('.field').style.display = showPath?'':'none';
      const sf = $('#dyn-security'); if(sf) sf.closest('.field').style.display = showSecurity?'':'none';
    };
    if(tr) tr.onchange();
  };
  protoSel.onchange = refreshProtoUI;
  refreshProtoUI();
  $('#nc-save').onclick = async ()=>{
    const proto = protoSel.value;
    const cfgId = $('#nc-config').value;
    if(!cfgId){ $('#nc-err').textContent = t('noConfigForProtocol'); return; }
    const body = {
      username: $('#nc-user').value.trim(),
      config_id: cfgId,
      node_id: $('#nc-node').value || null,
      days: parseInt($('#nc-days').value,10)||30,
      quota_gb: parseInt($('#nc-quota').value,10)||0,
    };
    const dv = (id)=>{ const el = $(id); return el && el.value.trim() ? el.value.trim() : undefined; };
    if(dv('#dyn-password')) body.password = dv('#dyn-password');
    if(dv('#dyn-connection_type')) body.connection_type = dv('#dyn-connection_type');
    if(dv('#dyn-transport')) body.transport = dv('#dyn-transport');
    if(dv('#dyn-security')) body.security = dv('#dyn-security');
    if(dv('#dyn-sni')) body.sni = dv('#dyn-sni');
    const btn = $('#nc-save'); btn.disabled = true;
    try{
      const r = await api('POST','/api/clients/', body);
      closeModal();
      showCreatedAccount(r);
      render();
    }catch(e){ $('#nc-err').textContent = e.message; btn.disabled=false; }
  };
}

function showCreatedAccount(r){
  const a = r.account || null;
  let body = '';
  if(a){
    const rows = [];
    rows.push([t('username'), a.username]);
    if(a.password) rows.push([t('password'), a.password]);
    if(a.uuid) rows.push(['UUID', a.uuid]);
    if(a.transport) rows.push([t('transport'), a.transport]);
    if(a.connection_type) rows.push([t('connType'), a.connection_type]);
    if(a.host) rows.push([t('host'), a.host]);
    if(a.port_udp) rows.push(['UDP', a.port_udp]);
    if(a.port_range) rows.push(['UDP', a.port_range]);
    if(a.sni) rows.push(['SNI', a.sni]);
    if(a.expires) rows.push([t('expiresAt'), fmtDate(a.expires)]);
    body += `<dl class="kv">${rows.map(([k,v])=>`<dt>${esc(k)}</dt><dd style="word-break:break-all">${esc(String(v))}</dd>`).join('')}</dl>`;
    if(a.connection) body += `<p class="hint">Connection</p><pre class="conn">${esc(a.connection)}</pre>`;
    if(a.payload) body += `<p class="hint">Payload</p><pre class="conn">${esc(a.payload)}</pre>`;
    if(a.links && a.links.length) body += a.links.map(l=>`<pre class="conn">${esc(l)}</pre>`).join('');
    if(a.connections) body += Object.entries(a.connections).map(([k,v])=>`<p class="hint">${esc(k)}</p><pre class="conn">${esc(String(v))}</pre>`).join('');
    if(a.quota_gb!=null) body += `<p class="muted">${t('quota')}: ${a.quota_gb} GB</p>`;
  } else if(r.uri){
    body += `<pre class="conn">${esc(r.uri)}</pre>`;
  }
  if(r.engine) body += `<p class="hint">${esc(safeEngineDetail(r.engine))}</p>`;
  if(r.traffic_accounting) body += `<p class="hint">${t('trafficHonest')}: ${esc(r.traffic_accounting)}</p>`;
  openModal(`${t('created')} — ${r.username}`, body, `<button class="btn primary" id="ca-close">${t('close')}</button>`);
  $('#ca-close').onclick = closeModal;
}

async function openCredentials(id){
  try{
    const r = await api('GET',`/api/clients/${id}/credentials`);
    const info = r.credentials || {};
    const rows = Object.entries(info).map(([k,v])=>`<dt>${esc(k)}</dt><dd style="word-break:break-all">${esc(typeof v==='object'?JSON.stringify(v):String(v??'—'))}</dd>`).join('');
    openModal(`${t('connectionInfo')} — ${r.username}`,
      `<dl class="kv">${rows}</dl><p class="hint">${t('credentialsNote')}</p>`);
  }catch(e){ toast(e.message,'error'); }
}

function openQuotaEdit(c){
  openModal(`${t('adjustQuota')} — ${c.username}`, `
    <p class="muted">${t('quota')}: ${fmtBytes(c.quota_bytes)} · ${t('used')}: ${fmtBytes(c.used_bytes)}</p>
    <div class="field"><label>${t('quotaGb')}</label>
      <input class="input" id="qe-val" type="number" min="0" value="${Math.round((c.quota_bytes||0)/1024**3)}"></div>
    <div class="error-text" id="qe-err"></div>`,
    `<button class="btn" id="qe-cancel">${t('cancel')}</button><button class="btn primary" id="qe-save">${t('save')}</button>`);
  $('#qe-cancel').onclick = closeModal;
  $('#qe-save').onclick = async ()=>{
    try{ await api('PATCH',`/api/clients/${c.id}/quota`,{quota_gb:parseInt($('#qe-val').value,10)||0});
      toast(t('saved')); closeModal();
      DATA.clientDetail = await api('GET',`/api/clients/${c.id}`).catch(()=>c); render();
    }catch(e){ $('#qe-err').textContent = e.message; }
  };
}

function openRenew(c){
  openModal(`${t('renewalOf')} — ${c.username}`, `
    <p class="muted">${t('expiresAt')}: ${fmtDate(c.expires_at)}</p>
    <div class="field"><label>${t('durationDays')}</label><input class="input" id="rn-days" type="number" value="30" min="1"></div>
    <div class="error-text" id="rn-err"></div>`,
    `<button class="btn" id="rn-cancel">${t('cancel')}</button><button class="btn primary" id="rn-save">${t('renew')}</button>`);
  $('#rn-cancel').onclick = closeModal;
  $('#rn-save').onclick = async ()=>{
    try{ await api('POST',`/api/clients/${c.id}/renew?days=${parseInt($('#rn-days').value,10)||30}`);
      toast(t('saved')); closeModal();
      DATA.clientDetail = await api('GET',`/api/clients/${c.id}`).catch(()=>c); render();
    }catch(e){ $('#rn-err').textContent = e.message; }
  };
}

/* ── user modals ─────────────────────────────────────────────────────────── */
function openCreateUser(role){
  const title = role==='admin'?t('createAdmin'):role==='reseller'?t('createReseller'):t('createSubReseller');
  openModal(title, `
    <div class="field"><label>${t('username')}</label><input class="input" id="nu-user" placeholder="name@domain">
      <div class="hint">${t('panelUsernameHint')}</div></div>
    <div class="field"><label>${t('password')}</label><input class="input" id="nu-pass" type="password"></div>
    <div class="field"><label>${t('quotaGb')}</label><input class="input" id="nu-quota" type="number" value="100" min="0"></div>
    <div class="field"><label>${t('durationDays')}</label><input class="input" id="nu-days" type="number" value="30" min="1"></div>
    ${ME.role==='super_admin'&&role!=='admin'?`<label class="checkbox-row"><input type="checkbox" id="nu-sub"> ${t('canCreateSub')}</label>`:''}
    <div class="error-text" id="nu-err"></div>`,
    `<button class="btn" id="nu-cancel">${t('cancel')}</button><button class="btn primary" id="nu-save">${t('create')}</button>`);
  $('#nu-cancel').onclick = closeModal;
  $('#nu-save').onclick = async ()=>{
    const body = { username:$('#nu-user').value.trim(), password:$('#nu-pass').value, role,
      days: parseInt($('#nu-days').value,10)||30,
      quota_gb: $('#nu-quota').value===''?null:parseInt($('#nu-quota').value,10) };
    const sub = $('#nu-sub'); if(sub) body.can_create_sub = sub.checked;
    try{ await api('POST','/api/users/', body); toast(t('created')); closeModal(); render(); }
    catch(e){ $('#nu-err').textContent = e.message; }
  };
}

function openUserQuota(u){
  openModal(`${t('adjustQuota')} — ${u.username}`, `
    <dl class="kv"><dt>${t('attributed')}</dt><dd>${u.attributed_bytes==null?t('unlimited'):fmtBytes(u.attributed_bytes)}</dd>
    <dt>${t('distClients')}</dt><dd>${fmtBytes(u.distributed_clients_bytes)}</dd>
    <dt>${t('distSubs')}</dt><dd>${fmtBytes(u.distributed_subs_bytes)}</dd>
    <dt>${t('available')}</dt><dd>${u.remaining_bytes==null?t('unlimited'):fmtBytes(u.remaining_bytes)}</dd></dl>
    <div class="field" style="margin-top:12px"><label>${t('quotaGb')}</label>
      <input class="input" id="uq-val" type="number" min="0" value="${u.attributed_bytes!=null?Math.round(u.attributed_bytes/1024**3):''}"></div>
    <div class="error-text" id="uq-err"></div>`,
    `<button class="btn" id="uq-cancel">${t('cancel')}</button><button class="btn primary" id="uq-save">${t('save')}</button>`);
  $('#uq-cancel').onclick = closeModal;
  $('#uq-save').onclick = async ()=>{
    const v = $('#uq-val').value;
    try{ await api('PATCH',`/api/users/${u.id}`,{quota_gb: v===''?null:parseInt(v,10)}); toast(t('saved')); closeModal(); render(); }
    catch(e){ $('#uq-err').textContent = e.message; }
  };
}

async function openGrantsModal(u){
  try{
    const r = await api('GET',`/api/users/${u.id}/protocols`);
    const current = new Set(r.explicit ? r.protocols : []);
    openModal(`${t('grantProtocols')} — ${u.username}`, `
      <p class="muted">${t('grantHint')}</p>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:4px;margin-top:10px">
      ${r.all_protocols.map(p=>`<label class="checkbox-row"><input type="checkbox" class="gp" value="${p}" ${current.has(p)?'checked':''}> ${p}</label>`).join('')}
      </div>
      <p class="hint">${t('explicit')}: ${r.explicit?t('yes'):t('no')} — ${r.explicit?(r.protocols.join(', ')||'—'):t('defaultAll')}</p>`,
      `<button class="btn" id="gp-cancel">${t('cancel')}</button><button class="btn primary" id="gp-save">${t('setProtocols')}</button>`);
    $('#gp-cancel').onclick = closeModal;
    $('#gp-save').onclick = async ()=>{
      const list = $$('.gp').filter(x=>x.checked).map(x=>x.value);
      try{ await api('PUT',`/api/users/${u.id}/protocols`,{protocols:list}); toast(t('saved')); closeModal(); render(); }
      catch(e){ toast(e.message,'error'); }
    };
  }catch(e){ toast(e.message,'error'); }
}

function openCreateNode(){
  const allP = ['SSH','UDP-Custom','ZiVPN','VLESS','VMess','Trojan','Shadowsocks','SOCKS','HTTP','XHTTP','Hysteria','Hysteria2','TUIC','WireGuard','OpenVPN','SlowDNS','UDP Gateway'];
  openModal(t('create')+' — '+t('nodes'), `
    <div class="field"><label>${t('name')}</label><input class="input" id="nn-name"></div>
    <div class="field"><label>${t('host')}</label><input class="input" id="nn-host" placeholder="vps2.example.com"></div>
    <div class="field"><label>${t('kind')}</label><select class="input" id="nn-kind">
      <option value="external">${t('external')}</option></select></div>
    <div class="field"><label>${t('protocolsOnNode')} (${t('allProtocols')} ${LANG==='fr'?'si vide':'if empty'})</label>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:4px">
      ${allP.map(p=>`<label class="checkbox-row"><input type="checkbox" class="np" value="${p}"> ${p}</label>`).join('')}</div></div>
    <p class="hint">${t('externalNote')}</p>
    <div class="error-text" id="nn-err"></div>`,
    `<button class="btn" id="nn-cancel">${t('cancel')}</button><button class="btn primary" id="nn-save">${t('create')}</button>`);
  $('#nn-cancel').onclick = closeModal;
  $('#nn-save').onclick = async ()=>{
    const protos = $$('.np').filter(x=>x.checked).map(x=>x.value);
    try{
      await api('POST','/api/nodes/',{name:$('#nn-name').value.trim(),host:$('#nn-host').value.trim(),kind:'external',protocols:protos});
      toast(t('created')); closeModal(); render();
    }catch(e){ $('#nn-err').textContent = e.message; }
  };
}

async function openNodeAssign(nodeId){
  try{
    await loadUsers();
    const assigned = await api('GET',`/api/nodes/${nodeId}/assign`).catch(()=>[]);
    const assignedIds = new Set(assigned.map(a=>a.user_id));
    const candidates = DATA.users.filter(u=>u.role!=='super_admin'&&u.role!=='client');
    openModal(t('assignToUser'), `
      <div style="display:grid;grid-template-columns:1fr;gap:4px">
      ${candidates.map(u=>`<label class="checkbox-row"><input type="checkbox" class="na" value="${u.id}" ${assignedIds.has(u.id)?'checked':''}> ${esc(u.username)} (${roleLabel(u.role)})</label>`).join('') || `<p class="muted">${t('noResults')}</p>`}
      </div>`, `<button class="btn" id="na-cancel">${t('cancel')}</button><button class="btn primary" id="na-save">${t('save')}</button>`);
    $('#na-cancel').onclick = closeModal;
    $('#na-save').onclick = async ()=>{
      const want = new Set($$('.na').filter(x=>x.checked).map(x=>x.value));
      try{
        for(const u of candidates){
          const had = assignedIds.has(u.id), w = want.has(u.id);
          if(w && !had) await api('POST',`/api/nodes/${nodeId}/assign`,{user_id:u.id});
          if(!w && had) await api('DELETE',`/api/nodes/${nodeId}/assign/${u.id}`);
        }
        toast(t('saved')); closeModal(); render();
      }catch(e){ toast(e.message,'error'); }
    };
  }catch(e){ toast(e.message,'error'); }
}

function openCreateConfig(){
  // §4 (owner-validated): never mix parameters of two protocols and NEVER
  // impose a PATH/transport on SSH — the form adapts to the chosen protocol.
  const TR_PROTOS = ['VLESS','VMess','Trojan','Shadowsocks'];   // real transport-based protocols
  openModal(t('create')+' — '+t('configs'), `
    <div class="field"><label>${t('name')}</label><input class="input" id="cc-name" placeholder="ORANGE PREMIUM"></div>
    <div class="field"><label>${t('protocol')}</label><select class="input" id="cc-proto">
      ${['VLESS','VMess','Trojan','SSH','UDP-Custom','ZiVPN','Shadowsocks','SOCKS','HTTP'].map(p=>`<option>${p}</option>`).join('')}</select></div>
    <div class="field" id="cc-tr-field"><label>${t('transport')}</label><select class="input" id="cc-transport">
      ${['raw','ws','grpc','xhttp','udp'].map(p=>`<option>${p}</option>`).join('')}</select></div>
    <div class="field" id="cc-path-field"><label>${t('path')} (ws/xhttp)</label><input class="input" id="cc-path" placeholder="/ws">
      <div class="hint">${t('pathHint')}</div></div>
    <div class="field"><label>${t('ports')}</label><input class="input" id="cc-ports" placeholder="443,80"></div>
    <p class="hint" id="cc-proto-hint"></p>
    <div class="error-text" id="cc-err"></div>`,
    `<button class="btn" id="cc-cancel">${t('cancel')}</button><button class="btn primary" id="cc-save">${t('create')}</button>`);
  const syncProto = ()=>{
    const pr = $('#cc-proto').value;
    const isTr = TR_PROTOS.includes(pr);
    $('#cc-tr-field').style.display = isTr ? '' : 'none';
    const trv = $('#cc-transport').value;
    // §1: one free-form PATH per VMess/VLESS configuration, optionally empty —
    // never imposed, never duplicated per client. Other protocols keep their
    // validated rules (PATH only for ws/xhttp).
    const pathVisible = (pr==='VLESS' || pr==='VMess') ? true : (isTr && (trv==='ws' || trv==='xhttp'));
    $('#cc-path-field').style.display = pathVisible ? '' : 'none';
    $('#cc-path-field label').textContent = (pr==='VLESS' || pr==='VMess') ? t('path') : t('path')+' (ws/xhttp)';
    if(pr==='VLESS' || pr==='VMess') $('#cc-path-field .hint').textContent = t('cfgPathHint');
    $('#cc-proto-hint').textContent = pr==='SSH' ? t('cfgSshHint') : (isTr ? '' : t('cfgPortsHint'));
    $('#cc-ports').placeholder = pr==='SSH' ? '22,80,443' : '443,80';
  };
  $('#cc-proto').onchange = syncProto;
  $('#cc-transport').onchange = syncProto;
  syncProto();
  $('#cc-cancel').onclick = closeModal;
  $('#cc-save').onclick = async ()=>{
    try{
      const pr = $('#cc-proto').value, isTr = TR_PROTOS.includes(pr);
      const body = {name:$('#cc-name').value.trim(), protocol:pr,
        ports:$('#cc-ports').value.trim(), engine:'', kind:'local'};
      if(isTr){
        body.transport = $('#cc-transport').value;
        const trv = body.transport;
        if(pr==='VLESS' || pr==='VMess'){
          body.path = $('#cc-path').value.trim()||null;   // free, optionally empty
        } else {
          body.path = (trv==='ws'||trv==='xhttp') ? ($('#cc-path').value.trim()||null) : null;
        }
      } else { body.transport = ''; body.path = null; }
      await api('POST','/api/configs/', body);
      toast(t('created')); closeModal(); render();
    }catch(e){ $('#cc-err').textContent = e.message; }
  };
}

function openEditConfig(id){
  // §1/§5.1 — modify transport, the single PATH and ports of a configuration.
  const c = DATA.configs.find(x=>x.id===id); if(!c) return;
  openModal(t('edit')+' — '+esc(c.name), `
    <div class="field"><label>${t('protocol')}</label><input class="input" value="${esc(c.protocol)}" disabled></div>
    <div class="field"><label>${t('transport')}</label><select class="input" id="ce-transport">
      ${['raw','ws','grpc','xhttp','udp'].map(x=>`<option ${x===(c.transport||'raw')?'selected':''}>${x}</option>`).join('')}</select></div>
    <div class="field"><label>${t('path')}</label><input class="input" id="ce-path" value="${esc(c.path||'')}" placeholder="/vpn (empty = none)">
      <div class="hint">${t('cfgPathHint')}</div></div>
    <div class="field"><label>${t('ports')}</label><input class="input" id="ce-ports" value="${esc(c.ports||'')}"></div>
    <p class="hint">${LANG==='fr'?'Les clients existants gardent leur endpoint d’origine ; les nouveaux utilisent ce PATH.':'Existing clients keep their original endpoint; new clients use this PATH.'}</p>
    <div class="error-text" id="ce-err"></div>`,
    `<button class="btn" id="ce-cancel">${t('cancel')}</button><button class="btn primary" id="ce-save">${t('save')||t('saved')}</button>`);
  $('#ce-cancel').onclick = closeModal;
  $('#ce-save').onclick = async ()=>{
    try{
      await api('PUT',`/api/configs/${id}`,{transport:$('#ce-transport').value,
        path:$('#ce-path').value.trim(), ports:$('#ce-ports').value.trim()});
      toast(t('saved')); closeModal(); render();
    }catch(e){ $('#ce-err').textContent = e.message; }
  };
}

/* ── bot bindings ────────────────────────────────────────────────────────── */
function bindBot(){
  const sv = $('#bot-save');
  if(sv) sv.onclick = async ()=>{
    const body = { enabled: $('#bot-enabled').checked };
    const tok = $('#bot-token').value.trim();
    if(tok) body.token = tok;
    try{ await api('PUT','/api/bot/settings', body); toast(t('saved')); render(); }
    catch(e){ toast(e.message,'error'); }
  };
  const init = $('#bot-init');
  if(init) init.onclick = async ()=>{
    try{
      const r = await api('POST','/api/bot/init');
      openModal(t('initSecret'), `<p class="hint">${t('secretOnce')}</p><pre class="conn">${esc(r.service_secret)}</pre>`);
    }catch(e){ toast(e.message,'error'); }
  };
  const act = (a)=>async ()=>{
    try{ const r = await api('POST',`/api/bot/service/${a}`); toast(r.detail); render(); }
    catch(e){ toast(e.message,'error'); }
  };
  const bs=$('#bot-start'); if(bs) bs.onclick=act('start');
  const bt=$('#bot-stop'); if(bt) bt.onclick=act('stop');
  const brt=$('#bot-restart'); if(brt) brt.onclick=act('restart');
  const test=$('#bot-test');
  if(test) test.onclick = async ()=>{
    test.disabled=true;
    try{
      const r = await api('POST','/api/bot/test');
      if(r.ok) toast(`@${r.bot.username} — ${r.bot.name}`);
      else toast(localizedError(r.error_code,r.error,r.incident_id),'error');
    }catch(e){ toast(e.message,'error'); }
    finally{ test.disabled=false; }
  };
  const lg=$('#bot-logs');
  if(lg) lg.onclick = async ()=>{
    try{ const r = await api('GET','/api/bot/logs');
      // Defense in depth: even if an old backend returns a log, the panel must
      // never render journalctl/systemd output. Raw logs belong to the terminal.
      openModal(t('logs'), `<p class="hint">${t('logsPrivate')}</p>`);
    }catch(e){ toast(e.message,'error'); }
  };
  const add=$('#ba-add');
  if(add) add.onclick = async ()=>{
    const tg = parseInt($('#ba-tgid').value,10);
    const uid = $('#ba-user').value;
    if(!tg || !uid){ toast(t('required'),'error'); return; }
    const admins = (DATA.bot.admins||[]).map(a=>({tg_id:a.tg_id,user_id:a.user_id}));
    admins.push({tg_id:tg,user_id:uid});
    try{ await api('PUT','/api/bot/settings',{admins}); toast(t('saved')); render(); }
    catch(e){ toast(e.message,'error'); }
  };
  $$('[data-botadmin-del]').forEach(b=> b.onclick = async ()=>{
    const admins = (DATA.bot.admins||[]).filter((a,i)=>String(i)!==b.dataset.botadminDel).map(a=>({tg_id:a.tg_id,user_id:a.user_id}));
    try{ await api('PUT','/api/bot/settings',{admins}); toast(t('deleted')); render(); }
    catch(e){ toast(e.message,'error'); }
  });
}

/* ── boot — NO hash routing (§10): the URL stays the bare domain ─────────── */
render();
