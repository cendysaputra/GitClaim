"""Dokumentasi tidak boleh tertinggal dari kode."""
import argparse
import re
from pathlib import Path

from gitclaim.cli import build_parser
from gitclaim.completion import _subparsers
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
    reference = (Path(__file__).resolve().parents[1] / "docs" / "commands.md").read_text("utf-8")
    missing = []
    shared = reference.split("\n## `", 1)[0]  # opsi global dan kelompok opsi bersama
    for name, sub in _subparsers(build_parser()).items():
        if f"## `{name}`" not in reference:
            missing.append(name)
            continue
        section = shared + reference.split(f"## `{name}`", 1)[1].split("\n## ", 1)[0]
        parsers = [sub, *_subparsers(sub).values()]
        for parser in parsers:
            for action in parser._actions:
                if isinstance(action, argparse._HelpAction | argparse._SubParsersAction):
                    continue
                missing += [f"{name} {opt}" for opt in action.option_strings if f"`{opt}`" not in section]
    assert not missing, f"Tambahkan ke docs/commands.md: {missing}"


def test_command_reference_names_the_right_option_groups():
    reference = (Path(__file__).resolve().parents[1] / "docs" / "commands.md").read_text("utf-8")
    groups = {"--patterns": "(#pola)", "--range": "(#rentang)", "--messages-only": "(#bagian-yang-diubah)",
              "--name": "(#identitas)"}
    wrong = []
    for name, sub in _subparsers(build_parser()).items():
        section = reference.split(f"## `{name}`", 1)[1].split("\n## ", 1)[0]
        opts = {o for a in sub._actions for o in a.option_strings}
        for opt, anchor in groups.items():
            if (opt in opts) != (anchor in section):
                wrong.append(f"{name}: {anchor}")
    assert not wrong, wrong


def test_relative_links_in_docs_point_to_existing_files():
    root = Path(__file__).resolve().parents[1]
    pages = [root / "README.md", root / "CONTRIBUTING.md", root / "SECURITY.md", *sorted((root / "docs").glob("*.md"))]
    broken = []
    for page in pages:
        for target in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", page.read_text("utf-8")):
            if "://" in target or target.startswith("mailto:"):
                continue
            if not (page.parent / target).exists():
                broken.append(f"{page.name} -> {target}")
    assert not broken, broken
