"""Copias consistentes y recuperación acotada a una cuenta."""

import sqlite3
from contextlib import closing

import pytest

from app.database import connect
from app.management import backup_database, reset_user_password, seed_demo
from app.security import verify_password


def test_demo_and_safe_backup(tmp_path):
    path = tmp_path / "demo.db"
    seed_demo(path)
    target = backup_database(path, tmp_path / "backup.db")
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 3
        assert (
            db.execute("SELECT COUNT(*) FROM attendance").fetchone()[0] == 60
        )
    with pytest.raises(ValueError):
        seed_demo(path)
    with pytest.raises(ValueError):
        backup_database(path, target)
    with pytest.raises(ValueError):
        backup_database(tmp_path / "missing.db", target)


def test_reset_affects_only_named_user(tmp_path):
    path = tmp_path / "demo.db"
    seed_demo(path)
    reset_user_password(path, "docente1", "Nueva-contraseña-2026")
    with connect(path) as db:
        first = db.execute(
            "SELECT password_hash FROM users WHERE username = 'docente1'"
        ).fetchone()[0]
        second = db.execute(
            "SELECT password_hash FROM users WHERE username = 'docente2'"
        ).fetchone()[0]
        assert verify_password("Nueva-contraseña-2026", first)
        assert verify_password("demo-docente-2026", second)
    with pytest.raises(ValueError):
        reset_user_password(path, "inexistente", "Nueva-contraseña-2026")
    with pytest.raises(ValueError):
        reset_user_password(path, "docente1", "corta")
