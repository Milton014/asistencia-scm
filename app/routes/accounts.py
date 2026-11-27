"""Administración multiusuario con protección del último administrador."""

from fastapi import APIRouter, Depends, HTTPException

from app.dependencies import administrator, get_db, require_row
from app.routes.auth import public_user
from app.schemas import UserCreate, UserUpdate
from app.security import hash_password

router = APIRouter(prefix="/api/users", tags=["Usuarios"])


def validate_teacher(db, data):
    if data.teacher_id is not None:
        teacher = require_row(db, "teachers", data.teacher_id)
        if data.active and not teacher["active"]:
            raise HTTPException(422, "El docente asociado debe estar activo.")


@router.get("")
def list_users(user=Depends(administrator), db=Depends(get_db)):
    return [public_user(row) for row in db.execute("SELECT * FROM users")]


@router.post("", status_code=201)
def create_user(
    data: UserCreate,
    user=Depends(administrator),
    db=Depends(get_db),
):
    db.execute("BEGIN IMMEDIATE")
    validate_teacher(db, data)
    new_id = db.execute(
        """INSERT INTO users
           (name, username, password_hash, role, teacher_id, active)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (
            data.name,
            data.username.lower(),
            hash_password(data.password),
            data.role,
            data.teacher_id,
            data.active,
        ),
    ).lastrowid
    return public_user(require_row(db, "users", new_id))


@router.put("/{user_id}")
def update_user(
    user_id: int,
    data: UserUpdate,
    user=Depends(administrator),
    db=Depends(get_db),
):
    db.execute("BEGIN IMMEDIATE")
    previous = require_row(db, "users", user_id)
    if (
        previous["role"] == "admin"
        and previous["active"]
        and (data.role != "admin" or not data.active)
    ):
        count = db.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'admin' AND active = 1"
        ).fetchone()[0]
        if count <= 1:
            raise HTTPException(409, "Debe quedar un administrador activo.")
    validate_teacher(db, data)
    password_hash = (
        hash_password(data.password)
        if data.password
        else previous["password_hash"]
    )
    db.execute(
        """UPDATE users SET name = ?, username = ?, role = ?, teacher_id = ?,
           active = ?, password_hash = ? WHERE id = ?""",
        (
            data.name,
            data.username.lower(),
            data.role,
            data.teacher_id,
            data.active,
            password_hash,
            user_id,
        ),
    )
    if (
        data.password
        or data.role != previous["role"]
        or data.teacher_id != previous["teacher_id"]
        or data.active != bool(previous["active"])
    ):
        db.execute("DELETE FROM auth_sessions WHERE user_id = ?", (user_id,))
    return public_user(require_row(db, "users", user_id))
