"""Tests locaux du mecanisme de versions et de mise a jour automatique."""
import json
import os
import stat
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="continent-update-test-")
os.environ["CONTINENT_DATA_DIR"] = os.path.join(TMP, "etc")
os.environ["CONTINENT_VERSION_FILE"] = os.path.join(TMP, "VERSION")
os.environ["CONTINENT_UPDATE_STATE"] = os.path.join(TMP, "last_update.json")
os.environ["CONTINENT_UPDATE_LOCK"] = os.path.join(TMP, "update.lock")
os.environ["CONTINENT_UPDATE_URL"] = "file:///" + ROOT.replace("\\", "/") + "/update.json"
os.environ["CONTINENT_NO_RESTART"] = "1"
sys.path.insert(0, os.path.join(ROOT, "module"))

import update_core  # noqa: E402


class UpdateTests(unittest.TestCase):
    def setUp(self):
        os.environ["CONTINENT_UPDATE_URL"] = "file:///" + ROOT.replace("\\", "/") + "/update.json"
        self.set_version("1.2.0")
        for name in ("last_update.json",):
            try:
                os.remove(os.path.join(TMP, name))
            except OSError:
                pass

    def set_version(self, v):
        with open(os.environ["CONTINENT_VERSION_FILE"], "w", encoding="utf-8") as f:
            f.write(v + "\n")

    def test_01_installed_version_and_status(self):
        self.assertEqual(update_core.installed_version(), "1.2.0")
        st = update_core.status(fetch=True)
        self.assertFalse(st["error"], st)
        self.assertEqual(st["installed"], "1.2.0")
        self.assertEqual(st["available"], "1.3.0")
        self.assertEqual(st["minimum_version"], "1.2.0")
        self.assertEqual(st["channel"], "stable")
        self.assertTrue(st["update_available"])
        self.assertFalse(st["update_required"])
        self.assertEqual(update_core.parse_version("1.10.0"), (1, 10, 0))

    def test_02_mandatory_policy(self):
        # Version installee sous le minimum autorise : mise a jour requise.
        self.set_version("1.1.0")
        st = update_core.status(fetch=True)
        self.assertTrue(st["update_available"])
        self.assertTrue(st["update_required"], st)
        # Version installee deja a jour.
        self.set_version("1.3.0")
        st = update_core.status(fetch=True)
        self.assertFalse(st["update_available"])
        self.assertFalse(st["update_required"])

    def test_03_reject_unstable_or_invalid_metadata(self):
        good = {"version": "2.0.0", "minimum_version": "1.0.0", "mandatory": True,
                "channel": "stable", "released": "2026-12-27", "notes": "test"}
        for bad in (dict(good, channel="beta"), dict(good, version="pas-une-version")):
            path = os.path.join(TMP, "bad.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(bad, f)
            os.environ["CONTINENT_UPDATE_URL"] = "file:///" + path.replace("\\", "/")
            ok, meta, err = update_core.remote_meta()
            self.assertFalse(ok, (bad, meta))
            self.assertTrue(err)
        path = os.path.join(TMP, "good.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(good, f)
        os.environ["CONTINENT_UPDATE_URL"] = "file:///" + path.replace("\\", "/")
        ok, meta, err = update_core.remote_meta()
        self.assertTrue(ok, err)
        self.assertEqual(meta["version"], "2.0.0")

    def test_04_auto_update_simulated(self):
        ok, msg = update_core.auto_update(license_check=lambda force_remote=False: (True, {"valid": True}))
        self.assertTrue(ok, msg)
        self.assertIn("simulee", msg)
        last = update_core.load_last_state()
        self.assertIn("last_run", last)
        self.assertTrue(last["last_run"]["ok"])
        self.assertEqual(last["last_run"]["version"], "1.3.0")
        # Deja a jour : aucune action.
        self.set_version("1.3.0")
        ok, msg = update_core.auto_update(license_check=lambda force_remote=False: (True, {"valid": True}))
        self.assertTrue(ok)
        self.assertIn("Deja a jour", msg)

    def test_05_auto_update_refused_when_license_invalid(self):
        ok, msg = update_core.auto_update(
            license_check=lambda force_remote=False: (False, {"valid": False, "status": "expired",
                                                              "message": "Licence expiree."}))
        self.assertFalse(ok)
        self.assertIn("Licence", msg)
        last = update_core.load_last_state()
        self.assertFalse(last["last_run"]["ok"])
        self.assertEqual(last["last_run"]["license"], "expired")

    def test_06_cli(self):
        import subprocess
        env = dict(os.environ)
        r = subprocess.run([sys.executable, os.path.join(ROOT, "module", "update_core.py"), "installed"],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "1.2.0")
        r = subprocess.run([sys.executable, os.path.join(ROOT, "module", "update_core.py"), "status"],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        self.assertEqual(data["available"], "1.3.0")


if __name__ == "__main__":
    unittest.main(verbosity=2)
