"""Pruebas unitarias de contraseñas, salts y tokens."""

from app.security import hash_password, token_hash, verify_password


def test_password_hashes_are_salted_and_verifiable():
    first = hash_password("secreto de prueba")
    second = hash_password("secreto de prueba")
    assert first != second
    assert verify_password("secreto de prueba", first)
    assert not verify_password("incorrecta", first)
    assert not verify_password("secreto de prueba", "hash dañado")
    assert "secreto" not in first


def test_token_hash_hides_original():
    digest = token_hash("token-de-prueba")
    assert len(digest) == 64
    assert digest == token_hash("token-de-prueba")
    assert digest != token_hash("otro-token")
