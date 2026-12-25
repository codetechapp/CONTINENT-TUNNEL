"""CONTINENT TUNNEL — data models (PostgreSQL, BIGINT bytes, TIMESTAMPTZ UTC)."""
from sqlalchemy import Column, String, Integer, BigInteger, Boolean, DateTime, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .database import Base
import uuid

def uid(): return str(uuid.uuid4())

class User(Base):
    __tablename__ = "users"
    id = Column(String(36), primary_key=True, default=uid)
    username = Column(String(128), unique=True, nullable=False)  # must contain @
    password_hash = Column(String(255), nullable=False)  # never plaintext
    role = Column(String(32), nullable=False)  # super_admin/admin/reseller/sub_reseller/client
    status = Column(String(16), default="active")  # active/suspended/expired
    parent_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    can_create_sub = Column(Boolean, default=False)  # only super_admin can grant
    quota_bytes = Column(BigInteger, nullable=True)  # NULL = unlimited (super_admin)
    used_bytes = Column(BigInteger, default=0)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    parent = relationship("User", remote_side=[id], backref="children")

class VpnConfig(Base):
    __tablename__ = "vpn_configs"
    id = Column(String(36), primary_key=True, default=uid)
    name = Column(String(128), unique=True, nullable=False)  # only visible to resellers
    protocol = Column(String(32), nullable=False)  # VLESS/VMess/Trojan/SSH/Hysteria2/...
    engine = Column(String(32), nullable=False)  # xray/sing-box/ssh/openvpn
    transport = Column(String(32), default="raw")  # raw/ws/grpc/xhttp/quic/...
    path = Column(String(255), nullable=True)  # only for ws/grpc/xhttp
    ports = Column(Text, default="")  # e.g. "443,80"
    kind = Column(String(16), default="local")  # local/external
    locked = Column(Boolean, default=False)
    lock_password_hash = Column(String(255), nullable=True)
    params = Column(Text, default="{}")  # JSON, confidential
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class Assignment(Base):
    __tablename__ = "config_assignments"
    id = Column(String(36), primary_key=True, default=uid)
    config_id = Column(String(36), ForeignKey("vpn_configs.id"), nullable=False)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    __table_args__ = (UniqueConstraint("config_id", "user_id"),)

class Node(Base):
    """VPN node registry (§6). 'local' = this VPS (real provisioning).
    'external' = registered + authorizable, provisioning honestly refused
    until a remote agent exists (documented limitation)."""
    __tablename__ = "nodes"
    id = Column(String(36), primary_key=True, default=uid)
    name = Column(String(128), unique=True, nullable=False)
    host = Column(String(255), nullable=False, default="")  # domain or IP
    kind = Column(String(16), default="local")  # local/external
    status = Column(String(16), default="active")  # active/disabled
    protocols = Column(Text, default="[]")  # JSON list; [] = all protocols
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class NodeAssignment(Base):
    """§6: nodes explicitly authorized to a user (admins/resellers)."""
    __tablename__ = "node_assignments"
    id = Column(String(36), primary_key=True, default=uid)
    node_id = Column(String(36), ForeignKey("nodes.id"), nullable=False)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    __table_args__ = (UniqueConstraint("node_id", "user_id"),)

class ProtocolGrant(Base):
    """§5: protocols a user is authorized to create clients for (super-admin
    decides). No rows at all for a user = legacy full access (documented)."""
    __tablename__ = "protocol_grants"
    id = Column(String(36), primary_key=True, default=uid)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    protocol = Column(String(32), nullable=False)
    granted_by = Column(String(36), nullable=True)
    __table_args__ = (UniqueConstraint("user_id", "protocol"),)

class BotSettings(Base):
    """§11: Telegram bot configuration — single row (id='main').
    Token encrypted at rest; service secret stored as sha256 hash only."""
    __tablename__ = "bot_settings"
    id = Column(String(16), primary_key=True, default="main")
    token_enc = Column(Text, nullable=True)          # telegram bot token, Fernet-encrypted
    enabled = Column(Boolean, default=False)
    admins = Column(Text, default="[]")              # JSON [{"tg_id": 123, "user_id": "..."}]
    secret_hash = Column(String(128), nullable=True)  # sha256 of the bot service secret
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

class BotUser(Base):
    """§8.2 — a Telegram user who started the bot, recorded ONCE (tg_id is the
    primary key, so duplicate/simultaneous /start events cannot create two
    rows or two notifications). Drives the one-time 'new user' notification
    and the super admin's list of bot users."""
    __tablename__ = "bot_users"
    tg_id = Column(BigInteger, primary_key=True)            # Telegram user id
    username = Column(String(128), default="")              # @username if any
    first_name = Column(String(128), default="")            # display name
    first_seen_at = Column(DateTime(timezone=True), server_default=func.now())
    last_seen_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    authorized = Column(Boolean, default=False)

class BotAccessRequest(Base):
    """§2.1 — a Telegram user without authorization asks to join the service.
    The super admin sees the request (with the sender's Telegram id), and can
    accept it (mapped to a panel account) or refuse it — from bot buttons."""
    __tablename__ = "bot_access_requests"
    id = Column(String(36), primary_key=True, default=uid)
    tg_id = Column(BigInteger, nullable=False, index=True)  # Telegram user id
    tg_username = Column(String(128), default="")           # @username if any
    message = Column(Text, default="")                      # the user's own message
    status = Column(String(16), default="pending")          # pending/accepted/refused
    handled_by = Column(String(36), nullable=True)          # super admin user id
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    handled_at = Column(DateTime(timezone=True), nullable=True)

class Client(Base):
    __tablename__ = "clients"
    id = Column(String(36), primary_key=True, default=uid)
    username = Column(String(128), unique=True, nullable=False)
    config_id = Column(String(36), ForeignKey("vpn_configs.id"), nullable=False)
    created_by = Column(String(36), ForeignKey("users.id"), nullable=False)
    # VPN credentials stored encrypted (authorized retrieval), panel passwords never stored here
    cred_uuid = Column(String(64), nullable=True)
    cred_password_enc = Column(Text, nullable=True)
    cred_username_enc = Column(Text, nullable=True)  # SSH / userpass protocols (encrypted)
    connection_type = Column(String(16), nullable=True)  # SSH validated logic: direct|payload|ws-tls|all
    node_id = Column(String(36), ForeignKey("nodes.id"), nullable=True)
    quota_bytes = Column(BigInteger, default=0)
    used_bytes = Column(BigInteger, default=0)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(16), default="active")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

class TrafficUsage(Base):
    __tablename__ = "traffic_usage"
    id = Column(String(36), primary_key=True, default=uid)
    client_id = Column(String(36), ForeignKey("clients.id"), nullable=False)
    bytes_up = Column(BigInteger, default=0)
    bytes_down = Column(BigInteger, default=0)
    recorded_at = Column(DateTime(timezone=True), server_default=func.now())

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(String(36), primary_key=True, default=uid)
    actor_id = Column(String(36), nullable=True)
    action = Column(String(64), nullable=False)
    target_type = Column(String(32), nullable=True)
    target_id = Column(String(36), nullable=True)
    details = Column(Text, default="{}")
    ip = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class Session(Base):
    __tablename__ = "sessions"
    id = Column(String(36), primary_key=True, default=uid)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    jti = Column(String(64), unique=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    last_seen = Column(DateTime(timezone=True), server_default=func.now())

class ClientLink(Base):
    __tablename__ = "client_links"
    id = Column(String(36), primary_key=True, default=uid)
    client_id = Column(String(36), ForeignKey("clients.id"), nullable=False)
    token_hash = Column(String(255), unique=True, nullable=False)  # hash only
    expires_at = Column(DateTime(timezone=True), nullable=True)
    revoked = Column(Boolean, default=False)

class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    id = Column(String(36), primary_key=True, default=uid)
    ip = Column(String(64), nullable=False)
    username = Column(String(128), nullable=False)
    success = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
