"""Tests locaux de la console terminal et du CLI (sans VPS)."""
import builtins
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="continent-console-")
for k, v in {
    "CONTINENT_DATA_DIR": os.path.join(TMP, "etc"),
    "CONTINENT_DB": os.path.join(TMP, "etc", "continent.db"),
    "CONTINENT_XRAY_CONFIG": os.path.join(TMP, "xray", "config.json"),
    "CONTINENT_XRAY_DIR": os.path.join(TMP, "xray"),
    "CONTINENT_NGINX_ROUTES": os.path.join(TMP, "nginx", "routes.conf"),
    "CONTINENT_NGINX_CERT": os.path.join(TMP, "xray", "xray.crt"),
    "CONTINENT_NGINX_KEY": os.path.join(TMP, "xray", "xray.key"),
    "CONTINENT_PANEL_DIR": os.path.join(TMP, "panel"),
    "CONTINENT_BOT_DIR": os.path.join(TMP, "bot"),
    "CONTINENT_BACKUP_DIR": os.path.join(TMP, "backups"),
    "CONTINENT_NO_RESTART": "1",
    "CONTINENT_NO_SYNC": "1",
    "CONTINENT_NO_COLOR": "1",
    "CONTINENT_LICENSE_BASE_URL": "file:///" + ROOT.replace("\\", "/") + "/tests/fixtures/source_a",
    "CONTINENT_PUBLIC_IP": "107.175.221.209",
    "CONTINENT_UPDATE_URL": "file:///" + ROOT.replace("\\", "/") + "/update.json",
}.items():
    os.environ[k] = v
sys.path.insert(0, os.path.join(ROOT, "module"))
sys.path.insert(0, os.path.join(ROOT, "menu"))

import configs_core  # noqa: E402
import console  # noqa: E402
import continent_core as core  # noqa: E402
import license_core  # noqa: E402
import store  # noqa: E402
import xray_core  # noqa: E402


class FakeSSH:
    def __init__(self):
        self.users = {}

    def create_ssh_account(self, username, password, days, created_by_id=None):
        if username in self.users:
            return False, "existe deja"
        self.users[username] = {"password": password, "days": days, "locked": False}
        return True, "OK"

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
        return True, "expire"

    def reset_ssh_password(self, username, password):
        if username not in self.users:
            return False, "introuvable"
        self.users[username]["password"] = password
        return True, "ok"

    def get_ssh_usernames(self):
        return list(self.users)

    def get_ssh_account_details(self, username):
        return (True, "Expiry : 2030-01-01") if username in self.users else (False, "absent")


def run_with_inputs(inputs, fn):
    it = iter(inputs)

    def fake_input(prompt=""):
        try:
            return next(it)
        except StopIteration:
            raise EOFError()
    old = builtins.input
    builtins.input = fake_input
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            fn()
    finally:
        builtins.input = old
    return buf.getvalue()


class ConsoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        store.init_db()
        xray_core.ensure_defaults()
        core.ssh_core = FakeSSH()
        res = license_core.check(key="TESTT-TESTT-TESTT-TESTT-TESTT", force_remote=True)
        assert res.get("valid"), res

    def test_01_frames_aligned_utf8_and_ascii(self):
        for mode in ("0", "1"):
            os.environ["CONTINENT_ASCII"] = mode
            for width in (42, 55, 78):
                os.environ["CONTINENT_TERM_WIDTH"] = str(width)
                box = console.box_lines("TITRE " * 8, [
                    "court", "ligne tres longue " * 7, "", "erreur: conflit 443/tcp"], width=width)
                lens = {console.visible_len(console.strip_ansi(l)) for l in box}
                self.assertEqual(lens, {width}, (mode, width, lens))
                if mode == "1":
                    for l in box:
                        self.assertTrue(all(ord(ch) < 128 for ch in l), l)
                else:
                    self.assertIn("┏", box[0])
        os.environ["CONTINENT_ASCII"] = "0"
        self.assertEqual(console.render_selfcheck(), [])
        os.environ.pop("CONTINENT_TERM_WIDTH", None)

    def test_02_menu_creates_ssh_and_vless(self):
        # Menu principal -> Categorie 1 -> [01] SSH -> [01] Creer un compte
        out = run_with_inputs(
            ["1", "1", "01", "alice", "", "30", "0", "",
             "", "02", "", "0", "0", "4"],
            console.Console().main_menu)
        self.assertIn("COMPTE CREE", out)
        self.assertIn("alice", out)
        row = store.query_one("SELECT * FROM clients WHERE proto='ssh' AND username='alice'")
        self.assertIsNotNone(row)
        self.assertEqual(row["status"], "active")
        # Menu principal -> Categorie 1 -> [02] VLESS -> [01] Creer -> config 1
        out = run_with_inputs(
            ["1", "2", "01", "1", "bob", "30", "100", "", "",
             "0", "0", "4"],
            console.Console().main_menu)
        self.assertIn("bob", out)
        c = store.query_one("SELECT * FROM clients WHERE proto='vless' AND username='bob'")
        self.assertIsNotNone(c)
        self.assertEqual(c["quota_bytes"], 100 * 1048576)
        ok, rows = core.list_accounts({"username": "root", "role": "owner", "status": "active"},
                                      proto="vless", search="bob")
        self.assertTrue(ok)
        self.assertEqual([r["username"] for r in rows], ["bob"])
        with open(store.XRAY_CONFIG, encoding="utf-8") as f:
            doc = json.load(f)
        txt = json.dumps(doc)
        self.assertIn("bob", txt)

    def test_03_ports_section(self):
        os.environ["CONTINENT_ASCII"] = "1"
        out = run_with_inputs(["0"], lambda: console.Console().ports_menu())
        self.assertIn("PORTS & PARE-FEU", out)
        self.assertIn("Dropbear", out)
        self.assertIn("OpenSSH", out)
        os.environ["CONTINENT_ASCII"] = "0"

    def test_03b_clear_uses_real_terminal_clear(self):
        class TTY:
            def __init__(self):
                self.data = ""

            def isatty(self):
                return True

            def write(self, s):
                self.data += s

            def flush(self):
                pass
        tty = TTY()
        old = sys.stdout
        sys.stdout = tty
        try:
            console.clear_screen()
        finally:
            sys.stdout = old
        self.assertIn("\033[2J", tty.data)
        self.assertIn("\033[H", tty.data)
        self.assertIn("\033[3J", tty.data)

    def test_03c_invalid_input_stops_after_three_tries(self):
        out = run_with_inputs(["x", "", "zzz", ""], console.Console().main_menu)
        self.assertIn("Trop de saisies invalides", out)
        self.assertIn("Choix invalide", out)

    def test_03d_license_gate_blocks_terminal(self):
        os.environ["CONTINENT_LICENSE_KEY"] = "SUSPN-SUSPN-SUSPN-SUSPN-SUSPN"
        try:
            out = run_with_inputs(["3"], console.Console().main_menu)
        finally:
            os.environ.pop("CONTINENT_LICENSE_KEY", None)
        self.assertIn("LICENCE CONTINENT TUNNEL", out)
        self.assertIn("suspended", out)
        self.assertNotIn("MENU PRINCIPAL", out)

    def test_03e_all_sections_open_without_crash(self):
        os.environ["CONTINENT_ASCII"] = "1"
        con = console.Console()
        for name in ("users_menu", "quotas_menu", "resellers_menu", "statistics_menu",
                     "system_info_menu", "security_menu", "installation_menu",
                     "backup_menu", "restore_menu", "update_menu", "rollback_menu",
                     "panel_menu", "bot_menu", "domain_menu", "certs_menu", "nodes_menu",
                     "services_menu", "logs_menu", "firewall_menu", "paths_menu",
                     "configs_menu", "accounts_center"):
            inputs = ["", "0"] if name == "accounts_center" else ["0"]
            with self.subTest(section=name):
                out = run_with_inputs(inputs, getattr(con, name))
                self.assertTrue(len(out) > 0, name)
        os.environ["CONTINENT_ASCII"] = "0"

    def test_04_routes_generation(self):
        cfgs = configs_core.list_configs()
        routes = xray_core.render_nginx_routes(cfgs)
        self.assertIn("location = /vless {", routes)
        self.assertIn("location ^~ /vless-grpc {", routes)
        self.assertIn("grpc_pass grpc://127.0.0.1:24456;", routes)
        self.assertIn("proxy_pass http://127.0.0.1:14016;", routes)
        for line in routes.splitlines():
            if line.startswith("location"):
                self.assertIn(" /", line, line)

    def test_05_cli(self):
        env = dict(os.environ)
        env["CONTINENT_ASCII"] = "1"
        cli = os.path.join(ROOT, "module", "continent_cli.py")
        r = subprocess.run([sys.executable, cli, "init"], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = subprocess.run([sys.executable, cli, "apply"], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("OK", r.stdout)
        r = subprocess.run([sys.executable, cli, "accounts", "--proto", "vless"],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("bob", r.stdout)
        r = subprocess.run([sys.executable, cli, "expire"], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("expired", r.stdout)
        r = subprocess.run([sys.executable, cli, "backup", "create", "--note", "test"],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        info = json.loads(r.stdout)
        self.assertTrue(os.path.exists(info["file"]))
        r = subprocess.run([sys.executable, cli, "backup", "list"],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(info["name"], r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
