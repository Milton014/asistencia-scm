"""Informes por alumno y generales con límites acumulados por curso."""

import csv
import io
from collections import defaultdict

from fastapi import HTTPException

from app.dependencies import course_scope, require_student
from app.services.policy import absence_policy, attendance_summary


def validate_dates(from_date, to_date):
    if from_date and to_date and from_date > to_date:
        raise HTTPException(422, "La fecha desde debe ser anterior a hasta.")


def load_rows(db, user, student_id=None, course_id=None):
    clause, params = course_scope(user)
    return [
        dict(r)
        for r in db.execute(
            f"""SELECT a.id, a.student_id, a.session_id, a.status,
            a.arrival_time,
            a.note, s.date, s.start_time, s.closed, st.dni, st.first_name,
            st.last_name, c.name AS course_name, c.id AS course_id,
            c.absence_limit_percent
            FROM attendance a JOIN class_sessions s ON s.id = a.session_id
            JOIN courses c ON c.id = s.course_id
            JOIN students st ON st.id = a.student_id
            WHERE {clause} AND (? IS NULL OR a.student_id = ?)
            AND (? IS NULL OR c.id = ?) ORDER BY s.date DESC, c.name""",
            (*params, student_id, student_id, course_id, course_id),
        )
    ]


def in_period(row, from_date, to_date):
    return (not from_date or row["date"] >= from_date) and (
        not to_date or row["date"] <= to_date
    )


def policy_for_rows(rows, limit):
    closed = [r for r in rows if r["closed"] and r["status"] is not None]
    return absence_policy(
        sum(r["status"] == "ausente" for r in closed), len(closed), limit
    )


def individual_report(db, user, student_id, from_date, to_date, course_id):
    validate_dates(from_date, to_date)
    student = dict(require_student(db, student_id, user))
    all_rows = load_rows(db, user, student_id, course_id)
    rows = [r for r in all_rows if in_period(r, from_date, to_date)]
    by_course = defaultdict(list)
    for row in all_rows:
        by_course[row["course_id"]].append(row)
    courses = []
    for cid, course_rows in by_course.items():
        head = course_rows[0]
        courses.append(
            {
                "course_id": cid,
                "course_name": head["course_name"],
                "policy": policy_for_rows(
                    course_rows, head["absence_limit_percent"]
                ),
            }
        )
    return {
        "student": student,
        "summary": attendance_summary(rows),
        "rows": rows,
        "courses": courses,
        "from_date": from_date,
        "to_date": to_date,
        "course_id": course_id,
    }


def overview_report(db, user, from_date, to_date, course_id):
    validate_dates(from_date, to_date)
    all_rows = load_rows(db, user, course_id=course_id)
    rows = [r for r in all_rows if in_period(r, from_date, to_date)]
    pairs = {}
    clause, params = course_scope(user)
    enrolled = db.execute(
        f"""SELECT st.id AS student_id, st.dni, st.first_name, st.last_name,
            c.id AS course_id, c.name AS course_name, c.absence_limit_percent
            FROM enrollments e JOIN students st ON st.id = e.student_id
            JOIN courses c ON c.id = e.course_id
            WHERE {clause} AND (? IS NULL OR c.id = ?)""",
        (*params, course_id, course_id),
    ).fetchall()
    for row in [*enrolled, *all_rows]:
        key = (row["student_id"], row["course_id"])
        pairs[key] = {
            k: row[k]
            for k in (
                "student_id",
                "course_id",
                "dni",
                "first_name",
                "last_name",
                "course_name",
                "absence_limit_percent",
            )
        }
    history_by_pair, filtered_by_pair = defaultdict(list), defaultdict(list)
    for row in all_rows:
        history_by_pair[(row["student_id"], row["course_id"])].append(row)
    for row in rows:
        filtered_by_pair[(row["student_id"], row["course_id"])].append(row)
    for key, pair in pairs.items():
        pair["summary"] = attendance_summary(filtered_by_pair[key])
        pair["policy"] = policy_for_rows(
            history_by_pair[key], pair["absence_limit_percent"]
        )
    items = sorted(
        pairs.values(),
        key=lambda p: (p["last_name"], p["first_name"], p["course_name"]),
    )
    summary = attendance_summary(rows)
    summary.update(
        {
            "students": len({p["student_id"] for p in items}),
            "courses": len({p["course_id"] for p in items}),
            "sessions": len({r["session_id"] for r in rows}),
            "over_limit": sum(
                p["policy"]["status"] == "superado" for p in items
            ),
            "at_limit": sum(p["policy"]["status"] == "limite" for p in items),
        }
    )
    return {
        "summary": summary,
        "rows": items,
        "from_date": from_date,
        "to_date": to_date,
        "course_id": course_id,
    }


def csv_text(rows):
    """Exporta UTF-8 con BOM y evita fórmulas en aplicaciones de planillas."""
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, delimiter=";")
    for row in rows:
        safe = []
        for value in row:
            text = "" if value is None else str(value)
            if text.lstrip().startswith(("=", "+", "-", "@")) or (
                text.startswith(("\t", "\r", "\n"))
            ):
                text = "'" + text
            safe.append(text)
        writer.writerow(safe)
    return "\ufeff" + stream.getvalue()
