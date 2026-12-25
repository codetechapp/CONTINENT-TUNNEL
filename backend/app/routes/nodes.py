"""§6 — nodes management. Super admin creates/updates/deletes nodes and assigns
them to users; admins/resellers see their authorized nodes only."""
import json
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from ..database import get_db
from ..models import Node, NodeAssignment, User
from ..services.audit import audit
from ..services.nodes import visible_nodes, node_protocols
from ..services.protocol_grants import ALL_PROTOCOLS
from ..validation import check_name, check_domain, ValidationError
from .users import current_user

router = APIRouter()


class NodeIn(BaseModel):
    name: str = Field(max_length=128)
    host: str = Field(max_length=255)
    kind: str = "external"           # local/external
    protocols: list[str] = []        # [] = all protocols
    status: str = "active"


class NodeUpdateIn(BaseModel):
    name: str | None = None
    host: str | None = None
    status: str | None = None
    protocols: list[str] | None = None


def _row(n: Node) -> dict:
    return {"id": n.id, "name": n.name, "host": n.host, "kind": n.kind,
            "status": n.status, "protocols": node_protocols(n)}


@router.get("/")
def list_nodes(actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.role == "super_admin":
        nodes = db.query(Node).all()
        if not any(x.kind == "local" for x in nodes):
            from ..database import ensure_local_node
            ln = Node(name="Local VPS", host="127.0.0.1", kind="local", status="active", protocols="[]")
            db.add(ln); db.commit()
            nodes = db.query(Node).all()
        rows = []
        for n in nodes:
            assigned = db.query(NodeAssignment).filter(NodeAssignment.node_id == n.id).count()
            rows.append({**_row(n), "assigned_users": assigned})
        return rows
    return [_row(n) for n in visible_nodes(db, actor)]


@router.post("/")
def create_node(body: NodeIn, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    try:
        name = check_name(body.name, "Node name")
    except ValidationError as e:
        raise HTTPException(400, str(e))
    if body.kind not in ("local", "external"):
        raise HTTPException(400, "Kind must be local or external")
    if body.kind == "external":
        try:
            host = check_domain(body.host)
        except ValidationError:
            import re
            if not re.match(r"^\d{1,3}(\.\d{1,3}){3}$", body.host or ""):
                raise HTTPException(400, "Host must be a domain or IPv4 address")
            host = body.host
    else:
        host = body.host or "127.0.0.1"
    if body.status not in ("active", "disabled"):
        raise HTTPException(400, "Invalid status")
    bad = [p for p in body.protocols if p not in ALL_PROTOCOLS]
    if bad:
        raise HTTPException(400, f"Unknown protocols: {', '.join(bad)}")
    if db.query(Node).filter(Node.name == name).first():
        raise HTTPException(400, "Node name already exists")
    n = Node(name=name, host=host, kind=body.kind, status=body.status,
             protocols=json.dumps(sorted(set(body.protocols))))
    db.add(n); db.commit()
    audit(db, actor.id, "node.create", "node", n.id, f'{{"name":"{name}","kind":"{body.kind}"}}',
          req.client.host if req.client else "")
    return _row(n)


@router.patch("/{node_id}")
def update_node(node_id: str, body: NodeUpdateIn, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    n = db.query(Node).filter(Node.id == node_id).first()
    if not n:
        raise HTTPException(404, "Node not found")
    try:
        if body.name is not None:
            n.name = check_name(body.name, "Node name")
        if body.status is not None:
            if body.status not in ("active", "disabled"):
                raise ValidationError("Invalid status")
            n.status = body.status
        if body.host is not None:
            n.host = body.host[:255]
        if body.protocols is not None:
            bad = [p for p in body.protocols if p not in ALL_PROTOCOLS]
            if bad:
                raise ValidationError(f"Unknown protocols: {', '.join(bad)}")
            n.protocols = json.dumps(sorted(set(body.protocols)))
    except ValidationError as e:
        raise HTTPException(400, str(e))
    db.commit()
    audit(db, actor.id, "node.update", "node", n.id, "{}", req.client.host if req.client else "")
    return _row(n)


@router.delete("/{node_id}")
def delete_node(node_id: str, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    n = db.query(Node).filter(Node.id == node_id).first()
    if not n:
        raise HTTPException(404, "Node not found")
    if n.kind == "local":
        raise HTTPException(400, "The local VPS node cannot be deleted")
    db.query(NodeAssignment).filter(NodeAssignment.node_id == node_id).delete()
    db.delete(n); db.commit()
    audit(db, actor.id, "node.delete", "node", node_id, "{}", req.client.host if req.client else "")
    return {"ok": True}


class AssignNodeIn(BaseModel):
    user_id: str = Field(max_length=36)


@router.post("/{node_id}/assign")
def assign_node(node_id: str, body: AssignNodeIn, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    n = db.query(Node).filter(Node.id == node_id).first()
    u = db.query(User).filter(User.id == body.user_id).first()
    if not n or not u:
        raise HTTPException(404, "Node or user not found")
    if not db.query(NodeAssignment).filter(NodeAssignment.node_id == node_id,
                                           NodeAssignment.user_id == body.user_id).first():
        db.add(NodeAssignment(node_id=node_id, user_id=body.user_id)); db.commit()
    audit(db, actor.id, "node.assign", "node", node_id, f'{{"user":"{u.username}"}}',
          req.client.host if req.client else "")
    return {"ok": True}


@router.delete("/{node_id}/assign/{user_id}")
def unassign_node(node_id: str, user_id: str, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    db.query(NodeAssignment).filter(NodeAssignment.node_id == node_id,
                                    NodeAssignment.user_id == user_id).delete()
    db.commit()
    audit(db, actor.id, "node.unassign", "node", node_id, "{}", req.client.host if req.client else "")
    return {"ok": True}


@router.get("/{node_id}/assign")
def list_assignments(node_id: str, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    rows = db.query(NodeAssignment).filter(NodeAssignment.node_id == node_id).all()
    out = []
    for r in rows:
        u = db.query(User).filter(User.id == r.user_id).first()
        if u:
            out.append({"user_id": u.id, "username": u.username, "role": u.role})
    return out
