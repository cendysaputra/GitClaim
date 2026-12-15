"""Bentuk pesan commit yang jarang tapi nyata: spasi aneh, CRLF, trailer di tengah, kutipan."""

from gitclaim.detect import Rules, clean_message

RULES = Rules.load()
CLAUDE = "Co-authored-by: Claude <noreply@anthropic.com>"


def cleaned(msg: str) -> str:
    return clean_message(msg, RULES)[0]


def test_extra_spaces_around_the_trailer():
    assert cleaned("fix: a\n\nCo-authored-by:   Claude   <noreply@anthropic.com>  \n") == "fix: a\n"
    assert cleaned("fix: a\n\n\tCo-authored-by: Claude <noreply@anthropic.com>\n") == "fix: a\n"
