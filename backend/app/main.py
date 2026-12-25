"""CONTINENT TUNNEL — backend central (FastAPI). Panel, terminal, bot share this API."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from .database import Base, engine, ensure_local_node
from .errors import register_error_handlers
from .routes import auth, users, clients, configs, quotas, stats, settings as settings_route, audit as audit_route, banner as banner_route, protocols as protocols_route, nodes as nodes_route, bot as bot_route, system as system_route

# Create tables (migrations versionnées: alembic à ajouter en Étape finale)
Base.metadata.create_all(bind=engine)
ensure_local_node()

# Lightweight additive migration: add cred_username_enc to pre-existing DBs
from sqlalchemy import text as _text, inspect as _inspect
try:
    cols = {c["name"] for c in _inspect(engine).get_columns("clients")}
    if "cred_username_enc" not in cols:
        with engine.begin() as conn:
            conn.execute(_text("ALTER TABLE clients ADD COLUMN cred_username_enc TEXT"))
except Exception:
    pass  # fresh DBs already have it via create_all

app = FastAPI(title="CONTINENT TUNNEL", version="2.1.0")

# Loud, honest warning when development defaults are still in use in production.
from .config import get_settings as _gs
_s = _gs()
if "change-me" in _s.database_url or _s.jwt_secret.startswith("change-me"):
    import logging as _logging
    _logging.getLogger("ct").warning(
        "DEVELOPMENT DEFAULT SECRETS IN USE — set CT_DATABASE_URL / CT_SECRET_KEY / "
        "CT_JWT_SECRET (the installer writes them to /etc/ct/backend.env). "
        "Never expose this instance publicly with default secrets.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
                   expose_headers=["X-Incident-Id", "X-Error-Code"])
register_error_handlers(app)

@app.get("/health")
def health():
    return {"status": "ok", "app": "CONTINENT TUNNEL"}

app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(users.router, prefix="/api/users", tags=["users"])
app.include_router(clients.router, prefix="/api/clients", tags=["clients"])
app.include_router(configs.router, prefix="/api/configs", tags=["configs"])
app.include_router(quotas.router, prefix="/api/quotas", tags=["quotas"])
app.include_router(stats.router, prefix="/api/stats", tags=["stats"])
app.include_router(settings_route.router, prefix="/api/settings", tags=["settings"])
app.include_router(audit_route.router, prefix="/api/audit", tags=["audit"])
app.include_router(banner_route.router, prefix="/api/banner", tags=["banner"])
app.include_router(protocols_route.router, prefix="/api/protocols", tags=["protocols"])
app.include_router(nodes_route.router, prefix="/api/nodes", tags=["nodes"])
app.include_router(bot_route.router, prefix="/api/bot", tags=["bot"])
app.include_router(system_route.router, prefix="/api/system", tags=["system"])

# Serve the panel (real SPA) at /
_panel = Path(__file__).resolve().parent.parent.parent / "panel"
if _panel.exists():
    app.mount("/", StaticFiles(directory=str(_panel), html=True), name="panel")
