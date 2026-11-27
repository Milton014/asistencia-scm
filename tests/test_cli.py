"""Pruebas de los comandos de administración local."""

import pytest

from app.cli import main


def test_demo_and_backup_commands(tmp_path, monkeypatch, capsys):
    db = tmp_path / "demo.db"
    monkeypatch.setattr(
        "sys.argv", ["manage.py", "demo", "--database", str(db)]
    )
    main()
    assert "Demo creada" in capsys.readouterr().out
    target = tmp_path / "copy.db"
    monkeypatch.setattr(
        "sys.argv",
        [
            "manage.py",
            "backup",
            "--database",
            str(db),
            "--output",
            str(target),
        ],
    )
    main()
    assert target.exists()


def test_reset_command_requires_username(monkeypatch):
    monkeypatch.setattr("sys.argv", ["manage.py", "reset-password"])
    with pytest.raises(SystemExit) as caught:
        main()
    assert caught.value.code == 2


def test_cli_reports_errors_without_modifying_data(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "sys.argv",
        [
            "manage.py",
            "reset-password",
            "--username",
            "admin",
            "--database",
            str(tmp_path / "missing.db"),
        ],
    )
    answers = iter(["Contraseña-2026", "diferente"])
    monkeypatch.setattr("getpass.getpass", lambda _: next(answers))
    with pytest.raises(SystemExit) as caught:
        main()
    assert caught.value.code == 1
