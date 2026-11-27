import sqlite3
from contextlib import contextmanager
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, username TEXT UNIQUE NOT NULL,
 password_hash TEXT NOT NULL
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
 id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, description TEXT NOT NULL DEFAULT '',
 active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS enrollments (
 course_id INTEGER NOT NULL REFERENCES courses(id), student_id INTEGER NOT NULL REFERENCES students(id),
 PRIMARY KEY(course_id, student_id)
);
CREATE TABLE IF NOT EXISTS class_sessions (
 id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id),
 date TEXT NOT NULL, start_time TEXT NOT NULL, grace_minutes INTEGER NOT NULL DEFAULT 15,
 closed INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(course_id, date)
);
CREATE TABLE IF NOT EXISTS attendance (
 id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES class_sessions(id),
 student_id INTEGER NOT NULL REFERENCES students(id),
 status TEXT CHECK(status IN ('presente','tarde','ausente')),
 arrival_time TEXT, note TEXT NOT NULL DEFAULT '', updated_at TEXT, updated_by INTEGER REFERENCES users(id),
 UNIQUE(session_id, student_id)
);
CREATE TABLE IF NOT EXISTS attendance_audit (
 id INTEGER PRIMARY KEY, attendance_id INTEGER NOT NULL REFERENCES attendance(id),
 previous_status TEXT, new_status TEXT, note TEXT NOT NULL DEFAULT '',
 changed_at TEXT NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_attendance_student ON attendance(student_id);
CREATE INDEX IF NOT EXISTS idx_sessions_date ON class_sessions(date);
"""


@contextmanager
def connect(path):
    connection = sqlite3.connect(str(path), timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript(SCHEMA)
