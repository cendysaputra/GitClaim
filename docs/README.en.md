# GitClaim (English)

[![CI](https://github.com/cendysaputra/GitClaim/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/cendysaputra/GitClaim/actions/workflows/ci.yml)
[![CodeQL](https://github.com/cendysaputra/GitClaim/actions/workflows/codeql.yml/badge.svg?branch=main)](https://github.com/cendysaputra/GitClaim/actions/workflows/codeql.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](../LICENSE)

GitClaim is a command-line tool that removes AI contributor traces (Claude Code,
GitHub Copilot, Devin, Cursor, Aider, Jules, Codex and others) from git history and
moves commit ownership to you.

Your code is **not** changed and no commit is dropped. Only metadata is rewritten:

- AI authors and committers are replaced with your identity (`git config user.name/email`).
- AI trailers (`Co-authored-by:`, `Signed-off-by:`, `Reviewed-by:`, ...) are removed.
  Trailers that belong to humans are kept.
- AI subject prefixes such as `aider: ` are stripped.
- Annotated tags are cleaned too: AI taggers are replaced and AI trailers removed.
- Attribution lines such as `🤖 Generated with [Claude Code]` are removed.
- Non-AI bots (dependabot, github-actions) are skipped unless you pass `--include-bots`.
- Review bots (CodeRabbit, Sourcery, Greptile, Ellipsis, Qodo Merge, Copilot code review) are covered too:
  accepting one of their suggestions on GitHub adds a `Co-authored-by:` trailer for the bot.

## Recognised tools

Names for `--only` / `--exclude`: `aider`, `amazon-q`, `amp`, `augment`, `claude`, `cline`, `codegen`, `coderabbit`, `codex`, `cody`, `copilot`, `crush`, `cursor`, `devin`, `ellipsis`, `factory`, `gemini`, `goose`, `greptile`, `jules`, `junie`, `kilo-code`, `kiro`, `lovable`, `mentat`, `opencode`, `openhands`, `qodo`, `qwen-code`, `roo-code`, `sourcery`, `sweep`, `tabnine`, `trae`, `v0`, `warp`, `windsurf`, plus `umum` for generic attribution lines (`🤖 Generated with ...`, `Generated-by: ...`) that name no specific tool. Names are case-insensitive, and the Claude Code footer counts as `claude`.
`gitclaim patterns --tools` prints the same list.

## Install

```bash
pip install git+https://github.com/cendysaputra/GitClaim
```

Requires Python 3.11+ and git 2.36+.

Since it is a command-line app, [pipx](https://pipx.pypa.io/) keeps its dependencies apart from your system Python:

```bash
pipx install git+https://github.com/cendysaputra/GitClaim
```

## Usage

```bash
gitclaim doctor               # is this repository ready for a rewrite? (-q: problems only)
gitclaim scan                 # report only, read-only
gitclaim show HEAD~3 HEAD~5   # what a rewrite would change in these commits
gitclaim rewrite --dry-run    # show before/after (--json for scripts)
gitclaim rewrite              # automatic backup, then rewrite
gitclaim push                 # force-push (--force-with-lease); shows each ref, then asks first
gitclaim restore              # go back to the latest backup (stops if you committed since; --yes to go anyway)
gitclaim patterns --match "Devin <devin-ai-integration[bot]@users.noreply.github.com>"  # which rule matches?
git log --format="%an <%ae>" | sort -u | gitclaim patterns --match -   # every author at once
```

Restore finds commits made after the backup by reachability, not by date (each rewrite records the tips it produced under `refs/gitclaim/after/`), so a fetched commit with an older date is not lost. Backups are not sent by a normal `git push`, but `git push --mirror` sends them too; `gitclaim doctor` warns about mirror remotes.

Common options:

| Option | Meaning |
| --- | --- |
| `--range main~20..main` | limit the commits (default: all local branches and tags); repeat it for several branches. Afterwards, rewrite mentions AI traces still held by other branches or tags |
| `--since 2026-01-01` | only commits/tags from that date (or an age: `30d`, `2w`, `12h`, `1y`, Indonesian `"2 minggu lalu"`, or `today`/`yesterday`); older history keeps its hashes |
| `--until 2026-06-30` | only commits/tags up to that date; a plain date means the end of that day |
| `--only claude,copilot`, `--exclude devin` | limit the AI tools (see `gitclaim patterns`) |
| `--identities-only` / `--messages-only` | only fix authors, or only clean messages |
| `--name`, `--email` | replacement identity |
| `--patterns file.toml` | extra patterns ([format](patterns.md)) |
| `--include-bots` | also process non-AI bots |
| `--no-tags` | leave annotated tag objects alone |

Global options (before the command name): `--color auto|always|never` (`NO_COLOR` is honoured too) and
`--no-config` to ignore `.gitclaim.toml` and the user config. `GITCLAIM_CONFIG` points at another user config file.
A `color = "never"` line in either config file sets the default colour mode.

The tool's own output, including usage and error messages, is in Indonesian. Every command and option is listed in the [command reference](commands.md) (in Indonesian). Other commands: `scan --summary|--format json|markdown|csv|--output FILE|--check|--quiet`, `backup list [--json]|create|show [--json]|verify [--json]|prune [--dry-run] [--older-than 30d]|drop`,
`restore --dry-run [--json]`, `push --all --tags --dry-run [--json]`, `mailmap [--write|--check|--json]`,
`hook install [--mode clean|check]|uninstall|status [--json]|show`, `clean-msg [--check|--diff] FILE`, `config show [--json]|get KEY|path|init`,
`patterns [--json|--tools] [--match TEXT]`,
`gitclaim completion bash|zsh|fish` (add `eval "$(gitclaim completion bash)"` to `~/.bashrc`;
for fish, write it to `~/.config/fish/completions/gitclaim.fish`; backup names are completed
after `restore` and `backup show|verify|drop`).

CI examples that check every pull/merge request: [GitHub Actions](../examples/github-actions.yml),
[GitLab CI](../examples/gitlab-ci.yml).

## pre-commit

```yaml
- repo: https://github.com/cendysaputra/GitClaim
  rev: main
  hooks:
    - id: gitclaim-clean-msg       # or gitclaim-check-msg to only reject
    - id: gitclaim-scan            # pre-push: reject a push while history still has AI traces
```

`gitclaim-check-msg` rejects such a commit without editing its message. `gitclaim-mailmap-check` replaces `gitclaim-scan` when you keep history as is and map AI identities in `.mailmap`
instead. The pre-push hooks need `pre-commit install --hook-type pre-push`.

## Exit codes

`0` success, `1` findings (`--check`, `doctor`, a broken backup in `backup verify`, a ref the remote would reject in `push --dry-run`) or a cancelled prompt, `2` error, `130` Ctrl+C.

## Good to know

- A rewrite changes the hash of every rewritten commit **and every commit after it**.
  Collaborators have to re-clone or rebase.
- GPG/SSH signatures on rewritten commits are lost; `doctor` warns when the repository has signed commits.
- `git notes` and `git stash` entries are not rewritten and stay on the old commits; `rewrite` warns about them.
  A detached HEAD is moved to the rewritten commit, and back again by `restore`. If HEAD sits on commits that no branch or tag holds,
  `rewrite` refuses until you create a branch (`git switch -c NAME`), since those commits would be neither
  rewritten nor backed up. With `--range` they are out of scope anyway, so the rewrite runs and HEAD stays.
- `rewrite --dry-run` also works on a dirty working tree (or mid-merge, in a shallow clone, with other worktrees)
  and warns about what would block the real rewrite.
- Annotated tags that point to a tree or blob instead of a commit cannot be rewritten by git-filter-repo. `rewrite`
  leaves them out of the plan, names them, and counts them separately at the end (exit code 1).
- Repositories using SHA-256 object ids (`git init --object-format=sha256`) cannot be rewritten yet, because
  git-filter-repo only supports SHA-1. `scan`, `show` and `mailmap` still work; `rewrite` refuses before making a backup.
- GitHub keeps pull request commits under `refs/pull/*`, which you cannot delete yourself.
- Forks and other people's clones still hold the old history.
- Commit text is written by other people, so terminal output replaces control characters and CSV output
  prefixes cells that start with `=`, `+`, `-` or `@` with `'`. JSON and the rewritten history keep the original text.
- Check your project's or employer's policy on disclosing AI use before removing attribution.

More questions are answered in the [FAQ](faq.md) (in Indonesian).

## License

[MIT](../LICENSE) © 2026 Cendy Saputra
