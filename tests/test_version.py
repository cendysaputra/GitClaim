import pytest

from gitclaim import __version__
from gitclaim.cli import main


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0
    assert capsys.readouterr().out.strip() == f"gitclaim {__version__}"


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
