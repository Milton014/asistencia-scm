"""Usuarios, permisos, aislamiento y revocación de sesiones."""

from conftest import ADMIN, create_day


def test_admin_can_manage_users_and_passwords_are_never_returned(
    admin_client,
    academy,
):
    users = admin_client.get("/api/users").json()
    assert len(users) == 3
    assert all(
        "password_hash" not in row and "password" not in row for row in users
    )
    assert users[0]["role"] == "admin"


def test_docente_cannot_administer_entities(teacher_client):
    for path, data in [
        (
            "/api/users",
            {
                "name": "Otro",
                "username": "otro",
                "role": "admin",
                "password": "Contraseña-segura",
            },
        ),
        (
            "/api/students",
            {"dni": "49999999", "first_name": "Otro", "last_name": "Alumno"},
        ),
        (
            "/api/teachers",
            {"dni": "29999999", "first_name": "Otro", "last_name": "Docente"},
        ),
        ("/api/courses", {"name": "Nuevo"}),
        (
            "/api/schedules",
            {
                "course_id": 1,
                "weekday": 0,
                "start_time": "08:00",
                "end_time": "10:00",
            },
        ),
    ]:
        assert teacher_client.post(path, json=data).status_code == 403
    assert teacher_client.get("/api/users").status_code == 403


def test_teacher_sees_only_own_course_students_reports_and_sessions(
    admin_client,
    teacher_client,
    academy,
):
    own, other = academy["courses"]
    other_day = create_day(admin_client, other["id"])
    record = admin_client.get(f"/api/sessions/{other_day['id']}").json()[
        "rows"
    ][0]
    assert [c["id"] for c in teacher_client.get("/api/courses").json()] == [
        own["id"]
    ]
    assert [s["id"] for s in teacher_client.get("/api/students").json()] == [
        academy["students"][0]["id"]
    ]
    for path in [
        f"/api/sessions/{other_day['id']}",
        f"/api/schedules?course_id={other['id']}",
        f"/api/reports/students/{academy['students'][1]['id']}",
        f"/api/reports/students/{academy['students'][1]['id']}/csv",
        f"/api/attendance/{record['id']}/history",
    ]:
        assert teacher_client.get(path).status_code == 404
    assert (
        teacher_client.post(
            f"/api/sessions/{other_day['id']}/close"
        ).status_code
        == 404
    )
    assert (
        teacher_client.patch(
            f"/api/attendance/{record['id']}", json={"status": "presente"}
        ).status_code
        == 404
    )
    overview = teacher_client.get("/api/reports/overview").json()
    assert all(row["course_id"] == own["id"] for row in overview["rows"])
    own_day = create_day(teacher_client, own["id"])
    result = teacher_client.post(
        f"/api/sessions/{own_day['id']}/attendance",
        json={
            "dni": academy["students"][0]["dni"],
            "status": "presente",
        },
    )
    assert result.status_code == 201


def test_cannot_remove_last_admin(admin_client):
    payload = {
        "name": "Administración",
        "username": "admin",
        "role": "admin",
        "active": False,
    }
    assert admin_client.put("/api/users/1", json=payload).status_code == 409


def test_disabling_user_revokes_existing_sessions(
    admin_client,
    teacher_client,
    academy,
):
    user = academy["users"][0]
    payload = {k: user[k] for k in ("name", "username", "role", "teacher_id")}
    payload["active"] = False
    assert (
        admin_client.put(f"/api/users/{user['id']}", json=payload).status_code
        == 200
    )
    assert teacher_client.get("/api/auth/me").status_code == 401


def test_archiving_teacher_revokes_access(
    admin_client, teacher_client, academy
):
    teacher = academy["teachers"][0]
    payload = {
        k: teacher[k] for k in ("dni", "first_name", "last_name", "email")
    }
    payload["active"] = False
    assert (
        admin_client.put(
            f"/api/teachers/{teacher['id']}", json=payload
        ).status_code
        == 200
    )
    assert teacher_client.get("/api/auth/me").status_code == 401
    assert (
        teacher_client.post(
            "/api/auth/login",
            json={"username": "docente0", "password": "Docente-seguro-2026"},
        ).status_code
        == 401
    )


def test_one_account_per_teacher_and_no_missing_teacher(admin_client, academy):
    payload = {
        "name": "Duplicado",
        "username": "duplicado",
        "password": "Prueba-segura-2026",
        "teacher_id": academy["teachers"][0]["id"],
    }
    assert admin_client.post("/api/users", json=payload).status_code == 409
    payload["teacher_id"] = 999
    assert admin_client.post("/api/users", json=payload).status_code == 404


def test_change_own_password_requires_old_password(admin_client):
    assert (
        admin_client.post(
            "/api/auth/password",
            json={
                "current_password": "incorrecta",
                "new_password": "Nueva-segura-2026",
            },
        ).status_code
        == 400
    )
    result = admin_client.post(
        "/api/auth/password",
        json={
            "current_password": ADMIN["password"],
            "new_password": "Nueva-segura-2026",
        },
    )
    assert result.status_code == 200
    assert admin_client.get("/api/auth/me").status_code == 200
    admin_client.post("/api/auth/logout")
    assert (
        admin_client.post(
            "/api/auth/login",
            json={"username": "admin", "password": ADMIN["password"]},
        ).status_code
        == 401
    )
    assert (
        admin_client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "Nueva-segura-2026"},
        ).status_code
        == 200
    )
