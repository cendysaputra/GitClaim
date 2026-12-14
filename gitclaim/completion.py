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


def _option_values(parser: argparse.ArgumentParser, tools: list[str]) -> dict[str, list[str]]:
    """Nilai yang bisa dilengkapi setelah opsi tertentu, mis. --format json."""
    values: dict[str, list[str]] = {"--only": tools, "--exclude": tools}
    for sub in [parser, *_subparsers(parser).values()]:
        for action in sub._actions:
            if action.option_strings and action.choices:
                for opt in action.option_strings:
                    values.setdefault(opt, sorted(map(str, action.choices)))
    return values


def bash(parser: argparse.ArgumentParser, tools: list[str] | None = None) -> str:
    commands = _subparsers(parser)
    value_cases = [f'        {opt}) COMPREPLY=($(compgen -W "{" ".join(words)}" -- "$cur")); return ;;'
                   for opt, words in sorted(_option_values(parser, tools or []).items())]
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
        '    local cur="${COMP_WORDS[COMP_CWORD]}" prev="${COMP_WORDS[COMP_CWORD-1]}"',
        '    case "$prev" in',
        *value_cases,
        "    esac",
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


def zsh(parser: argparse.ArgumentParser, tools: list[str] | None = None) -> str:
    """zsh memakai script bash lewat bashcompinit."""
    return "autoload -U +X bashcompinit && bashcompinit\n" + bash(parser, tools)
