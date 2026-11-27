"""Informes generales e individuales y reglas de faltas acumuladas."""

from conftest import create_day

from app.services.reports import csv_text


def record(client, course, student, day, status, closed=True):
    session = create_day(client, course["id"], day)
    if status is not None:
        assert (
            client.post(
                f"/api/sessions/{session['id']}/attendance",
                json={
                    "dni": student["dni"],
                    "status": status,
                },
            ).status_code
            == 201
        )
    if closed:
        assert (
            client.post(f"/api/sessions/{session['id']}/close").status_code
            == 200
        )
    return session


def test_25_percent_uses_closed_classes_only(admin_client, academy):
    course, student = academy["courses"][0], academy["students"][0]
    for day, status in [
        (2, "ausente"),
        (3, "presente"),
        (4, "tarde"),
        (5, "presente"),
    ]:
        record(admin_client, course, student, f"2026-03-0{day}", status)
    record(
        admin_client, course, student, "2026-03-06", "ausente", closed=False
    )
    record(admin_client, course, student, "2026-03-07", None, closed=False)
    report = admin_client.get(f"/api/reports/students/{student['id']}").json()
    policy = report["courses"][0]["policy"]
    assert policy["absences"] == 1
    assert policy["closed_classes"] == 4
    assert policy["absence_percent"] == 25
    assert policy["status"] == "limite"
    filtered = admin_client.get(
        f"/api/reports/students/{student['id']}?from_date=2026-03-05"
    ).json()
    assert filtered["courses"][0]["policy"] == policy
    assert filtered["summary"]["total"] == 3


def test_global_totals_csv_and_limits_change_with_correction(
    admin_client, academy
):
    course, student = academy["courses"][0], academy["students"][0]
    session = record(admin_client, course, student, "2026-03-02", "ausente")
    data = admin_client.get("/api/reports/overview").json()
    assert data["summary"]["students"] == 2
    assert data["summary"]["over_limit"] == 1
    assert data["summary"]["ausente"] == 1
    assert data["summary"]["percentage"] == 0
    exported = admin_client.get("/api/reports/overview/csv")
    assert exported.status_code == 200
    assert exported.content.startswith(b"\xef\xbb\xbf")
    assert "superado" in exported.text
    attendance = admin_client.get(f"/api/sessions/{session['id']}").json()[
        "rows"
    ][0]
    admin_client.patch(
        f"/api/attendance/{attendance['id']}",
        json={"status": "presente", "note": "Corrección verificada"},
    )
    assert (
        admin_client.get("/api/reports/overview").json()["summary"][
            "over_limit"
        ]
        == 0
    )
    assert (
        admin_client.get("/api/reports/overview").json()["summary"][
            "percentage"
        ]
        == 100
    )


def test_filters_scope_empty_reports_and_invalid_range(
    admin_client, teacher_client, academy
):
    for index in range(2):
        record(
            admin_client,
            academy["courses"][index],
            academy["students"][index],
            "2026-03-02",
            "presente",
        )
    rows = teacher_client.get("/api/reports/overview").json()["rows"]
    assert len(rows) == 1
    assert (
        academy["students"][1]["dni"]
        not in teacher_client.get("/api/reports/overview/csv").text
    )
    foreign = teacher_client.get(
        f"/api/reports/overview?course_id={academy['courses'][1]['id']}"
    ).json()
    assert foreign["rows"] == []
    filtered = admin_client.get(
        "/api/reports/overview?from_date=2026-04-01"
    ).json()
    assert filtered["summary"]["registered"] == 0
    assert filtered["summary"]["percentage"] is None
    assert (
        admin_client.get(
            "/api/reports/overview?from_date=2026-04-01&to_date=2026-03-01"
        ).status_code
        == 422
    )
    assert (
        admin_client.get(
            "/api/reports/overview/csv?from_date=2026-04-01&to_date=2026-03-01"
        ).status_code
        == 422
    )


def test_csv_neutralizes_spreadsheet_formulas():
    exported = csv_text(
        [["=1+1", " +SUM(A1)", "@test", "-10", "\tfoo", "Normal", None]]
    )
    assert "'=1+1" in exported
    assert "' +SUM" in exported
    assert "'@test" in exported
    assert "Normal" in exported
