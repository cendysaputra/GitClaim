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


def test_english_readme_mentions_every_command():
    english = (Path(__file__).resolve().parents[1] / "docs" / "README.en.md").read_text("utf-8")
    sub = next(a for a in build_parser()._actions if a.dest == "cmd")
    missing = [cmd for cmd in sub.choices if cmd not in english]
    assert not missing, missing


def test_pre_commit_hooks_point_at_real_commands():
    text = (Path(__file__).resolve().parents[1] / ".pre-commit-hooks.yaml").read_text("utf-8")
    hooks = text.split("- id:")[1:]
    assert hooks
    sub = next(a for a in build_parser()._actions if a.dest == "cmd")
    for block in hooks:
        argv = block.split("entry:", 1)[1].splitlines()[0].split()
        assert argv[0] == "gitclaim" and argv[1] in sub.choices
        files = ["MSG"] if "pass_filenames: true" in block else []
        sub.choices[argv[1]].parse_args([*argv[2:], *files])


def test_contributing_maps_every_module():
    root = Path(__file__).resolve().parents[1]
    contributing = (root / "CONTRIBUTING.md").read_text("utf-8")
    modules = [p.name for p in (root / "gitclaim").glob("*.py") if not p.name.startswith("__")]
    missing = [m for m in modules if f"`{m}`" not in contributing and f"`gitclaim/{m}`" not in contributing]
    assert not missing, missing


def test_english_readme_lists_every_builtin_tool():
    english = (Path(__file__).resolve().parents[1] / "docs" / "README.en.md").read_text("utf-8")
    missing = [t for t in Rules.load().tool_names if f"`{t}`" not in english]
    assert not missing, f"Tambahkan ke 'Recognised tools' di docs/README.en.md: {missing}"


def test_readme_mentions_every_pre_commit_hook():
    root = Path(__file__).resolve().parents[1]
    text = (root / ".pre-commit-hooks.yaml").read_text("utf-8")
    ids = [line.split(":", 1)[1].strip() for line in text.splitlines() if line.startswith("- id:")]
    for doc in ("README.md", "docs/README.en.md"):
        readme = (root / doc).read_text("utf-8")
        missing = [i for i in ids if f"`{i}`" not in readme and f"id: {i}" not in readme]
        assert not missing, (doc, missing)


def test_command_reference_lists_every_command_and_option():
    import argparse

    from gitclaim.completion import _subparsers

    reference = (Path(__file__).resolve().parents[1] / "docs" / "commands.md").read_text("utf-8")
    missing = []
    for name, sub in _subparsers(build_parser()).items():
        if f"## `{name}`" not in reference:
            missing.append(name)
        parsers = [sub, *_subparsers(sub).values()]
        for parser in parsers:
            for action in parser._actions:
                if isinstance(action, argparse._HelpAction | argparse._SubParsersAction):
                    continue
                missing += [f"{name} {opt}" for opt in action.option_strings if f"`{opt}`" not in reference]
    assert not missing, f"Tambahkan ke docs/commands.md: {missing}"
