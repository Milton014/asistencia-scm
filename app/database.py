"""SQLite con transacciones, claves foráneas y migración desde SCM 3."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS teachers (
 id INTEGER PRIMARY KEY, dni TEXT UNIQUE NOT NULL,
 first_name TEXT NOT NULL, last_name TEXT NOT NULL,
 email TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, username TEXT UNIQUE NOT NULL,
 password_hash TEXT NOT NULL,
 role TEXT NOT NULL DEFAULT 'docente' CHECK(role IN ('admin','docente')),
 active INTEGER NOT NULL DEFAULT 1,
 teacher_id INTEGER REFERENCES teachers(id)
);
CREATE TABLE IF NOT EXISTS auth_sessions (
 token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS login_attempts (
 client TEXT PRIMARY KEY, attempts INTEGER NOT NULL, window_start TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS students (
 id INTEGER PRIMARY KEY, dni TEXT UNIQUE NOT NULL, first_name TEXT NOT NULL,
 last_name TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS courses (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE,
 description TEXT NOT NULL DEFAULT '',
 active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS enrollments (
 course_id INTEGER NOT NULL REFERENCES courses(id),
 student_id INTEGER NOT NULL REFERENCES students(id),
 PRIMARY KEY(course_id, student_id)
);
CREATE TABLE IF NOT EXISTS class_sessions (
 id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id),
 date TEXT NOT NULL, start_time TEXT NOT NULL,
 grace_minutes INTEGER NOT NULL DEFAULT 15,
 closed INTEGER NOT NULL DEFAULT 0,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(course_id, date)
);
CREATE TABLE IF NOT EXISTS attendance (
 id INTEGER PRIMARY KEY,
 session_id INTEGER NOT NULL REFERENCES class_sessions(id),
 student_id INTEGER NOT NULL REFERENCES students(id),
 status TEXT CHECK(status IN ('presente','tarde','ausente')),
 arrival_time TEXT, note TEXT NOT NULL DEFAULT '', updated_at TEXT,
 updated_by INTEGER REFERENCES users(id),
 UNIQUE(session_id, student_id)
);
CREATE TABLE IF NOT EXISTS attendance_audit (
 id INTEGER PRIMARY KEY,
 attendance_id INTEGER NOT NULL REFERENCES attendance(id),
 previous_status TEXT, new_status TEXT, note TEXT NOT NULL DEFAULT '',
 changed_at TEXT NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_attendance_student ON attendance(student_id);
CREATE INDEX IF NOT EXISTS idx_sessions_date ON class_sessions(date);
CREATE TABLE IF NOT EXISTS schedules (
 id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id),
 weekday INTEGER NOT NULL CHECK(weekday BETWEEN 0 AND 6),
 start_time TEXT NOT NULL, end_time TEXT NOT NULL,
 grace_minutes INTEGER NOT NULL DEFAULT 15,
 active INTEGER NOT NULL DEFAULT 1,
 UNIQUE(course_id, weekday)
);
"""


@contextmanager
def connect(path):
    """Abre una conexión y confirma o revierte la unidad de trabajo."""
    connection = sqlite3.connect(
        str(path), timeout=15, check_same_thread=False
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def _add_column(db, table, column, definition):
    columns = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
    if column not in columns:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _backup_before_migration(path):
    """Crea una copia consistente antes de modificar una base anterior."""
    if not path.exists() or path.stat().st_size == 0:
        return
    with connect(path) as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        has_users = db.execute(
            "SELECT 1 FROM sqlite_master WHERE name = 'users'"
        ).fetchone()
        if version >= 4 or not has_users:
            return
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        backup = path.with_name(f"{path.stem}.pre-v4-{stamp}.db")
        destination = sqlite3.connect(backup)
        try:
            db.backup(destination)
        finally:
            destination.close()


def initialize(path):
    """Inicializa o migra sin borrar alumnos, cuentas ni asistencias."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    _backup_before_migration(path)
    with connect(path) as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        # La cuenta única de v3 conserva sus permisos de administración.
        _add_column(db, "users", "role", "TEXT NOT NULL DEFAULT 'admin'")
        _add_column(db, "users", "active", "INTEGER NOT NULL DEFAULT 1")
        _add_column(
            db, "users", "teacher_id", "INTEGER REFERENCES teachers(id)"
        )
        _add_column(
            db, "courses", "teacher_id", "INTEGER REFERENCES teachers(id)"
        )
        _add_column(
            db,
            "courses",
            "absence_limit_percent",
            "INTEGER NOT NULL DEFAULT 25",
        )
        db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_user_teacher "
            "ON users(teacher_id) WHERE teacher_id IS NOT NULL"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_courses_teacher "
            "ON courses(teacher_id)"
        )
        db.execute("PRAGMA user_version = 4")
