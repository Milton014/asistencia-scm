"""Pruebas unitarias de los contratos de cada entidad."""

import pytest
from pydantic import ValidationError

from app.schemas import Course, Schedule, Student, Teacher, UserCreate


def test_dni_and_names_are_normalized():
    student = Student(dni="40.123.456", first_name=" Ana ", last_name="Pérez")
    assert student.dni == "40123456"
    assert student.first_name == "Ana"


def test_teacher_email_rejects_invalid_value():
    with pytest.raises(ValidationError):
        Teacher(
            dni="30123456", first_name="Ana", last_name="Pérez", email="malo"
        )


@pytest.mark.parametrize("limit", [-1, 101, 25.5])
def test_course_limit_is_integer_percentage(limit):
    with pytest.raises(ValidationError):
        Course(name="Curso", absence_limit_percent=limit)


def test_teacher_account_requires_association():
    with pytest.raises(ValidationError):
        UserCreate(name="Docente", username="docente", password="12345678901")


@pytest.mark.parametrize(
    "start,end",
    [
        ("10:00", "08:00"),
        ("10:00", "10:00"),
        ("08:00+03:00", "10:00+03:00"),
    ],
)
def test_schedule_rejects_invalid_interval(start, end):
    with pytest.raises(ValidationError):
        Schedule(course_id=1, weekday=0, start_time=start, end_time=end)
