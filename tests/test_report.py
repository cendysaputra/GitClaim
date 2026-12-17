import csv
import io

import pytest

from gitclaim.detect import Change, Meta, Reason
from gitclaim.gitutil import Commit, TagObj
from gitclaim.report import (
    CSV_FIELDS,
    human_size,
    iso_date,
    markdown_report,
    message_diff,
    subject,
    summarize,
    terminal_safe,
    write_csv,
)


def test_iso_date_is_utc_with_z():
    assert iso_date(0) == "1970-01-01T00:00:00Z"
    assert iso_date(1704067200) == "2024-01-01T00:00:00Z"


@pytest.mark.parametrize(("n", "text"), [
    (0, "0 B"), (512, "512 B"), (1023, "1023 B"), (1024, "1.0 KB"), (1536, "1.5 KB"),
    (34 * 1024, "34 KB"), (1023 * 1024, "1023 KB"), (1024**2, "1.0 MB"), (int(2.1 * 1024**2), "2.1 MB"),
    (3 * 1024**3, "3.0 GB"), (20 * 1024**3, "20 GB"),
])
def test_human_size(n, text):
    assert human_size(n) == text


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
    assert subject("abcdef\nbody", 4) == "abc…"
    assert subject("abc\r\nbody") == "abc"
    assert subject("abcd", 4) == "abcd"
    assert subject("") == ""


def test_summarize_counts_per_tool_and_bot():
    meta = Meta("a", "a@x", "a", "a@x", "m\n")

    def hit(*reasons):
        return (Commit("0" * 40, meta, False), Change(new=meta, reasons=list(reasons)))

    hits = [
        hit(Reason("trailer", "claude", "x")),
        hit(Reason("trailer", "claude", "x"), Reason("baris", "umum", "y")),
        hit(Reason("author", None, "dependabot")),
    ]
    per_tool = summarize(hits, [])
    assert list(per_tool) == ["claude", "bot", "umum"]
    assert per_tool["claude"] == {"item": 2, "trailer": 2}
    assert per_tool["bot"] == {"item": 1, "author": 1}


def test_write_csv_defuses_spreadsheet_formulas():
    out = io.StringIO()
    write_csv([{"kind": "commit", "subject": '=HYPERLINK("http://x","klik")', "name": "-1+2",
                "author": "@budi", "signed": False}], out)
    [row] = list(csv.DictReader(io.StringIO(out.getvalue())))
    assert row["subject"].startswith("'=")
    assert row["name"] == "'-1+2"
    assert row["author"] == "'@budi"
    assert row["signed"] == "False"


def test_terminal_safe_keeps_text_and_replaces_control_characters():
    assert terminal_safe("fix: \x1b[2Jbersih\ttab") == "fix: �[2Jbersih\ttab"
    assert terminal_safe("café ✓ 🤖") == "café ✓ 🤖"


def test_terminal_safe_covers_c1_controls_and_delete():
    assert terminal_safe("a\x9b31mb\x7fc\rd") == "a�31mb�c�d"
    assert terminal_safe("baris 1\nbaris 2") == "baris 1\nbaris 2"


@pytest.mark.parametrize(("name", "shown"), [
    ("v1&<x>", "`v1&<x>`"),
    ("a|b", "`a\\|b`"),
    ("we`ird", "`` we`ird ``"),
])
def test_markdown_tag_names_are_shown_verbatim_in_code(name, shown):
    tag = TagObj(name, "a" * 40, "Claude", "noreply@anthropic.com", "release\n", False, 0)
    change = Change(Meta("Claude", "noreply@anthropic.com", "", "", "release\n"),
                    [Reason("tagger", "claude", "Claude <noreply@anthropic.com>")])
    out = markdown_report([], [], [(tag, change)])
    assert f"| tag {shown} |" in out
