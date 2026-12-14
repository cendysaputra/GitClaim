import pytest

from gitclaim import config

from .helpers import COPILOT, DEPENDABOT, commit, init_repo, sh


@pytest.fixture
def empty_repo(tmp_path, monkeypatch):
    init_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def repo(empty_repo):
    r = empty_repo
    commit(r, "a.txt", "init")
    commit(r, "b.txt", "feat: b\n\nbody\n\n"
           "Co-authored-by: Claude <noreply@anthropic.com>\n"
           "Co-authored-by: Ani <ani@example.com>\n"
           "Claude-Session: https://claude.ai/code/session_abc")
    commit(r, "c.txt", "fix: c", author=COPILOT, committer=COPILOT)
    commit(r, "d.txt", "chore(deps): bump", author=DEPENDABOT)
    commit(r, "e.txt", "docs: e\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)")
    sh("git", "tag", "v1", cwd=r)
    return r


@pytest.fixture
def remote(repo, tmp_path_factory):
    path = tmp_path_factory.mktemp("remote")
    sh("git", "init", "-q", "--bare", str(path), cwd=repo)
    sh("git", "remote", "add", "origin", str(path), cwd=repo)
    sh("git", "push", "-q", "origin", "main", cwd=repo)
    return path


@pytest.fixture(autouse=True)
def isolated_user_config(tmp_path_factory, monkeypatch):
    """Jangan biarkan config milik developer ikut terbaca di test."""
    path = tmp_path_factory.mktemp("userconfig") / "config.toml"
    monkeypatch.setattr(config, "user_config_path", lambda: path)
    return path
