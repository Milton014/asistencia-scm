"""Migración, backup automático, claves foráneas y rollback."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from app.database import connect, initialize


def test_v3_migration_preserves_accounts_and_records(tmp_path):
    path = tmp_path / "legacy.db"
    schema = Path(__file__).with_name("fixtures") / "schema_v3.sql"
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript(schema.read_text(encoding="utf-8"))
        db.execute("INSERT INTO users VALUES (1,'Original','original','hash')")
        db.execute(
            "INSERT INTO students(id,dni,first_name,last_name) "
            "VALUES (1,'40123456','Ana','Pérez')"
        )
        db.execute("INSERT INTO courses(id,name) VALUES (1,'Curso original')")
        db.execute("INSERT INTO enrollments VALUES (1,1)")
        db.execute(
            "INSERT INTO class_sessions(id,course_id,date,start_time) "
            "VALUES (1,1,'2026-03-02','08:00')"
        )
        db.execute(
            "INSERT INTO attendance(session_id,student_id,status) "
            "VALUES (1,1,'presente')"
        )
    initialize(path)
    initialize(path)
    with connect(path) as db:
        assert db.execute("SELECT role FROM users").fetchone()[0] == "admin"
        assert (
            db.execute("SELECT status FROM attendance").fetchone()[0]
            == "presente"
        )
        assert (
            db.execute("SELECT absence_limit_percent FROM courses").fetchone()[
                0
            ]
            == 25
        )
        assert db.execute("PRAGMA user_version").fetchone()[0] == 4
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    backups = list(tmp_path.glob("legacy.pre-v4-*.db"))
    assert len(backups) == 1
    with closing(sqlite3.connect(backups[0])) as db:
        assert "role" not in {
            r[1] for r in db.execute("PRAGMA table_info(users)")
        }
        assert db.execute("SELECT COUNT(*) FROM attendance").fetchone()[0] == 1


def test_transaction_rollback_and_foreign_keys(tmp_path):
    path = tmp_path / "app.db"
    initialize(path)
    with pytest.raises(sqlite3.IntegrityError), connect(path) as db:
        db.execute("INSERT INTO courses(id,name) VALUES (1,'Curso')")
        db.execute("INSERT INTO enrollments VALUES (1,999)")
    with connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM courses").fetchone()[0] == 0
