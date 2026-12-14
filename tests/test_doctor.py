from gitclaim import doctor
from gitclaim.detect import Rules

from .helpers import sh


def by_name(checks):
    return {c.name: c for c in checks}


def test_healthy_repo(repo):
    checks = by_name(doctor.run(Rules.load()))
    assert all(c.ok for c in checks.values() if c.fatal), [c for c in checks.values() if not c.ok]
    assert checks["identitas"].detail == "Budi <budi@example.com>"


def test_ai_identity_and_dirty_tree_are_flagged(repo):
    sh("git", "config", "user.email", "noreply@anthropic.com", cwd=repo)
    (repo / "a.txt").write_text("dirty")
    checks = by_name(doctor.run(Rules.load()))
    assert not checks["identitas"].ok
    assert not checks["working tree"].ok


def test_linked_worktree_is_flagged(repo, tmp_path_factory):
    wt = tmp_path_factory.mktemp("wt") / "feature"
    sh("git", "worktree", "add", "-q", "-b", "feature", str(wt), cwd=repo)
    check = by_name(doctor.run(Rules.load()))["worktree"]
    assert not check.ok and "feature" in check.detail


def test_missing_hook_is_only_a_warning(repo):
    check = by_name(doctor.run(Rules.load()))["hook commit-msg"]
    assert not check.ok and not check.fatal
