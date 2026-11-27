"""Autenticación y permisos aplicados en el servidor."""

import sqlite3
from collections.abc import Iterator

from fastapi import Depends, HTTPException, Request

from app.config import COOKIE, now
from app.database import connect
from app.security import token_hash

TABLES = {
    "users",
    "students",
    "teachers",
    "courses",
    "schedules",
    "class_sessions",
    "attendance",
}


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    """Proporciona una transacción independiente por solicitud."""
    with connect(request.app.state.database_path) as db:
        yield db


def require_row(db, table: str, item_id: int) -> sqlite3.Row:
    """Busca un registro usando tablas permitidas y parámetros SQL."""
    if table not in TABLES:
        raise ValueError("Tabla no permitida")
    row = db.execute(
        f"SELECT * FROM {table} WHERE id = ?", (item_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, "El registro no existe.")
    return row


def current_user(request: Request, db=Depends(get_db)) -> dict:
    """Revalida la cuenta y el docente en cada petición protegida."""
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Iniciá sesión para continuar.")
    user = db.execute(
        """SELECT u.id, u.name, u.username, u.role, u.teacher_id, u.active
           FROM users u JOIN auth_sessions s ON s.user_id = u.id
           LEFT JOIN teachers t ON t.id = u.teacher_id
           WHERE s.token_hash = ? AND s.expires_at > ? AND u.active = 1
           AND (u.role = 'admin' OR t.active = 1)""",
        (token_hash(token), now().isoformat()),
    ).fetchone()
    if user is None:
        raise HTTPException(401, "La sesión venció o la cuenta está inactiva.")
    return dict(user)


def administrator(user=Depends(current_user)) -> dict:
    """Restringe las tareas de administración a su rol correspondiente."""
    if user["role"] != "admin":
        raise HTTPException(403, "Esta operación requiere un administrador.")
    return user


def course_scope(user: dict, alias: str = "c") -> tuple[str, tuple]:
    """Genera el filtro de visibilidad de cursos para el usuario actual."""
    if user["role"] == "admin":
        return "1 = 1", ()
    return f"{alias}.teacher_id = ?", (user["teacher_id"],)


def require_course(db, course_id: int, user: dict) -> sqlite3.Row:
    """Impide leer o modificar cursos ajenos incluso conociendo su ID."""
    course = require_row(db, "courses", course_id)
    if user["role"] != "admin" and (
        course["teacher_id"] != user["teacher_id"]
    ):
        raise HTTPException(404, "El curso no existe o no está asignado.")
    return course


def require_student(db, student_id: int, user: dict) -> sqlite3.Row:
    """Permite al docente consultar alumnos de sus cursos o historiales."""
    student = require_row(db, "students", student_id)
    if user["role"] == "admin":
        return student
    visible = db.execute(
        """SELECT 1 FROM enrollments e JOIN courses c ON c.id = e.course_id
           WHERE e.student_id = ? AND c.teacher_id = ?
           UNION
           SELECT 1 FROM attendance a
           JOIN class_sessions s ON s.id = a.session_id
           JOIN courses c ON c.id = s.course_id
           WHERE a.student_id = ? AND c.teacher_id = ? LIMIT 1""",
        (student_id, user["teacher_id"], student_id, user["teacher_id"]),
    ).fetchone()
    if visible is None:
        raise HTTPException(404, "El alumno no está en tus cursos.")
    return student
