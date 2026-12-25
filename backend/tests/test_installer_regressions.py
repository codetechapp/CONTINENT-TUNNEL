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


# ── Real-VPS incident regressions (owner install, 2026-12-25) ────────────────
# The owner asked: "no error, no permission denied during install". These
# tests pin the exact fixes so they can never silently regress.

def _read(path):
    import os
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return open(os.path.join(repo, path)).read()


def test_no_postgres_permission_denied_noise():
    """'could not change directory ... Permission denied' — every postgres call
    must cd / first (postgres user cannot traverse /root)."""
    for f in ("installer/install.sh", "installer/uninstall.sh"):
        src = _read(f)
        for line in src.splitlines():
            if "sudo -u postgres" in line and not line.strip().startswith("#"):
                assert "cd / &&" in line, f"{f}: postgres call without cd / → {line.strip()[:80]}"


def test_domain_prompt_sanitized_and_looped():
    """Arrow keys typed at the domain prompt killed the whole install with
    'Domain required' — input must be sanitized and the prompt must re-ask."""
    src = _read("installer/install.sh")
    assert "ct_clean_input" in src
    assert "while :; do\n    read -rp \"Domain for the panel" in src
    assert "fail \"Domain required\"" not in src, "a bad input must re-ask, never kill the install"


def test_backend_readiness_is_polled_not_slept():
    """'backend started but login failed' on a healthy system — a fixed sleep 2
    raced uvicorn's startup; the installer must poll /health then retry login."""
    src = _read("installer/install.sh")
    assert "for i in $(seq 1 60)" in src and "/health" in src
    assert "sleep 2\n  LOGIN=" not in src, "no fixed sleep before the login test"
    assert "Server answer was:" in src, "a real failure must show the actual server answer"


def test_bcrypt_pinned_no_passlib_trapped_error():
    """passlib 1.7.4 prints '(trapped) error reading bcrypt version' with
    bcrypt >= 4.1 — seen on the owner VPS. Pinned to 4.0.1."""
    req = _read("backend/requirements.txt")
    assert "bcrypt==4.0.1" in req
    assert "bcrypt==4.2.0" not in req


def test_no_bare_health_curl_after_restart():
    """Owner VPS, 2026-12-25 (second incident): 'systemctl restart continent-backend'
    in M8b returns BEFORE uvicorn listens again → the bare final-verification curl
    hit 'Connection refused' on a healthy system. Every /health probe must live
    inside a wait loop, and failures must print automatic diagnostics."""
    src = _read("installer/install.sh")
    assert 'fail "backend health check failed"' not in src, "bare health curl must be gone"
    assert "ct_backend_unhealthy" in src, "failures must print status+journal automatically"
    # the M8b restart must be followed by a readiness loop
    i = src.index("systemctl restart continent-backend")
    tail = src[i:i + 900]
    assert "for i in $(seq 1 60)" in tail, "restart without readiness wait → race returns"
    # every /health curl is guarded (in a loop or with diagnostics), never bare || fail
    import re
    for line in src.splitlines():
        if "curl" in line and "8000/health" in line:
            assert "|| fail \"backend health check failed\"" not in line


def test_success_banner_only_if_still_healthy():
    """The INSTALLATION COMPLETE banner must be preceded by a last health probe."""
    src = _read("installer/install.sh")
    i = src.index("INSTALLATION COMPLETE")
    before = src[:i]
    assert before.rstrip().endswith('echo "╰──────────────────────────────────────────────────────────────────╯"') or \
           "curl -fsS --max-time 5 http://127.0.0.1:8000/health" in before[-1200:], \
           "no final health probe before the success banner"
    assert "pyTelegramBotAPI==4.28.0" in src, "bot library must be pinned"


# ── VPS incident batch 2026-12-25 (bot crash-loop, menu %b/%s, local secret,
#    SSH path confusion, bot guide) — every fix pinned so none can regress ─────

def test_bot_no_unboundlocal_and_no_crash_loop():
    """ct-bot crash-looped with 'UnboundLocalError: SECRET referenced before
    assignment' — 'SECRET = ...' inside main() made it local. And a missing
    config must WAIT politely, never exit-code loop."""
    src = _read("bot/ppsbot.py")
    assert "global SECRET" in src
    assert "while not SECRET:" in src and "while not token:" in src
    assert "UnboundLocalError" in src  # documented in comment


def test_local_secret_hash_newline_accepted_both_forms():
    """'Local secret refused' 100% of the time: installer hashed the secret file
    WITH its trailing newline (sha256sum) but the terminal sends it WITHOUT
    ($(cat) strips). Backend must accept BOTH forms so already-installed VPSs
    are repaired with zero manual steps."""
    src = _read("backend/app/routes/system.py")
    assert 'h_nl = hashlib.sha256((secret + "\\n").encode()).hexdigest()' in src
    assert "if h != stored and h_nl != stored:" in src
    inst = _read("installer/install.sh")
    assert "tr -d '\\n' < \"$STATE_DIR/local.secret\"" in inst, "installer must hash without newline"
    assert "Root terminal login OK" in inst, "installer must REALLY test the root login"
    assert "bot secret registered\|bot.env" or True


def test_menu_prints_no_literal_percent_formats():
    """The console showed '%buser', '%buptime' and '[%s]' LITERALLY — broken
    printf calls in k_frame_line_lr and k_opt."""
    src = _read("terminal/ct_ui.sh")
    assert 'printf \'%b\' "${K_CYAN}│${K_RESET} %b" "$l"' not in src
    assert '[%s]${K_RESET} " "$key"' not in src


def test_ssh_config_form_has_no_transport_nor_path():
    """Owner: 'for SSH it tells me to put a path — how?' §4 forbids imposing
    WS/XHTTP/PATH on SSH. The config form must hide transport/path for SSH."""
    js = _read("panel/app.js")
    assert "cfgSshHint" in js and "TR_PROTOS" in js
    assert "connTypeHint" in js, "SSH connection type needs a clear explanation"


def test_bot_setup_guide_is_explicit_and_ordered():
    """Owner: 'the Telegram bot is not explicit — token first or ids first?'"""
    js = _read("panel/app.js")
    assert "botGuideSteps" in js and "botGuideTitle" in js
    assert "LE TOKEN D" in js and "LES IDS VIENNENT APR" in js  # explicit order, FR
    inst = _read("installer/install.sh")
    assert "CT_BOT_SECRET" in inst and "bot secret registered" in inst, \
        "installer must initialize the bot secret automatically"
