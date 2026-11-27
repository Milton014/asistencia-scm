"""Reglas de registro y trazabilidad de asistencia."""

from datetime import datetime, timedelta

from fastapi import HTTPException

from app.config import now
from app.dependencies import require_row


def resolve_status(session, data, clock=None):
    """Determina presencia/tardanza, con comparación a precisión de minutos."""
    clock = clock or now()
    arrival = (
        data.arrival_time.strftime("%H:%M") if data.arrival_time else None
    )
    status = data.status
    if status == "automatico":
        if session["date"] != clock.date().isoformat() and not arrival:
            raise HTTPException(
                422,
                "Para una fecha anterior indicá la hora o un estado manual.",
            )
        arrival = arrival or clock.strftime("%H:%M")
        arrived = datetime.fromisoformat(f"{session['date']}T{arrival}")
        threshold = datetime.fromisoformat(
            f"{session['date']}T{session['start_time']}"
        ) + timedelta(minutes=session["grace_minutes"])
        status = "tarde" if arrived > threshold else "presente"
    elif (
        status != "ausente"
        and not arrival
        and session["date"] == clock.date().isoformat()
    ):
        arrival = clock.strftime("%H:%M")
    return status, None if status == "ausente" else arrival


def update_attendance(db, record, status, arrival, note, user):
    """Guarda el estado y su auditoría en la misma transacción."""
    stamp = now().isoformat()
    db.execute(
        """UPDATE attendance SET status = ?, arrival_time = ?, note = ?,
           updated_at = ?, updated_by = ? WHERE id = ?""",
        (status, arrival, note, stamp, user["id"], record["id"]),
    )
    db.execute(
        """INSERT INTO attendance_audit
           (attendance_id, previous_status, new_status, note,
            changed_at, user_id)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (record["id"], record["status"], status, note, stamp, user["id"]),
    )
    return dict(require_row(db, "attendance", record["id"]))
