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
    from gitclaim.report import subject

    assert subject("short\nbody") == "short"
    assert subject("a" * 80, 70) == "a" * 69 + "…"
    assert subject("crlf\r\nbody") == "crlf"


def test_confirm_accepts_common_yes_answers(monkeypatch):
    import sys

    from gitclaim import cli

    class FakeTty(io.StringIO):
        def isatty(self):
            return True

    monkeypatch.setattr(sys, "stdin", FakeTty())
    for answer, expected in [("ya", True), ("Y", True), ("yes", True), ("tidak", False), ("", False)]:
        monkeypatch.setattr("builtins.input", lambda _p, a=answer: a)
        assert cli.confirm("Lanjut?", False) is expected

    def eof(_p):
        raise EOFError

    monkeypatch.setattr("builtins.input", eof)
    assert cli.confirm("Lanjut?", False) is False


def test_short_list():
    from gitclaim.cli import short_list

    assert short_list(["a", "b"]) == "a, b"
    assert short_list([str(i) for i in range(8)]) == "0, 1, 2, 3, 4, dan 3 lainnya"


def test_color_flag_overrides_detection(repo, capsys, monkeypatch):
    from gitclaim import cli

    monkeypatch.setattr(cli, "C", cli.C)
    assert cli.main(["--color", "always", "scan"]) == 0
    assert "\033[" in capsys.readouterr().out
    assert cli.main(["--color", "never", "scan"]) == 0
    assert "\033[" not in capsys.readouterr().out


def test_diff_line_colors_each_kind(monkeypatch):
    from gitclaim import cli

    monkeypatch.setattr(cli, "C", True)
    assert cli.diff_line("-gone") == "\x1b[31m-gone\x1b[0m"
    assert cli.diff_line("+new") == "\x1b[32m+new\x1b[0m"
    assert cli.diff_line(" ctx") == "\x1b[2m ctx\x1b[0m"
    monkeypatch.setattr(cli, "C", False)
    assert cli.diff_line("-gone") == "-gone"
