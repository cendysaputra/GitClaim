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
