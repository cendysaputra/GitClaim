"""Dokumentasi tidak boleh tertinggal dari kode."""

from pathlib import Path

from gitclaim.cli import build_parser
from gitclaim.config import KEYS
from gitclaim.detect import Rules

README = (Path(__file__).resolve().parents[1] / "README.md").read_text("utf-8")


def test_every_builtin_tool_is_listed_in_the_readme():
    missing = [t for t in Rules.load().tool_names if f"| `{t}` |" not in README]
    assert not missing, f"Tambahkan ke tabel 'Tool yang dikenali' di README: {missing}"


def test_every_config_key_is_documented():
    missing = [k for k in KEYS if f"`{k}`" not in README]
    assert not missing, missing


def test_every_command_is_mentioned():
    sub = next(a for a in build_parser()._actions if a.dest == "cmd")
    missing = [cmd for cmd in sub.choices if f"gitclaim {cmd}" not in README]
    assert not missing, missing
