from pathlib import Path

from gitclaim.detect import Rules

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
EXAMPLE = EXAMPLES / "patterns.toml"


def test_example_patterns_load_and_match():
    rules = Rules.load([EXAMPLE])
    assert "internal-bot" in rules.tool_names
    assert rules.classify("Acme Copilot", "x@example.com") == "ai"
    assert "paired-with" in rules.trailer_keys
    assert rules.classify("Release", "release-bot@example.com") is None
    assert Rules.load([EXAMPLE], include_bots=True).classify("Release", "release-bot@example.com") == "bot"


def test_github_actions_example_uses_real_scan_options():
    from gitclaim.cli import build_parser

    text = (EXAMPLES / "github-actions.yml").read_text("utf-8")
    line = next(ln for ln in text.splitlines() if "gitclaim scan" in ln)
    argv = line.split("gitclaim", 1)[1].rstrip(" \\")
    argv = argv.replace('"origin/${{ github.base_ref }}..HEAD"', "origin/main..HEAD")
    args = build_parser().parse_args(argv.split())
    assert args.check and args.no_tags and args.format == "markdown"


def test_gitlab_ci_example_uses_real_scan_options():
    from gitclaim.cli import build_parser

    text = (EXAMPLES / "gitlab-ci.yml").read_text("utf-8")
    line = next(ln for ln in text.splitlines() if "gitclaim scan" in ln)
    argv = line.split("gitclaim", 1)[1].split("||")[0]
    argv = argv.replace('"origin/$CI_MERGE_REQUEST_TARGET_BRANCH_NAME..HEAD"', "origin/main..HEAD")
    args = build_parser().parse_args(argv.split())
    assert args.check and args.no_tags and args.format == "markdown"
    assert str(args.output) == "gitclaim.md"
    assert "GIT_DEPTH: 0" in text


def test_ci_examples_fetch_full_history_and_do_not_keep_credentials():
    actions = (EXAMPLES / "github-actions.yml").read_text("utf-8")
    assert "fetch-depth: 0" in actions
    assert "persist-credentials: false" in actions
    gitlab = (EXAMPLES / "gitlab-ci.yml").read_text("utf-8")
    assert "expire_in:" in gitlab
