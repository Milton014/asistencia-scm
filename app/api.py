"""Entrada compatible de la aplicación SCM."""

from app.config import ROOT, now
from app.factory import create_app

__all__ = ["ROOT", "create_app", "now"]
