"""Satu test per tool AI bawaan: identitas dan baris atribusinya dikenali."""

from gitclaim.detect import Rules, clean_message

RULES = Rules.load()


def test_opencode_is_recognised():
    assert RULES.tool_of('opencode', 'noreply@opencode.ai') == 'opencode'
    msg = 'feat: x\n\nCo-Authored-By: opencode <noreply@opencode.ai>\n'
    assert clean_message(msg, RULES)[0] == 'feat: x\n'
    assert RULES.tool_of('Open Code', 'dev@opencode.example') is None


def test_crush_is_recognised():
    assert RULES.tool_of('Crush', 'crush@charm.land') == 'crush'
    msg = 'fix: y\n\n💘 Generated with Crush\n\nCo-Authored-By: Crush <crush@charm.land>\n'
    assert clean_message(msg, RULES)[0] == 'fix: y\n'


def test_warp_is_recognised():
    assert RULES.tool_of('Warp', 'agent@warp.dev') == 'warp'
    msg = 'docs: z\n\nCo-Authored-By: Warp <agent@warp.dev>\n'
    assert clean_message(msg, RULES)[0] == 'docs: z\n'
    assert RULES.tool_of('Warp Fan', 'fan@example.com') is None


def test_qwen_code_is_recognised():
    assert RULES.tool_of('Qwen-Coder', 'qwen-coder@alibabacloud.com') == 'qwen-code'
    msg = 'feat: q\n\nCo-authored-by: Qwen-Coder <qwen-coder@alibabacloud.com>\n'
    assert clean_message(msg, RULES)[0] == 'feat: q\n'


def test_v0_is_recognised():
    assert RULES.tool_of('v0[bot]', '12345+v0[bot]@users.noreply.github.com') == 'v0'
    assert RULES.tool_of('v0rtex', 'v0rtex@example.com') is None


def test_codegen_is_recognised():
    assert RULES.tool_of('codegen-sh[bot]', '12345+codegen-sh[bot]@users.noreply.github.com') == 'codegen'
    msg = 'fix: c\n\nCo-authored-by: codegen-sh[bot] <12345+codegen-sh[bot]@users.noreply.github.com>\n'
    assert clean_message(msg, RULES)[0] == 'fix: c\n'


def test_windsurf_is_recognised():
    msg = 'feat: w\n\nGenerated with Windsurf\n'
    assert clean_message(msg, RULES)[0] == 'feat: w\n'
