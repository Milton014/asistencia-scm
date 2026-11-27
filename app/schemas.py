"""Contratos de entrada con validaciones explícitas."""

import datetime as dt
import re
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Setup(Input):
    name: str = Field(min_length=2, max_length=80)
    username: str = Field(
        min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9_.-]+$"
    )
    password: str = Field(min_length=10, max_length=128)


class Login(Input):
    username: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=128)


class Student(Input):
    dni: str
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    active: bool = True

    @field_validator("dni")
    @classmethod
    def validate_dni(cls, value):
        value = value.replace(".", "").replace(" ", "")
        if not re.fullmatch(r"[0-9]{7,8}", value):
            raise ValueError("El DNI debe tener 7 u 8 dígitos.")
        return value


class Course(Input):
    name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=240)
    active: bool = True
    teacher_id: int | None = Field(default=None, gt=0)
    absence_limit_percent: int = Field(default=25, ge=0, le=100)


class Enrollment(Input):
    student_ids: list[int] = Field(max_length=5000)


class ClassSession(Input):
    course_id: int = Field(gt=0)
    date: dt.date
    start_time: dt.time | None = None
    grace_minutes: int | None = Field(default=None, ge=0, le=180)


class Mark(Input):
    dni: str
    status: Literal["automatico", "presente", "tarde", "ausente"] = (
        "automatico"
    )
    arrival_time: dt.time | None = None
    note: str = Field(default="", max_length=500)
    validate_dni = field_validator("dni")(Student.validate_dni.__func__)


class Correction(Input):
    status: Literal["presente", "tarde", "ausente"]
    arrival_time: dt.time | None = None
    note: str = Field(default="", max_length=500)


class Teacher(Student):
    email: str = Field(default="", max_length=160)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value):
        if value and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("Ingresá un correo válido o dejá el campo vacío.")
        return value


class UserCreate(Setup):
    role: Literal["admin", "docente"] = "docente"
    teacher_id: int | None = Field(default=None, gt=0)
    active: bool = True

    @model_validator(mode="after")
    def teacher_required(self):
        if self.role == "docente" and self.teacher_id is None:
            raise ValueError(
                "Una cuenta docente requiere un docente asociado."
            )
        return self


class UserUpdate(Input):
    name: str = Field(min_length=2, max_length=80)
    username: str = Field(
        min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9_.-]+$"
    )
    role: Literal["admin", "docente"]
    teacher_id: int | None = Field(default=None, gt=0)
    active: bool = True
    password: str | None = Field(default=None, min_length=10, max_length=128)

    @model_validator(mode="after")
    def teacher_required(self):
        if self.role == "docente" and self.teacher_id is None:
            raise ValueError(
                "Una cuenta docente requiere un docente asociado."
            )
        return self


class PasswordChange(Input):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class Schedule(Input):
    course_id: int = Field(gt=0)
    weekday: int = Field(ge=0, le=6)
    start_time: dt.time
    end_time: dt.time
    grace_minutes: int = Field(default=15, ge=0, le=180)
    active: bool = True

    @model_validator(mode="after")
    def valid_interval(self):
        if self.start_time.tzinfo or self.end_time.tzinfo:
            raise ValueError("Ingresá horarios locales sin zona horaria.")
        if self.start_time >= self.end_time:
            raise ValueError("La hora de fin debe ser posterior al inicio.")
        return self
