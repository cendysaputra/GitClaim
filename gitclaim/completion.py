"""Script completion shell, dibuat dari parser argparse supaya selalu sinkron dengan opsi yang ada."""

from __future__ import annotations

import argparse


def _options(parser: argparse.ArgumentParser) -> list[str]:
    return sorted(opt for action in parser._actions for opt in action.option_strings)


def _subparsers(parser: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser]:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return dict(action.choices)
    return {}


def bash(parser: argparse.ArgumentParser) -> str:
    commands = _subparsers(parser)
    cases = []
    for name, sub in sorted(commands.items()):
        words = _options(sub) + sorted(_subparsers(sub))
        for action in sub._actions:
            if action.choices and not action.option_strings and not isinstance(action, argparse._SubParsersAction):
                words += sorted(map(str, action.choices))
        cases.append(f'        {name}) opts="{" ".join(words)}" ;;')
    return "\n".join([
        "# bash completion untuk gitclaim. Pasang: eval \"$(gitclaim completion bash)\"",
        "_gitclaim() {",
        '    local cur="${COMP_WORDS[COMP_CWORD]}"',
        "    if [ \"$COMP_CWORD\" -eq 1 ]; then",
        f'        COMPREPLY=($(compgen -W "{" ".join(sorted(commands) + _options(parser))}" -- "$cur"))',
        "        return",
        "    fi",
        "    local opts",
        '    case "${COMP_WORDS[1]}" in',
        *cases,
        '        *) opts="" ;;',
        "    esac",
        '    COMPREPLY=($(compgen -W "$opts" -- "$cur"))',
        "}",
        "complete -o default -F _gitclaim gitclaim",
        "",
    ])


def zsh(parser: argparse.ArgumentParser) -> str:
    """zsh memakai script bash lewat bashcompinit."""
    return "autoload -U +X bashcompinit && bashcompinit\n" + bash(parser)
