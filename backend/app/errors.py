"""Global error handling — no raw tracebacks, no stack leaks; one module failing
must not prevent the rest of the system from starting."""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

def register_error_handlers(app: FastAPI):
    @app.exception_handler(404)
    async def not_found(request: Request, exc):
        return JSONResponse({"error": "Not found", "code": 404}, status_code=404)

    @app.exception_handler(500)
    async def server_error(request: Request, exc):
        return JSONResponse({"error": "Internal server error", "code": 500}, status_code=500)

    @app.exception_handler(SQLAlchemyError)
    async def db_error(request: Request, exc):
        # Log server-side, never expose details
        import logging
        logging.getLogger("ct").error("DB error: %s", exc)
        return JSONResponse({"error": "Database error", "code": 503}, status_code=503)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc):
        import logging
        logging.getLogger("ct").exception("Unhandled error on %s", request.url.path)
        return JSONResponse({"error": "Internal server error", "code": 500}, status_code=500)
