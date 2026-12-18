import argparse

import pytest

from gitclaim import argparse_id
from gitclaim.cli import main


def test_unknown_message_is_left_alone():
    assert argparse_id.translate("pesan yang tidak dikenal") == "pesan yang tidak dikenal"


def test_every_translation_keeps_its_placeholders():
    for en, idn in argparse_id.MESSAGES.items():
        for token in ("%s", "%r", "%(prog)s", "%(message)s", "%(value)r", "%(choices)s", "%(type)s",
                      "%(argument_name)s", "%(option)s", "%(matches)s", "%(filename)s", "%(error)s"):
            assert en.count(token) == idn.count(token), (en, token)


def test_install_translates_argparse_messages():
    argparse_id.install()
    assert argparse._("usage: ") == "pemakaian: "


def test_missing_argument_error_is_in_indonesian(capsys):
    with pytest.raises(SystemExit) as e:
        main(["clean-msg"])
    assert e.value.code == 2
    err = capsys.readouterr().err
    assert err.startswith("pemakaian: gitclaim clean-msg")
    assert "kesalahan: argumen ini wajib diisi: file" in err


def test_invalid_choice_error_is_in_indonesian(capsys):
    with pytest.raises(SystemExit):
        main(["--color", "pelangi", "scan"])
    assert "pilihan tidak dikenal: 'pelangi'" in capsys.readouterr().err


def test_help_headings_are_in_indonesian(capsys):
    with pytest.raises(SystemExit):
        main(["scan", "-h"])
    out = capsys.readouterr().out
    assert "opsi:" in out
    assert "options:" not in out
