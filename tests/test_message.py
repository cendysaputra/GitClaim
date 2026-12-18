import io

import pytest

from gitclaim import message

SCISSORS = "# ------------------------ >8 ------------------------\n"


def test_split_scissors_without_a_scissors_line_keeps_everything():
    assert message.split_scissors("feat: x\n\nbody\n") == ("feat: x\n\nbody\n", "")


def test_split_scissors_cuts_at_the_line():
    head, tail = message.split_scissors("feat: x\n" + SCISSORS + "diff --git a b\n")
    assert head == "feat: x\n"
    assert tail.startswith("# ---")


def test_split_scissors_ignores_a_scissors_line_quoted_in_the_body():
    text = "feat: x\n\n> # ------------------------ >8 ------------------------\n"
    assert message.split_scissors(text)[1] == ""


@pytest.mark.parametrize("comment", [";", "!", "%"])
def test_auto_comment_char_matches_any_candidate(comment):
    text = "x\n" + SCISSORS.replace("#", comment, 1)
    assert message.split_scissors(text, "auto")[0] == "x\n"


def test_custom_comment_string_is_escaped():
    line = "// ------------------------ >8 ------------------------\n"
    assert message.split_scissors("x\n" + line, "//")[0] == "x\n"
    assert message.split_scissors("x\n" + SCISSORS, "//")[1] == ""


def test_crlf_scissors_line_is_recognised():
    assert message.split_scissors("x\r\n" + SCISSORS.replace("\n", "\r\n"))[0] == "x\r\n"


def test_non_utf8_bytes_survive_a_round_trip(tmp_path):
    f = tmp_path / "MSG"
    raw = "café\n".encode("latin-1")
    f.write_bytes(raw)
    message.write_file(f, message.read_file(f))
    assert f.read_bytes() == raw


def test_text_streams_without_a_buffer_are_supported(monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("halo\n"))
    assert message.read_stdin() == "halo\n"
    out = io.StringIO()
    monkeypatch.setattr("sys.stdout", out)
    message.write_stdout("dunia\n")
    assert out.getvalue() == "dunia\n"


def test_stdin_bytes_round_trip_through_stdout(monkeypatch):
    raw = "fitur caf\u00e9\n".encode("latin-1")  # bukan UTF-8 yang valid
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(raw)))
    text = message.read_stdin()
    out = io.TextIOWrapper(io.BytesIO(), write_through=True)
    monkeypatch.setattr("sys.stdout", out)
    message.write_stdout(text)
    assert out.buffer.getvalue() == raw
