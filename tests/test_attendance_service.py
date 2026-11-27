"""Pruebas unitarias del cálculo automático de la llegada."""

from datetime import datetime

import pytest
from fastapi import HTTPException

from app.config import ARGENTINA
from app.schemas import Mark
from app.services.attendance import resolve_status

SESSION = {"date": "2026-03-02", "start_time": "08:00", "grace_minutes": 15}
CLOCK = datetime(2026, 3, 2, 9, 0, tzinfo=ARGENTINA)


@pytest.mark.parametrize(
    "arrival,status",
    [("07:59", "presente"), ("08:15", "presente"), ("08:16", "tarde")],
)
def test_arrival_threshold(arrival, status):
    mark = Mark(dni="40123456", arrival_time=arrival)
    assert resolve_status(SESSION, mark, CLOCK) == (status, arrival)


def test_automatic_current_time_and_manual_absence():
    assert resolve_status(SESSION, Mark(dni="40123456"), CLOCK) == (
        "tarde",
        "09:00",
    )
    assert resolve_status(
        SESSION,
        Mark(dni="40123456", status="ausente", arrival_time="08:00"),
        CLOCK,
    ) == ("ausente", None)


def test_past_automatic_arrival_requires_time():
    past = {**SESSION, "date": "2026-03-01"}
    with pytest.raises(HTTPException) as caught:
        resolve_status(past, Mark(dni="40123456"), CLOCK)
    assert caught.value.status_code == 422
