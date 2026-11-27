"""Ingreso, primera cuenta y mantenimiento de la sesión propia."""

import os
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.config import COOKIE, now
from app.dependencies import current_user, get_db, require_row
from app.schemas import Login, PasswordChange, Setup
from app.security import hash_password, token_hash, verify_password

router = APIRouter(prefix="/api/auth", tags=["Acceso"])
PUBLIC_FIELDS = ("id", "name", "username", "role", "teacher_id", "active")


def public_user(row) -> dict:
    """Devuelve únicamente campos seguros para la interfaz."""
    return {field: row[field] for field in PUBLIC_FIELDS}


def start_login(db, user_id: int, response: Response) -> None:
    """Emite una cookie privada y guarda su huella por doce horas."""
    token = secrets.token_urlsafe(32)
    db.execute(
        "DELETE FROM auth_sessions WHERE expires_at <= ?", (now().isoformat(),)
    )
    db.execute(
        "INSERT INTO auth_sessions VALUES (?, ?, ?)",
        (
            token_hash(token),
            user_id,
            (now() + timedelta(hours=12)).isoformat(),
        ),
    )
    response.set_cookie(
        COOKIE,
        token,
        max_age=43200,
        httponly=True,
        samesite="strict",
        secure=os.getenv("SCM_SECURE_COOKIE", "0") == "1",
    )


@router.get("/status")
def auth_status(db=Depends(get_db)):
    return {
        "setup_required": db.execute("SELECT COUNT(*) FROM users").fetchone()[
            0
        ]
        == 0
    }


@router.post("/setup", status_code=201)
def setup(data: Setup, response: Response, db=Depends(get_db)):
    db.execute("BEGIN IMMEDIATE")
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
        raise HTTPException(409, "La cuenta administradora ya fue creada.")
    user_id = db.execute(
        "INSERT INTO users(name, username, password_hash, role) "
        "VALUES (?, ?, ?, 'admin')",
        (data.name, data.username.lower(), hash_password(data.password)),
    ).lastrowid
    start_login(db, user_id, response)
    return public_user(require_row(db, "users", user_id))


@router.post("/login")
def login(
    data: Login, request: Request, response: Response, db=Depends(get_db)
):
    # Conservamos los intentos fallidos aunque la solicitud sea rechazada.
    client = request.client.host if request.client else "local"
    db.execute("BEGIN IMMEDIATE")
    attempt = db.execute(
        "SELECT * FROM login_attempts WHERE client = ?", (client,)
    ).fetchone()
    if attempt and datetime.fromisoformat(attempt["window_start"]) < (
        now() - timedelta(minutes=15)
    ):
        db.execute("DELETE FROM login_attempts WHERE client = ?", (client,))
        attempt = None
    if attempt and attempt["attempts"] >= 10:
        raise HTTPException(429, "Demasiados intentos. Esperá 15 minutos.")
    user = db.execute(
        "SELECT * FROM users WHERE username = ?", (data.username.lower(),)
    ).fetchone()
    valid = bool(
        user
        and user["active"]
        and verify_password(data.password, user["password_hash"])
    )
    if valid and user["role"] == "docente":
        teacher = db.execute(
            "SELECT active FROM teachers WHERE id = ?", (user["teacher_id"],)
        ).fetchone()
        valid = bool(teacher and teacher["active"])
    if not valid:
        db.execute(
            "INSERT INTO login_attempts VALUES (?, 1, ?) ON CONFLICT(client) "
            "DO UPDATE SET attempts = attempts + 1",
            (client, now().isoformat()),
        )
        db.commit()
        raise HTTPException(401, "Usuario o contraseña incorrectos.")
    db.execute("DELETE FROM login_attempts WHERE client = ?", (client,))
    start_login(db, user["id"], response)
    return public_user(user)


@router.get("/me")
def me(user=Depends(current_user)):
    return user


@router.post("/logout")
def logout(request: Request, response: Response, db=Depends(get_db)):
    db.execute(
        "DELETE FROM auth_sessions WHERE token_hash = ?",
        (token_hash(request.cookies.get(COOKIE, "")),),
    )
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.post("/password")
def change_password(
    data: PasswordChange,
    response: Response,
    user=Depends(current_user),
    db=Depends(get_db),
):
    db.execute("BEGIN IMMEDIATE")
    stored = require_row(db, "users", user["id"])
    if not verify_password(data.current_password, stored["password_hash"]):
        raise HTTPException(400, "La contraseña actual no es correcta.")
    db.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?",
        (hash_password(data.new_password), user["id"]),
    )
    db.execute("DELETE FROM auth_sessions WHERE user_id = ?", (user["id"],))
    start_login(db, user["id"], response)
    return {"ok": True}
