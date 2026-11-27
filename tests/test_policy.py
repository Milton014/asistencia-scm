"""Pruebas unitarias del límite porcentual y los denominadores."""

import pytest

from app.services.policy import absence_policy, attendance_summary


@pytest.mark.parametrize(
    "absences,classes,limit,status",
    [
        (0, 0, 25, "sin_datos"),
        (0, 4, 25, "regular"),
        (1, 5, 25, "alerta"),
        (1, 4, 25, "limite"),
        (1, 3, 25, "superado"),
        (1, 8, 25, "regular"),
        (0, 1, 0, "regular"),
        (1, 1, 0, "superado"),
        (10, 10, 100, "limite"),
        (1, 3, 33, "superado"),
    ],
)
def test_limit_exact_boundaries(absences, classes, limit, status):
    result = absence_policy(absences, classes, limit)
    assert result["status"] == status
    assert result["remaining_absences"] >= 0
    assert result["allowed_absences"] == limit * classes // 100


def test_pending_does_not_lower_attendance():
    result = attendance_summary(
        [
            {"status": "presente"},
            {"status": "tarde"},
            {"status": "ausente"},
            {"status": None},
        ]
    )
    assert result["percentage"] == 66.7
    assert result["registered"] == 3
    assert result["total"] == 4


def test_no_registered_classes_has_no_percentage():
    assert attendance_summary([])["percentage"] is None
    assert attendance_summary([{"status": None}])["percentage"] is None
