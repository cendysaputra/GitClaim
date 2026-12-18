import shutil
import subprocess
import sys

import pytest

from gitclaim import backup
from gitclaim.cli import build_parser, main
from gitclaim.completion import _fish_quote, _options, _subparsers, bash, fish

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
    script = bash(build_parser())
    subprocess.run(["bash", "-n"], input=script, text=True, check=True)


def test_zsh_completion_loads_bashcompinit(capsys):
    assert main(["completion", "zsh"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("autoload -U +X bashcompinit && bashcompinit\n")
    assert "complete -o default -F _gitclaim gitclaim" in out


@NEEDS_BASH
@pytest.mark.parametrize(("words", "expected"), [
    (["gitclaim", "scan", "--only", "cla"], "claude"),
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


@NEEDS_BASH
def test_bash_completion_offers_backup_names(repo, capsys):
    name = backup.create()
    main(["completion", "bash"])
    script = capsys.readouterr().out

    def complete(*words):
        # kata terakhir kosong: kursor baru mulai mengetik argumen berikutnya
        probe = (f'{script}\nCOMP_WORDS=({" ".join(words)} ""); COMP_CWORD={len(words)}; '
                 '_gitclaim; echo "${COMPREPLY[@]}"')
        return subprocess.run(["bash", "-c", probe], text=True, capture_output=True, check=True).stdout.split()

    assert name in complete("gitclaim", "restore")
    assert name in complete("gitclaim", "backup", "drop")
    assert name not in complete("gitclaim", "backup")  # di sini yang dilengkapi nama aksinya
    assert name not in complete("gitclaim", "backup", "prune")


def test_every_command_and_option_is_in_the_completion():
    parser = build_parser()
    script = bash(parser)
    for name, sub in _subparsers(parser).items():
        line = next(ln for ln in script.splitlines() if ln.strip().startswith(f"{name})"))
        missing = [opt for opt in _options(sub) if opt not in line.split('"')[1].split()]
        assert not missing, (name, missing)


def test_fish_completion_covers_commands_options_and_values(capsys):
    assert main(["completion", "fish"]) == 0
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert "complete -c gitclaim -f" in lines
    assert any(ln.startswith("complete -c gitclaim -n __fish_use_subcommand -a scan -d ") for ln in lines)
    scan = [ln for ln in lines if "'__fish_seen_subcommand_from scan'" in ln]
    assert any("-l format -xa 'csv json markdown text'" in ln for ln in scan)
    assert any("-s o -l output -rF" in ln for ln in scan)
    assert any("-l only -xa '" in ln and "claude" in ln for ln in scan)
    assert "complete -c gitclaim -n '__fish_seen_subcommand_from clean-msg' -F" in lines
    assert "complete -c gitclaim -n '__fish_seen_subcommand_from hook' -a 'install show status uninstall'" in lines
    assert any("-l color -xa 'always auto never'" in ln for ln in lines)
    restore = [ln for ln in lines if "-n '__fish_seen_subcommand_from restore' -a '(git for-each-ref" in ln]
    assert len(restore) == 1
    assert any("__fish_seen_subcommand_from show verify drop' -a '(git for-each-ref" in ln for ln in lines)


def test_fish_quotes_are_escaped():
    assert _fish_quote("program's") == "'program\\'s'"
    assert _fish_quote("a\\b") == "'a\\\\b'"


NEEDS_FISH = pytest.mark.skipif(not shutil.which("fish"), reason="butuh fish")


@NEEDS_FISH
def test_fish_completion_is_valid_fish():
    subprocess.run(["fish", "--no-execute"], input=fish(build_parser()), text=True, check=True)


def test_zsh_completion_includes_every_command(capsys):
    main(["completion", "zsh"])
    zsh = capsys.readouterr().out
    main(["completion", "bash"])
    bash = capsys.readouterr().out
    assert zsh.endswith(bash)


@NEEDS_BASH
def test_bash_completion_lists_options_of_backup_actions(capsys):
    main(["completion", "bash"])
    script = capsys.readouterr().out
    probe = f'{script}\nCOMP_WORDS=(gitclaim backup prune --); COMP_CWORD=3; _gitclaim; echo "${{COMPREPLY[@]}}"'
    out = subprocess.run(["bash", "-c", probe], text=True, capture_output=True, check=True).stdout.split()
    assert {"--keep", "--older-than", "--dry-run", "--yes"} <= set(out)


def test_fish_completion_lists_options_of_backup_actions(capsys):
    main(["completion", "fish"])
    lines = capsys.readouterr().out.splitlines()
    when = "'__fish_seen_subcommand_from backup; and __fish_seen_subcommand_from prune'"
    prune = [ln for ln in lines if when in ln]
    assert any("-l keep -r" in ln for ln in prune)
    assert any("-s y -l yes" in ln for ln in prune)
