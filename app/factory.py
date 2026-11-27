"""Composición de la aplicación y tratamiento uniforme de errores."""

import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import ROOT, VERSION, now
from app.database import connect, initialize
from app.routes import accounts, attendance, auth, catalog, reports, schedules


def create_app(database_path=None):
    """Construye una instancia aislable para producción y pruebas."""
    db_path = Path(
        database_path
        or os.getenv("SCM_DATABASE", ROOT / "data" / "asistencia.db")
    )

    @asynccontextmanager
    async def lifespan(app):
        initialize(db_path)
        yield

    app = FastAPI(
        title="SCM · Asistencia multiusuario",
        version=VERSION,
        lifespan=lifespan,
    )
    app.state.database_path = db_path

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            origin = request.headers.get("origin")
            if origin:
                parsed = urlsplit(origin)
                if (
                    parsed.netloc != request.headers.get("host")
                    or parsed.scheme != request.url.scheme
                ):
                    return JSONResponse(
                        {"detail": "Origen de solicitud no permitido."}, 403
                    )
            if request.headers.get("sec-fetch-site") == "cross-site":
                return JSONResponse(
                    {"detail": "Origen de solicitud no permitido."}, 403
                )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        if request.url.path == "/":
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                "img-src 'self' data:; connect-src 'self'; "
                "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
            )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        errors = exc.errors()
        custom = next(
            (
                e["msg"].removeprefix("Value error, ")
                for e in errors
                if e["type"] == "value_error"
            ),
            "Revisá los campos indicados, sus formatos y valores permitidos.",
        )
        return JSONResponse(
            status_code=422,
            content={
                "detail": custom,
                "fields": [
                    ".".join(str(p) for p in e["loc"][1:]) for e in errors
                ],
            },
        )

    @app.exception_handler(sqlite3.IntegrityError)
    async def integrity_error(request, exc):
        return JSONResponse(
            status_code=409,
            content={
                "detail": "Ya existe un registro con esos datos o una "
                "relación "
                "no es válida. Revisá DNI, usuario, curso y día del horario.",
            },
        )

    @app.get("/api/health", tags=["Sistema"])
    def health():
        with connect(db_path) as db:
            db.execute("SELECT 1")
        return {
            "status": "ok",
            "version": VERSION,
            "date": now().date().isoformat(),
        }

    for module in (auth, accounts, catalog, schedules, attendance, reports):
        app.include_router(module.router)
    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

    @app.get("/", include_in_schema=False)
    def frontend():
        return FileResponse(ROOT / "static" / "index.html")

    return app
