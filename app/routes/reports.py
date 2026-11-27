"""Paneles de informes y exportaciones autorizadas por usuario."""

from datetime import date

from fastapi import APIRouter, Depends, Response

from app.dependencies import current_user, get_db
from app.services.reports import csv_text, individual_report, overview_report

router = APIRouter(prefix="/api/reports", tags=["Informes"])


def date_string(value):
    return value.isoformat() if value else None


def csv_response(rows, filename):
    return Response(
        csv_text(rows),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/overview")
def overview(
    from_date: date | None = None,
    to_date: date | None = None,
    course_id: int | None = None,
    user=Depends(current_user),
    db=Depends(get_db),
):
    return overview_report(
        db, user, date_string(from_date), date_string(to_date), course_id
    )


@router.get("/overview/csv")
def overview_csv(
    from_date: date | None = None,
    to_date: date | None = None,
    course_id: int | None = None,
    user=Depends(current_user),
    db=Depends(get_db),
):
    data = overview_report(
        db, user, date_string(from_date), date_string(to_date), course_id
    )
    rows = [
        [
            "DNI",
            "Alumno",
            "Curso",
            "Presentes",
            "Tardanzas",
            "Ausentes",
            "Pendientes",
            "% asistencia período",
            "Faltas acumuladas",
            "Clases cerradas",
            "% faltas acumuladas",
            "Límite %",
            "Situación",
        ]
    ]
    for item in data["rows"]:
        s, p = item["summary"], item["policy"]
        rows.append(
            [
                item["dni"],
                f"{item['last_name']}, {item['first_name']}",
                item["course_name"],
                s["presente"],
                s["tarde"],
                s["ausente"],
                s["pendiente"],
                s["percentage"],
                p["absences"],
                p["closed_classes"],
                p["absence_percent"],
                p["limit_percent"],
                p["status"],
            ]
        )
    return csv_response(rows, "asistencia-general.csv")


@router.get("/students/{student_id}")
def report(
    student_id: int,
    from_date: date | None = None,
    to_date: date | None = None,
    course_id: int | None = None,
    user=Depends(current_user),
    db=Depends(get_db),
):
    return individual_report(
        db,
        user,
        student_id,
        date_string(from_date),
        date_string(to_date),
        course_id,
    )


@router.get("/students/{student_id}/csv")
def report_csv(
    student_id: int,
    from_date: date | None = None,
    to_date: date | None = None,
    course_id: int | None = None,
    user=Depends(current_user),
    db=Depends(get_db),
):
    data = individual_report(
        db,
        user,
        student_id,
        date_string(from_date),
        date_string(to_date),
        course_id,
    )
    student = data["student"]
    rows = [
        [
            "DNI",
            "Alumno",
            "Fecha",
            "Curso",
            "Estado",
            "Hora de llegada",
            "Observación",
        ]
    ]
    for row in data["rows"]:
        rows.append(
            [
                student["dni"],
                f"{student['last_name']}, {student['first_name']}",
                row["date"],
                row["course_name"],
                row["status"] or "pendiente",
                row["arrival_time"],
                row["note"],
            ]
        )
    s = data["summary"]
    rows.extend(
        [
            [],
            [
                "Resumen",
                "Presentes",
                "Tardanzas",
                "Ausentes",
                "Pendientes",
                "% asistencia",
            ],
            [
                "",
                s["presente"],
                s["tarde"],
                s["ausente"],
                s["pendiente"],
                s["percentage"],
            ],
            [],
            [
                "Curso",
                "Faltas acumuladas",
                "Clases cerradas",
                "% faltas",
                "Límite %",
                "Situación",
            ],
        ]
    )
    for course in data["courses"]:
        p = course["policy"]
        rows.append(
            [
                course["course_name"],
                p["absences"],
                p["closed_classes"],
                p["absence_percent"],
                p["limit_percent"],
                p["status"],
            ]
        )
    return csv_response(rows, f"asistencia-{student['dni']}.csv")
