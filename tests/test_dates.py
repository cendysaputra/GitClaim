import pytest

from gitclaim.dates import parse_since, parse_until


def test_iso_with_offset():
    assert parse_since("2024-01-01T00:00:00+00:00") == 1704067200
    assert parse_since("2024-01-01 07:00+07:00") == 1704067200


def test_unix_timestamp():
    assert parse_since("@1704067200") == 1704067200


def test_naive_date_uses_local_time(monkeypatch):
    import os
    import time

    if not hasattr(time, "tzset"):
        pytest.skip("tzset tidak ada di Windows")
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    try:
        assert parse_since("2024-01-01") == 1704067200
    finally:
        monkeypatch.delenv("TZ")
        time.tzset()
    assert os.environ.get("TZ") is None


def test_garbage_is_rejected():
    with pytest.raises(ValueError, match="tidak dikenali"):
        parse_since("kemarin")


@pytest.mark.parametrize(("value", "ago"), [
    ("12h", 12 * 3600), ("30d", 30 * 86400), ("2W", 14 * 86400), ("0d", 0), ("1y", 365 * 86400),
])
def test_relative_dates(value, ago):
    assert parse_since(value, now=2_000_000_000) == 2_000_000_000 - ago


def test_relative_date_defaults_to_now():
    import time

    assert abs(parse_since("1d") - (time.time() - 86400)) < 5


def test_until_plain_date_covers_whole_day(monkeypatch):
    import time

    if not hasattr(time, "tzset"):
        pytest.skip("tzset tidak ada di Windows")
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    try:
        assert parse_until("2024-01-01") == 1704067200 + 86400 - 1
    finally:
        monkeypatch.delenv("TZ")
        time.tzset()


def test_until_with_time_is_exact():
    assert parse_until("2024-01-01T00:00+00:00") == 1704067200
    assert parse_until("@1704067200") == 1704067200
    assert parse_until("1d", now=2_000_000_000) == 2_000_000_000 - 86400


def test_until_rejects_garbage():
    with pytest.raises(ValueError, match="tidak dikenali"):
        parse_until("besok")
