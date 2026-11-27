"""Interfaz de administración local del servidor."""

import argparse
import getpass
import os

from app.config import ROOT, now
from app.management import backup_database, reset_user_password, seed_demo


def main():
    """Ejecuta una operación administrativa elegida explícitamente."""
    parser = argparse.ArgumentParser(description="Administración de SCM")
    parser.add_argument(
        "command", choices=["demo", "reset-password", "backup"]
    )
    parser.add_argument(
        "--database",
        default=os.getenv(
            "SCM_DATABASE", str(ROOT / "data" / "asistencia.db")
        ),
    )
    parser.add_argument("--output", help="Archivo nuevo para el backup")
    parser.add_argument(
        "--username", help="Cuenta cuya contraseña se recupera"
    )
    args = parser.parse_args()
    try:
        if args.command == "demo":
            seed_demo(args.database)
            print("Demo creada. Admin: admin / demo-asistencia-2026")
            print("Docentes: docente1 o docente2 / demo-docente-2026")
        elif args.command == "backup":
            destination = args.output or str(
                ROOT / "data" / f"backup-{now().strftime('%Y%m%d-%H%M%S')}.db"
            )
            result = backup_database(args.database, destination)
            print(f"Backup guardado en {result}")
        else:
            if not args.username:
                parser.error("reset-password requiere --username USUARIO")
            password = getpass.getpass("Nueva contraseña: ")
            if password != getpass.getpass("Repetir contraseña: "):
                raise ValueError("Las contraseñas no coinciden.")
            reset_user_password(args.database, args.username, password)
            print("Contraseña actualizada. Sus sesiones fueron cerradas.")
    except ValueError as exc:
        parser.exit(1, f"{exc}\n")
