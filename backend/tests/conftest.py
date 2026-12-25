"""Shared fixtures: seeded API test client (super admin, admin, VLESS config)."""
import os
import sys
import tempfile

os.environ.setdefault("CT_DATABASE_URL", "sqlite:///" + tempfile.mktemp(suffix=".db"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import User, VpnConfig
from app.auth import hash_password


@pytest.fixture
def client():
    engine = create_engine("sqlite:///" + tempfile.mktemp(suffix=".db"))
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    def override():
        s = Session()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override
    s = Session()
    # Seed: super admin, admin with quota, VLESS config
    sa = User(username="boss@ct", password_hash=hash_password("secret1"), role="super_admin")
    s.add(sa)
    adm = User(username="adm@ct", password_hash=hash_password("secret1"), role="admin",
               parent_id=None, quota_bytes=100 * 1024**3)
    s.add(adm)
    cfg = VpnConfig(name="ORANGE PREMIUM", protocol="VLESS", engine="xray", transport="ws", path="/ws", ports="443")
    s.add(cfg)
    s.commit()
    s.close()
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
