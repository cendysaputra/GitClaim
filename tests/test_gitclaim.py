import os
import subprocess

import pytest

from gitclaim.cli import main
from gitclaim.detect import Meta, Rules, transform

ME = ("Budi", "budi@example.com")


def sh(*args, cwd, env=None):
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True,
                          env={**os.environ, **(env or {})}).stdout.strip()


def commit(repo, fname, msg, author=None, committer=None):
    (repo / fname).write_text(fname)
    sh("git", "add", fname, cwd=repo)
    env = {}
    if author:
        env.update(GIT_AUTHOR_NAME=author[0], GIT_AUTHOR_EMAIL=author[1])
    if committer:
        env.update(GIT_COMMITTER_NAME=committer[0], GIT_COMMITTER_EMAIL=committer[1])
    sh("git", "commit", "-q", "-m", msg, cwd=repo, env=env)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    sh("git", "init", "-q", "-b", "main", cwd=tmp_path)
    sh("git", "config", "user.name", ME[0], cwd=tmp_path)
    sh("git", "config", "user.email", ME[1], cwd=tmp_path)
    sh("git", "config", "commit.gpgsign", "false", cwd=tmp_path)
    commit(tmp_path, "a.txt", "init")
    commit(tmp_path, "b.txt", "feat: b\n\nbody\n\n"
           "Co-authored-by: Claude <noreply@anthropic.com>\n"
           "Co-authored-by: Ani <ani@example.com>\n"
           "Claude-Session: https://claude.ai/code/session_abc")
    commit(tmp_path, "c.txt", "fix: c",
           author=("Copilot", "198982749+Copilot@users.noreply.github.com"),
           committer=("Copilot", "198982749+Copilot@users.noreply.github.com"))
    commit(tmp_path, "d.txt", "chore(deps): bump",
           author=("dependabot[bot]", "49699333+dependabot[bot]@users.noreply.github.com"))
    commit(tmp_path, "e.txt", "docs: e\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)")
    sh("git", "tag", "v1", cwd=tmp_path)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def log(repo):
    return sh("git", "log", "--format=%an|%ae|%cn|%ce|%B%x00", cwd=repo)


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


def test_scan_readonly(repo, capsys):
    before = sh("git", "rev-parse", "HEAD", cwd=repo)
    assert main(["scan"]) == 0
    out = capsys.readouterr().out
    assert "3 ada jejak AI" in out
    assert sh("git", "rev-parse", "HEAD", cwd=repo) == before


def test_dry_run_changes_nothing(repo):
    before = sh("git", "rev-parse", "HEAD", cwd=repo)
    assert main(["rewrite", "--dry-run"]) == 0
    assert sh("git", "rev-parse", "HEAD", cwd=repo) == before


def test_rewrite_and_restore(repo):
    before = sh("git", "rev-parse", "HEAD", cwd=repo)
    tree_before = sh("git", "rev-parse", "HEAD^{tree}", cwd=repo)
    assert main(["rewrite", "--yes"]) == 0

    out = log(repo)
    assert "anthropic" not in out and "Copilot" not in out and "Claude" not in out
    assert "Co-authored-by: Ani <ani@example.com>" in out
    assert "dependabot[bot]" in out  # bot non-AI tidak disentuh
    assert sh("git", "rev-parse", "HEAD^{tree}", cwd=repo) == tree_before  # isi kode sama
    assert sh("git", "rev-list", "--count", "HEAD", cwd=repo) == "5"  # tidak ada commit hilang
    assert sh("git", "rev-parse", "v1^{commit}", cwd=repo) == sh("git", "rev-parse", "HEAD", cwd=repo)
    assert sh("git", "status", "--porcelain", cwd=repo) == ""

    assert main(["restore"]) == 0
    assert sh("git", "rev-parse", "HEAD", cwd=repo) == before


def test_refuses_ai_identity(repo):
    sh("git", "config", "user.name", "Claude", cwd=repo)
    sh("git", "config", "user.email", "noreply@anthropic.com", cwd=repo)
    with pytest.raises(SystemExit):
        main(["rewrite", "--yes"])


def test_refuses_dirty_tree(repo):
    (repo / "a.txt").write_text("dirty")
    assert main(["rewrite", "--yes"]) == 1
