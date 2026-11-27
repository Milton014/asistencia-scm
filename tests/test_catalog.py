"""Altas, modificaciones y validaciones del catálogo académico."""


def test_teacher_duplicate_dni_invalid_email_and_update(admin_client, academy):
    teacher = academy["teachers"][0]
    payload = {
        k: teacher[k] for k in ("dni", "first_name", "last_name", "email")
    }
    assert admin_client.post("/api/teachers", json=payload).status_code == 409
    assert (
        admin_client.post(
            "/api/teachers",
            json={**payload, "dni": "38888888", "email": "incorrecto"},
        ).status_code
        == 422
    )
    payload["first_name"] = "Nombre actualizado"
    assert (
        admin_client.put(
            f"/api/teachers/{teacher['id']}", json=payload
        ).json()["first_name"]
        == "Nombre actualizado"
    )


def test_course_assignment_and_percentage(admin_client, academy):
    course = academy["courses"][0]
    data = {"name": course["name"], "teacher_id": 999}
    assert (
        admin_client.put(f"/api/courses/{course['id']}", json=data).status_code
        == 404
    )
    data["teacher_id"] = academy["teachers"][1]["id"]
    data["absence_limit_percent"] = 30
    assert (
        admin_client.put(f"/api/courses/{course['id']}", json=data).json()[
            "absence_limit_percent"
        ]
        == 30
    )
    data["absence_limit_percent"] = 101
    assert (
        admin_client.put(f"/api/courses/{course['id']}", json=data).status_code
        == 422
    )
