import shutil
import subprocess
import sys

import pytest

from gitclaim.cli import build_parser, main

# Di Windows `bash` bisa jadi bash WSL yang tidak melihat file/PATH yang sama; cukup dites di Unix.
NEEDS_BASH = pytest.mark.skipif(sys.platform == "win32" or not shutil.which("bash"), reason="butuh bash Unix")


def test_bash_completion_lists_commands_and_options(capsys):
    assert main(["completion", "bash"]) == 0
    out = capsys.readouterr().out
    assert "complete -o default -F _gitclaim gitclaim" in out
    for cmd in ("scan", "rewrite", "restore", "backup", "completion"):
        assert f"        {cmd}) " in out
    scan_line = next(line for line in out.splitlines() if line.strip().startswith("scan)"))
    assert "--check" in scan_line and "--since" in scan_line
    backup_line = next(line for line in out.splitlines() if line.strip().startswith("backup)"))
    assert "prune" in backup_line and "create" in backup_line
    hook_line = next(line for line in out.splitlines() if line.strip().startswith("hook)"))
    assert "install" in hook_line


@NEEDS_BASH
def test_bash_completion_is_valid_bash():
    from gitclaim.completion import bash

    script = bash(build_parser())
    subprocess.run(["bash", "-n"], input=script, text=True, check=True)


def test_zsh_completion_loads_bashcompinit(capsys):
    assert main(["completion", "zsh"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("autoload -U +X bashcompinit && bashcompinit\n")
    assert "complete -o default -F _gitclaim gitclaim" in out


@NEEDS_BASH
@pytest.mark.parametrize(("words", "expected"), [
    (["gitclaim", "scan", "--only", "cl"], "claude"),
    (["gitclaim", "scan", "--format", "mark"], "markdown"),
    (["gitclaim", "hook", "install", "--mode", "ch"], "check"),
])
def test_bash_completion_fills_option_values(capsys, words, expected):
    main(["completion", "bash"])
    script = capsys.readouterr().out
    cword = len(words) - 1
    probe = f'{script}\nCOMP_WORDS=({" ".join(words)}); COMP_CWORD={cword}; _gitclaim; echo "${{COMPREPLY[@]}}"'
    out = subprocess.run(["bash", "-c", probe], text=True, capture_output=True, check=True).stdout.split()
    assert out == [expected]


def test_every_command_and_option_is_in_the_completion():
    from gitclaim.completion import _options, _subparsers, bash

    parser = build_parser()
    script = bash(parser)
    for name, sub in _subparsers(parser).items():
        line = next(ln for ln in script.splitlines() if ln.strip().startswith(f"{name})"))
        missing = [opt for opt in _options(sub) if opt not in line.split('"')[1].split()]
        assert not missing, (name, missing)
