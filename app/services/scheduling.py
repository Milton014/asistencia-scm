"""Validación de horarios y solapamientos docentes."""

from fastapi import HTTPException


def check_teacher_conflict(
    db,
    teacher_id,
    weekday,
    start_time,
    end_time,
    exclude_schedule=None,
    exclude_course=None,
):
    """Los intervalos contiguos son válidos; los superpuestos se rechazan."""
    if teacher_id is None:
        return
    conflict = db.execute(
        """SELECT c.name FROM schedules s
           JOIN courses c ON c.id = s.course_id
           WHERE c.teacher_id = ? AND c.active = 1 AND s.active = 1
           AND s.weekday = ? AND s.start_time < ? AND s.end_time > ?
           AND (? IS NULL OR s.id != ?)
           AND (? IS NULL OR c.id != ?) LIMIT 1""",
        (
            teacher_id,
            weekday,
            end_time,
            start_time,
            exclude_schedule,
            exclude_schedule,
            exclude_course,
            exclude_course,
        ),
    ).fetchone()
    if conflict:
        raise HTTPException(
            409,
            f"El docente ya tiene clase en ese horario: {conflict['name']}.",
        )


def check_course_assignment(db, course_id, teacher_id):
    """Revalida todos los horarios al cambiar o reactivar un curso."""
    rows = db.execute(
        "SELECT * FROM schedules WHERE course_id = ? AND active = 1",
        (course_id,),
    ).fetchall()
    for row in rows:
        check_teacher_conflict(
            db,
            teacher_id,
            row["weekday"],
            row["start_time"],
            row["end_time"],
            exclude_course=course_id,
        )
