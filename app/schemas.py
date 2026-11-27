import re
from datetime import date as Date, time as Time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Setup(Input):
    name: str = Field(min_length=2, max_length=80)
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9_.-]+$")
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


class Enrollment(Input):
    student_ids: list[int] = Field(max_length=5000)


class ClassSession(Input):
    course_id: int = Field(gt=0)
    date: Date
    start_time: Time
    grace_minutes: int = Field(default=15, ge=0, le=180)


class Mark(Input):
    dni: str
    status: Literal["automatico", "presente", "tarde", "ausente"] = "automatico"
    arrival_time: Time | None = None
    note: str = Field(default="", max_length=500)
    validate_dni = field_validator("dni")(Student.validate_dni.__func__)


class Correction(Input):
    status: Literal["presente", "tarde", "ausente"]
    arrival_time: Time | None = None
    note: str = Field(default="", max_length=500)
