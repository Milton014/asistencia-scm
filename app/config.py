"""Configuración compartida del sistema de asistencia."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARGENTINA = timezone(timedelta(hours=-3))
COOKIE = "scm_session"
VERSION = "4.0.0"


def now() -> datetime:
    """Devuelve la hora académica de Argentina, independiente del host."""
    return datetime.now(ARGENTINA)
