#!/usr/bin/env python3
"""CONTINENT TUNNEL — real traffic collector.

Reads the Xray access log and increments per-client usage in the database
(same code path as the backend: app.services.traffic.collect_xray).
Run periodically, e.g. cron every 5 minutes:

    */5 * * * * /opt/ct-venv/bin/python /opt/continent-tunnel/tools/traffic_collector.py

Honesty rules (never simulated):
  - log missing / unreadable  -> prints {"status": "unavailable", "reason": ...}, exit 0
  - nothing invented: only bytes actually parsed from the log are counted
  - idempotent: resumes from /var/lib/ct/xray.offset
  - quota exceeded -> the concerned client is auto-suspended (that client only)

Database: CT_DATABASE_URL (same env file as the backend, /etc/ct/backend.env).
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))


def main() -> int:
    if not os.environ.get("CT_DATABASE_URL") and os.path.exists("/etc/ct/backend.env"):
        # Reuse the installer-generated environment (no secrets in this repo).
        for line in open("/etc/ct/backend.env"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k, v)
    try:
        from app.database import SessionLocal
        from app.services.traffic import collect_xray
    except Exception as e:  # backend not importable -> honest failure
        print(json.dumps({"status": "error", "reason": f"backend not importable: {e}"}))
        return 1
    db = SessionLocal()
    try:
        res = collect_xray(db)
        print(json.dumps(res))
        return 0 if res.get("status") in ("ok", "unavailable") else 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
