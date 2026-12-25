"""CONTINENT TUNNEL — backend central (FastAPI). Panel, terminal, bot share this API."""
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from .database import get_db, Base, engine
from .config import get_settings
from .routes import auth, users, clients, configs, quotas, stats, settings as settings_route

Base.metadata.create_all(bind=engine)
app = FastAPI(title="CONTINENT TUNNEL", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

@app.get("/health")
def health(): return {"status": "ok", "app": "CONTINENT TUNNEL"}

app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(users.router, prefix="/api/users", tags=["users"])
app.include_router(clients.router, prefix="/api/clients", tags=["clients"])
app.include_router(configs.router, prefix="/api/configs", tags=["configs"])
app.include_router(quotas.router, prefix="/api/quotas", tags=["quotas"])
app.include_router(stats.router, prefix="/api/stats", tags=["stats"])
app.include_router(settings_route.router, prefix="/api/settings", tags=["settings"])
