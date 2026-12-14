import pytest

from gitclaim import hook

from .helpers import commit, log, sh


def test_install_and_uninstall(empty_repo):
    assert hook.status() == "absent"
    path = hook.install()
    assert hook.status() == "installed"
    assert hook.MARKER in path.read_text()
    assert hook.uninstall()
    assert hook.status() == "absent"
    assert not hook.uninstall()


def test_foreign_hook_is_kept_unless_forced(empty_repo):
    path = hook.hooks_dir() / "commit-msg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\necho mine\n")
    with pytest.raises(FileExistsError):
        hook.install()
    hook.install(force=True)
    assert (path.parent / "commit-msg.bak").read_text() == "#!/bin/sh\necho mine\n"
    hook.uninstall()
    assert path.read_text() == "#!/bin/sh\necho mine\n"


def test_core_hooks_path_is_respected(empty_repo):
    sh("git", "config", "core.hooksPath", ".githooks", cwd=empty_repo)
    assert hook.install() == empty_repo / ".githooks" / "commit-msg"


def test_hook_cleans_real_commits(empty_repo):
    hook.install()
    commit(empty_repo, "a.txt", "feat: a\n\nCo-authored-by: Claude <noreply@anthropic.com>")
    assert "anthropic" not in log(empty_repo)


def test_check_mode_rejects_the_commit(empty_repo):
    import subprocess

    hook.install(mode="check")
    (empty_repo / "a.txt").write_text("a")
    sh("git", "add", "a.txt", cwd=empty_repo)
    p = subprocess.run(["git", "commit", "-q", "-m", "feat: a\n\nCo-authored-by: Claude <noreply@anthropic.com>"],
                       cwd=empty_repo, capture_output=True, text=True)
    assert p.returncode != 0
    assert "Co-authored-by" in p.stderr
