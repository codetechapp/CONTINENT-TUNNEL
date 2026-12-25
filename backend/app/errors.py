"""Centralized error handling (mission §13 / panel §9.5).

- Every internal failure gets an incident reference (CT-xxxxxxxx).
- Full technical details (tracebacks, SQL, absolute paths, commands, systemd
  output) are written ONLY to the private backend logs — never returned to the
  panel or the Telegram bot.
- API responses carry a safe message + error_code + incident_id so each
  interface can display its own localized, understandable message.
- `safe_http_error` is the helper routes use when an engine/service fails with
  technical output: it logs the detail privately and raises an HTTPException
  whose detail is a safe message + incident reference.
"""
import logging
import re
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy.exc import SQLAlchemyError

log = logging.getLogger("ct")

MESSAGES = {
    "unexpected": "An unexpected error occurred. The operation was not completed.",
    "database": "A database error occurred. The operation was not completed.",
    "protocol": "The engine could not complete this operation. Nothing was created or changed.",
    "configuration": "The external service configuration could not be applied. No changes were kept.",
    "dns": "DNS resolution failed. Check the domain configuration on the VPS.",
    "tls": "The TLS certificate could not be checked.",
}

# These patterns identify technical output, not ordinary validation messages.
# They are used only to withhold raw details from non-terminal interfaces.
_TECHNICAL_RE = re.compile(
    r"traceback|file \"|line [0-9]+, in|sqlalchemy|\bsql\b|sqlite|"
    r"/etc/|/home/|/root/|systemctl|journalctl|nginx:\s*\[emerg\]|"
    r"fileNotFoundError|permission denied|command not found",
    re.IGNORECASE,
)


def is_technical_detail(value) -> bool:
    if isinstance(value, str):
        return bool(_TECHNICAL_RE.search(value))
    if isinstance(value, dict):
        return any(is_technical_detail(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return any(is_technical_detail(v) for v in value)
    return False


def new_incident() -> str:
    return "CT-" + uuid.uuid4().hex[:8].upper()


def is_local_terminal_request(request: Request) -> bool:
    """True only for the explicitly marked terminal on the VPS itself.

    The panel never sends X-CT-Terminal. Requiring loopback as well prevents a
    remote panel user from gaining raw logs by simply adding that header.
    """
    host = getattr(getattr(request, "client", None), "host", "") or ""
    return (request.headers.get("X-CT-Terminal") == "1"
            and host in ("127.0.0.1", "::1", "localhost"))


def incident_payload(category: str, status: int, request: Request, exc, extra: str = ""):
    inc = new_incident()
    path = getattr(getattr(request, "url", None), "path", "")
    # Keep the full private diagnostic, including the traceback when present.
    log.error("INCIDENT %s category=%s path=%s %s exc=%r",
              inc, category, path, extra, exc,
              exc_info=(type(exc), exc, exc.__traceback__) if exc is not None else None)
    msg = MESSAGES.get(category, MESSAGES["unexpected"])
    return {"detail": msg, "error": msg, "code": status,
            "error_code": category, "incident_id": inc}


def safe_http_error(status: int, category: str, friendly: str, technical: str,
                    request: Request | None = None) -> HTTPException:
    """Log the technical detail privately; raise a safe, readable error.

    `friendly` must contain no paths/commands/secrets. The caller keeps the
    full technical detail in the private logs under the incident reference.
    """
    # If a lower layer already created an incident (for example nginx -t),
    # propagate that same reference instead of creating a confusing second one.
    existing = re.search(r"\bCT-[0-9A-Fa-f]{8}\b", f"{friendly} {technical}")
    inc = existing.group(0).upper() if existing else new_incident()
    path = getattr(getattr(request, "url", None), "path", "") if request is not None else ""
    log.error("INCIDENT %s category=%s path=%s technical=%s", inc, category, path, technical)
    message = friendly if f"(incident {inc})" in friendly else f"{friendly} (incident {inc})"
    return HTTPException(status_code=status, detail=message,
                         headers={"X-Incident-Id": inc, "X-Error-Code": category})


def safe_error_payload(category: str, friendly: str, technical, request: Request | None = None) -> dict:
    """Safe payload for routes that return ``ok: false`` with HTTP 200.

    These responses bypass exception handlers, so they need the same private
    logging and incident reference explicitly.
    """
    inc = new_incident()
    path = getattr(getattr(request, "url", None), "path", "") if request is not None else ""
    log.error("INCIDENT %s category=%s path=%s technical=%s", inc, category, path, technical)
    return {"ok": False, "error": f"{friendly} (incident {inc})",
            "error_code": category, "incident_id": inc}


def register_error_handlers(app: FastAPI):
    @app.exception_handler(RequestValidationError)
    async def request_validation_error(request: Request, exc: RequestValidationError):
        # FastAPI's default 422 body includes the submitted values and internal
        # field locations. Keep that diagnostic private; interfaces get a safe
        # category and an incident reference instead.
        inc = new_incident()
        log.error("INCIDENT %s category=validation path=%s errors=%r",
                  inc, request.url.path, exc.errors())
        msg = "The provided information is invalid. Please check it and try again."
        return JSONResponse({"detail": f"{msg} (incident {inc})", "error": msg,
                             "error_code": "validation", "incident_id": inc},
                            status_code=422,
                            headers={"X-Incident-Id": inc, "X-Error-Code": "validation"})

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        """Keep normal validation/auth messages, but never forward raw technical
        output. Categorized errors also carry their incident id in JSON, not
        only in headers (useful to every interface)."""
        headers = dict(exc.headers or {})
        lower_headers = {k.lower(): v for k, v in headers.items()}
        code = lower_headers.get("x-error-code")
        inc = lower_headers.get("x-incident-id")
        detail = exc.detail
        technical = is_technical_detail(detail)
        if not technical and not code and not inc:
            # Preserve FastAPI's normal response shape for ordinary auth and
            # validation errors; only categorized/technical errors are enriched.
            return JSONResponse({"detail": detail}, status_code=exc.status_code,
                                headers=headers)
        if technical:
            inc = inc or new_incident()
            category = code or ("database" if "sql" in str(detail).lower() else "unexpected")
            log.error("INCIDENT %s category=%s path=%s technical=%s",
                      inc, category, request.url.path, detail)
            msg = MESSAGES.get(category, MESSAGES["unexpected"])
            detail = f"{msg} (incident {inc})"
            code = category
        elif code or inc:
            # safe_http_error has already sanitized the message; make the
            # incident/category available in the body as well as headers.
            inc = inc or new_incident()
        payload = {"detail": detail, "error": detail}
        if code:
            payload["error_code"] = code
        if inc:
            payload["incident_id"] = inc
            headers["X-Incident-Id"] = inc
        if code:
            headers["X-Error-Code"] = code
        return JSONResponse(payload, status_code=exc.status_code, headers=headers)

    @app.exception_handler(404)
    async def not_found(request: Request, exc):
        return JSONResponse({"error": "Not found", "code": 404}, status_code=404)

    @app.exception_handler(500)
    async def server_error(request: Request, exc):
        return JSONResponse(incident_payload("unexpected", 500, request, exc), status_code=500)

    @app.exception_handler(SQLAlchemyError)
    async def db_error(request: Request, exc):
        return JSONResponse(incident_payload("database", 503, request, exc), status_code=503)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc):
        return JSONResponse(incident_payload("unexpected", 500, request, exc), status_code=500)
