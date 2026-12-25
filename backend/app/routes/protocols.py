"""Protocol specs — single source of truth for every creation form (panel,
terminal, bot). Field lists come from PROTOCOL_FIELDS (owner-validated logic);
transports limited to what is REALLY wired; engine presence probed for real."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User, VpnConfig, Assignment
from ..services.protocols import PROTOCOL_FIELDS, XRAY_TRANSPORTS_WIRED
from ..services import xray_accounts
from ..services.protocol_grants import allowed_protocols
from ..services.nodes import visible_nodes, node_protocols
from ..services.systeminfo import engine_status
from .users import current_user

router = APIRouter()

# Protocols with a fully validated creation flow in THIS build (real engine ops)
CREATION_WIRED = ["SSH", "UDP-Custom", "ZiVPN", "VLESS", "VMess", "Trojan"]


@router.get("/specs")
def specs(actor: User = Depends(current_user), db: Session = Depends(get_db)):
    reality_ok, _ = xray_accounts.reality_available()
    nodes = visible_nodes(db, actor)
    allowed = allowed_protocols(db, actor)
    fields = {}
    for proto in CREATION_WIRED:
        f = PROTOCOL_FIELDS.get(proto, {}).get("fields", [])
        if proto in XRAY_TRANSPORTS_WIRED:
            transports = list(XRAY_TRANSPORTS_WIRED[proto])
            if proto == "VLESS" and reality_ok:
                transports = transports + ["reality"]
            f = [dict(x) for x in f]
            for x in f:
                if x["name"] == "transport":
                    x["options"] = transports
        fields[proto] = f
    return {
        "creation_wired": [p for p in CREATION_WIRED if p in allowed],
        "all_protocols_allowed": allowed,
        "fields": fields,
        "reality_available": reality_ok,
        "engines": engine_status(),
        "nodes": [{"id": n.id, "name": n.name, "kind": n.kind,
                   "protocols": node_protocols(n)} for n in nodes],
        # visible configs, with the protocol revealed ONLY when the actor is
        # authorized to create that protocol (confidentiality preserved §16)
        "configs": _visible_configs_with_protocol(db, actor, allowed),
    }


def _visible_configs_with_protocol(db, actor, allowed):
    cfgs = db.query(VpnConfig).all()
    if actor.role != "super_admin":
        assigned = {a.config_id for a in db.query(Assignment).filter(Assignment.user_id == actor.id).all()}
        cfgs = [c for c in cfgs if c.id in assigned]
    out = []
    for c in cfgs:
        if c.protocol in allowed:
            # The creation form needs the configuration-owned PATH (and the
            # transport/ports for honest read-only display). This is not a
            # client credential: it is the same configuration data the backend
            # uses automatically when the client is created.
            out.append({"id": c.id, "name": c.name, "protocol": c.protocol,
                        "transport": c.transport, "path": c.path, "ports": c.ports})
    return out
