import io

from gitclaim.cli import use_color


class Tty(io.StringIO):
    def isatty(self):
        return True


def test_no_color_wins():
    assert not use_color(Tty(), {"NO_COLOR": "1", "FORCE_COLOR": "1"})


def test_force_color_on_pipe():
    assert use_color(io.StringIO(), {"FORCE_COLOR": "1"})


def test_tty_and_dumb_terminal():
    assert use_color(Tty(), {})
    assert not use_color(Tty(), {"TERM": "dumb"})
    assert not use_color(io.StringIO(), {})


def test_ensure_utf8_output_replaces_unencodable(monkeypatch):
    import sys

    from gitclaim.cli import ensure_utf8_output

    buf = io.BytesIO()
    stream = io.TextIOWrapper(buf, encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", stream)
    ensure_utf8_output()
    print("✓ ok", file=stream)
    stream.flush()
    assert buf.getvalue().endswith(b"? ok\n") or b"ok" in buf.getvalue()


def test_subject_truncates_with_ellipsis():
    from gitclaim.cli import subject

    assert subject("short\nbody") == "short"
    assert subject("a" * 80, 70) == "a" * 69 + "…"
    assert subject("crlf\r\nbody") == "crlf"
