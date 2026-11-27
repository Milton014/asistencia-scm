"""Fixtures compartidas que crean bases temporales sin datos reales."""

import pytest
from fastapi.testclient import TestClient

from app.factory import create_app

ADMIN = {
    "name": "Administración",
    "username": "admin",
    "password": "Prueba-segura-2026",
}


@pytest.fixture
def admin_client(tmp_path):
    with TestClient(create_app(tmp_path / "app.db")) as client:
        assert client.post("/api/auth/setup", json=ADMIN).status_code == 201
        yield client


@pytest.fixture
def academy(admin_client):
    client = admin_client
    teachers, courses, students, users = [], [], [], []
    for i in range(2):
        teachers.append(
            client.post(
                "/api/teachers",
                json={
                    "dni": str(30000000 + i),
                    "first_name": f"Docente {i}",
                    "last_name": "Prueba",
                    "email": f"docente{i}@example.test",
                },
            ).json()
        )
        students.append(
            client.post(
                "/api/students",
                json={
                    "dni": str(40000000 + i),
                    "first_name": f"Alumno {i}",
                    "last_name": "Prueba",
                },
            ).json()
        )
        courses.append(
            client.post(
                "/api/courses",
                json={
                    "name": f"Curso {i}",
                    "teacher_id": teachers[i]["id"],
                },
            ).json()
        )
        assert (
            client.put(
                f"/api/courses/{courses[i]['id']}/enrollments",
                json={"student_ids": [students[i]["id"]]},
            ).status_code
            == 200
        )
        users.append(
            client.post(
                "/api/users",
                json={
                    "name": f"Docente {i}",
                    "username": f"docente{i}",
                    "password": "Docente-seguro-2026",
                    "role": "docente",
                    "teacher_id": teachers[i]["id"],
                },
            ).json()
        )
    return {
        "teachers": teachers,
        "courses": courses,
        "students": students,
        "users": users,
    }


@pytest.fixture
def teacher_client(admin_client, academy):
    with TestClient(admin_client.app) as client:
        result = client.post(
            "/api/auth/login",
            json={
                "username": "docente0",
                "password": "Docente-seguro-2026",
            },
        )
        assert result.status_code == 200
        yield client


def create_day(client, course_id, day="2026-03-02"):
    response = client.post(
        "/api/sessions",
        json={
            "course_id": course_id,
            "date": day,
            "start_time": "08:00",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()
