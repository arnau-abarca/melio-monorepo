"""IDs and time (task 1.7)."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from melio.kernel.clock import Clock, FixedClock, SystemClock
from melio.kernel.ids import IdGenerator, Uuid7IdGenerator


def test_ids_are_uuid7_unique_and_sort_by_creation() -> None:
    generator: IdGenerator = Uuid7IdGenerator()
    ids = [generator.new_id() for _ in range(1000)]
    assert {i.version for i in ids} == {7}
    assert len(set(ids)) == 1000
    assert ids == sorted(ids)
    assert [str(i) for i in ids] == sorted(str(i) for i in ids)


def test_system_clock_is_in_utc() -> None:
    clock: Clock = SystemClock()
    before = datetime.now(UTC)
    now = clock.now()
    assert now.tzinfo is UTC
    assert before <= now <= datetime.now(UTC)


def test_fixed_clock_controls_now() -> None:
    start = datetime(2026, 12, 24, 10, 0, tzinfo=UTC)
    clock = FixedClock(start)
    assert clock.now() == clock.now() == start
    clock.advance(timedelta(days=14))
    assert clock.now() == start + timedelta(days=14)


def test_fixed_clock_converts_to_utc() -> None:
    clock = FixedClock(datetime(2026, 12, 24, 10, 0, tzinfo=timezone(timedelta(hours=1))))
    assert clock.now().isoformat() == "2026-12-24T09:00:00+00:00"


def test_fixed_clock_needs_a_time_zone() -> None:
    with pytest.raises(ValueError, match="time zone"):
        FixedClock(datetime(2026, 12, 24, 10, 0))
