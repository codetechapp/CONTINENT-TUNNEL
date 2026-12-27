#!/usr/bin/env python3
"""CONTINENT TUNNEL - Panel web.
Même source métier que le bot Telegram : utilise les modules ssh_core, xray_core,
zivpn_core et system_core. Écoute sur 127.0.0.1 derrière nginx (HTTPS 443).
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
MODULES_DIR = os.path.join(BASE_DIR, "modules")
if MODULES_DIR not in sys.path:
    sys.path.insert(0, MODULES_DIR)

try:
    import ssh_core
    import xray_core
    import zivpn_core
    import system_core
except Exception as exc:  # pragma: no cover
    sys.stderr.write("Modules introuvables: %s\n" % exc)
    sys.exit(1)

SESSION_TTL = 8 * 3600
PBKDF2_ITER = 200000
XRAY_PROTOS = ("vmess", "vless", "trojan", "socks")
ALL_PROTOS = ("ssh", "zivpn") + XRAY_PROTOS
USER_RE = re.compile(r"^[A-Za-z0-9_]{2,32}$")
PW_RE = re.compile(r"^[\x21-\x7e]{4,64}$")

_DUMMY_HASH = None
_lock = threading.Lock()
_sessions = {}
_fails = {}


def load_cfg():
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_cfg(cfg):
    tmp = CONFIG_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, CONFIG_FILE)


def hash_password(pw, salt=None, iters=PBKDF2_ITER):
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), bytes.fromhex(salt), iters)
    return "pbkdf2$%d$%s$%s" % (iters, salt, dk.hex())


def verify_password(pw, stored):
    try:
        kind, iters, salt, digest = stored.split("$")
        if kind != "pbkdf2":
            return False
        cand = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), bytes.fromhex(salt), int(iters)).hex()
        return hmac.compare_digest(cand, digest)
    except Exception:
        return False


def strip_tags(text):
    return re.sub(r"<[^>]+>", "", str(text))


def new_session(username, role):
    token = secrets.token_urlsafe(32)
    with _lock:
        now = time.time()
        for t in [k for k, v in _sessions.items() if v["exp"] < now]:
            del _sessions[t]
        _sessions[token] = {"user": username, "role": role, "exp": now + SESSION_TTL}
    return token


def get_session(token):
    if not token:
        return None
    with _lock:
        s = _sessions.get(token)
        if not s:
            return None
        if s["exp"] < time.time():
            del _sessions[token]
            return None
        out = dict(s)
    try:
        u = load_cfg()["users"].get(out["user"])
    except Exception:
        return None
    if not u:
        drop_session(token)
        return None
    out["role"] = u.get("role", "reseller")
    return out


def drop_session(token):
    with _lock:
        _sessions.pop(token, None)


def client_blocked(ip):
    now = time.time()
    with _lock:
        rec = _fails.get(ip)
        if not rec:
            return False
        if now - rec["t"] > 300:
            del _fails[ip]
            return False
        return rec["n"] >= 5


def note_fail(ip):
    with _lock:
        rec = _fails.get(ip)
        if not rec or time.time() - rec["t"] > 300:
            _fails[ip] = {"n": 1, "t": time.time()}
        else:
            rec["n"] += 1


def clear_fails(ip):
    with _lock:
        _fails.pop(ip, None)


def valid_days(raw, max_days):
    try:
        days = int(raw)
    except Exception:
        return None
    if days < 1 or days > 3650:
        return None
    if max_days and days > max_days:
        return None
    return days


def do_action(sess, action, data):
    role = sess["role"]
    cfg = load_cfg()
    max_days = 0
    if role != "owner":
        max_days = int(cfg["users"].get(sess["user"], {}).get("max_days", 0) or 0)

    if action == "list":
        proto = data.get("proto", "ssh")
        if proto not in ALL_PROTOS:
            return False, "Protocole inconnu."
        if proto == "ssh":
            names = ssh_core.get_ssh_usernames()
            getter = ssh_core.get_ssh_account_details
        elif proto == "zivpn":
            names = zivpn_core.get_zivpn_usernames()
            getter = zivpn_core.get_zivpn_account_details
        else:
            names = xray_core.get_xray_usernames(proto)
            getter = lambda u: xray_core.get_xray_account_details(proto, u)
        out = []
        for n in names:
            ok, detail = getter(n)
            out.append({"username": n, "details": strip_tags(detail) if ok else ""})
        return True, out

    if action == "status":
        return True, strip_tags(system_core.get_vps_status())

    if action in ("create", "renew", "delete", "lock", "unlock"):
        proto = data.get("proto", "")
        username = str(data.get("username", "")).strip()
        if proto not in ALL_PROTOS or not USER_RE.match(username):
            return False, "Protocole ou nom d'utilisateur invalide."
        if action == "create":
            days = valid_days(data.get("days"), max_days)
            if days is None:
                return False, "Durée invalide" + (" (max %d j)" % max_days if max_days else "") + "."
            password = str(data.get("password", ""))
            if proto in ("ssh", "zivpn"):
                if not password:
                    password = secrets.token_urlsafe(8)[:12]
                if not PW_RE.match(password):
                    return False, "Mot de passe invalide (4 à 64 caractères ASCII)."
            if proto == "ssh":
                ok, msg = ssh_core.create_ssh_account(username, password, days)
            elif proto == "zivpn":
                ok, msg = zivpn_core.create_zivpn_account(username, password, days)
            else:
                ok, msg = xray_core.create_xray_account(proto, username, days)
            return ok, strip_tags(msg)
        if action == "renew":
            days = valid_days(data.get("days"), max_days)
            if days is None:
                return False, "Durée invalide."
            if proto == "ssh":
                ok, msg = ssh_core.renew_ssh_account(username, days)
            elif proto == "zivpn":
                ok, msg = zivpn_core.renew_zivpn_account(username, days)
            else:
                ok, msg = xray_core.renew_xray_account(proto, username, days)
            return ok, strip_tags(msg)
        if action == "delete":
            if proto == "ssh":
                ok, msg = ssh_core.delete_ssh_account(username)
            elif proto == "zivpn":
                ok, msg = zivpn_core.delete_zivpn_account(username)
            else:
                ok, msg = xray_core.delete_xray_account(proto, username)
            return ok, strip_tags(msg)
        if action in ("lock", "unlock"):
            if proto != "ssh":
                return False, "Verrouillage disponible pour SSH seulement."
            fn = ssh_core.lock_ssh_account if action == "lock" else ssh_core.unlock_ssh_account
            ok, msg = fn(username)
            return ok, strip_tags(msg)

    if action in ("users_list", "user_add", "user_del"):
        if role != "owner":
            return False, "Réservé au propriétaire."
        cfg = load_cfg()
        if action == "users_list":
            return True, [
                {"username": u, "role": v.get("role", "reseller"), "max_days": v.get("max_days", 0)}
                for u, v in cfg["users"].items()
            ]
        if action == "user_add":
            username = str(data.get("username", "")).strip()
            password = str(data.get("password", ""))
            urole = data.get("role", "reseller")
            if not USER_RE.match(username) or username in cfg["users"]:
                return False, "Nom d'utilisateur invalide ou déjà utilisé."
            if urole not in ("owner", "reseller"):
                return False, "Rôle invalide."
            if not PW_RE.match(password):
                return False, "Mot de passe invalide (4 à 64 caractères ASCII)."
            md = 0
            if urole == "reseller":
                md = valid_days(data.get("max_days") or 30, 0) or 30
            cfg["users"][username] = {"pw": hash_password(password), "role": urole, "max_days": md}
            save_cfg(cfg)
            return True, "Utilisateur ajouté."
        if action == "user_del":
            username = str(data.get("username", "")).strip()
            if username == sess["user"]:
                return False, "Impossible de supprimer son propre compte."
            if username not in cfg["users"]:
                return False, "Utilisateur introuvable."
            owners = [u for u, v in cfg["users"].items() if v.get("role") == "owner"]
            if cfg["users"][username].get("role") == "owner" and len(owners) <= 1:
                return False, "Il faut garder au moins un propriétaire."
            del cfg["users"][username]
            save_cfg(cfg)
            with _lock:
                for t in [k for k, v in _sessions.items() if v["user"] == username]:
                    del _sessions[t]
            return True, "Utilisateur supprimé."
    return False, "Action inconnue."


PAGE = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CONTINENT TUNNEL - Panel</title>
<style>
:root{--deep:#04263d;--sea:#07314d;--wave:#0a4a6e;--line:#14739f;--foam:#7dd3fc;--text:#e6f6ff;--accent:#0ea5e9;--danger:#dc2626}
*{box-sizing:border-box}
body{font-family:system-ui,sans-serif;background:linear-gradient(160deg,#021a2c 0%,#04263d 45%,#06395a 100%);background-attachment:fixed;color:#e6f6ff;margin:0;min-height:100vh}
header{background:linear-gradient(90deg,#063a5c,#0a5680);padding:14px 20px;display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #14739f;box-shadow:0 2px 10px rgba(0,0,0,.35)}
header b{color:#bae6fd;letter-spacing:.5px}
main{max-width:1000px;margin:20px auto;padding:0 12px}
input,select,button{padding:8px 10px;margin:3px;border-radius:8px;border:1px solid #1a7fae;background:#062b44;color:#e6f6ff;font-size:14px}
input:focus,select:focus{outline:2px solid #38bdf8;outline-offset:0}
button{background:#0284c7;border:0;cursor:pointer;font-weight:600;transition:background .15s}
button:hover{background:#0ea5e9}
button.del{background:#b91c1c}
button.del:hover{background:#dc2626}
table{width:100%;border-collapse:collapse;margin-top:10px}
td,th{border-bottom:1px solid #0f5f8a;padding:7px 6px;text-align:left;font-size:14px}
th{color:#7dd3fc;font-weight:600}
pre{background:#052a43;border:1px solid #0f5f8a;padding:10px;border-radius:8px;white-space:pre-wrap;color:#cfefff}
.card{background:#07314d;padding:16px;border-radius:12px;margin:12px 0;border:1px solid #0f5f8a;box-shadow:0 4px 14px rgba(0,0,0,.25)}
.card b{color:#7dd3fc}
h3{color:#bae6fd;margin-top:0}
</style></head><body>
<header><b>&#12308;&#12309; CONTINENT TUNNEL Panel</b><span id="who"></span></header>
<main>
<div id="login" class="card">
<h3>Connexion</h3>
<input id="lu" placeholder="Utilisateur"><br>
<input id="lp" type="password" placeholder="Mot de passe"><br>
<button onclick="login()">Se connecter</button>
<pre id="lmsg"></pre>
</div>
<div id="app" style="display:none">
<div class="card">
<b>État du serveur</b> <button onclick="status()">Actualiser</button>
<pre id="status"></pre>
</div>
<div class="card">
<b>Comptes</b>
<select id="proto" onchange="list()">
<option value="ssh">SSH</option><option value="zivpn">ZIVPN</option>
<option value="vmess">VMess</option><option value="vless">VLESS</option>
<option value="trojan">Trojan</option><option value="socks">SOCKS</option>
</select>
<button onclick="list()">Lister</button>
<table><thead><tr><th>Nom</th><th>Détails</th><th>Actions</th></tr></thead><tbody id="rows"></tbody></table>
</div>
<div class="card">
<b>Créer / renouveler</b><br>
<input id="cu" placeholder="Nom d'utilisateur">
<input id="cp" placeholder="Mot de passe (SSH/ZIVPN)">
<input id="cd" placeholder="Jours" size="5">
<button onclick="create()">Créer</button>
<button onclick="renew()">Renouveler</button>
<pre id="omsg"></pre>
</div>
<div class="card" id="usersCard" style="display:none">
<b>Utilisateurs du panel (propriétaire)</b> <button onclick="users()">Actualiser</button>
<div><input id="nu" placeholder="Utilisateur"><input id="np" type="password" placeholder="Mot de passe">
<select id="nr"><option value="reseller">Revendeur</option><option value="owner">Propriétaire</option></select>
<input id="nm" placeholder="Jours max (revendeur)" size="10"><button onclick="addUser()">Ajouter</button></div>
<table><thead><tr><th>Nom</th><th>Rôle</th><th>Jours max</th><th></th></tr></thead><tbody id="urows"></tbody></table>
<pre id="umsg"></pre>
</div>
<button onclick="logout()">Déconnexion</button>
</div>
</main>
<script>
let ROLE='';
function el(id){return document.getElementById(id)}
function api(path,body){
  return fetch('api/'+path,{method:'POST',credentials:'same-origin',
    headers:{'Content-Type':'application/json','X-Requested-With':'continentpanel'},
    body:JSON.stringify(body||{})}).then(r=>r.json());
}
function login(){
  api('login',{username:el('lu').value,password:el('lp').value}).then(r=>{
    if(r.ok){start(r);}else{el('lmsg').textContent=r.error||'Erreur';}
  });
}
function start(me){
  ROLE=me.role;el('who').textContent=me.user+' ('+me.role+')';
  el('login').style.display='none';el('app').style.display='block';
  if(ROLE==='owner'){el('usersCard').style.display='block';users();}
  status();list();
}
function logout(){api('logout').then(()=>location.reload());}
function status(){api('status').then(r=>{el('status').textContent=r.ok?r.data:r.error;});}
function list(){
  api('list',{proto:el('proto').value}).then(r=>{
    const tb=el('rows');tb.textContent='';
    if(!r.ok){el('omsg').textContent=r.error;return;}
    r.data.forEach(function(a){
      const tr=document.createElement('tr');
      const td1=document.createElement('td');td1.textContent=a.username;
      const td2=document.createElement('td');td2.textContent=a.details.split('\\n').slice(0,4).join(' | ');
      const td3=document.createElement('td');
      const bd=document.createElement('button');bd.textContent='Supprimer';bd.className='del';
      bd.onclick=function(){act('delete',a.username);};
      td3.appendChild(bd);
      if(el('proto').value==='ssh'){
        const bl=document.createElement('button');bl.textContent='Verrouiller';
        bl.onclick=function(){act('lock',a.username);};
        const bu=document.createElement('button');bu.textContent='Déverrouiller';
        bu.onclick=function(){act('unlock',a.username);};
        td3.appendChild(bl);td3.appendChild(bu);
      }
      tr.appendChild(td1);tr.appendChild(td2);tr.appendChild(td3);tb.appendChild(tr);
    });
  });
}
function act(a,u){api(a,{proto:el('proto').value,username:u}).then(r=>{el('omsg').textContent=r.ok?r.data:r.error;list();});}
function create(){
  api('create',{proto:el('proto').value,username:el('cu').value,password:el('cp').value,days:el('cd').value})
    .then(r=>{el('omsg').textContent=r.ok?r.data:r.error;list();});
}
function renew(){
  api('renew',{proto:el('proto').value,username:el('cu').value,days:el('cd').value})
    .then(r=>{el('omsg').textContent=r.ok?r.data:r.error;list();});
}
function users(){
  api('users_list').then(r=>{
    const tb=el('urows');tb.textContent='';
    if(!r.ok)return;
    r.data.forEach(function(u){
      const tr=document.createElement('tr');
      [u.username,u.role,String(u.max_days)].forEach(function(v){const td=document.createElement('td');td.textContent=v;tr.appendChild(td);});
      const td=document.createElement('td');
      const b=document.createElement('button');b.textContent='Supprimer';b.className='del';
      b.onclick=function(){api('user_del',{username:u.username}).then(x=>{el('umsg').textContent=x.ok?x.data:x.error;users();});};
      td.appendChild(b);tr.appendChild(td);tb.appendChild(tr);
    });
  });
}
function addUser(){
  api('user_add',{username:el('nu').value,password:el('np').value,role:el('nr').value,max_days:el('nm').value})
    .then(r=>{el('umsg').textContent=r.ok?r.data:r.error;users();});
}
api('me').then(r=>{if(r.ok)start(r);});
</script></body></html>
"""


class Handler(BaseHTTPRequestHandler):
    server_version = "ContinentPanel/1.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send(self, code, body, ctype="application/json", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; connect-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        for k, v in (extra or []):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _token(self):
        raw = self.headers.get("Cookie", "")
        c = cookies.SimpleCookie()
        try:
            c.load(raw)
        except Exception:
            return None
        m = c.get("ct_session")
        return m.value if m else None

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if n < 0 or n > 65536:
            return None
        try:
            data = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except Exception:
            return None
        return data if isinstance(data, dict) else None

    def _ip(self):
        peer = self.client_address[0]
        if peer in ("127.0.0.1", "::1"):
            return self.headers.get("X-Real-IP") or peer
        return peer

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            return self._send(200, PAGE, "text/html")
        if path == "/api/me":
            s = get_session(self._token())
            if not s:
                return self._send(401, {"ok": False, "error": "Non connecté."})
            return self._send(200, {"ok": True, "user": s["user"], "role": s["role"]})
        return self._send(404, {"ok": False, "error": "Introuvable."})

    def do_POST(self):
        path = self.path.split("?")[0]
        if not path.startswith("/api/"):
            return self._send(404, {"ok": False, "error": "Introuvable."})
        action = path[5:]
        if self.headers.get("X-Requested-With") != "continentpanel":
            return self._send(403, {"ok": False, "error": "Requête refusée."})
        data = self._body()
        if data is None:
            return self._send(400, {"ok": False, "error": "Requête invalide."})
        ip = self._ip()

        if action == "login":
            if client_blocked(ip):
                return self._send(429, {"ok": False, "error": "Trop de tentatives. Réessayez dans 5 minutes."})
            username = str(data.get("username", ""))
            password = str(data.get("password", ""))
            cfg = load_cfg()
            u = cfg["users"].get(username)
            if not u:
                global _DUMMY_HASH
                if _DUMMY_HASH is None:
                    _DUMMY_HASH = hash_password(secrets.token_hex(12))
                verify_password(password, _DUMMY_HASH)
                note_fail(ip)
                return self._send(401, {"ok": False, "error": "Identifiants incorrects."})
            if not verify_password(password, u.get("pw", "")):
                note_fail(ip)
                return self._send(401, {"ok": False, "error": "Identifiants incorrects."})
            clear_fails(ip)
            token = new_session(username, u.get("role", "reseller"))
            cookie = "ct_session=%s; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=%d" % (token, SESSION_TTL)
            return self._send(200, {"ok": True, "user": username, "role": u.get("role", "reseller")}, extra=[("Set-Cookie", cookie)])

        if action == "logout":
            drop_session(self._token())
            return self._send(200, {"ok": True}, extra=[("Set-Cookie", "ct_session=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0")])

        s = get_session(self._token())
        if not s:
            return self._send(401, {"ok": False, "error": "Non connecté."})
        try:
            ok, res = do_action(s, action, data)
        except Exception as exc:
            sys.stderr.write("Erreur action %s: %s\n" % (action, exc))
            return self._send(500, {"ok": False, "error": "Erreur interne."})
        if ok:
            return self._send(200, {"ok": True, "data": res})
        return self._send(200, {"ok": False, "error": res})


def init_config():
    if os.path.exists(CONFIG_FILE):
        return
    pw = secrets.token_urlsafe(12)
    cfg = {"port": 8787, "users": {"admin": {"pw": hash_password(pw), "role": "owner", "max_days": 0}}}
    save_cfg(cfg)
    print("admin / %s" % pw)


def main():
    if sys.argv[1:2] == ["--init"]:
        return init_config()
    cfg = load_cfg()
    port = int(cfg.get("port", 8787))
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.daemon_threads = True
    sys.stderr.write("CONTINENT TUNNEL panel écoute sur 127.0.0.1:%d\n" % port)
    srv.serve_forever()


if __name__ == "__main__":
    main()
