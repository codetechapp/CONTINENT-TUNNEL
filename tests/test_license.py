"""Tests du systeme de licence signee (Ed25519, cache, expiration, 7 jours)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="continent-license-test-")
FIX = "file:///" + ROOT.replace("\\", "/") + "/tests/fixtures/"
os.environ["CONTINENT_DATA_DIR"] = os.path.join(TMP, "etc")
os.environ["CONTINENT_LICENSE_BASE_URL"] = FIX + "source_a"
os.environ["CONTINENT_PUBLIC_IP"] = "107.175.221.209"
os.environ["CONTINENT_NO_RESTART"] = "1"
sys.path.insert(0, os.path.join(ROOT, "module"))

import license_core  # noqa: E402

VALID = "TESTT-TESTT-TESTT-TESTT-TESTT"
EXPRD = "EXPRD-EXPRD-EXPRD-EXPRD-EXPRD"
OTHIP = "OTHIP-OTHIP-OTHIP-OTHIP-OTHIP"
SUSPN = "SUSPN-SUSPN-SUSPN-SUSPN-SUSPN"
MINIM = "MINIM-MINIM-MINIM-MINIM-MINIM"
RENEW = "RENEW-RENEW-RENEW-RENEW-RENEW"


class LicenseTests(unittest.TestCase):
    def setUp(self):
        os.environ["CONTINENT_LICENSE_BASE_URL"] = FIX + "source_a"
        os.environ["CONTINENT_PUBLIC_IP"] = "107.175.221.209"
        os.environ.pop("CONTINENT_LICENSE_OFFLINE", None)
        os.environ.pop("CONTINENT_LICENSE_TODAY", None)
        os.environ.pop("CONTINENT_LICENSE_KEY", None)
        for name in ("license.json", "license.key", "public_ip"):
            try:
                os.remove(os.path.join(license_core.DATA_DIR, name))
            except OSError:
                pass

    def test_01_valid_key_and_multiple_ips(self):
        res = license_core.check(key=VALID, force_remote=True)
        self.assertTrue(res["valid"], res)
        self.assertEqual(res["status"], "valid")
        self.assertEqual(res["expires"], "2099-12-31")
        self.assertEqual(res["source"], "remote")
        self.assertIn("107.175.221.209", res["ips"])
        self.assertIn("198.51.100.10", res["ips"])
        # Deuxieme IP autorisee par la meme cle
        os.environ["CONTINENT_PUBLIC_IP"] = "198.51.100.10"
        res = license_core.check(key=VALID, force_remote=True)
        self.assertTrue(res["valid"], res)
        # IP non autorisee
        os.environ["CONTINENT_PUBLIC_IP"] = "203.0.113.9"
        res = license_core.check(key=VALID, force_remote=True)
        self.assertFalse(res["valid"])
        self.assertEqual(res["status"], "ip_denied")
        # Cle inconnue / format invalide
        os.environ["CONTINENT_PUBLIC_IP"] = "107.175.221.209"
        res = license_core.check(key="ZZZZZ-ZZZZZ-ZZZZZ-ZZZZZ-ZZZZZ", force_remote=True)
        self.assertEqual(res["status"], "unknown_key")
        res = license_core.check(key="pas-une-cle", force_remote=True)
        self.assertEqual(res["status"], "invalid_format")
        res = license_core.check(key=SUSPN, force_remote=True)
        self.assertEqual(res["status"], "suspended")

    def test_02_cache_signed_and_offline(self):
        res = license_core.check(key=VALID, force_remote=True)
        self.assertTrue(res["valid"])
        st = license_core.load_state()
        self.assertIn("payload", st)
        self.assertIn("signature", st)
        ok, doc, err = license_core.verify_signed(st["payload"].encode("utf-8"), st["signature"])
        self.assertTrue(ok, err)
        # Panne GitHub : cache signe toujours valide, source = cache
        st["last_remote_ok_ts"] = 0
        license_core.save_state(st)
        os.environ["CONTINENT_LICENSE_OFFLINE"] = "1"
        res = license_core.check(key=VALID, force_remote=True)
        self.assertTrue(res["valid"], res)
        self.assertEqual(res["source"], "cache")
        self.assertFalse(res["remote_ok"])
        self.assertIn("hors ligne", res["remote_error"])
        ok_g, res_g = license_core.guard()
        self.assertTrue(ok_g)
        # Cache local modifie => signature invalide => refuse
        st = license_core.load_state()
        doc = json.loads(st["payload"])
        doc["licenses"][0]["expires"] = "2199-12-31"
        st["payload"] = json.dumps(doc)
        license_core.save_state(st)
        res = license_core.check(key=VALID, force_remote=True)
        self.assertFalse(res["valid"], res)
        self.assertEqual(res["status"], "unverified")
        # Retour en ligne : la source centrale repare le cache
        os.environ.pop("CONTINENT_LICENSE_OFFLINE", None)
        res = license_core.check(key=VALID, force_remote=True)
        self.assertTrue(res["valid"], res)
        self.assertEqual(res["expires"], "2099-12-31")

    def test_03_expiration_and_seven_days(self):
        os.environ["CONTINENT_LICENSE_TODAY"] = "2025-01-10"
        res = license_core.check(key=EXPRD, force_remote=True)
        self.assertFalse(res["valid"])
        self.assertEqual(res["status"], "expired")
        self.assertEqual(res["expired_since"], "2025-01-10")
        self.assertFalse(res["uninstall_due"])
        os.environ["CONTINENT_LICENSE_TODAY"] = "2025-01-16"
        res = license_core.check(key=EXPRD, force_remote=True)
        self.assertEqual(res["status"], "expired")
        self.assertFalse(res["uninstall_due"])
        # Panne reseau : jamais de desinstallation
        os.environ["CONTINENT_LICENSE_OFFLINE"] = "1"
        os.environ["CONTINENT_LICENSE_TODAY"] = "2025-01-20"
        res = license_core.check(key=EXPRD, force_remote=True)
        self.assertFalse(res["uninstall_due"])
        ok_u, msg = license_core.maybe_auto_uninstall(res)
        self.assertFalse(ok_u)
        os.environ.pop("CONTINENT_LICENSE_OFFLINE", None)
        res = license_core.check(key=EXPRD, force_remote=True)
        self.assertEqual(res["status"], "expired")
        self.assertTrue(res["uninstall_due"])

    def test_04_prolongation_and_reactivation(self):
        os.environ["CONTINENT_LICENSE_BASE_URL"] = FIX + "source_c"
        os.environ["CONTINENT_LICENSE_TODAY"] = "2025-02-01"
        res = license_core.check(key=RENEW, force_remote=True)
        self.assertEqual(res["status"], "expired")
        self.assertEqual(res["expires"], "2025-01-01")
        ok_g, _ = license_core.guard()
        self.assertFalse(ok_g)
        # Prolongation publiee sur la source centrale
        os.environ["CONTINENT_LICENSE_BASE_URL"] = FIX + "source_b"
        os.environ["CONTINENT_LICENSE_TODAY"] = "2025-02-02"
        res = license_core.check(key=RENEW, force_remote=True)
        self.assertTrue(res["valid"], res)
        self.assertEqual(res["expires"], "2099-12-31")
        self.assertIsNone(res.get("expired_since"))
        ok_g, _ = license_core.guard()
        self.assertTrue(ok_g)

    def test_05_auto_uninstall_order_and_safety(self):
        os.environ["CONTINENT_LICENSE_TODAY"] = "2025-01-20"
        res = license_core.check(key=MINIM, force_remote=True)
        self.assertFalse(res["uninstall_due"], res)
        self.assertEqual(res["expired_since"], "2025-01-20")
        os.environ["CONTINENT_LICENSE_TODAY"] = "2025-01-27"
        res = license_core.check(key=MINIM, force_remote=True)
        self.assertTrue(res["uninstall_due"], res)
        # Simulation : sauvegarde d'abord, puis desinstallation --force
        os.environ["CONTINENT_NO_RESTART"] = "0"
        calls = []

        class FakePath:
            def exists(self, p):
                return True

            def __getattr__(self, k):
                return getattr(os.path, k)

        class FakeOS:
            name = "posix"
            environ = os.environ
            path = FakePath()

            def __getattr__(self, k):
                return getattr(os, k)

        fake_os = FakeOS()
        real_os = license_core.os
        real_run = subprocess.run

        def fake_run(cmd, *a, **k):
            calls.append(list(cmd))
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")

        license_core.os = fake_os
        subprocess.run = fake_run
        try:
            ok_u, msg = license_core.maybe_auto_uninstall(res)
        finally:
            license_core.os = real_os
            subprocess.run = real_run
            os.environ["CONTINENT_NO_RESTART"] = "1"
        self.assertTrue(ok_u, msg)
        self.assertEqual(len(calls), 2, calls)
        self.assertIn("backup", calls[0])
        self.assertIn("create", calls[0])
        self.assertTrue(any(str(x).endswith("uninstall") for x in calls[1]), calls[1])
        self.assertIn("--force", calls[1])
        self.assertTrue(license_core.load_state().get("auto_uninstall_done"))

    def test_06_uninstall_cancelled_if_prolonged(self):
        os.environ["CONTINENT_LICENSE_TODAY"] = "2025-01-20"
        res = license_core.check(key=RENEW, force_remote=True)
        # RENEW est valide dans source_a (2099) : pas de desinstallation
        self.assertTrue(res["valid"])
        self.assertFalse(res["uninstall_due"])
        ok_u, msg = license_core.maybe_auto_uninstall({"uninstall_due": True, "remote_ok": False})
        self.assertFalse(ok_u)
        # Expiree dans source_c, puis prolongee dans source_b avant le recheck
        os.environ["CONTINENT_LICENSE_BASE_URL"] = FIX + "source_c"
        os.environ["CONTINENT_LICENSE_TODAY"] = "2025-02-01"
        res = license_core.check(key=RENEW, force_remote=True)
        os.environ["CONTINENT_LICENSE_TODAY"] = "2025-02-09"
        res = license_core.check(key=RENEW, force_remote=True)
        self.assertTrue(res["uninstall_due"], res)
        os.environ["CONTINENT_LICENSE_BASE_URL"] = FIX + "source_b"
        os.environ["CONTINENT_NO_RESTART"] = "0"
        calls = []
        class FakePath:
            def exists(self, p):
                return ("uninstall" in str(p)) or os.path.exists(p)

            def __getattr__(self, k):
                return getattr(os.path, k)

        class FakeOS:
            name = "posix"
            environ = os.environ
            path = FakePath()

            def __getattr__(self, k):
                return getattr(os, k)

        fake_os = FakeOS()
        real_os = license_core.os
        real_run = subprocess.run
        license_core.os = fake_os
        subprocess.run = lambda cmd, *a, **k: calls.append(list(cmd))
        try:
            ok_u, msg = license_core.maybe_auto_uninstall(res)
        finally:
            license_core.os = real_os
            subprocess.run = real_run
            os.environ["CONTINENT_NO_RESTART"] = "1"
        self.assertFalse(ok_u)
        self.assertIn("prolongee", msg.lower())
        self.assertEqual(calls, [])

    def test_07_cli_activate_and_status(self):
        env = dict(os.environ)
        env["CONTINENT_LICENSE_BASE_URL"] = FIX + "source_a"
        env["CONTINENT_PUBLIC_IP"] = "107.175.221.209"
        env["CONTINENT_LICENSE_TODAY"] = "2026-12-27"
        cli = os.path.join(ROOT, "module", "license_core.py")
        r = subprocess.run([sys.executable, cli, "activate", "--key", VALID],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(license_core.KEY_FILE, encoding="utf-8") as f:
            self.assertEqual(f.read().strip(), VALID)
        r = subprocess.run([sys.executable, cli, "status", "--json"],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        self.assertTrue(data["valid"], data)
        self.assertEqual(data["status"], "valid")

    def test_08_production_source_signature(self):
        with open(os.path.join(ROOT, "license", "licenses.json"), "rb") as f:
            payload = f.read()
        with open(os.path.join(ROOT, "license", "licenses.json.sig"), encoding="ascii") as f:
            sig = f.read().strip()
        ok, doc, err = license_core.verify_signed(payload, sig)
        self.assertTrue(ok, err)
        entry = license_core._find_entry(doc, "WFM2J-RA2P8-65N52-WWVSE-44RQJ")
        self.assertIsNotNone(entry)
        self.assertIn("107.175.221.209", entry["ips"])
        self.assertEqual(entry["expires"], "2027-12-27")
        self.assertEqual(entry.get("status", "active"), "active")


if __name__ == "__main__":
    unittest.main(verbosity=2)
