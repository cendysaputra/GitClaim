from pathlib import Path

from gitclaim.detect import Rules

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "patterns.toml"


def test_example_patterns_load_and_match():
    rules = Rules.load([EXAMPLE])
    assert "internal-bot" in rules.tool_names
    assert rules.classify("Acme Copilot", "x@example.com") == "ai"
    assert "paired-with" in rules.trailer_keys
    assert rules.classify("Release", "release-bot@example.com") is None
    assert Rules.load([EXAMPLE], include_bots=True).classify("Release", "release-bot@example.com") == "bot"
