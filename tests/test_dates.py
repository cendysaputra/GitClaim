import os
import time

import pytest

from gitclaim.dates import ago, parse_since, parse_until


def test_iso_with_offset():
    assert parse_since("2024-01-01T00:00:00+00:00") == 1704067200
    assert parse_since("2024-01-01 07:00+07:00") == 1704067200


def test_unix_timestamp():
    assert parse_since("@1704067200") == 1704067200


def test_naive_date_uses_local_time(monkeypatch):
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
        parse_since("lusa")


@pytest.mark.parametrize(("value", "ago"), [
    ("12h", 12 * 3600), ("30d", 30 * 86400), ("2W", 14 * 86400), ("0d", 0), ("1y", 365 * 86400),
])
def test_relative_dates(value, ago):
    assert parse_since(value, now=2_000_000_000) == 2_000_000_000 - ago


@pytest.mark.parametrize(("value", "ago"), [
    ("12 jam", 12 * 3600), ("3 hari lalu", 3 * 86400), ("2 minggu yang lalu", 14 * 86400),
    ("1 Tahun", 365 * 86400), ("30hari", 30 * 86400),
])
def test_indonesian_relative_dates(value, ago):
    assert parse_since(value, now=2_000_000_000) == 2_000_000_000 - ago


@pytest.mark.parametrize("value", ["2 bulan", "minggu lalu", "3 hari depan", "lalu 3 hari"])
def test_unsupported_indonesian_phrases_are_rejected(value):
    with pytest.raises(ValueError, match="tidak dikenali"):
        parse_since(value)


def test_relative_date_defaults_to_now():
    assert abs(parse_since("1d") - (time.time() - 86400)) < 5


def test_until_plain_date_covers_whole_day(monkeypatch):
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


@pytest.fixture
def utc(monkeypatch):
    if not hasattr(time, "tzset"):
        pytest.skip("tzset tidak ada di Windows")
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    yield
    monkeypatch.delenv("TZ")
    time.tzset()


def test_today_and_yesterday(utc):
    noon = 1704110400  # 2024-01-01 12:00 UTC
    assert parse_since("today", now=noon) == 1704067200
    assert parse_since("hari-ini", now=noon) == 1704067200
    assert parse_since("Yesterday", now=noon) == 1704067200 - 86400
    assert parse_since("kemarin", now=noon) == 1704067200 - 86400
    assert parse_until("today", now=noon) == 1704067200 + 86400 - 1
    assert parse_until("yesterday", now=noon) == 1704067200 - 1


def test_relative_units_ignore_case_and_spaces():
    now = 2_000_000_000
    assert parse_since("2W", now=now) == parse_since("2w", now=now) == now - 14 * 86400
    assert parse_since(" 30 d ", now=now) == now - 30 * 86400
    assert parse_since("0d", now=now) == now


def test_epoch_and_bad_unix_values():
    assert parse_since("@0") == 0
    with pytest.raises(ValueError, match="tidak dikenali"):
        parse_since("@-5")
    with pytest.raises(ValueError, match="tidak dikenali"):
        parse_since("@12abc")


def test_until_day_words_are_trimmed(utc):
    noon = 1704110400
    assert parse_until("  TODAY ", now=noon) == parse_until("today", now=noon)


@pytest.mark.parametrize(("seconds", "text"), [
    (0, "baru saja"), (59, "baru saja"), (60, "1 menit lalu"), (3599, "59 menit lalu"),
    (3600, "1 jam lalu"), (86399, "23 jam lalu"), (86400, "1 hari lalu"), (40 * 86400, "40 hari lalu"),
    (-5, "baru saja"),
])
def test_ago(seconds, text):
    assert ago(seconds) == text
