"""clean-msg dengan file yang tidak biasa: tidak ada, bukan UTF-8, atau lewat stdin."""

import subprocess
import sys

import pytest

from gitclaim.cli import main

from .helpers import sh


def test_missing_message_file_is_a_clear_error(tmp_path, capsys):
    assert main(["clean-msg", str(tmp_path / "nope.txt")]) == 2
    err = capsys.readouterr().err
    assert "Tidak bisa membaca" in err
    assert "Traceback" not in err


def test_a_folder_is_not_a_message_file(tmp_path, capsys):
    assert main(["clean-msg", "--check", str(tmp_path)]) == 2
    assert "Tidak bisa membaca" in capsys.readouterr().err


TRAILER = b"Co-Authored-By: Claude <noreply@anthropic.com>\n"


def test_latin1_message_keeps_its_bytes(tmp_path):
    f = tmp_path / "COMMIT_EDITMSG"
    f.write_bytes(b"Perbaiki caf\xe9\n\n" + TRAILER)
    assert main(["clean-msg", str(f)]) == 0
    assert f.read_bytes() == b"Perbaiki caf\xe9\n"


def test_line_endings_are_written_back_unchanged(tmp_path):
    # write_text menerjemahkan \n jadi \r\n di Windows; pesan commit harus kembali persis seperti aslinya.
    f = tmp_path / "COMMIT_EDITMSG"
    f.write_bytes(b"feat: a\n\nbody\n\n" + TRAILER)
    assert main(["clean-msg", str(f)]) == 0
    assert f.read_bytes() == b"feat: a\n\nbody\n"


def test_check_reports_a_latin1_message_without_touching_it(tmp_path, capsys):
    f = tmp_path / "COMMIT_EDITMSG"
    original = b"Caf\xe9\n\n" + TRAILER
    f.write_bytes(original)
    assert main(["clean-msg", "--check", str(f)]) == 1
    assert f.read_bytes() == original
    assert "Claude" in capsys.readouterr().err


def test_stdin_message_that_is_not_utf8_passes_through(repo):
    p = subprocess.run([sys.executable, "-m", "gitclaim", "--no-config", "clean-msg", "-"],
                       input=b"Caf\xe9\n\n" + TRAILER, capture_output=True, check=False)
    assert p.returncode == 0, p.stderr
    assert p.stdout == b"Caf\xe9\n"


DIFF_BELOW = "diff --git a/x b/x\n+Co-authored-by: Claude <noreply@anthropic.com>\n"


@pytest.mark.parametrize(("setting", "char"), [(";", ";"), ("auto", "%")])
def test_scissors_line_with_a_custom_comment_char(empty_repo, setting, char):
    sh("git", "config", "core.commentChar", setting, cwd=empty_repo)
    f = empty_repo / "COMMIT_EDITMSG"
    scissors = f"{char} ------------------------ >8 ------------------------\n"
    f.write_text("feat: x\n\n" + TRAILER.decode() + scissors + DIFF_BELOW)
    assert main(["clean-msg", str(f)]) == 0
    assert f.read_text() == "feat: x\n" + scissors + DIFF_BELOW
