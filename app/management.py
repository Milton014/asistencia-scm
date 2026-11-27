"""Operaciones locales de demo, recuperación y copias de seguridad."""

import sqlite3
from datetime import timedelta
from pathlib import Path

from app.config import now
from app.database import connect, initialize
from app.security import hash_password


def backup_database(source, destination):
    """Crea una copia consistente mediante la API de backup de SQLite."""
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if not source.is_file():
        raise ValueError("La base indicada no existe.")
    if destination == source or destination.exists():
        raise ValueError("Elegí una ruta nueva para el backup.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with connect(source) as db:
        target = sqlite3.connect(destination)
        try:
            db.backup(target)
        finally:
            target.close()
    return destination


def reset_user_password(path, username, password):
    """Recupera una sola cuenta y revoca únicamente sus sesiones."""
    if not Path(path).is_file():
        raise ValueError("La base indicada no existe.")
    if not 10 <= len(password) <= 128 or password != password.strip():
        raise ValueError("Usá de 10 a 128 caracteres, sin espacios externos.")
    initialize(path)
    with connect(path) as db:
        user = db.execute(
            "SELECT id FROM users WHERE username = ?", (username.lower(),)
        ).fetchone()
        if user is None:
            raise ValueError("No existe ese usuario.")
        db.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(password), user["id"]),
        )
        db.execute(
            "DELETE FROM auth_sessions WHERE user_id = ?", (user["id"],)
        )
        db.execute("DELETE FROM login_attempts")


def seed_demo(path):
    """Carga únicamente datos ficticios y exige una base vacía."""
    initialize(path)
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        for table in ("users", "students", "teachers", "courses"):
            if db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]:
                raise ValueError("La demo requiere una base vacía.")
        db.execute(
            "INSERT INTO users(name, username, password_hash, role) "
            "VALUES (?, ?, ?, 'admin')",
            (
                "Administración demo",
                "admin",
                hash_password("demo-asistencia-2026"),
            ),
        )
        for i, first in enumerate(("Laura", "Diego"), start=1):
            db.execute(
                "INSERT INTO teachers(id, dni, first_name, last_name) "
                "VALUES (?, ?, ?, 'Demostración')",
                (i, str(30000000 + i), first),
            )
            db.execute(
                """INSERT INTO users
                   (name, username, password_hash, role, teacher_id)
                   VALUES (?, ?, ?, 'docente', ?)""",
                (first, f"docente{i}", hash_password("demo-docente-2026"), i),
            )
        names = [
            ("Agustina", "Acosta"),
            ("Mateo", "Benítez"),
            ("Valentina", "Cáceres"),
            ("Joaquín", "Díaz"),
            ("Sofía", "Fernández"),
            ("Tomás", "García"),
            ("Camila", "López"),
            ("Nicolás", "Martínez"),
            ("Lucía", "Pérez"),
            ("Santiago", "Ramírez"),
            ("Martina", "Sánchez"),
            ("Benjamín", "Torres"),
        ]
        for i, (first, last) in enumerate(names, start=1):
            db.execute(
                "INSERT INTO students(id, dni, first_name, last_name) "
                "VALUES (?, ?, ?, ?)",
                (i, str(40123455 + i), first, last),
            )
        for i, name in enumerate(
            ("Programación III", "Práctica Profesional II"), start=1
        ):
            db.execute(
                "INSERT INTO courses(id, name, description, teacher_id) "
                "VALUES (?, ?, 'Datos ficticios de demostración', ?)",
                (i, name, i),
            )
            db.execute(
                """INSERT INTO schedules
                   (course_id, weekday, start_time, end_time)
                   VALUES (?, ?, '08:00', '10:00')""",
                (i, i - 1),
            )
        for sid in range(1, 13):
            db.execute("INSERT INTO enrollments VALUES (1, ?)", (sid,))
        for sid in range(1, 7):
            db.execute("INSERT INTO enrollments VALUES (2, ?)", (sid,))
        for offset in (28, 21, 14, 7, 0):
            session_id = db.execute(
                """INSERT INTO class_sessions
                   (course_id, date, start_time, grace_minutes, closed)
                   VALUES (1, ?, '08:00', 15, ?)""",
                (
                    (now().date() - timedelta(days=offset)).isoformat(),
                    bool(offset),
                ),
            ).lastrowid
            for sid in range(1, 13):
                status = "presente"
                if sid in (8, 9):
                    status = "tarde"
                if sid == 10 or (sid == 11 and offset == 28):
                    status = "ausente"
                if offset == 0 and sid in (11, 12):
                    status = None
                arrival = (
                    "08:05"
                    if status == "presente"
                    else "08:24"
                    if status == "tarde"
                    else None
                )
                record = db.execute(
                    """INSERT INTO attendance
                       (session_id, student_id, status, arrival_time, note,
                        updated_at, updated_by)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        session_id,
                        sid,
                        status,
                        arrival,
                        "Registro ficticio" if status else "",
                        now().isoformat() if status else None,
                        1 if status else None,
                    ),
                ).lastrowid
                if status:
                    db.execute(
                        """INSERT INTO attendance_audit
                           (attendance_id, new_status, note,
                            changed_at, user_id)
                           VALUES (?, ?, 'Registro ficticio', ?, 1)""",
                        (record, status, now().isoformat()),
                    )
