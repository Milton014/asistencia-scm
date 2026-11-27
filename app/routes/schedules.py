"""Horarios semanales y detección de superposición del docente."""

from fastapi import APIRouter, Depends, HTTPException

from app.dependencies import (
    administrator,
    course_scope,
    current_user,
    get_db,
    require_course,
    require_row,
)
from app.schemas import Schedule
from app.services.scheduling import check_teacher_conflict

router = APIRouter(prefix="/api/schedules", tags=["Horarios"])


@router.get("")
def list_schedules(
    course_id: int | None = None,
    user=Depends(current_user),
    db=Depends(get_db),
):
    if course_id is not None:
        require_course(db, course_id, user)
    clause, params = course_scope(user)
    return [
        dict(row)
        for row in db.execute(
            f"""SELECT s.*, c.name AS course_name,
            t.first_name || ' ' || t.last_name AS teacher_name
            FROM schedules s JOIN courses c ON c.id = s.course_id
            LEFT JOIN teachers t ON t.id = c.teacher_id
            WHERE {clause} AND (? IS NULL OR c.id = ?)
            ORDER BY s.weekday, s.start_time, c.name""",
            (*params, course_id, course_id),
        )
    ]


def save_schedule(db, data, user, schedule_id=None):
    db.execute("BEGIN IMMEDIATE")
    if schedule_id is not None:
        require_row(db, "schedules", schedule_id)
    course = require_course(db, data.course_id, user)
    start = data.start_time.strftime("%H:%M")
    end = data.end_time.strftime("%H:%M")
    if start >= end:
        raise HTTPException(422, "El horario debe durar al menos un minuto.")
    if data.active and course["active"]:
        check_teacher_conflict(
            db,
            course["teacher_id"],
            data.weekday,
            start,
            end,
            exclude_schedule=schedule_id,
        )
    values = (
        data.course_id,
        data.weekday,
        start,
        end,
        data.grace_minutes,
        data.active,
    )
    if schedule_id is None:
        schedule_id = db.execute(
            """INSERT INTO schedules
               (course_id, weekday, start_time, end_time,
                grace_minutes, active)
               VALUES (?, ?, ?, ?, ?, ?)""",
            values,
        ).lastrowid
    else:
        db.execute(
            """UPDATE schedules SET course_id = ?, weekday = ?, start_time = ?,
               end_time = ?, grace_minutes = ?, active = ? WHERE id = ?""",
            (*values, schedule_id),
        )
    return dict(require_row(db, "schedules", schedule_id))


@router.post("", status_code=201)
def add_schedule(
    data: Schedule,
    user=Depends(administrator),
    db=Depends(get_db),
):
    return save_schedule(db, data, user)


@router.put("/{schedule_id}")
def edit_schedule(
    schedule_id: int,
    data: Schedule,
    user=Depends(administrator),
    db=Depends(get_db),
):
    return save_schedule(db, data, user, schedule_id)
