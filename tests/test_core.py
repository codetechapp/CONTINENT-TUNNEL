"""Tests locaux du backend CONTINENT TUNNEL (aucun VPS, aucun reseau)."""
import base64
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="continent-test-")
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
os.environ["CONTINENT_BOT_TEST"] = "1"
sys.path.insert(0, os.path.join(ROOT, "module"))

import backup_core
import configs_core
import continent_core as core
import ports_core
import store
import xray_conf
import xray_core


class FakeSSH:
    def __init__(self):
        self.users = {}

    def create_ssh_account(self, username, password, days, created_by_id=None):
        if username in self.users:
            return False, "<b>existe deja</b>"
        self.users[username] = {"password": password, "days": days, "locked": False}
        return True, f"<b>OK {username}</b>"

    def delete_ssh_account(self, username):
        if username not in self.users:
            return False, "introuvable"
        del self.users[username]
        return True, "supprime"

    def lock_ssh_account(self, username):
        if username not in self.users:
            return False, "introuvable"
        self.users[username]["locked"] = True
        return True, "verrouille"

    def unlock_ssh_account(self, username):
        if username not in self.users:
            return False, "introuvable"
        self.users[username]["locked"] = False
        return True, "deverrouille"

    def set_ssh_expiry(self, username, expiry):
        if username not in self.users:
            return False, "introuvable"
        self.users[username]["expiry"] = expiry
        return True, f"expire {expiry}"

    def reset_ssh_password(self, username, password):
        if username not in self.users:
            return False, "introuvable"
        self.users[username]["password"] = password
        return True, "ok"

    def get_ssh_usernames(self):
        return list(self.users)

    def get_ssh_account_details(self, username):
        return (True, "Expiry : 2030-01-01") if username in self.users else (False, "absent")


class FakeZivpn:
    def __init__(self):
        self.users = {}

    def create_zivpn_account(self, username, password, days, created_by_id=None):
        if username in self.users:
            return False, "existe deja"
        self.users[username] = {"password": password, "expiry": "2030-01-01", "active": True}
        return True, f"<b>ZIVPN {username}</b>"

    def delete_zivpn_account(self, username):
        if username not in self.users:
            return False, "introuvable"
        del self.users[username]
        return True, "supprime"

    def suspend_zivpn_account(self, username):
        self.users[username]["active"] = False
        return True, "suspendu"

    def resume_zivpn_account(self, username):
        self.users[username]["active"] = True
        return True, "reactive"

    def set_zivpn_expiry(self, username, expiry):
        self.users[username]["expiry"] = expiry
        return True, "ok"

    def reset_zivpn_password(self, username, password):
        self.users[username]["password"] = password
        return True, "ok"

    def _load_users(self):
        return {k: dict(v) for k, v in self.users.items()}


def actor(username, role=None):
    if role is None:
        u = store.get_user(username)
        role = u["role"] if u else "owner"
    return {"username": username, "role": role, "status": "active"}


class CoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        store.init_db()
        xray_core.ensure_defaults()
        core.ssh_core = FakeSSH()
        core.zivpn_core = FakeZivpn()
        core.create_user("root", "secret123", role="owner", max_days=0, created_by="test")
        core.create_user("admin1", "secret123", role="admin", max_days=0, created_by="root")
        core.create_user("res1", "secret123", role="reseller", max_days=15,
                         quota_days=60, quota_accounts=3, created_by="root")
        core.create_user("res2", "secret123", role="reseller", max_days=15,
                         quota_days=30, quota_accounts=2, created_by="root")

    def test_x25519_rfc7748(self):
        scalar = bytes.fromhex(
            "a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4")
        u = bytes.fromhex(
            "e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c")
        out = xray_conf.x25519(scalar, u)
        self.assertEqual(out.hex(),
                         "c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552")

    def test_defaults_and_config(self):
        cfgs = store.query("SELECT * FROM configs")
        self.assertEqual(len(cfgs), 8)
        doc = json.load(open(store.XRAY_CONFIG))
        self.assertEqual(doc["api"]["tag"], "api")
        self.assertEqual(xray_conf.validate_xray_doc(doc), [])
        paths = {(c["protocol"], c["path"]) for c in cfgs}
        self.assertIn(("vless", "/vless"), paths)
        self.assertIn(("trojan", "trojan-grpc"), paths)
        routes = open(store.NGINX_ROUTES).read()
        self.assertIn("location = /vless", routes)
        self.assertIn("proxy_pass http://127.0.0.1:14016", routes)

    def test_account_xray_lifecycle(self):
        root = actor("root")
        ok, res = core.create_account(root, "vless", "alice", 10)
        self.assertTrue(ok, res)
        self.assertIn("link", res["links"])
        self.assertTrue(res["links"]["link"].startswith("vless://"))
        ok, lst = core.list_accounts(root, proto="vless")
        self.assertTrue(any(a["username"] == "alice" for a in lst))
        doc = json.load(open(store.XRAY_CONFIG))
        ib = [i for i in doc["inbounds"] if i["protocol"] == "vless" and i.get("streamSettings", {}).get("network") == "websocket"][0]
        self.assertTrue(any(c["email"].startswith("alice@") for c in ib["settings"]["clients"]))
        ok, det = core.account_detail(root, "vless", "alice")
        self.assertTrue(ok)
        self.assertEqual(det["status"], "active")
        ok, msg = core.suspend_account(root, "vless", "alice")
        self.assertTrue(ok, msg)
        doc = json.load(open(store.XRAY_CONFIG))
        ib = [i for i in doc["inbounds"] if i["protocol"] == "vless" and i.get("streamSettings", {}).get("network") == "websocket"][0]
        self.assertFalse(any(c["email"].startswith("alice@") for c in ib["settings"]["clients"]))
        ok, msg = core.resume_account(root, "vless", "alice")
        self.assertTrue(ok, msg)
        ok, msg = core.renew_account(root, "vless", "alice", 5)
        self.assertTrue(ok, msg)
        ok, msg = core.delete_account(root, "vless", "alice")
        self.assertTrue(ok, msg)
        ok, _ = core.account_detail(root, "vless", "alice")
        self.assertFalse(ok)

    def test_all_xray_protocols(self):
        root = actor("root")
        # Configuration directe de test pour chaque protocole (ports libres).
        specs = [
            ("vless", "raw", "tls", 20001, "reality-test"),
            ("vmess", "raw", "none", 20002, ""),
            ("shadowsocks", "raw", "none", 20003, ""),
            ("socks", "raw", "none", 20004, ""),
            ("http", "raw", "tls", 20005, ""),
            ("wireguard", "none", "none", 20006, ""),
            ("hysteria", "hysteria", "tls", 20007, ""),
            ("masque", "masque", "tls", 20008, ""),
        ]
        created = []
        for i, (proto, trans, sec, port, name) in enumerate(specs):
            extra = {}
            if proto == "wireguard":
                extra = {"secret_key": "x", "address": "10.99.0.1/24"}
                extra["secret_key"], extra["public_key"] = xray_conf.wg_keypair()
            if proto == "hysteria":
                extra = {"version": 2}
            if proto == "masque":
                extra = {"address": "10.88.0.1/24"}
            data = {"name": "t-%s" % proto, "protocol": proto, "transport": trans,
                    "security": sec, "listen": "127.0.0.1", "port": port, "path": "",
                    "expose": "direct", "public_port": 0, "extra": extra}
            ok, res = core.config_save(root, data)
            self.assertTrue(ok, (proto, res))
            cid = res["id"]
            created.append(cid)
            ok, res = core.create_account(root, proto, "u" + proto, 7, config_id=cid)
            self.assertTrue(ok, (proto, res))
            ok, d = core.account_detail(root, proto, "u" + proto, cid)
            self.assertTrue(ok, d)
            self.assertTrue(d["links"], proto)
            if proto == "wireguard":
                self.assertIn("[Interface]", d["links"]["config"])
            if proto == "hysteria":
                self.assertTrue(d["links"]["link"].startswith("hysteria2://"))
            self.assertTrue(core.suspend_account(root, proto, "u" + proto, cid)[0])
            self.assertTrue(core.resume_account(root, proto, "u" + proto, cid)[0])
            self.assertTrue(core.delete_account(root, proto, "u" + proto, cid)[0])
        doc = json.load(open(store.XRAY_CONFIG))
        self.assertEqual(xray_conf.validate_xray_doc(doc), [])
        protos = {i["protocol"] for i in doc["inbounds"]}
        for p in ("vless", "vmess", "shadowsocks", "socks", "http", "wireguard", "hysteria", "masque"):
            self.assertIn(p, protos)
        for cid in created:
            self.assertTrue(core.config_delete(root, cid)[0])

    def test_reality_and_links(self):
        priv, pub = xray_conf.reality_keypair()
        self.assertTrue(priv and pub and priv != pub)
        root = actor("root")
        data = {"name": "t-reality", "protocol": "vless", "transport": "raw",
                "security": "reality", "listen": "127.0.0.1", "port": 21001,
                "path": "", "expose": "direct", "public_port": 0, "flow": "xtls-rprx-vision",
                "extra": {"target": "www.microsoft.com:443",
                          "server_names": ["www.microsoft.com"]}}
        ok, res = core.config_save(root, data)
        self.assertTrue(ok, res)
        ok, res = core.create_account(root, "vless", "realityu", 3, config_id=res["id"])
        self.assertTrue(ok, res)
        link = res["links"]["link"]
        self.assertIn("security=reality", link)
        self.assertIn("pbk=", link)
        self.assertIn("flow=xtls-rprx-vision", link)
        self.assertTrue(core.delete_account(root, "vless", "realityu", res["config_id"])[0])
        self.assertTrue(core.config_delete(root, res["config_id"])[0])

    def test_matrix_validation(self):
        root = actor("root")
        bad = [
            {"name": "bad1", "protocol": "vless", "transport": "websocket", "security": "reality", "port": 22001},
            {"name": "bad2", "protocol": "hysteria", "transport": "hysteria", "security": "none", "port": 22002},
            {"name": "bad3", "protocol": "masque", "transport": "raw", "security": "tls", "port": 22003},
            {"name": "bad5", "protocol": "vless", "transport": "websocket", "security": "tls",
             "port": 22, "expose": "direct"},
            {"name": "bad6", "protocol": "vless", "transport": "websocket", "security": "tls",
             "port": 22006, "expose": "nginx", "public_port": 443, "path": "sans-slash"},
        ]
        for d in bad:
            d.setdefault("listen", "127.0.0.1")
            ok, res = core.config_save(root, d)
            self.assertFalse(ok, (d["name"], res))
        # 443 UDP libre pour Hysteria malgre nginx TCP 443.
        ok, free = core.check_port(root, 443, "udp", "0.0.0.0")
        self.assertTrue(free["free"])
        ok, free = core.check_port(root, 443, "tcp", "0.0.0.0")
        self.assertFalse(free["free"])

    def test_path_change_keeps_clients(self):
        root = actor("root")
        cfgs = store.query("SELECT * FROM configs WHERE protocol='vmess'")
        cid = cfgs[0]["id"]
        old = cfgs[0]["path"]
        ok, res = core.create_account(root, "vmess", "pathuser", 5, config_id=cid)
        self.assertTrue(ok, res)
        ok, msg = core.config_set_path(root, cid, "/newpath")
        self.assertTrue(ok, msg)
        self.assertIn("1 compte", msg)
        ok, d = core.account_detail(root, "vmess", "pathuser", cid)
        self.assertTrue(d["links"]["link"])
        ok, _ = core.config_set_path(root, cid, "")
        self.assertFalse(ok)
        self.assertTrue(core.config_set_path(root, cid, old)[0])
        self.assertTrue(core.delete_account(root, "vmess", "pathuser", cid)[0])

    def test_roles_and_quotas(self):
        res = actor("res1")
        # Creation dans le quota
        ok, r1 = core.create_account(res, "ssh", "c1", 10, password="pass1234")
        self.assertTrue(ok, r1)
        ok, r2 = core.create_account(res, "ssh", "c2", 10, password="pass1234")
        self.assertTrue(ok, r2)
        ok, r3 = core.create_account(res, "zivpn", "c3", 10, password="pass1234")
        self.assertTrue(ok, r3)
        # 4e compte refuse (quota comptes = 3)
        ok, r4 = core.create_account(res, "ssh", "c4", 5, password="pass1234")
        self.assertFalse(ok)
        self.assertIn("Quota de comptes", r4)
        # Duree > max_days refusee
        ok, r5 = core.create_account(res, "ssh", "c5", 20, password="pass1234")
        self.assertFalse(ok)
        self.assertIn("maximum", r5)
        # Quota jours : 30 utilises sur 60, reste 30
        q = store.quota_summary("res1")
        self.assertEqual(q["received_days"], 60)
        self.assertEqual(q["allocated_days"], 30)
        self.assertEqual(q["remaining_days"], 30)
        self.assertEqual(q["accounts_active"], 3)
        # Isolation : res2 ne peut pas voir les comptes de res1
        res_b = actor("res2")
        ok, rows = core.list_accounts(res_b, proto="ssh")
        self.assertEqual(rows, [])
        with self.assertRaises(PermissionError):
            core.account_detail(res_b, "ssh", "c1")
        with self.assertRaises(PermissionError):
            core.delete_account(res_b, "ssh", "c1")
        # Reseller ne peut pas gerer configs/utilisateurs/backup
        with self.assertRaises(PermissionError):
            core.config_save(res, {"name": "hack", "protocol": "vless", "transport": "raw",
                                   "security": "tls", "port": 23001})
        with self.assertRaises(PermissionError):
            core.list_panel_users(res)
        with self.assertRaises(PermissionError):
            core.admin_update_user(res, "res1", {"quota_days": 9999})
        # Reseller ne peut pas augmenter sa propre limite
        with self.assertRaises(PermissionError):
            core.admin_update_user(res, "res1", {"max_days": 3650})
        # Admin ne peut pas gerer utilisateurs ni backup
        adm = actor("admin1", "admin")
        with self.assertRaises(PermissionError):
            core.list_panel_users(adm)
        with self.assertRaises(PermissionError):
            backup_core.create_backup(adm)
        # Quota jours depasse refuse
        ok, r6 = core.create_account(res, "ssh", "c6", 8, password="pass1234")
        self.assertFalse(ok)
        # Nettoyage pour les autres tests
        for proto, name in (("ssh", "c1"), ("ssh", "c2"), ("zivpn", "c3")):
            self.assertTrue(core.delete_account(res, proto, name)[0])
        # Renouvellement + quota (30 jours deja distribues, 30 restants)
        ok, r7 = core.create_account(res, "vless", "q1", 10)
        self.assertTrue(ok, r7)
        q = store.quota_summary("res1")
        self.assertEqual(q["remaining_days"], 20)
        ok, r8 = core.renew_account(res, "vless", "q1", 15)
        self.assertTrue(ok, r8)
        self.assertEqual(store.quota_summary("res1")["remaining_days"], 5)
        ok, r9 = core.renew_account(res, "vless", "q1", 10)
        self.assertFalse(ok)
        self.assertIn("Quota insuffisant", r9)
        self.assertTrue(core.delete_account(res, "vless", "q1")[0])
        q = store.quota_summary("res1")
        self.assertEqual(q["consumed_days"], 55)

    def test_subreseller_quota(self):
        root = actor("root")
        core.admin_update_user(root, "res2", {"quota_days": 100, "quota_days_used": 0}
                               if False else {"quota_days": 100})
        res2 = actor("res2")
        ok, msg = core.reseller_create_sub(res2, {"username": "sub1", "password": "pass1234",
                                                  "quota_days": 40, "quota_accounts": 2, "max_days": 5})
        self.assertTrue(ok, msg)
        q = store.quota_summary("res2")
        self.assertEqual(q["allocated_days"], 40)
        ok, msg = core.reseller_create_sub(res2, {"username": "sub2", "password": "pass1234",
                                                  "quota_days": 80, "quota_accounts": 2, "max_days": 5})
        self.assertFalse(ok)
        sub = actor("sub1", "sub_reseller")
        ok, r = core.create_account(sub, "ssh", "subcli", 4, password="pass1234")
        self.assertTrue(ok, r)
        with self.assertRaises(PermissionError):
            core.reseller_create_sub(sub, {"username": "sub3", "password": "pass1234",
                                           "quota_days": 1, "quota_accounts": 1, "max_days": 1})
        self.assertTrue(core.delete_account(sub, "ssh", "subcli")[0])
        self.assertTrue(core.admin_delete_user(res2, "sub1")[0])

    def test_concurrency_duplicate_and_quota(self):
        root = actor("root")
        results = []

        def worker(i):
            try:
                ok, res = core.create_account(root, "vmess", "dupuser", 5)
                results.append(ok)
            except Exception as exc:
                results.append("err:%s" % exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(results.count(True), 1, results)
        ok, rows = core.list_accounts(root, proto="vmess", search="dupuser")
        self.assertEqual(len(rows), 1)
        self.assertTrue(core.delete_account(root, "vmess", "dupuser")[0])

        core.create_user("resq", "secret123", role="reseller", max_days=10,
                         quota_days=10, quota_accounts=10, created_by="root")
        resq = actor("resq")
        out = []

        def create(i):
            ok, _ = core.create_account(resq, "ssh", "cc%d" % i, 6, password="pass1234")
            out.append(ok)

        th = [threading.Thread(target=create, args=(i,)) for i in range(5)]
        for t in th:
            t.start()
        for t in th:
            t.join()
        self.assertEqual(out.count(True), 1, out)  # 2 x 6 j > 10 j
        q = store.quota_summary("resq")
        self.assertLessEqual(q["remaining_days"], 4)
        ok, rows = core.list_accounts(resq, proto="ssh")
        for a in rows:
            core.delete_account(resq, a["proto"], a["username"])

    def test_system_accounts_lifecycle(self):
        root = actor("root")
        ok, res = core.create_account(root, "ssh", "sysuser", 30, password="pass1234")
        self.assertTrue(ok, res)
        self.assertEqual(res["password"], "pass1234")
        ok, res = core.suspend_account(root, "ssh", "sysuser")
        self.assertTrue(ok)
        self.assertTrue(core.ssh_core.users["sysuser"]["locked"])
        ok, res = core.resume_account(root, "ssh", "sysuser")
        self.assertTrue(ok)
        ok, res = core.renew_account(root, "ssh", "sysuser", 5)
        self.assertTrue(ok)
        ok, res = core.reset_account_password(root, "ssh", "sysuser", "newpass99")
        self.assertTrue(ok)
        self.assertEqual(core.ssh_core.users["sysuser"]["password"], "newpass99")
        ok, det = core.account_detail(root, "ssh", "sysuser")
        self.assertTrue(ok)
        self.assertEqual(det["proto"], "ssh")
        ok, res = core.delete_account(root, "ssh", "sysuser")
        self.assertTrue(ok, res)
        # Injection dans le nom
        ok, res = core.create_account(root, "ssh", "x;rm -rf /", 5, password="pass1234")
        self.assertFalse(ok)
        # ZIVPN
        ok, res = core.create_account(root, "zivpn", "ziv1", 7, password="pass1234")
        self.assertTrue(ok, res)
        self.assertTrue(core.suspend_account(root, "zivpn", "ziv1")[0])
        self.assertFalse(core.zivpn_core.users["ziv1"]["active"])
        self.assertTrue(core.resume_account(root, "zivpn", "ziv1")[0])
        self.assertTrue(core.delete_account(root, "zivpn", "ziv1")[0])

    def test_own_xray_port_not_conflict(self):
        import configs_core
        cfg = {"protocol": "vless", "transport": "websocket", "expose": "nginx",
               "port": 14016, "listen": "127.0.0.1"}
        fake = [{"service": "socket en ecoute (127.0.0.1)", "port": 14016, "proto": "tcp",
                 "listen": "127.0.0.1", "can_share": False}]
        os.makedirs(os.path.dirname(configs_core.store.XRAY_CONFIG), exist_ok=True)
        with open(configs_core.store.XRAY_CONFIG, "w", encoding="utf-8") as f:
            json.dump({"inbounds": [{"port": 14016}]}, f)
        with mock.patch.object(configs_core.ports_core, "find_conflicts", return_value=fake):
            self.assertEqual(configs_core._check_ports(cfg), [])
        other = dict(cfg, port=19999)
        with mock.patch.object(configs_core.ports_core, "find_conflicts",
                               return_value=[dict(fake[0], port=19999)]):
            self.assertEqual(len(configs_core._check_ports(other)), 1)

    def test_ssh_engine_chpasswd_format(self):
        import ssh_core
        cmds = []
        with mock.patch.object(ssh_core, "_user_exists", return_value=False), \
             mock.patch.object(ssh_core, "_run",
                              side_effect=lambda cmd, *a, **k: (cmds.append(cmd) or (0, "", ""))), \
             mock.patch.object(ssh_core.subprocess, "getoutput", return_value="ok"):
            ok, res = ssh_core.create_ssh_account("fmtuser", "Pa$s1234", 2)
        self.assertTrue(ok, res)
        self.assertEqual(cmds[1], "printf '%s:%s\\n' fmtuser 'Pa$s1234' | chpasswd")

    def test_dropbear_ports(self):
        root = actor("root")
        ok, msg = core.set_dropbear_ports(root, "22")
        self.assertFalse(ok)
        ok, msg = core.set_dropbear_ports(root, "109,443")
        self.assertFalse(ok)
        ok, msg = core.set_dropbear_ports(root, "2222,109")
        self.assertTrue(ok, msg)
        self.assertEqual(ports_core.dropbear_ports(), [2222, 109])
        ok, msg = core.set_dropbear_ports(root, "109,143")
        self.assertTrue(ok, msg)
        with self.assertRaises(PermissionError):
            core.set_dropbear_ports(actor("res1"), "2222")

    def test_backup_restore(self):
        root = actor("root")
        ok, res = core.create_account(root, "vless", "bkuser", 12)
        self.assertTrue(ok, res)
        core.create_user("hold", "pw123456", role="reseller", max_days=5,
                         quota_days=7, quota_accounts=2, created_by="root")
        ok, info = backup_core.create_backup(root, passphrase="phrase-test")
        self.assertTrue(ok, info)
        self.assertTrue(info["encrypted"])
        self.assertTrue(os.path.getsize(info["file"]) > 0)
        # corruption
        bad = os.path.join(TMP, "backups", "backup-bad.tar.gz")
        with open(bad, "wb") as f:
            f.write(b"not an archive")
        ok, res = backup_core.restore_backup(root, bad)
        self.assertFalse(ok)
        # mot de passe faux
        ok, res = backup_core.restore_backup(root, info["file"], passphrase="faux")
        self.assertFalse(ok)
        # suppression puis restauration
        self.assertTrue(core.delete_account(root, "vless", "bkuser")[0])
        ok, res = backup_core.restore_backup(root, info["file"], passphrase="phrase-test")
        self.assertTrue(ok, res)
        ok, det = core.account_detail(root, "vless", "bkuser")
        self.assertTrue(ok, det)
        self.assertTrue(store.get_user("hold"))
        # archive non chiffree
        ok, info2 = backup_core.create_backup(root)
        self.assertTrue(ok, info2)
        self.assertFalse(info2["encrypted"])
        # archive corrompue apres creation (octet modifie)
        raw = bytearray(open(info2["file"], "rb").read())
        raw[len(raw) // 2] ^= 0xFF
        bad2 = os.path.join(TMP, "backups", "backup-corrupt.tar.gz")
        open(bad2, "wb").write(raw)
        ok, res = backup_core.restore_backup(root, bad2)
        self.assertFalse(ok)
        # nettoyage
        core.delete_account(actor("root"), "vless", "bkuser")
        core.admin_delete_user(root, "hold")

    def test_telegram_users_and_conversations(self):
        store.set_setting("super_admin", "999")
        row, is_new = core.tg_touch({"id": 1001, "first_name": "Ann", "last_name": "B",
                                     "username": "ann"})
        self.assertTrue(is_new)
        self.assertTrue(core.tg_mark_notified(1001))
        self.assertFalse(core.tg_mark_notified(1001))  # une seule notification
        row, is_new = core.tg_touch({"id": 1001, "first_name": "Ann", "last_name": "B",
                                     "username": "ann"})
        self.assertFalse(is_new)
        self.assertFalse(core.tg_mark_notified(1001))
        self.assertIsNone(core.tg_role(1001))
        ok, res = core.tg_request_access(1001, "Bonjour, je veux un acces")
        self.assertTrue(ok, res)
        ok, res2 = core.tg_request_access(1001, "spam")
        self.assertFalse(ok)
        owner = actor("root")
        ok, reqs = core.list_access_requests(owner)
        self.assertEqual(len(reqs), 1)
        rid = reqs[0]["id"]
        ok, res = core.resolve_access_request(owner, rid, True)
        self.assertTrue(ok, res)
        role = core.tg_role(1001)
        self.assertEqual(role["role"], "reseller")
        self.assertIsNotNone(store.get_user(role["username"]))
        # conversation
        ok, conv = core.conv_open(owner, 1001)
        self.assertTrue(ok, conv)
        cid = conv["id"]
        ok, c = core.conv_can_send(owner, cid)
        self.assertTrue(ok)
        core.conv_record(1001, "out", "root", "Salut", conv_id=cid)
        core.conv_record(1001, "in", "ann", "Ca va", conv_id=cid)
        ok, msgs = core.conv_messages(owner, cid)
        self.assertEqual(len(msgs), 2)
        ok, msg = core.conv_close(owner, cid)
        self.assertTrue(ok)
        ok, c = core.conv_can_send(owner, cid)
        self.assertFalse(ok)
        self.assertIn("fermee", c)
        # un nouveau message utilisateur cree une nouvelle conversation ouverte
        core.conv_record(1001, "in", "ann", "Nouveau sujet")
        newc = core.conv_get_for_user(1001)
        self.assertIsNotNone(newc)
        self.assertNotEqual(newc["id"], cid)
        # anti-spam deuxieme demande refusee; refus d'une demande
        row, _ = core.tg_touch({"id": 1002, "first_name": "Bob"})
        core.tg_request_access(1002, "moi aussi")
        ok, reqs = core.list_access_requests(owner)
        ok, res = core.resolve_access_request(owner, reqs[0]["id"], False)
        self.assertTrue(ok)
        self.assertIsNone(core.tg_role(1002))
        ok, msg = core.tg_authorize(owner, 1001, False)
        self.assertTrue(ok)
        self.assertIsNone(core.tg_role(1001))

    def test_logs_and_audit(self):
        root = actor("root")
        rows = store.list_audit(100)
        self.assertTrue(any(r["action"] == "account_create" for r in rows))
        ok, d = core.dashboard(root)
        self.assertTrue(ok)
        self.assertIn("accounts", d)


if __name__ == "__main__":
    unittest.main(verbosity=2)
