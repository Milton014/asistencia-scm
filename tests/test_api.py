import csv
import io
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.api import create_app, now
from app.database import connect

ACCOUNT = {
    "name": "Docente de prueba",
    "username": "docente",
    "password": "contraseña-segura-2026",
}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "test.db")) as client:
        assert client.post("/api/auth/setup", json=ACCOUNT).status_code == 201
        yield client


def make_student(client, dni="40123456", first_name="Ana", last_name="Pérez"):
    response = client.post(
        "/api/students",
        json={"dni": dni, "first_name": first_name, "last_name": last_name},
    )
    assert response.status_code == 201, response.text
    return response.json()


def make_course(client, students, name="Programación III"):
    course = client.post("/api/courses", json={"name": name}).json()
    assert (
        client.put(
            f"/api/courses/{course['id']}/enrollments",
            json={"student_ids": [s["id"] for s in students]},
        ).status_code
        == 200
    )
    return course


def make_session(client, course, day="2026-03-10", **kwargs):
    response = client.post(
        "/api/sessions",
        json={
            "course_id": course["id"],
            "date": day,
            "start_time": "08:00",
            "grace_minutes": 15,
            **kwargs,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def mark(client, session, student, **kwargs):
    return client.post(
        f"/api/sessions/{session['id']}/attendance",
        json={"dni": student["dni"], **kwargs},
    )


def test_frontend_health_and_authentication(tmp_path):
    with TestClient(create_app(tmp_path / "auth.db")) as c:
        assert c.get("/").status_code == 200
        assert (
            "script-src 'self'"
            in c.get("/").headers["content-security-policy"]
        )
        assert c.get("/static/app.js").status_code == 200
        assert c.get("/api/health").json()["status"] == "ok"
        assert c.get("/api/students").status_code == 401
        assert c.get("/api/auth/status").json()["setup_required"]
        created = c.post("/api/auth/setup", json=ACCOUNT)
        assert created.status_code == 201
        assert "HttpOnly" in created.headers["set-cookie"]
        assert "SameSite=strict" in created.headers["set-cookie"]
        assert c.post("/api/auth/setup", json=ACCOUNT).status_code == 409
        assert c.get("/api/auth/me").json()["name"] == ACCOUNT["name"]
        c.post("/api/auth/logout")
        assert c.get("/api/students").status_code == 401
        assert (
            c.post(
                "/api/auth/login",
                json={"username": "docente", "password": "incorrecta"},
            ).status_code
            == 401
        )
        assert (
            c.post(
                "/api/auth/login",
                json={"username": "DOCENTE", "password": ACCOUNT["password"]},
            ).status_code
            == 200
        )


def test_cross_site_mutations_rejected(client):
    assert (
        client.post(
            "/api/students",
            json={
                "dni": "40123456",
                "first_name": "Ana",
                "last_name": "Pérez",
            },
            headers={"Origin": "https://evil.example"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/auth/logout", headers={"Sec-Fetch-Site": "cross-site"}
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/auth/logout", headers={"Origin": "http://testserver"}
        ).status_code
        == 200
    )


def test_rate_limit_persists_failed_attempts(client):
    client.post("/api/auth/logout")
    for _ in range(10):
        assert (
            client.post(
                "/api/auth/login",
                json={"username": "docente", "password": "incorrecta"},
            ).status_code
            == 401
        )
    assert (
        client.post(
            "/api/auth/login",
            json={"username": "docente", "password": ACCOUNT["password"]},
        ).status_code
        == 429
    )


@pytest.mark.parametrize(
    "dni",
    ["123", "123456789", "1234ABCD", "１２３４５６７８", "", None, 40123456],
)
def test_invalid_student_dni(client, dni):
    assert (
        client.post(
            "/api/students",
            json={"dni": dni, "first_name": "Ana", "last_name": "Pérez"},
        ).status_code
        == 422
    )


def test_normalization_duplicates_and_update(client):
    student = make_student(client, "40.123.456")
    assert student["dni"] == "40123456"
    assert (
        client.post(
            "/api/students",
            json={
                "dni": "40123456",
                "first_name": "Otro",
                "last_name": "Nombre",
            },
        ).status_code
        == 409
    )
    response = client.put(
        f"/api/students/{student['id']}",
        json={
            "dni": "40123456",
            "first_name": "Ana María",
            "last_name": "Pérez",
            "active": False,
        },
    )
    assert response.json()["active"] == 0
    assert (
        client.get("/api/students?q=40123456").json()[0]["first_name"]
        == "Ana María"
    )


def test_whole_attendance_flow_and_persistence(client):
    students = [make_student(client, str(40123456 + i)) for i in range(4)]
    course = make_course(client, students)
    session = make_session(client, course)
    detail = client.get(f"/api/sessions/{session['id']}").json()
    assert detail["summary"]["pendiente"] == 4
    present = mark(client, session, students[0], arrival_time="08:15")
    assert (
        present.status_code == 201 and present.json()["status"] == "presente"
    )
    late = mark(client, session, students[1], arrival_time="08:16")
    assert late.status_code == 201 and late.json()["status"] == "tarde"
    absent = mark(
        client, session, students[2], status="ausente", arrival_time="08:00"
    )
    assert absent.json()["arrival_time"] is None
    assert (
        mark(client, session, students[0], status="presente").status_code
        == 409
    )
    closed = client.post(f"/api/sessions/{session['id']}/close")
    assert closed.json()["absences_added"] == 1
    assert (
        client.post(f"/api/sessions/{session['id']}/close").status_code == 409
    )
    assert (
        mark(client, session, students[3], status="presente").status_code
        == 409
    )
    final = client.get(f"/api/sessions/{session['id']}").json()
    assert final["summary"] == {
        "total": 4,
        "presente": 1,
        "tarde": 1,
        "ausente": 2,
        "pendiente": 0,
    }
    with TestClient(create_app(client.app.state.database_path)) as restarted:
        restarted.post(
            "/api/auth/login",
            json={"username": "docente", "password": ACCOUNT["password"]},
        )
        assert (
            restarted.get(f"/api/sessions/{session['id']}").json()["summary"]
            == final["summary"]
        )


def test_old_dates_need_explicit_time_for_auto_but_not_manual(client):
    student = make_student(client)
    session = make_session(client, make_course(client, [student]))
    assert mark(client, session, student).status_code == 422
    assert mark(client, session, student, status="tarde").status_code == 201


def test_today_automatic_clock(client):
    student = make_student(client)
    session = make_session(
        client,
        make_course(client, [student]),
        day=now().date().isoformat(),
        start_time="00:00",
        grace_minutes=0,
    )
    result = mark(client, session, student)
    assert result.status_code == 201
    assert result.json()["arrival_time"] is not None
    assert result.json()["status"] in {"presente", "tarde"}


def test_sessions_are_unique_and_require_enrollments(client):
    student = make_student(client)
    course = make_course(client, [])
    payload = {
        "course_id": course["id"],
        "date": "2026-03-10",
        "start_time": "08:00",
    }
    assert client.post("/api/sessions", json=payload).status_code == 422
    client.put(
        f"/api/courses/{course['id']}/enrollments",
        json={"student_ids": [student["id"]]},
    )
    assert client.post("/api/sessions", json=payload).status_code == 201
    assert client.post("/api/sessions", json=payload).status_code == 409
    payload["date"] = (now().date() + timedelta(days=1)).isoformat()
    assert client.post("/api/sessions", json=payload).status_code == 422
    payload["date"] = "2026-02-30"
    assert client.post("/api/sessions", json=payload).status_code == 422


def test_snapshot_enrollments_and_archival(client):
    first, second = make_student(client), make_student(client, "41123456")
    course = make_course(client, [first])
    old = make_session(client, course)
    assert (
        client.put(
            f"/api/courses/{course['id']}/enrollments",
            json={"student_ids": [first["id"], 999]},
        ).status_code
        == 422
    )
    assert client.get("/api/courses").json()[0]["student_ids"] == [first["id"]]
    client.put(
        f"/api/courses/{course['id']}/enrollments",
        json={"student_ids": [first["id"], second["id"]]},
    )
    assert mark(client, old, second, status="presente").status_code == 404
    client.put(
        f"/api/students/{first['id']}",
        json={
            "dni": first["dni"],
            "first_name": "Ana",
            "last_name": "Pérez",
            "active": False,
        },
    )
    new = make_session(client, course, day="2026-03-11")
    assert (
        client.get(f"/api/sessions/{old['id']}").json()["rows"][0][
            "student_id"
        ]
        == first["id"]
    )
    assert (
        client.get(f"/api/sessions/{new['id']}").json()["rows"][0][
            "student_id"
        ]
        == second["id"]
    )
    assert (
        client.get(f"/api/reports/students/{first['id']}").json()["summary"][
            "total"
        ]
        == 1
    )


def test_correction_requires_reason_and_is_audited(client):
    student = make_student(client)
    session = make_session(client, make_course(client, [student]))
    client.post(f"/api/sessions/{session['id']}/close")
    record = client.get(f"/api/sessions/{session['id']}").json()["rows"][0]
    url = f"/api/attendance/{record['id']}"
    assert client.patch(url, json={"status": "presente"}).status_code == 422
    assert (
        client.patch(
            url,
            json={
                "status": "tarde",
                "arrival_time": "08:30",
                "note": "Corrección docente",
            },
        ).status_code
        == 200
    )
    history = client.get(url + "/history").json()
    assert len(history) == 2
    assert history[0]["previous_status"] == "ausente"
    assert history[0]["new_status"] == "tarde"
    assert history[0]["user_name"] == ACCOUNT["name"]


def test_reports_filters_pending_and_csv(client):
    student = make_student(client, first_name="=SUM(A1)", last_name="Pérez")
    course = make_course(client, [student])
    for day, status in [
        (10, "presente"),
        (11, "tarde"),
        (12, "ausente"),
        (13, None),
    ]:
        session = make_session(client, course, day=f"2026-03-{day}")
        if status:
            assert (
                mark(
                    client,
                    session,
                    student,
                    status=status,
                    note="=HYPERLINK(test)",
                ).status_code
                == 201
            )
    url = f"/api/reports/students/{student['id']}"
    data = client.get(url).json()
    assert data["summary"] == {
        "presente": 1,
        "tarde": 1,
        "ausente": 1,
        "pendiente": 1,
        "total": 4,
        "registered": 3,
        "percentage": 66.7,
    }
    assert (
        client.get(url + "?from_date=2026-03-10&to_date=2026-03-11").json()[
            "summary"
        ]["percentage"]
        == 100
    )
    assert (
        client.get(url + "?from_date=2026-03-13").json()["summary"][
            "percentage"
        ]
        is None
    )
    assert client.get(url + "?course_id=999").json()["summary"]["total"] == 0
    assert (
        client.get(
            url + "?from_date=2026-04-01&to_date=2026-03-01"
        ).status_code
        == 422
    )
    downloaded = client.get(url + "/csv?to_date=2026-03-12")
    assert downloaded.status_code == 200
    assert downloaded.content.startswith(b"\xef\xbb\xbf")
    csv_rows = list(
        csv.reader(
            io.StringIO(downloaded.text.lstrip("\ufeff")), delimiter=";"
        )
    )
    assert csv_rows[1][6] == "'=HYPERLINK(test)"
    assert "pendiente" not in downloaded.text


def test_concurrent_marking_is_not_duplicated(client):
    student = make_student(client)
    session = make_session(client, make_course(client, [student]))
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda _: (
                    mark(
                        client, session, student, status="presente"
                    ).status_code
                ),
                range(2),
            )
        )
    assert sorted(results) == [201, 409]
    detail = client.get(f"/api/sessions/{session['id']}").json()
    assert detail["summary"]["presente"] == 1


def test_expired_session_rejected(client):
    with connect(client.app.state.database_path) as db:
        db.execute(
            "UPDATE auth_sessions SET expires_at=?",
            ((now() - timedelta(days=1)).isoformat(),),
        )
    assert client.get("/api/students").status_code == 401


def test_archived_course_cannot_open_session(client):
    student = make_student(client)
    course = make_course(client, [student])
    assert (
        client.put(
            f"/api/courses/{course['id']}",
            json={"name": course["name"], "active": False},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/sessions",
            json={
                "course_id": course["id"],
                "date": "2026-03-10",
                "start_time": "08:00",
            },
        ).status_code
        == 409
    )


def test_missing_records_and_bad_states(client):
    assert client.get("/api/sessions/999").status_code == 404
    assert client.get("/api/reports/students/999").status_code == 404
    assert (
        client.patch(
            "/api/attendance/999", json={"status": "presente"}
        ).status_code
        == 404
    )
    assert (
        client.patch(
            "/api/attendance/999", json={"status": "inventado"}
        ).status_code
        == 422
    )
