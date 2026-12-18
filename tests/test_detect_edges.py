"""Bentuk pesan commit yang jarang tapi nyata: spasi aneh, CRLF, trailer di tengah, kutipan."""

from gitclaim.detect import Rules, clean_message

RULES = Rules.load()
CLAUDE = "Co-authored-by: Claude <noreply@anthropic.com>"


def cleaned(msg: str) -> str:
    return clean_message(msg, RULES)[0]


def test_extra_spaces_around_the_trailer():
    assert cleaned("fix: a\n\nCo-authored-by:   Claude   <noreply@anthropic.com>  \n") == "fix: a\n"
    assert cleaned("fix: a\n\n\tCo-authored-by: Claude <noreply@anthropic.com>\n") == "fix: a\n"


def test_trailer_key_case_does_not_matter():
    for key in ("co-authored-by", "CO-AUTHORED-BY", "Co-Authored-By"):
        assert cleaned(f"fix: a\n\n{key}: Claude <noreply@anthropic.com>\n") == "fix: a\n", key


def test_trailer_in_the_middle_of_the_body():
    assert cleaned(f"fix: a\n\n{CLAUDE}\n\nMore body.\n") == "fix: a\n\nMore body.\n"


def test_missing_final_newline_is_kept_missing():
    assert cleaned(f"fix: a\n\n{CLAUDE}") == "fix: a"


def test_crlf_message_with_attribution_line():
    msg = "fix: a\r\n\r\nbody\r\n\r\n🤖 Generated with [Claude Code](https://claude.com/claude-code)\r\n"
    assert cleaned(msg) == "fix: a\r\n\r\nbody\r\n"


def test_message_that_was_only_attribution():
    assert cleaned(f"{CLAUDE}\n") == "(no message)\n"


def test_quoted_trailer_is_not_a_trailer():
    msg = f"fix: a\n\n> {CLAUDE}\n"
    assert cleaned(msg) == msg


def test_human_trailers_survive_next_to_ai_ones():
    msg = f"fix: a\n\nCo-authored-by: Ani <ani@example.com>\n{CLAUDE}\n"
    assert cleaned(msg) == "fix: a\n\nCo-authored-by: Ani <ani@example.com>\n"
    msg = "fix: a\n\nSigned-off-by: Claude <noreply@anthropic.com>\nSigned-off-by: Ani <ani@example.com>\n"
    assert cleaned(msg) == "fix: a\n\nSigned-off-by: Ani <ani@example.com>\n"


def test_unknown_trailer_key_is_not_removed():
    msg = "fix: a\n\nX-Bot: Claude <noreply@anthropic.com>\n"
    assert cleaned(msg) == msg


def test_prefix_without_subject_is_kept():
    assert cleaned("aider: \n") == "aider: \n"
    assert cleaned(f"aider: fix x\n\n{CLAUDE}\n") == "fix x\n"


def test_user_blank_lines_away_from_the_removal_are_kept():
    assert cleaned(f"fix: a\n\n\n\nbody\n\n\n\n{CLAUDE}\n") == "fix: a\n\n\n\nbody\n"


def test_non_ascii_subject_is_untouched():
    assert cleaned(f"perbaikan: ünïcode ✓\n\n{CLAUDE}\n") == "perbaikan: ünïcode ✓\n"


def test_byte_order_mark_does_not_hide_the_first_line():
    msg = "\ufeff🤖 Generated with [Claude Code](https://claude.com/claude-code)\n\nFix thing\n"
    assert cleaned(msg) == "\ufeffFix thing\n"
    assert cleaned("\ufeffCo-Authored-By: Claude <noreply@anthropic.com>\n") == "\ufeff(no message)\n"


def test_byte_order_mark_is_kept_when_nothing_changes():
    msg = "\ufeffFix thing\n"
    new, reasons = clean_message(msg, RULES)
    assert new == msg and reasons == []


def test_removing_the_first_line_leaves_no_blank_line_before_the_subject():
    msg = "🤖 Generated with [Claude Code](https://claude.com/claude-code)\n\nFix thing\n\nbody\n"
    assert cleaned(msg) == "Fix thing\n\nbody\n"
