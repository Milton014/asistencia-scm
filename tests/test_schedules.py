"""Horarios semanales, permisos y conflictos de agenda."""


def payload(course_id, **changes):
    return {
        "course_id": course_id,
        "weekday": 0,
        "start_time": "08:00",
        "end_time": "10:00",
        **changes,
    }


def test_schedule_crud_and_session_prefill(admin_client, academy):
    course = academy["courses"][0]
    created = admin_client.post(
        "/api/schedules", json=payload(course["id"], grace_minutes=10)
    )
    assert created.status_code == 201
    schedule = created.json()
    assert (
        admin_client.put(
            f"/api/schedules/{schedule['id']}",
            json=payload(course["id"], grace_minutes=7),
        ).status_code
        == 200
    )
    session = admin_client.post(
        "/api/sessions", json={"course_id": course["id"], "date": "2026-03-02"}
    )
    assert session.status_code == 201
    assert session.json()["start_time"] == "08:00"
    assert session.json()["grace_minutes"] == 7
    assert (
        admin_client.get("/api/schedules").json()[0]["course_name"]
        == course["name"]
    )


def test_duplicate_course_day_and_invalid_times(admin_client, academy):
    cid = academy["courses"][0]["id"]
    assert (
        admin_client.post("/api/schedules", json=payload(cid)).status_code
        == 201
    )
    assert (
        admin_client.post("/api/schedules", json=payload(cid)).status_code
        == 409
    )
    assert (
        admin_client.post(
            "/api/schedules", json=payload(cid, weekday=7)
        ).status_code
        == 422
    )
    assert (
        admin_client.post(
            "/api/schedules", json=payload(cid, start_time="11:00")
        ).status_code
        == 422
    )
    assert (
        admin_client.post(
            "/api/schedules",
            json=payload(cid, start_time="08:00:01", end_time="08:00:30"),
        ).status_code
        == 422
    )


def test_same_teacher_cannot_overlap_but_adjacent_classes_are_valid(
    admin_client, academy
):
    teacher = academy["teachers"][0]
    first = academy["courses"][0]
    second = admin_client.post(
        "/api/courses",
        json={"name": "Otro curso", "teacher_id": teacher["id"]},
    ).json()
    admin_client.post("/api/schedules", json=payload(first["id"]))
    assert (
        admin_client.post(
            "/api/schedules",
            json=payload(second["id"], start_time="09:00", end_time="11:00"),
        ).status_code
        == 409
    )
    assert (
        admin_client.post(
            "/api/schedules",
            json=payload(second["id"], start_time="10:00", end_time="12:00"),
        ).status_code
        == 201
    )


def test_different_teachers_can_overlap_and_reassignment_is_checked(
    admin_client, academy
):
    first, second = academy["courses"]
    assert (
        admin_client.post(
            "/api/schedules", json=payload(first["id"])
        ).status_code
        == 201
    )
    assert (
        admin_client.post(
            "/api/schedules", json=payload(second["id"])
        ).status_code
        == 201
    )
    assert (
        admin_client.put(
            f"/api/courses/{second['id']}",
            json={"name": second["name"], "teacher_id": first["teacher_id"]},
        ).status_code
        == 409
    )


def test_archived_schedule_does_not_block_and_teacher_scope(
    admin_client, teacher_client, academy
):
    first, second = academy["courses"]
    admin_client.post(
        "/api/schedules", json=payload(first["id"], active=False)
    )
    admin_client.post("/api/schedules", json=payload(second["id"]))
    rows = teacher_client.get("/api/schedules").json()
    assert len(rows) == 1 and rows[0]["course_id"] == first["id"]
    assert (
        admin_client.post(
            "/api/sessions",
            json={"course_id": first["id"], "date": "2026-03-02"},
        ).status_code
        == 422
    )
