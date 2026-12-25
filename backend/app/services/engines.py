"""Engine wiring: every protocol account must be backed by a real engine.

SSH engine = real system user (useradd / chpasswd / usermod / userdel) — root only.
Nothing is ever faked: each call returns an explicit (ok, detail) and the API
surfaces it. On a non-root dev machine the engine reports 'requires root'
instead of pretending the account was provisioned.
"""
import datetime
import os
import shutil
import subprocess


def _root_engine_available() -> tuple:
    if os.geteuid() != 0:
        return False, "requires root on the VPS"
    for b in ("useradd", "chpasswd", "usermod", "userdel"):
        if not shutil.which(b):
            return False, f"{b} not found"
    return True, ""


def _run(args, input_text=None):
    try:
        r = subprocess.run(args, input=input_text, capture_output=True, text=True, timeout=15)
        return r.returncode == 0, (r.stderr or r.stdout).strip()
    except Exception as e:  # noqa: BLE001 — reported, never swallowed silently
        return False, str(e)


def _expiry(days: int) -> str:
    return (datetime.date.today() + datetime.timedelta(days=days)).isoformat()


def provision_ssh_user(username: str, password: str, days: int) -> tuple:
    ok, why = _root_engine_available()
    if not ok:
        return False, why
    expiry = _expiry(days)
    exists, _ = _run(["id", "-u", username])
    if exists:
        ok1, e1 = _run(["usermod", "-e", expiry, "-s", "/bin/false", username])
    else:
        ok1, e1 = _run(["useradd", "-e", expiry, "-s", "/bin/false", "-M", username])
    if not ok1:
        return False, f"useradd: {e1}"
    ok2, e2 = _run(["chpasswd"], input_text=f"{username}:{password}\n")
    if not ok2:
        return False, f"chpasswd: {e2}"
    return True, f"SSH system user {username} provisioned (expires {expiry})"


def suspend_ssh_user(username: str) -> tuple:
    ok, why = _root_engine_available()
    if not ok:
        return False, why
    ok1, e1 = _run(["usermod", "-L", username])
    return ok1, ("locked (login refused, data kept)" if ok1 else f"usermod -L: {e1}")


def resume_ssh_user(username: str) -> tuple:
    ok, why = _root_engine_available()
    if not ok:
        return False, why
    ok1, e1 = _run(["usermod", "-U", username])
    return ok1, ("unlocked" if ok1 else f"usermod -U: {e1}")


def delete_ssh_user(username: str) -> tuple:
    ok, why = _root_engine_available()
    if not ok:
        return False, why
    exists, _ = _run(["id", "-u", username])
    if not exists:
        return True, "no system user to remove"
    ok1, e1 = _run(["userdel", "-r", username])
    return ok1, ("removed" if ok1 else f"userdel: {e1}")


def set_ssh_expiry(username: str, expires_at) -> tuple:
    ok, why = _root_engine_available()
    if not ok:
        return False, why
    d = expires_at.date().isoformat() if hasattr(expires_at, "date") else str(expires_at)[:10]
    ok1, e1 = _run(["usermod", "-e", d, username])
    return ok1, (f"expiry set {d}" if ok1 else f"usermod -e: {e1}")


def set_ssh_password(username: str, password: str) -> tuple:
    ok, why = _root_engine_available()
    if not ok:
        return False, why
    ok1, e1 = _run(["chpasswd"], input_text=f"{username}:{password}\n")
    return ok1, ("password updated" if ok1 else f"chpasswd: {e1}")


def is_ssh_engine(cfg) -> bool:
    return bool(cfg) and (getattr(cfg, "engine", "") == "ssh" or getattr(cfg, "protocol", "") == "SSH")
