import pytest

from uav_sar.environment.dynamic_events import DynamicEvents


@pytest.mark.parametrize(
    ("time_s", "expected"),
    [(1.0, False), (2.0, True), (1000.0, True)],
)
def test_event_without_end(time_s, expected):
    event = {"start": 2.0, "end": None}
    events = DynamicEvents([event])

    assert bool(events.active_at(time_s)) is expected


@pytest.mark.parametrize(
    ("time_s", "expected"),
    [(1.0, False), (2.0, True), (3.9, True), (4.0, False)],
)
def test_event_finite_interval(time_s, expected):
    event = {"start": 2.0, "end": 4.0}
    events = DynamicEvents([event])

    assert bool(events.active_at(time_s)) is expected


def test_missing_end_means_no_expiry():
    events = DynamicEvents([{"start": 2.0}])

    assert events.active_at(1000.0)