from dataclasses import replace

import pytest

from gitclaim.detect import Meta, PatternError, Rules, clean_message, header_breakers, transform, transform_tag

from .helpers import ME


def test_transform_keeps_human_coauthor():
    rules = Rules.load()
    m = Meta("Budi", "budi@example.com", "Budi", "budi@example.com",
             "x\n\nCo-authored-by: Claude <noreply@anthropic.com>\nCo-authored-by: Ani <ani@example.com>\n")
    ch = transform(m, rules, *ME)
    assert ch.new.message == "x\n\nCo-authored-by: Ani <ani@example.com>\n"


def test_transform_untouched_commit():
    rules = Rules.load()
    m = Meta("Budi", "budi@example.com", "Budi", "budi@example.com", "hello\n")
    assert not transform(m, rules, *ME).changed


def test_bots_only_with_flag():
    m = Meta("dependabot[bot]", "x@users.noreply.github.com", "a", "b", "bump\n")
    assert not transform(m, Rules.load(), *ME).changed
    assert transform(m, Rules.load(include_bots=True), *ME).changed


def test_message_made_only_of_ai_trailer_gets_placeholder():
    msg, reasons = clean_message("Co-authored-by: Claude <noreply@anthropic.com>\n", Rules.load())
    assert msg == "(no message)\n"
    assert reasons


def test_user_spacing_outside_removed_lines_is_kept():
    msg = "a\n\n\n\nb\n\nCo-authored-by: Claude <noreply@anthropic.com>\n"
    assert clean_message(msg, Rules.load())[0] == "a\n\n\n\nb\n"


def test_removed_block_in_the_middle_leaves_one_blank_line():
    msg = ("a\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)\n\n"
           "Co-authored-by: Claude <noreply@anthropic.com>\n\nlast\n")
    assert clean_message(msg, Rules.load())[0] == "a\n\nlast\n"


def test_crlf_messages_are_cleaned():
    msg = "a\r\n\r\nbody\r\n\r\nCo-authored-by: Claude <noreply@anthropic.com>\r\n\r\nx\r\n"
    assert clean_message(msg, Rules.load())[0] == "a\r\n\r\nbody\r\n\r\nx\r\n"


def test_crlf_placeholder_keeps_line_ending():
    msg = "Co-authored-by: Claude <noreply@anthropic.com>\r\n"
    assert clean_message(msg, Rules.load())[0] == "(no message)\r\n"


def test_other_trailers_with_ai_identity_are_removed():
    msg = ("fix\n\nSigned-off-by: Budi <budi@example.com>\n"
           "Signed-off-by: Claude <noreply@anthropic.com>\n"
           "Reviewed-by: Copilot <198982749+Copilot@users.noreply.github.com>\n")
    new, reasons = clean_message(msg, Rules.load())
    assert new == "fix\n\nSigned-off-by: Budi <budi@example.com>\n"
    assert len(reasons) == 2


def test_unknown_trailer_key_is_left_alone():
    msg = "fix\n\nSee-also: Claude <noreply@anthropic.com>\n"
    assert clean_message(msg, Rules.load())[0] == msg


def test_aider_subject_prefix_is_removed():
    new, reasons = clean_message("aider: add retry to fetch\n\nbody\n", Rules.load())
    assert new == "add retry to fetch\n\nbody\n"
    assert [str(r) for r in reasons] == ["prefix subject (aider): aider:"]


def test_prefix_alone_is_not_stripped_to_empty_subject():
    assert clean_message("aider:\n", Rules.load())[0] == "aider:\n"


@pytest.mark.parametrize(("name", "email"), [
    ("Claude", "noreply@anthropic.com"),
    ("claude[bot]", "209825114+claude[bot]@users.noreply.github.com"),
    ("Copilot", "198982749+Copilot@users.noreply.github.com"),
    ("devin-ai-integration[bot]", "158243242+devin-ai-integration[bot]@users.noreply.github.com"),
    ("Cursor Agent", "cursoragent@cursor.com"),
    ("Budi (aider)", "budi@example.com"),
    ("google-labs-jules[bot]", "161369871+google-labs-jules[bot]@users.noreply.github.com"),
    ("lovable-dev[bot]", "lovable-dev[bot]@users.noreply.github.com"),
    ("factory-droid[bot]", "factory-droid[bot]@users.noreply.github.com"),
])
def test_known_ai_identities(name, email):
    assert Rules.load().classify(name, email) == "ai"


@pytest.mark.parametrize(("name", "email"), [
    ("Budi", "budi@example.com"),
    ("Claude Monet", "claude.monet@example.com"),
    ("GitHub", "noreply@github.com"),
])
def test_humans_and_github_are_not_ai(name, email):
    assert Rules.load().classify(name, email) is None


def test_codex_task_link_line_is_removed():
    msg = "feat: x\n\nhttps://chatgpt.com/codex/tasks/task_e_123abc\n"
    assert clean_message(msg, Rules.load())[0] == "feat: x\n"


def test_link_inside_a_sentence_is_kept():
    msg = "feat: x\n\nsee https://chatgpt.com/codex/tasks/task_e_123abc for context\n"
    assert clean_message(msg, Rules.load())[0] == msg


def test_transform_tag_replaces_ai_tagger_and_cleans_message():
    ch = transform_tag("Claude", "noreply@anthropic.com",
                       "v1\n\nCo-authored-by: Claude <noreply@anthropic.com>\n", Rules.load(), *ME)
    assert ch.changed
    assert (ch.new.author_name, ch.new.author_email) == ME
    assert ch.new.message == "v1\n"


def test_transform_tag_human_tagger_untouched():
    assert not transform_tag("Budi", "budi@example.com", "v1\n", Rules.load(), *ME).changed


def test_tools_sections_are_loaded_with_their_name(tmp_path):
    f = tmp_path / "p.toml"
    f.write_text("[tools.robo]\nidentities = ['robo@internal']\nmessage_lines = ['^robo-run: .*$']\n")
    rules = Rules.load([f])
    assert rules.tool_of("Robo", "robo@internal") == "robo"
    assert clean_message("x\n\nrobo-run: 42\n", rules)[0] == "x\n"


def test_tool_sections_can_add_trailer_keys(tmp_path):
    f = tmp_path / "p.toml"
    f.write_text("[tools.robo]\nidentities = ['robo@internal']\ntrailer_keys = ['Paired-With']\n")
    rules = Rules.load([f])
    assert "paired-with" in rules.trailer_keys
    assert "co-authored-by" in rules.trailer_keys  # kunci bawaan tetap ada
    cleaned, _ = clean_message("x\n\nPaired-with: Robo <robo@internal>\nPaired-with: Budi <budi@example.com>\n", rules)
    assert cleaned == "x\n\nPaired-with: Budi <budi@example.com>\n"


def test_tool_names_ignore_case():
    rules = Rules.load().restrict(["Claude", "COPILOT"], None)
    assert rules.tool_names == ["claude", "copilot"]
    assert "claude" not in Rules.load().restrict(None, ["Claude"]).tool_names


def test_restrict_that_leaves_no_tool_is_an_error():
    with pytest.raises(PatternError, match="tidak menyisakan"):
        Rules.load().restrict(["claude"], ["claude"])
    every = Rules.load().tool_names
    with pytest.raises(PatternError, match="tidak menyisakan"):
        Rules.load().restrict(None, every)
    assert Rules.load().restrict(["claude", "copilot"], ["claude"]).tool_names == ["copilot"]


def test_flat_ai_section_still_supported(tmp_path):
    f = tmp_path / "p.toml"
    f.write_text("[ai]\nidentities = ['robo@internal']\n")
    assert Rules.load([f]).tool_of("Robo", "robo@internal") == "lainnya"


@pytest.mark.parametrize(("name", "email", "tool"), [
    ("Claude", "noreply@anthropic.com", "claude"),
    ("Copilot", "198982749+Copilot@users.noreply.github.com", "copilot"),
    ("Cursor Agent", "cursoragent@cursor.com", "cursor"),
    ("Budi (aider)", "budi@example.com", "aider"),
])
def test_builtin_patterns_are_named(name, email, tool):
    assert Rules.load().tool_of(name, email) == tool


def test_reasons_name_the_tool():
    m = Meta("Copilot", "198982749+Copilot@users.noreply.github.com", "Budi", "budi@example.com",
             "x\n\nCo-authored-by: Claude <noreply@anthropic.com>\n\n🤖 Generated with [Claude Code](https://x.y)\n")
    ch = transform(m, Rules.load(), *ME)
    assert [(r.kind, r.tool) for r in ch.reasons] == [
        ("author", "copilot"), ("trailer", "claude"), ("baris", "claude"),
    ]
    assert str(ch.reasons[0]).startswith("author (copilot): Copilot <")


def test_bot_reason_is_labelled_bot():
    m = Meta("dependabot[bot]", "x@users.noreply.github.com", "a", "b", "bump\n")
    ch = transform(m, Rules.load(include_bots=True), *ME)
    assert str(ch.reasons[0]) == "author (bot): dependabot[bot] <x@users.noreply.github.com>"


def test_restrict_only_and_exclude():
    rules = Rules.load()
    only = rules.restrict(only=["claude"])
    assert only.tool_of("Claude", "noreply@anthropic.com") == "claude"
    assert only.tool_of("Copilot", "198982749+Copilot@users.noreply.github.com") is None
    ex = rules.restrict(exclude=["claude"])
    assert ex.tool_of("Claude", "noreply@anthropic.com") is None
    assert ex.tool_of("Copilot", "198982749+Copilot@users.noreply.github.com") == "copilot"


def test_restrict_rejects_unknown_tool():
    with pytest.raises(PatternError, match="Tool tidak dikenal: nope"):
        Rules.load().restrict(only=["nope"])


def test_identities_only_and_messages_only():
    rules = Rules.load()
    meta = Meta("Claude", "noreply@anthropic.com", "Claude", "noreply@anthropic.com",
                "feat: x\n\nCo-authored-by: Claude <noreply@anthropic.com>\n")
    ids = transform(meta, replace(rules, fix_messages=False), "Me", "me@x")
    assert ids.new.author_name == "Me" and "Co-authored-by" in ids.new.message
    msgs = transform(meta, replace(rules, fix_identities=False), "Me", "me@x")
    assert msgs.new.author_name == "Claude" and "Co-authored-by" not in msgs.new.message


def test_amp_trailer_and_thread_line_are_removed():
    msg = ("fix: y\n\nAmp-Thread-ID: https://ampcode.com/threads/T-123\n"
           "Co-authored-by: Amp <amp@ampcode.com>\n")
    new, reasons = clean_message(msg, Rules.load())
    assert new == "fix: y\n"
    assert {r.tool for r in reasons} == {"amp"}


def test_amp_word_in_prose_is_kept():
    msg = "fix: amp up the retries\n\namp-thread pool resized\n"
    assert clean_message(msg, Rules.load())[0] == msg


def test_coderabbit_is_ai_even_without_include_bots():
    rules = Rules.load()
    ident = ("coderabbitai[bot]", "136622811+coderabbitai[bot]@users.noreply.github.com")
    assert rules.classify(*ident) == "ai"
    assert rules.tool_of(*ident) == "coderabbit"


def test_sourcery_suggestions_are_ai():
    rules = Rules.load()
    ident = ("sourcery-ai[bot]", "58596630+sourcery-ai[bot]@users.noreply.github.com")
    assert rules.tool_of(*ident) == "sourcery"
    msg = "fix: z\n\nCo-authored-by: sourcery-ai[bot] <58596630+sourcery-ai[bot]@users.noreply.github.com>\n"
    assert clean_message(msg, rules)[0] == "fix: z\n"


def test_greptile_suggestions_are_ai():
    rules = Rules.load()
    ident = ("greptile-apps[bot]", "12345+greptile-apps[bot]@users.noreply.github.com")
    assert rules.tool_of(*ident) == "greptile"
    msg = "fix: z\n\nCo-authored-by: greptile-apps[bot] <12345+greptile-apps[bot]@users.noreply.github.com>\n"
    assert clean_message(msg, rules)[0] == "fix: z\n"


def test_ellipsis_suggestions_are_ai():
    rules = Rules.load()
    ident = ("ellipsis-dev[bot]", "12345+ellipsis-dev[bot]@users.noreply.github.com")
    assert rules.tool_of(*ident) == "ellipsis"
    msg = "fix: z\n\nCo-authored-by: ellipsis-dev[bot] <12345+ellipsis-dev[bot]@users.noreply.github.com>\n"
    assert clean_message(msg, rules)[0] == "fix: z\n"


def test_qodo_suggestions_are_ai():
    rules = Rules.load()
    ident = ("qodo-merge-pro[bot]", "12345+qodo-merge-pro[bot]@users.noreply.github.com")
    assert rules.tool_of(*ident) == "qodo"
    msg = "fix: z\n\nCo-authored-by: qodo-merge-pro[bot] <12345+qodo-merge-pro[bot]@users.noreply.github.com>\n"
    assert clean_message(msg, rules)[0] == "fix: z\n"


def test_copilot_code_review_suggestions_are_ai():
    ident = ("copilot-pull-request-reviewer[bot]", "12345+copilot-pull-request-reviewer[bot]@users.noreply.github.com")
    assert Rules.load().tool_of(*ident) == "copilot"


@pytest.mark.parametrize(
    "ident",
    [
        ("Greptile Fan", "fan@example.com"),
        ("Ellipsis", "ellipsis@example.com"),
        ("Sourcery Dev", "dev@sourcery.example"),
        ("qodo-merge", "qodo@example.com"),
        ("copilot-pull-request-reviewer-fan", "fan@example.com"),
    ],
)
def test_review_bot_patterns_do_not_catch_humans(ident):
    assert Rules.load().tool_of(*ident) is None


def test_unknown_tool_suggests_the_closest_name():
    with pytest.raises(PatternError, match="claud → claude"):
        Rules.load().restrict(only=["claud"])
    with pytest.raises(PatternError) as e:
        Rules.load().restrict(exclude=["zzz"])
    assert "Mungkin" not in str(e.value)


IDEMPOTENCE_SAMPLES = [
    "feat: x\n\nCo-authored-by: Claude <noreply@anthropic.com>\n",
    "feat: x\n\nbody\n\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)\n\n"
    "Co-authored-by: Claude <noreply@anthropic.com>",
    "aider: fix\n\nCo-authored-by: x (aider) <noreply@aider.chat>\n",
    "a\r\n\r\nb\r\n\r\nCo-authored-by: Claude <noreply@anthropic.com>\r\n",
    "Co-authored-by: Claude <noreply@anthropic.com>",
    "x\n\nAmp-Thread: https://ampcode.com/threads/T-1\nCo-authored-by: Amp <amp@ampcode.com>\n\nmore\n",
    "plain human message\n\n\n\nwith gaps\n",
]


@pytest.mark.parametrize("message", IDEMPOTENCE_SAMPLES)
def test_cleaning_twice_changes_nothing_more(message):
    rules = Rules.load()
    once, _ = clean_message(message, rules)
    twice, reasons = clean_message(once, rules)
    assert twice == once
    assert reasons == []


def test_header_breakers_lists_each_bad_character_once():
    assert header_breakers("Budi Santoso") == []
    assert header_breakers("budi+git@example.com") == []
    assert header_breakers("a<b>c<") == ["<", ">"]
    assert header_breakers("x\r\ny\0") == ["\x00", "\n", "\r"]
