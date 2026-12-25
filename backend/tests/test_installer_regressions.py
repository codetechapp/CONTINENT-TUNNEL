"""Regression tests for REAL installer failures seen on a customer VPS (2026-12-25).

Failure 1: `tar -xzf sing-box.tar.gz -C /tmp/ct-sb` failed on a fresh machine
  (tar does NOT create the -C directory) and, with `set -u` (no -e), the
  failure was SILENT → milestone m5 recorded done without sing-box installed.
Failure 2: a Docker container already held port 80 → nginx could never start →
  certbot failed and the installer printed a misleading "DNS / firewall"
  message. The installer must detect the occupied port and name the holder.

These tests execute the REAL functions from installer/preflight.sh.
"""
import os
import socket
import subprocess
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PREFLIGHT = os.path.join(REPO, "installer", "preflight.sh")
INSTALL = os.path.join(REPO, "installer", "install.sh")


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def test_preflight_and_installer_are_valid_bash():
    for f in (PREFLIGHT, INSTALL):
        r = subprocess.run(["bash", "-n", f], capture_output=True, text=True)
        assert r.returncode == 0, f"bash -n failed for {f}: {r.stderr}"


def test_installer_wires_preflight_guards():
    src = open(INSTALL).read()
    assert '. "$PKG_DIR/installer/preflight.sh"' in src, "install.sh must source preflight.sh"
    assert "ct_assert_ports_free 80 443" in src, "install.sh must run the port pre-flight"
    assert "ct_heal_engine_binaries" in src, "install.sh must heal engine binaries (M5b)"
    assert "ct_port_occupants" in src, "certbot/nginx failure paths must name the port holder"


def test_heal_engine_binaries_from_empty_tmp(tmp_path):
    """The exact real-world bug: extraction into a non-existent directory."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    # simulate the customer's fresh VPS: /tmp extraction dirs absent
    subprocess.run(["bash", "-c", "rm -rf /tmp/ct-sb /tmp/ct-xray"], check=True)
    script = (
        f'. "{PREFLIGHT}"; '
        f'CT_BIN_DIR="{bindir}" ct_heal_engine_binaries "{REPO}"'
    )
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, f"heal failed: {r.stdout} {r.stderr}"
    assert (bindir / "xray").exists() and (bindir / "sing-box").exists()
    v1 = subprocess.run([str(bindir / "xray"), "version"], capture_output=True, text=True, timeout=30)
    v2 = subprocess.run([str(bindir / "sing-box"), "version"], capture_output=True, text=True, timeout=30)
    assert v1.returncode == 0 and v2.returncode == 0
    # idempotent: second call must also succeed with binaries already present
    r2 = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=120)
    assert r2.returncode == 0


def test_port_conflict_detected_and_named():
    """Occupy a port, then the pre-flight must fail and name the process."""
    port = _free_port()
    srv = subprocess.Popen(["python3", "-m", "http.server", str(port), "--bind", "0.0.0.0"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(1)
        r = subprocess.run(
            ["bash", "-c", f'. "{PREFLIGHT}"; ct_assert_ports_free {port}'],
            capture_output=True, text=True, timeout=30)
        assert r.returncode != 0, "occupied port must fail the pre-flight"
        out = r.stdout + r.stderr
        assert "ALREADY USED" in out
        assert "Holder" in out and "pid=" in out, f"holder not named: {out}"
    finally:
        srv.terminate()
        srv.wait(timeout=10)


def test_free_port_passes_preflight():
    port = _free_port()
    r = subprocess.run(
        ["bash", "-c", f'. "{PREFLIGHT}"; ct_assert_ports_free {port}'],
        capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, f"free port must pass: {r.stdout} {r.stderr}"


# --- Cycle 8: from-zero reinstall must be bulletproof on the customer's VPS ---
def _fake_ufw(tmp_path, state):
    d = tmp_path / "ufwbin"
    d.mkdir(exist_ok=True)
    log = tmp_path / "ufw_calls.log"
    log.write_text("")
    exe = d / "ufw"
    exe.write_text(
        "#!/bin/bash\n"
        f'echo "$@" >> "{log}"\n'
        'case "$1" in\n'
        f'  status) echo "Status: {state}";;\n'
        '  allow) exit 0;;\n'
        'esac\n')
    exe.chmod(0o755)
    return d, log


def test_firewall_opened_when_ufw_active(tmp_path):
    """ufw active → 22/80/443 must be opened (real VPS failure: certbot could
    never succeed because the installer never touched the firewall)."""
    bindir, log = _fake_ufw(tmp_path, "active")
    env = dict(os.environ, PATH=f"{bindir}:{os.environ['PATH']}")
    r = subprocess.run(["bash", "-c", f'. "{PREFLIGHT}"; ct_open_firewall_for_panel'],
                       capture_output=True, text=True, env=env, timeout=30)
    assert r.returncode == 0, r.stderr
    calls = log.read_text()
    assert "allow 22/tcp" in calls and "allow 80/tcp" in calls and "allow 443/tcp" in calls


def test_firewall_untouched_when_ufw_inactive(tmp_path):
    """ufw inactive → the installer must NOT enable/touch anything."""
    bindir, log = _fake_ufw(tmp_path, "inactive")
    env = dict(os.environ, PATH=f"{bindir}:{os.environ['PATH']}")
    r = subprocess.run(["bash", "-c", f'. "{PREFLIGHT}"; ct_open_firewall_for_panel'],
                       capture_output=True, text=True, env=env, timeout=30)
    assert r.returncode == 0, r.stderr
    assert "allow" not in log.read_text(), "no rules may be added when ufw is inactive"


def test_from_zero_reinstall_guards_present():
    src = open(INSTALL).read()
    # --reset path exists, demands explicit RESET confirmation, never touches packages
    assert '"--reset" = "$1"' in src or '${1:-}" = "--reset"' in src
    assert 'Type RESET to start a from-zero installation' in src
    assert "DROP DATABASE IF EXISTS continent" in src
    # state dir recreated after reset (else milestone() would fail on missing dir)
    reset_pos = src.index("--reset")
    assert "mkdir -p \"$STATE_DIR\"" in src[reset_pos:reset_pos + 2500]
    # M6 opens the firewall before certbot and diagnoses Let's Encrypt rate limits
    assert "ct_open_firewall_for_panel" in src
    assert "too many failed attempts" in src
    # M7 self-heals an existing role password (previous install leftovers)
    assert "ALTER ROLE continent WITH LOGIN PASSWORD" in src
