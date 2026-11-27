"""Contraseñas con scrypt y tokens de sesión sin texto plano en disco."""

import hashlib
import hmac
import secrets


def hash_password(password):
    """Deriva un hash con sal única por contraseña."""
    salt = secrets.token_hex(16)
    digest = hashlib.scrypt(
        password.encode(), salt=salt.encode(), n=16384, r=8, p=1
    ).hex()
    return f"{salt}${digest}"


def verify_password(password, stored):
    """Compara sin filtrar datos y tolera hashes almacenados inválidos."""
    try:
        salt, expected = stored.split("$", 1)
    except (AttributeError, ValueError):
        return False
    digest = hashlib.scrypt(
        password.encode(), salt=salt.encode(), n=16384, r=8, p=1
    ).hex()
    return hmac.compare_digest(digest, expected)


def token_hash(token):
    """Guarda solo la huella del token de sesión aleatorio."""
    return hashlib.sha256(token.encode()).hexdigest()
