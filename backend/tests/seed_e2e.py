"""Seed for the E2E smoke test (run before e2e_smoke.sh).

Usage:
  cd backend
  rm -f e2e_fresh.db
  ../.venv/bin/python tests/seed_e2e.py
  CT_DATABASE_URL="sqlite:///$PWD/e2e_fresh.db" ../.venv/bin/python -m uvicorn app.main:app --port 8770 &
  bash tests/e2e_smoke.sh 8770
"""
import os
import sys

os.environ.setdefault("CT_DATABASE_URL", "sqlite:///" + os.path.join(os.getcwd(), "e2e_fresh.db"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import Base, engine, SessionLocal  # noqa: E402
from app.models import User, VpnConfig  # noqa: E402
from app.auth import hash_password  # noqa: E402

Base.metadata.create_all(engine)
s = SessionLocal()
if not s.query(User).filter_by(username="boss@ct").first():
    s.add(User(username="boss@ct", password_hash=hash_password("secret1"), role="super_admin"))
    s.add(VpnConfig(name="ORANGE PREMIUM", protocol="VLESS", engine="xray",
                    transport="ws", path="/ws", ports="443"))
    s.commit()
print("seeded ok (boss@ct / secret1 + config ORANGE PREMIUM)")
