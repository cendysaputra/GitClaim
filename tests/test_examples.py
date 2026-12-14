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
