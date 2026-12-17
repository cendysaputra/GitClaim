import pytest

from gitclaim import __version__
from gitclaim.cli import main


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0
    assert capsys.readouterr().out.strip() == f"gitclaim {__version__}"


def test_builtin_help_texts_are_in_indonesian():
    from gitclaim.cli import build_parser
    from gitclaim.completion import _subparsers

    def parsers(p):
        yield p
        for sub in _subparsers(p).values():
            yield from parsers(sub)

    helps = [a.help for p in parsers(build_parser()) for a in p._actions if a.option_strings]
    assert helps and all(h for h in helps)
    assert not [h for h in helps if "show this help" in h or "show program" in h]


def test_no_command_is_usage_error(capsys):
    with pytest.raises(SystemExit) as e:
        main([])
    assert e.value.code == 2


def test_python_dash_m_entry_point(monkeypatch, capsys):
    import runpy
    import sys

    import pytest

    monkeypatch.setattr(sys, "argv", ["gitclaim", "--version"])
    with pytest.raises(SystemExit) as e:
        runpy.run_module("gitclaim", run_name="__main__")
    assert e.value.code == 0
    assert capsys.readouterr().out.startswith("gitclaim ")
