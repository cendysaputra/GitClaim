"""Script completion shell, dibuat dari parser argparse supaya selalu sinkron dengan opsi yang ada."""

from __future__ import annotations

import argparse
from pathlib import Path


def _options(parser: argparse.ArgumentParser) -> list[str]:
    return sorted(opt for action in parser._actions for opt in action.option_strings)


def _subparsers(parser: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser]:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return dict(action.choices)
    return {}


def _nested(parser: argparse.ArgumentParser) -> dict[tuple[str, str], argparse.ArgumentParser]:
    """Sub-subperintah, mis. ("backup", "prune"), supaya opsinya juga ikut dilengkapi."""
    return {(name, child): grand for name, sub in _subparsers(parser).items()
            for child, grand in _subparsers(sub).items()}


def _option_values(parser: argparse.ArgumentParser, tools: list[str]) -> dict[str, list[str]]:
    """Nilai yang bisa dilengkapi setelah opsi tertentu, mis. --format json."""
    values: dict[str, list[str]] = {"--only": tools, "--exclude": tools}
    for sub in [parser, *_subparsers(parser).values(), *_nested(parser).values()]:
        for action in sub._actions:
            if action.option_strings and action.choices:
                for opt in action.option_strings:
                    values.setdefault(opt, sorted(map(str, action.choices)))
    return values


# Nama backup dibaca dari refs/gitclaim/backup/<nama>/... saat tab ditekan, supaya selalu terbaru.
BACKUP_NAMES_CMD = ("git for-each-ref --format='%(refname:lstrip=3)' refs/gitclaim/backup 2>/dev/null"
                    " | cut -d/ -f1 | sort -u")
BACKUP_ACTIONS = ("show", "verify", "drop")  # `gitclaim backup <aksi> NAMA`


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
    nested = [f'            "{name} {child}") opts="{" ".join(_options(grand))}" ;;'
              for (name, child), grand in sorted(_nested(parser).items())]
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
        '    if [ "$COMP_CWORD" -ge 3 ]; then',
        '        case "${COMP_WORDS[1]} ${COMP_WORDS[2]}" in',
        *nested,
        "        esac",
        "    fi",
        '    if [ "${COMP_WORDS[1]}" = restore ] || { [ "${COMP_WORDS[1]}" = backup ] && [ "$COMP_CWORD" -ge 3 ] '
        f'&& [[ " {" ".join(BACKUP_ACTIONS)} " == *" ${{COMP_WORDS[2]}} "* ]]; }}; then',
        f'        opts="$opts $({BACKUP_NAMES_CMD})"',
        "    fi",
        '    COMPREPLY=($(compgen -W "$opts" -- "$cur"))',
        "}",
        "complete -o default -F _gitclaim gitclaim",
        "",
    ])


def zsh(parser: argparse.ArgumentParser, tools: list[str] | None = None) -> str:
    """zsh memakai script bash lewat bashcompinit."""
    return "autoload -U +X bashcompinit && bashcompinit\n" + bash(parser, tools)


def _fish_quote(text: str) -> str:
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _fish_option(action: argparse.Action, condition: str, values: dict[str, list[str]]) -> str:
    parts = ["complete -c gitclaim", f"-n {_fish_quote(condition)}"]
    parts += [f"-l {opt[2:]}" if opt.startswith("--") else f"-s {opt[1:]}" for opt in action.option_strings]
    words = next((values[o] for o in action.option_strings if o in values), None)
    if words:
        parts.append(f"-xa {_fish_quote(' '.join(words))}")
    elif action.type is Path:
        parts.append("-rF")  # nama file
    elif action.nargs != 0:
        parts.append("-r")
    if action.help and action.help != argparse.SUPPRESS:
        parts.append(f"-d {_fish_quote(action.help.split(' (')[0])}")
    return " ".join(parts)


def fish(parser: argparse.ArgumentParser, tools: list[str] | None = None) -> str:
    """Script completion fish. Pasang: gitclaim completion fish > ~/.config/fish/completions/gitclaim.fish"""
    values = _option_values(parser, tools or [])
    commands = _subparsers(parser)
    sub_action = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    helps = {a.dest: a.help or "" for a in sub_action._choices_actions}
    lines = ["# fish completion untuk gitclaim", "complete -c gitclaim -f"]
    lines += [_fish_option(action, "__fish_use_subcommand", values)
              for action in parser._actions if action.option_strings and action.dest != "help"]
    for name, sub in sorted(commands.items()):
        lines.append(f"complete -c gitclaim -n __fish_use_subcommand -a {name} -d {_fish_quote(helps.get(name, ''))}")
        seen = f"__fish_seen_subcommand_from {name}"
        for action in sub._actions:
            if action.option_strings:
                if action.dest != "help":
                    lines.append(_fish_option(action, seen, values))
            elif action.choices:
                words = _fish_quote(" ".join(sorted(action.choices)))
                lines.append(f"complete -c gitclaim -n {_fish_quote(seen)} -a {words}")
            elif action.type is Path:
                lines.append(f"complete -c gitclaim -n {_fish_quote(seen)} -F")
    for (name, child), grand in sorted(_nested(parser).items()):
        when = f"__fish_seen_subcommand_from {name}; and __fish_seen_subcommand_from {child}"
        lines += [_fish_option(action, when, values)
                  for action in grand._actions if action.option_strings and action.dest != "help"]
    backups = _fish_quote(f"({BACKUP_NAMES_CMD})")
    lines.append(f"complete -c gitclaim -n {_fish_quote('__fish_seen_subcommand_from restore')} -a {backups}")
    actions = " ".join(BACKUP_ACTIONS)
    when = f"__fish_seen_subcommand_from backup; and __fish_seen_subcommand_from {actions}"
    lines.append(f"complete -c gitclaim -n {_fish_quote(when)} -a {backups}")
    return "\n".join(lines) + "\n"
