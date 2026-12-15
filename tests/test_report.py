import csv
import io

from gitclaim.report import CSV_FIELDS, iso_date, message_diff, write_csv


def test_iso_date_is_utc_with_z():
    assert iso_date(0) == "1970-01-01T00:00:00Z"
    assert iso_date(1704067200) == "2024-01-01T00:00:00Z"


def test_message_diff_shows_only_the_changed_lines_with_context():
    old = "feat: x\n\nbody\n\nCo-authored-by: Claude <noreply@anthropic.com>\n"
    new = "feat: x\n\nbody\n"
    diff = message_diff(old, new)
    assert "-Co-authored-by: Claude <noreply@anthropic.com>" in diff
    assert not any(line.startswith(("---", "+++")) for line in diff)
    assert " body" in diff
    assert message_diff(new, new) == []


def test_write_csv_joins_lists_and_fills_missing_columns():
    out = io.StringIO()
    write_csv([{"kind": "tag", "name": "v1", "tools": ["claude", "copilot"], "reasons": []}], out)
    rows = list(csv.DictReader(io.StringIO(out.getvalue())))
    assert list(rows[0]) == CSV_FIELDS
    assert rows[0]["tools"] == "claude | copilot"
    assert rows[0]["sha"] == "" and rows[0]["reasons"] == ""


def test_write_csv_quotes_awkward_subjects():
    out = io.StringIO()
    write_csv([{"kind": "commit", "sha": "a" * 40, "subject": 'fix: "a", b', "tools": ["claude"]}], out)
    [row] = list(csv.DictReader(io.StringIO(out.getvalue())))
    assert row["subject"] == 'fix: "a", b'
    assert '"fix: ""a"", b"' in out.getvalue()


def test_subject_cuts_long_lines_and_drops_cr():
    from gitclaim.report import subject

    assert subject("abcdef\nbody", 4) == "abc…"
    assert subject("abc\r\nbody") == "abc"
    assert subject("abcd", 4) == "abcd"
    assert subject("") == ""
