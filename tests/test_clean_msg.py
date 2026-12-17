"""clean-msg dengan file yang tidak biasa: tidak ada, bukan UTF-8, atau lewat stdin."""

from gitclaim.cli import main


def test_missing_message_file_is_a_clear_error(tmp_path, capsys):
    assert main(["clean-msg", str(tmp_path / "nope.txt")]) == 2
    err = capsys.readouterr().err
    assert "Tidak bisa membaca" in err
    assert "Traceback" not in err


def test_a_folder_is_not_a_message_file(tmp_path, capsys):
    assert main(["clean-msg", "--check", str(tmp_path)]) == 2
    assert "Tidak bisa membaca" in capsys.readouterr().err
