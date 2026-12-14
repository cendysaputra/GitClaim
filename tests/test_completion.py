import shutil
import subprocess

import pytest

from gitclaim.cli import build_parser, main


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


@pytest.mark.skipif(not shutil.which("bash"), reason="bash tidak ada")
def test_bash_completion_is_valid_bash():
    from gitclaim.completion import bash

    script = bash(build_parser())
    subprocess.run(["bash", "-n"], input=script, text=True, check=True)


def test_zsh_completion_loads_bashcompinit(capsys):
    assert main(["completion", "zsh"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("autoload -U +X bashcompinit && bashcompinit\n")
    assert "complete -o default -F _gitclaim gitclaim" in out


@pytest.mark.skipif(not shutil.which("bash"), reason="bash tidak ada")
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
