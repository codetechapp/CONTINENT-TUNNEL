"""Tests d'integration HTTP du panel web (serveur local, sans VPS)."""
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="continent-panel-test-")
os.environ["CONTINENT_DATA_DIR"] = os.path.join(TMP, "etc")
os.environ["CONTINENT_DB"] = os.path.join(TMP, "etc", "continent.db")
os.environ["CONTINENT_XRAY_CONFIG"] = os.path.join(TMP, "xray", "config.json")
os.environ["CONTINENT_XRAY_DIR"] = os.path.join(TMP, "xray")
os.environ["CONTINENT_NGINX_ROUTES"] = os.path.join(TMP, "nginx", "routes.conf")
os.environ["CONTINENT_NGINX_CERT"] = os.path.join(TMP, "xray", "xray.crt")
os.environ["CONTINENT_NGINX_KEY"] = os.path.join(TMP, "xray", "xray.key")
os.environ["CONTINENT_PANEL_DIR"] = os.path.join(TMP, "panel")
os.environ["CONTINENT_BOT_DIR"] = os.path.join(TMP, "bot")
os.environ["CONTINENT_BACKUP_DIR"] = os.path.join(TMP, "backups")
os.environ["CONTINENT_ZIVPN_CONFIG"] = os.path.join(TMP, "zivpn", "config.json")
os.environ["CONTINENT_ZIVPN_USERS"] = os.path.join(TMP, "zivpn", "user.txt")
os.environ["CONTINENT_NO_RESTART"] = "1"
os.environ["CONTINENT_NO_SYNC"] = "1"
os.environ["CONTINENT_LICENSE_BASE_URL"] = "file:///" + ROOT.replace("\\", "/") + "/tests/fixtures/source_a"
os.environ["CONTINENT_PUBLIC_IP"] = "107.175.221.209"
os.environ["CONTINENT_UPDATE_URL"] = "file:///" + ROOT.replace("\\", "/") + "/update.json"
os.environ["CONTINENT_VERSION_FILE"] = os.path.join(TMP, "VERSION")
os.environ["CONTINENT_UPDATE_STATE"] = os.path.join(TMP, "last_update.json")
with open(os.environ["CONTINENT_VERSION_FILE"], "w", encoding="utf-8") as _vf:
    _vf.write("1.2.0\n")
sys.path.insert(0, os.path.join(ROOT, "module"))
sys.path.insert(0, os.path.join(ROOT, "menu"))

import continent_core as core
import license_core
import store
import telegram_api
from http.server import ThreadingHTTPServer
import continentpanel as panel

# Licence de test signee (cle publique de production, IP de test) pour autoriser les actions protegees.
_lic_fixture = license_core.check(key="TESTT-TESTT-TESTT-TESTT-TESTT", force_remote=True)
assert _lic_fixture.get("valid"), _lic_fixture


class FakeSSH:
    def __init__(self):
        self.users = {}

    def create_ssh_account(self, username, password, days, created_by_id=None):
        if username in self.users:
            return False, "existe deja"
        self.users[username] = {"password": password, "locked": False}
        return True, f"<b>OK {username}</b>"

    def delete_ssh_account(self, username):
        if username not in self.users:
            return False, "introuvable"
        del self.users[username]
        return True, "supprime"

    def lock_ssh_account(self, username):
        self.users[username]["locked"] = True
        return True, "verrouille"

    def unlock_ssh_account(self, username):
        self.users[username]["locked"] = False
        return True, "deverrouille"

    def set_ssh_expiry(self, username, expiry):
        return True, "expire"

    def reset_ssh_password(self, username, password):
        self.users[username]["password"] = password
        return True, "ok"

    def get_ssh_usernames(self):
        return list(self.users)

    def get_ssh_account_details(self, username):
        return True, "Expiry : 2030-01-01"


class PanelApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        store.init_db()
        core.ssh_core = FakeSSH()
        core.create_user("admin", "adminpass1", role="owner", max_days=0, created_by="test")
        core.create_user("res", "respass1", role="reseller", max_days=10,
                         quota_days=20, quota_accounts=2, created_by="admin")
        core.create_user("adm", "admpass1", role="admin", max_days=0, created_by="admin")
        panel.init_config()
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), panel.Handler)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def conn(self):
        return http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)

    def get(self, path):
        c = self.conn()
        c.request("GET", path)
        r = c.getresponse()
        body = r.read().decode()
        headers = dict(r.getheaders())
        c.close()
        return r.status, headers, body

    def post(self, path, data, cookie=None, ajax=True, ctype="application/json"):
        c = self.conn()
        headers = {"Content-Type": ctype}
        if ajax:
            headers["X-Requested-With"] = "continentpanel"
        if cookie:
            headers["Cookie"] = cookie
        raw = data if isinstance(data, (bytes, str)) else json.dumps(data)
        c.request("POST", path, body=raw, headers=headers)
        r = c.getresponse()
        rawb = r.read().decode()
        hdrs = dict(r.getheaders())
        c.close()
        try:
            js = json.loads(rawb)
        except Exception:
            js = None
        return r.status, js, hdrs

    def login(self, user, pw, ip="10.0.0.1"):
        st, js, hdrs = self.post("/api/login", {"username": user, "password": pw})
        self.assertEqual(st, 200, js)
        cookie = hdrs.get("Set-Cookie", "")
        self.assertIn("HttpOnly", cookie)
        self.assertIn("Secure", cookie)
        self.assertIn("SameSite=Strict", cookie)
        return cookie.split(";")[0]

    def call(self, cookie, action, data=None, expect_ok=True):
        st, js, _ = self.post("/api/" + action, data or {}, cookie=cookie)
        self.assertEqual(st, 200, (action, st, js))
        if expect_ok:
            self.assertTrue(js["ok"], (action, js))
            return js["data"]
        self.assertFalse(js["ok"], (action, js))
        return js["error"]

    def test_01_page_and_security_headers(self):
        st, hdrs, body = self.get("/")
        self.assertEqual(st, 200)
        self.assertIn("CONTINENT TUNNEL", body)
        self.assertIn("PPS TECH", body)
        self.assertIn("Continent Team", body)
        self.assertIn("linear-gradient", body)
        self.assertNotIn("<canvas", body.lower())
        self.assertIn("textContent", body)
        self.assertIn("licenseView", body)
        self.assertIn("@keyframes floaty", body)
        self.assertIn("@keyframes spin", body)
        self.assertIn("default-src 'none'", hdrs.get("Content-Security-Policy", ""))
        self.assertEqual(hdrs.get("X-Frame-Options"), "DENY")
        self.assertEqual(hdrs.get("X-Content-Type-Options"), "nosniff")
        st, _, _ = self.get("/inconnu")
        self.assertEqual(st, 404)

    def test_02_auth_and_bruteforce(self):
        st, js, _ = self.post("/api/login", {"username": "admin", "password": "bad"})
        self.assertEqual(st, 401)
        # CSRF / type de contenu
        st, _, _ = self.post("/api/login", {"username": "admin", "password": "x"}, ajax=False)
        self.assertEqual(st, 403)
        st, _, _ = self.post("/api/login", {"username": "admin", "password": "x"}, ctype="text/plain")
        self.assertEqual(st, 415)
        st, _, _ = self.post("/api/login", "{invalide", ctype="application/json")
        self.assertEqual(st, 400)
        # 5 echecs -> 429 meme avec le bon mot de passe
        ip = {"X-Real-IP": "203.0.113.9"}
        c = self.conn()
        for _ in range(5):
            c.request("POST", "/api/login", body=json.dumps({"username": "admin", "password": "bad"}),
                      headers={"Content-Type": "application/json",
                               "X-Requested-With": "continentpanel", "X-Real-IP": "203.0.113.9"})
            c.getresponse().read()
        c.request("POST", "/api/login", body=json.dumps({"username": "admin", "password": "adminpass1"}),
                  headers={"Content-Type": "application/json",
                           "X-Requested-With": "continentpanel", "X-Real-IP": "203.0.113.9"})
        r = c.getresponse()
        js = json.loads(r.read().decode())
        c.close()
        self.assertEqual(r.status, 429)
        self.assertFalse(js["ok"])
        # me sans session
        st, _, body = self.get("/api/me")
        self.assertEqual(st, 401)

    def test_03_owner_full_flow(self):
        cookie = self.login("admin", "adminpass1")
        me = self.json_get("/api/me", cookie)
        self.assertEqual(me["role"], "owner")
        dash = self.call(cookie, "dashboard")
        self.assertIn("accounts", dash)
        cat = self.call(cookie, "catalog")
        self.assertIn("vless", cat["xray_protocols"])
        # creation compte VMess
        res = self.call(cookie, "account_create", {"proto": "vmess", "username": "webuser",
                                                  "days": 5, "quota_mb": 100, "note": "test"})
        self.assertEqual(res["username"], "webuser")
        self.assertIn("link", res["links"])
        cid = res["config_id"]
        lst = self.call(cookie, "accounts_list", {"proto": "vmess", "search": "webuser"})
        self.assertEqual(len(lst), 1)
        self.assertEqual(lst[0]["config_name"], "vmess-ws")
        det = self.call(cookie, "account_detail", {"proto": "vmess", "username": "webuser", "config_id": cid})
        self.assertEqual(det["status"], "active")
        self.assertIn("link", det["links"])
        self.call(cookie, "account_renew", {"proto": "vmess", "username": "webuser", "days": 3, "config_id": cid})
        self.call(cookie, "account_quota", {"proto": "vmess", "username": "webuser", "quota_mb": 50, "config_id": cid})
        self.call(cookie, "account_suspend", {"proto": "vmess", "username": "webuser", "config_id": cid})
        det = self.call(cookie, "account_detail", {"proto": "vmess", "username": "webuser", "config_id": cid})
        self.assertEqual(det["status"], "suspended")
        err = self.call(cookie, "account_resume", {"proto": "vmess", "username": "webuser", "config_id": cid},
                        expect_ok=True)
        # configs
        cfgs = self.call(cookie, "configs_list")
        self.assertEqual(len(cfgs), 8)
        created = self.call(cookie, "config_save", {
            "name": "api-test-cfg", "protocol": "vless", "transport": "httpupgrade",
            "security": "tls", "listen": "127.0.0.1", "port": 24001, "path": "/hu",
            "expose": "direct", "public_port": 0})
        self.assertIn("id", created)
        nid = created["id"]
        msg = self.call(cookie, "config_path", {"id": nid, "path": "/hu2"})
        self.assertIn("/hu2", msg)
        err = self.call(cookie, "config_path", {"id": nid, "path": "x"}, expect_ok=False)
        self.call(cookie, "config_toggle", {"id": nid, "enabled": False})
        self.call(cookie, "config_toggle", {"id": nid, "enabled": True})
        self.call(cookie, "config_delete", {"id": nid})
        # conflit de port via API
        err = self.call(cookie, "config_save", {
            "name": "conflict", "protocol": "vless", "transport": "raw", "security": "tls",
            "listen": "0.0.0.0", "port": 22, "path": "", "expose": "direct", "public_port": 0},
            expect_ok=False)
        self.assertIn("Conflit", err)
        # ports
        pm = self.call(cookie, "ports_list")
        self.assertTrue(any(p["port"] == 22 for p in pm["ports"]))
        free = self.call(cookie, "port_check", {"port": 443, "proto": "udp", "listen": "0.0.0.0"})
        self.assertTrue(free["free"])
        # dropbear
        err = self.call(cookie, "dropbear_set", {"ports": "22"}, expect_ok=False)
        self.assertIn("22", err)
        self.call(cookie, "dropbear_set", {"ports": "109,143"})
        # utilisateurs
        users = self.call(cookie, "users_list")
        self.assertTrue(any(u["username"] == "res" for u in users))
        self.call(cookie, "user_create", {"username": "newres", "password": "pass1234",
                                           "role": "reseller", "max_days": 7,
                                           "quota_days": 14, "quota_accounts": 2})
        err = self.call(cookie, "user_create", {"username": "neg", "password": "pass1234",
                                                "role": "reseller", "quota_days": -5}, expect_ok=False)
        self.call(cookie, "user_update", {"username": "newres", "quota_days": 30, "max_days": 10})
        self.call(cookie, "user_delete", {"username": "newres"})
        # sauvegardes
        bk = self.call(cookie, "backup_create", {"passphrase": "pw-test", "note": "api"})
        self.assertIn("name", bk)
        lst = self.call(cookie, "backups_list")
        self.assertTrue(any(b["name"] == bk["name"] for b in lst))
        # journal
        audit = self.call(cookie, "audit_list", {"limit": 50})
        self.assertTrue(any(r["action"] == "account_create" for r in audit))
        # domain refuse invalide
        err = self.call(cookie, "domain_set", {"domain": "pas un domaine"}, expect_ok=False)
        # panel info owner only
        info = self.call(cookie, "panel_info")
        self.assertIn("url", info)
        # profil + changement de mot de passe
        self.call(cookie, "password_change", {"old_password": "adminpass1",
                                               "new_password": "adminpass2"})
        self.call(cookie, "password_change", {"old_password": "adminpass2",
                                               "new_password": "adminpass1"})
        # logout
        st, js, _ = self.post("/api/logout", {}, cookie=cookie)
        self.assertEqual(st, 200)
        st, js, _ = self.post("/api/dashboard", {}, cookie=cookie)
        self.assertEqual(st, 401)
        # nettoyage du compte cree
        cookie = self.login("admin", "adminpass1")
        self.call(cookie, "account_delete", {"proto": "vmess", "username": "webuser", "config_id": cid})

    def test_06_license_cert_updates_and_permissions(self):
        owner = self.login("admin", "adminpass1")
        lic = self.call(owner, "license_status")
        self.assertTrue(lic["valid"], lic)
        self.assertEqual(lic["status"], "valid")
        self.assertEqual(lic["expires"], "2099-12-31")
        chk = self.call(owner, "license_check")
        self.assertTrue(chk["valid"], chk)
        up = self.call(owner, "update_status")
        self.assertEqual(up["installed"], "1.2.0")
        self.assertEqual(up["available"], "1.3.0")
        self.assertTrue(up["update_available"])
        self.assertFalse(up["error"], up)
        upd = self.call(owner, "update_apply")
        self.assertIn("simulee", upd)
        ci = self.call(owner, "cert_info")
        self.assertIn("valid", ci)
        self.assertIn("domain", ci)
        with mock.patch.object(core, "cert_ensure", return_value=(True, {"message": "certificat ok"})) as m:
            r = self.call(owner, "cert_issue", {"domain": "exemple.test"})
            m.assert_called_once()
            self.assertIn("certificat ok", r["message"])
        with mock.patch.object(core, "cert_renew", return_value=(True, {"message": "renouvele"})) as m:
            r = self.call(owner, "cert_renew")
            self.assertIn("renouvele", r["message"])
        # tg_mark_blocked : interdit aux roles sans telegram.manage
        res = self.login("res", "respass1")
        st, js, _ = self.post("/api/tg_mark_blocked", {"tg_id": 555, "blocked": False}, cookie=res)
        self.assertEqual(st, 403, js)
        adm = self.login("adm", "admpass1")
        self.call(adm, "tg_mark_blocked", {"tg_id": 555, "blocked": False})
        self.call(owner, "tg_mark_blocked", {"tg_id": 555, "blocked": True})
        # licence_status accessible a tous les roles connectes
        lic_r = self.call(res, "license_status")
        self.assertTrue(lic_r["valid"])

    def test_07_license_gate_http(self):
        cookie = self.login("admin", "adminpass1")
        os.environ["CONTINENT_LICENSE_KEY"] = "SUSPN-SUSPN-SUSPN-SUSPN-SUSPN"
        try:
            st, js, _ = self.post("/api/dashboard", {}, cookie=cookie)
            self.assertEqual(st, 403, js)
            self.assertFalse(js["ok"])
            self.assertTrue(js.get("locked"))
            self.assertEqual(js["license"]["status"], "suspended")
            st, js, _ = self.post("/api/account_create", {"proto": "ssh", "username": "blocked1",
                                                         "password": "pass1234", "days": 1}, cookie=cookie)
            self.assertEqual(st, 403, js)
            # actions autorisees malgre le blocage
            st, js, _ = self.post("/api/license_status", {}, cookie=cookie)
            self.assertEqual(st, 200, js)
            self.assertFalse(js["data"]["valid"])
            st, js, _ = self.post("/api/license_check", {}, cookie=cookie)
            self.assertEqual(st, 200, js)
            self.assertEqual(js["data"]["status"], "suspended")
            st, js, _ = self.post("/api/profile", {}, cookie=cookie)
            self.assertEqual(st, 200, js)
        finally:
            os.environ.pop("CONTINENT_LICENSE_KEY", None)
        st, js, _ = self.post("/api/dashboard", {}, cookie=cookie)
        self.assertEqual(st, 200, js)
        self.assertTrue(js["ok"])

    def json_get(self, path, cookie):
        c = self.conn()
        c.request("GET", path, headers={"Cookie": cookie})
        r = c.getresponse()
        js = json.loads(r.read().decode())
        c.close()
        return js

    def test_04_reseller_and_admin_restrictions(self):
        res = self.login("res", "respass1")
        # creation dans le quota
        r1 = self.call(res, "account_create", {"proto": "ssh", "username": "rcli1",
                                                "password": "pass1234", "days": 5})
        r2 = self.call(res, "account_create", {"proto": "ssh", "username": "rcli2",
                                                "password": "pass1234", "days": 5})
        # 3e compte refuse (quota comptes 2)
        err = self.call(res, "account_create", {"proto": "ssh", "username": "rcli3",
                                                 "password": "pass1234", "days": 1}, expect_ok=False)
        self.assertIn("Quota", err)
        # duree > max_days
        self.call(res, "account_delete", {"proto": "ssh", "username": "rcli2"})
        err = self.call(res, "account_create", {"proto": "ssh", "username": "rcli3",
                                                 "password": "pass1234", "days": 11}, expect_ok=False)
        self.assertIn("maximum", err)
        # liste scopee
        lst = self.call(res, "accounts_list", {})
        self.assertTrue(all(a["created_by"] == "res" for a in lst))
        # interdictions serveur
        for action, data in (("users_list", {}), ("config_save", {"name": "hack"}),
                             ("backup_create", {}), ("audit_list", {}),
                             ("user_create", {"username": "x", "password": "pass1234"}),
                             ("dropbear_set", {"ports": "2222"})):
            st, js, _ = self.post("/api/" + action, data, cookie=res)
            self.assertEqual(st, 403, (action, st, js))
        # detail d'un compte d'un autre (cree par admin)
        owner = self.login("admin", "adminpass1")
        res_admin = self.call(owner, "account_create", {"proto": "ssh", "username": "ownercli",
                                                         "password": "pass1234", "days": 5})
        st, js, _ = self.post("/api/account_detail", {"proto": "ssh", "username": "ownercli"}, cookie=res)
        self.assertEqual(st, 403)
        self.assertIn("appartient", js["error"])
        self.call(owner, "account_delete", {"proto": "ssh", "username": "ownercli"})
        # admin : pas d'acces users/backup
        adm = self.login("adm", "admpass1")
        for action in ("users_list", "backup_create", "audit_list" if False else "panel_info"):
            st, js, _ = self.post("/api/" + action, {}, cookie=adm)
            self.assertEqual(st, 403, (action, st, js))
        # admin peut gerer les comptes
        self.call(adm, "account_create", {"proto": "vmess", "username": "admcli", "days": 2})
        self.call(adm, "account_delete", {"proto": "vmess", "username": "admcli"})
        # suppression d'un utilisateur : sa session devient invalide
        core.create_user("tempu", "temppass1", role="reseller", max_days=5,
                         quota_days=5, quota_accounts=1, created_by="admin")
        tck = self.login("tempu", "temppass1")
        self.call(owner, "user_delete", {"username": "tempu"})
        st, js, _ = self.post("/api/dashboard", {}, cookie=tck)
        self.assertEqual(st, 401)
        # nettoyage
        self.call(res, "account_delete", {"proto": "ssh", "username": "rcli1"})

    def test_05_telegram_messaging_api(self):
        owner = self.login("admin", "adminpass1")
        store.set_setting("super_admin", "777")
        core.tg_touch({"id": 555, "first_name": "Lina", "username": "lina"})
        ok, req = core.tg_request_access(555, "Bonjour, acces svp")
        self.assertTrue(ok)
        reqs = self.call(owner, "tg_requests", {"status": "pending"})
        rid = [r for r in reqs if r["tg_id"] == 555][0]["id"]
        self.call(owner, "tg_request_resolve", {"id": rid, "accept": True})
        users = self.call(owner, "tg_users", {"search": "lina"})
        self.assertTrue(any(u["tg_id"] == 555 and u["authorized"] for u in users))
        conv = self.call(owner, "conv_open", {"tg_id": 555})
        cid = conv["id"]
        with mock.patch.object(telegram_api, "send_message", return_value=(True, "ok")) as m:
            self.call(owner, "conv_send", {"conv_id": cid, "text": "Salut, comment vas-tu ?"})
            m.assert_called_once()
        msgs = self.call(owner, "conv_messages", {"conv_id": cid})
        self.assertEqual(msgs[-1]["text"], "Salut, comment vas-tu ?")
        self.assertEqual(msgs[-1]["delivered"], 1)
        # echec Telegram : pas de faux succes
        with mock.patch.object(telegram_api, "send_message",
                               return_value=(False, "Forbidden: bot was blocked by the user")):
            err = self.call(owner, "conv_send", {"conv_id": cid, "text": "Test echec"}, expect_ok=False)
            self.assertIn("Envoi echoue", err)
        msgs = self.call(owner, "conv_messages", {"conv_id": cid})
        self.assertEqual(msgs[-1]["delivered"], 0)
        self.assertTrue(core.get_tg_user(555)["blocked"])
        # conversation fermee : envoi refuse
        self.call(owner, "conv_close", {"conv_id": cid})
        err = self.call(owner, "conv_send", {"conv_id": cid, "text": "Apres fermeture"}, expect_ok=False)
        self.assertIn("fermee", err)
        # revocation
        self.call(owner, "tg_authorize", {"tg_id": 555, "authorize": False})
        self.assertIsNone(core.tg_role(555))


if __name__ == "__main__":
    unittest.main(verbosity=2)
