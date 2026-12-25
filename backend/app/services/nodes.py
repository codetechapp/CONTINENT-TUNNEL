"""§6 — node registry & authorization (server-enforced, honest limits).

- Super admin manages nodes; admins/resellers/sub-resellers can only create
  clients on nodes explicitly authorized to them.
- No explicit node assignment = legacy behavior: the local VPS only.
- The protocol must be available on the target node (node.protocols, empty
  list = all protocols).
- Provisioning on an EXTERNAL node is honestly refused in this build (no
  remote agent yet) — documented in docs/LIMITATIONS.md, never pretended.
"""
import json
from sqlalchemy.orm import Session
from ..models import Node, NodeAssignment, User


def node_protocols(node: Node) -> list:
    try:
        p = json.loads(node.protocols or "[]")
        return p if isinstance(p, list) else []
    except ValueError:
        return []


def visible_nodes(db: Session, actor: User) -> list:
    """Nodes this user may create clients on."""
    if actor.role == "super_admin":
        return db.query(Node).filter(Node.status == "active").all()
    rows = db.query(NodeAssignment).filter(NodeAssignment.user_id == actor.id).all()
    if rows:
        ids = [r.node_id for r in rows]
        return db.query(Node).filter(Node.id.in_(ids), Node.status == "active").all()
    # legacy: local VPS only (documented default)
    return db.query(Node).filter(Node.kind == "local", Node.status == "active").all()


def resolve_node(db: Session, actor: User, node_id: str | None) -> tuple:
    """Returns (node, error). Enforces §6 server-side."""
    if node_id:
        node = db.query(Node).filter(Node.id == node_id, Node.status == "active").first()
        if not node:
            return None, "Node not found or disabled"
    else:
        node = db.query(Node).filter(Node.kind == "local", Node.status == "active").first()
        if not node:
            # self-heal: the local VPS node always exists (idempotent)
            node = Node(name="Local VPS", host="127.0.0.1", kind="local", status="active", protocols="[]")
            db.add(node)
            try:
                db.commit()
            except Exception:
                db.rollback()
                node = db.query(Node).filter(Node.kind == "local", Node.status == "active").first()
            if not node:
                return None, "No local node registered — restart the backend"
    if actor.role != "super_admin":
        allowed = {n.id for n in visible_nodes(db, actor)}
        if node.id not in allowed:
            return None, "This node is not authorized for your account — ask the super administrator"
    return node, ""


def protocol_available_on(node: Node, protocol: str) -> bool:
    protos = node_protocols(node)
    return not protos or protocol in protos
