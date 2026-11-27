"""Jornadas y registros con permisos por curso y cierre transaccional."""

from fastapi import APIRouter, Depends, HTTPException

from app.config import now
from app.dependencies import (
    course_scope,
    current_user,
    get_db,
    require_course,
    require_row,
)
from app.schemas import ClassSession, Correction, Mark
from app.services.attendance import resolve_status, update_attendance
from app.services.policy import attendance_summary

router = APIRouter(prefix="/api", tags=["Asistencia"])


def authorized_session(db, session_id, user):
    session = require_row(db, "class_sessions", session_id)
    require_course(db, session["course_id"], user)
    return session


@router.get("/sessions")
def sessions(
    course_id: int | None = None,
    user=Depends(current_user),
    db=Depends(get_db),
):
    if course_id is not None:
        require_course(db, course_id, user)
    clause, params = course_scope(user)
    return [
        dict(r)
        for r in db.execute(
            f"""SELECT s.*, c.name AS course_name,
            (SELECT COUNT(*) FROM attendance a WHERE a.session_id = s.id)
                AS total
            FROM class_sessions s JOIN courses c ON c.id = s.course_id
            WHERE {clause} AND (? IS NULL OR s.course_id = ?)
            ORDER BY s.date DESC, s.id DESC""",
            (*params, course_id, course_id),
        )
    ]


@router.post("/sessions", status_code=201)
def add_session(
    data: ClassSession,
    user=Depends(current_user),
    db=Depends(get_db),
):
    if data.date > now().date():
        raise HTTPException(422, "La jornada no puede estar en el futuro.")
    db.execute("BEGIN IMMEDIATE")
    course = require_course(db, data.course_id, user)
    if not course["active"]:
        raise HTTPException(409, "El curso está archivado.")
    schedule = db.execute(
        "SELECT * FROM schedules WHERE course_id = ? AND weekday = ? "
        "AND active = 1",
        (data.course_id, data.date.weekday()),
    ).fetchone()
    start_time = (
        data.start_time.strftime("%H:%M")
        if data.start_time
        else schedule["start_time"]
        if schedule
        else None
    )
    if start_time is None:
        raise HTTPException(
            422, "No hay horario ese día. Indicá la hora de inicio."
        )
    grace = data.grace_minutes
    if grace is None:
        grace = schedule["grace_minutes"] if schedule else 15
    roster = db.execute(
        """SELECT e.student_id FROM enrollments e
           JOIN students st ON st.id = e.student_id
           WHERE e.course_id = ? AND st.active = 1""",
        (data.course_id,),
    ).fetchall()
    if not roster:
        raise HTTPException(
            422, "El curso requiere alumnos activos inscriptos."
        )
    new_id = db.execute(
        """INSERT INTO class_sessions
           (course_id, date, start_time, grace_minutes) VALUES (?, ?, ?, ?)""",
        (data.course_id, data.date.isoformat(), start_time, grace),
    ).lastrowid
    db.executemany(
        "INSERT INTO attendance(session_id, student_id) VALUES (?, ?)",
        [(new_id, row[0]) for row in roster],
    )
    return dict(require_row(db, "class_sessions", new_id))


@router.get("/sessions/{session_id}")
def session_detail(
    session_id: int,
    user=Depends(current_user),
    db=Depends(get_db),
):
    session = dict(authorized_session(db, session_id, user))
    course = require_row(db, "courses", session["course_id"])
    session["course_name"] = course["name"]
    rows = [
        dict(r)
        for r in db.execute(
            """SELECT a.*, st.dni, st.first_name, st.last_name
           FROM attendance a
           JOIN students st ON st.id = a.student_id WHERE a.session_id = ?
           ORDER BY st.last_name, st.first_name""",
            (session_id,),
        )
    ]
    summary = attendance_summary(rows)
    # Se mantiene el contrato de resumen de la versión anterior.
    summary.pop("registered")
    summary.pop("percentage")
    return {"session": session, "rows": rows, "summary": summary}


@router.post("/sessions/{session_id}/attendance", status_code=201)
def mark(
    session_id: int,
    data: Mark,
    user=Depends(current_user),
    db=Depends(get_db),
):
    db.execute("BEGIN IMMEDIATE")
    session = authorized_session(db, session_id, user)
    if session["closed"]:
        raise HTTPException(409, "La jornada está cerrada. Usá Corregir.")
    record = db.execute(
        """SELECT a.* FROM attendance a
           JOIN students st ON st.id = a.student_id
           WHERE a.session_id = ? AND st.dni = ?""",
        (session_id, data.dni),
    ).fetchone()
    if record is None:
        raise HTTPException(
            404, "Ese DNI no pertenece a la lista de la jornada."
        )
    if record["status"] is not None:
        raise HTTPException(
            409, "El alumno ya tiene un registro. Usá Corregir."
        )
    status, arrival = resolve_status(session, data)
    return update_attendance(db, record, status, arrival, data.note, user)


@router.patch("/attendance/{attendance_id}")
def correct(
    attendance_id: int,
    data: Correction,
    user=Depends(current_user),
    db=Depends(get_db),
):
    db.execute("BEGIN IMMEDIATE")
    record = require_row(db, "attendance", attendance_id)
    session = authorized_session(db, record["session_id"], user)
    if session["closed"] and not data.note:
        raise HTTPException(422, "Indicá el motivo de la corrección.")
    arrival = (
        data.arrival_time.strftime("%H:%M") if data.arrival_time else None
    )
    return update_attendance(
        db,
        record,
        data.status,
        None if data.status == "ausente" else arrival,
        data.note,
        user,
    )


@router.get("/attendance/{attendance_id}/history")
def history(
    attendance_id: int,
    user=Depends(current_user),
    db=Depends(get_db),
):
    record = require_row(db, "attendance", attendance_id)
    authorized_session(db, record["session_id"], user)
    return [
        dict(r)
        for r in db.execute(
            """SELECT a.*, u.name AS user_name FROM attendance_audit a
           JOIN users u ON u.id = a.user_id
           WHERE attendance_id = ? ORDER BY a.id DESC""",
            (attendance_id,),
        )
    ]


@router.post("/sessions/{session_id}/close")
def close_session(
    session_id: int,
    user=Depends(current_user),
    db=Depends(get_db),
):
    db.execute("BEGIN IMMEDIATE")
    session = authorized_session(db, session_id, user)
    if session["closed"]:
        raise HTTPException(409, "La jornada ya está cerrada.")
    pending = db.execute(
        "SELECT * FROM attendance WHERE session_id = ? AND status IS NULL",
        (session_id,),
    ).fetchall()
    for row in pending:
        update_attendance(
            db,
            row,
            "ausente",
            None,
            "Ausencia registrada al cerrar la jornada.",
            user,
        )
    db.execute(
        "UPDATE class_sessions SET closed = 1 WHERE id = ?", (session_id,)
    )
    return {"ok": True, "absences_added": len(pending)}
