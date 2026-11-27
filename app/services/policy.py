"""Cálculos de asistencia y límites sin dependencias HTTP ni SQLite."""


def attendance_summary(rows: list[dict]) -> dict:
    """Resume estados; los pendientes no alteran los porcentajes."""
    counts = {"presente": 0, "tarde": 0, "ausente": 0, "pendiente": 0}
    for row in rows:
        counts[row["status"] or "pendiente"] += 1
    registered = counts["presente"] + counts["tarde"] + counts["ausente"]
    return {
        **counts,
        "total": len(rows),
        "registered": registered,
        "percentage": (
            round(100 * (counts["presente"] + counts["tarde"]) / registered, 1)
            if registered
            else None
        ),
    }


def absence_policy(absences: int, closed_classes: int, limit: int) -> dict:
    """Compara fracciones exactas; el redondeo se usa solo al mostrar."""
    if closed_classes == 0:
        status = "sin_datos"
    elif absences * 100 > limit * closed_classes:
        status = "superado"
    elif absences > 0 and absences * 100 == limit * closed_classes:
        status = "limite"
    elif absences > 0 and absences * 500 >= limit * closed_classes * 4:
        status = "alerta"
    else:
        status = "regular"
    allowed = limit * closed_classes // 100
    return {
        "absences": absences,
        "closed_classes": closed_classes,
        "limit_percent": limit,
        "absence_percent": (
            round(100 * absences / closed_classes, 1)
            if closed_classes
            else None
        ),
        "allowed_absences": allowed,
        "remaining_absences": max(0, allowed - absences),
        "status": status,
    }
