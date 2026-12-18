import builtins
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from gitclaim import backup, doctor, hook
from gitclaim.cli import main
from gitclaim.detect import Rules

from .helpers import sh


def by_name(checks):
    return {c.name: c for c in checks}


def test_healthy_repo(repo):
    checks = by_name(doctor.run(Rules.load()))
    assert all(c.ok for c in checks.values() if c.fatal), [c for c in checks.values() if not c.ok]
    assert checks["identitas"].detail == "Budi <budi@example.com>"
    assert checks["gitclaim"].detail.startswith("versi ")


def test_head_on_a_branch_passes(repo):
    assert by_name(doctor.run(Rules.load()))["HEAD"].detail == "di branch main"


def test_detached_head_on_a_branch_commit_passes(repo):
    sh("git", "checkout", "-q", "--detach", "HEAD~1", cwd=repo)
    head = by_name(doctor.run(Rules.load()))["HEAD"]
    assert head.ok and head.fatal


def test_detached_head_on_a_loose_commit_is_flagged(repo):
    sh("git", "checkout", "-q", "--detach", cwd=repo)
    sh("git", "commit", "-q", "--allow-empty", "-m", "lepas", cwd=repo)
    head = by_name(doctor.run(Rules.load()))["HEAD"]
    assert not head.ok
    assert "git switch -c" in head.detail


def test_ai_identity_and_dirty_tree_are_flagged(repo):
    sh("git", "config", "user.email", "noreply@anthropic.com", cwd=repo)
    (repo / "a.txt").write_text("dirty")
    checks = by_name(doctor.run(Rules.load()))
    assert not checks["identitas"].ok
    assert not checks["working tree"].ok


def test_identity_that_breaks_headers_is_flagged(repo):
    checks = by_name(doctor.run(Rules.load(), "Budi <budi@example.com>", "budi@example.com"))
    assert not checks["identitas"].ok
    assert "merusak header commit" in checks["identitas"].detail


def test_linked_worktree_is_flagged(repo, tmp_path_factory):
    wt = tmp_path_factory.mktemp("wt") / "feature"
    sh("git", "worktree", "add", "-q", "-b", "feature", str(wt), cwd=repo)
    check = by_name(doctor.run(Rules.load()))["worktree"]
    assert not check.ok and "feature" in check.detail


def test_missing_hook_is_only_a_warning(repo):
    check = by_name(doctor.run(Rules.load()))["hook commit-msg"]
    assert not check.ok and not check.fatal


def test_missing_filter_repo_and_identity(repo, monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "git_filter_repo":
            raise ImportError(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    monkeypatch.setattr(doctor, "config", lambda key: "")
    checks = by_name(doctor.run(Rules.load()))
    assert not checks["git-filter-repo"].ok and "pip install" in checks["git-filter-repo"].detail
    assert not checks["identitas"].ok


def test_outside_a_repo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    checks = by_name(doctor.run(Rules.load(), "Me", "me@example.com"))
    assert not checks["repo"].ok


def test_repo_without_commits_is_flagged(empty_repo):
    check = by_name(doctor.run(Rules.load()))["commit"]
    assert not check.ok and "belum punya commit" in check.detail


def test_hook_with_a_deleted_python_is_flagged(repo):
    path = hook.install()
    assert not hook.python_missing()
    path.write_text(path.read_text().replace(Path(sys.executable).as_posix(), "/nonexistent/python"))
    assert hook.python_missing()
    check = by_name(doctor.run(Rules.load()))["hook commit-msg"]
    assert not check.ok and "sudah tidak ada" in check.detail


@pytest.mark.skipif(sys.platform == "win32", reason="Python palsu berupa script sh")
def test_hook_with_a_python_without_gitclaim_is_flagged(repo, tmp_path):
    fake = tmp_path / "python"
    fake.write_text("#!/bin/sh\nexit 1\n")
    fake.chmod(0o755)
    path = hook.install()
    assert not hook.python_lacks_gitclaim()
    path.write_text(path.read_text().replace(Path(sys.executable).as_posix(), fake.as_posix()))
    assert not hook.python_missing() and hook.python_lacks_gitclaim()
    check = by_name(doctor.run(Rules.load()))["hook commit-msg"]
    assert not check.ok and "gitclaim sudah tidak ada" in check.detail


def test_remote_is_reported_but_never_fatal(repo):
    check = by_name(doctor.run(Rules.load()))["remote"]
    assert not check.ok and not check.fatal
    assert "push butuh remote" in check.detail
    sh("git", "remote", "add", "origin", "https://example.com/x.git", cwd=repo)
    sh("git", "remote", "add", "fork", "https://example.com/y.git", cwd=repo)
    check = by_name(doctor.run(Rules.load()))["remote"]
    assert check.ok and check.detail == "fork, origin"


def test_latest_backup_is_verified(repo):
    assert by_name(doctor.run(Rules.load()))["backup"].detail.startswith("belum ada")
    ts = backup.create()
    check = by_name(doctor.run(Rules.load()))["backup"]
    assert check.ok and check.detail == f"1 backup, terbaru {ts} utuh"
    backup.bundle_path(ts).unlink()
    check = by_name(doctor.run(Rules.load()))["backup"]
    assert not check.ok and not check.fatal and "bundle tidak ada" in check.detail


def test_quiet_shows_only_problems(repo, capsys):
    main(["doctor", "--quiet"])
    out = capsys.readouterr().out
    assert "✓" not in out and "Siap untuk rewrite" not in out
    assert "hook" in out  # hook belum dipasang: peringatan tetap tampil
    (repo / "a.txt").write_text("dirty")
    assert main(["doctor", "-q"]) == 1
    out = capsys.readouterr().out
    assert "working tree" in out and "masalah perlu dibereskan" in out


def test_unsigned_history_passes_signature_check(repo):
    check = by_name(doctor.run(Rules.load()))["signature"]
    assert check.ok and not check.fatal
    assert check.detail == "tidak ada commit ber-signature"


def test_signed_commits_are_only_a_warning(repo, monkeypatch):
    monkeypatch.setattr(doctor, "read_commits", lambda refs: [SimpleNamespace(signed=True)] * 2)
    check = by_name(doctor.run(Rules.load()))["signature"]
    assert not check.ok and not check.fatal
    assert check.detail.startswith("2 commit ber-signature")


def test_config_files_are_listed(repo):
    assert by_name(doctor.run(Rules.load()))["config"].detail == "tidak ada file config"
    (repo / ".gitclaim.toml").write_text('since = "30d"\n')
    check = by_name(doctor.run(Rules.load()))["config"]
    assert check.ok and check.detail.endswith(".gitclaim.toml")


def test_broken_config_is_flagged_even_with_no_config(repo, capsys):
    (repo / ".gitclaim.toml").write_text("sinse = 1\n")
    assert main(["--no-config", "doctor"]) == 1
    out = capsys.readouterr().out
    assert "config" in out and "Mungkin maksudnya 'since'" in out


def test_json_lists_every_check_with_its_severity(repo, capsys):
    assert main(["doctor", "--json"]) == 0
    checks = {c["name"]: c for c in json.loads(capsys.readouterr().out)}
    assert {"config", "signature", "backup", "remote"} <= set(checks)
    assert checks["config"]["fatal"] and not checks["signature"]["fatal"]
    assert all(set(c) == {"name", "ok", "detail", "fatal"} for c in checks.values())


def test_json_reports_a_loose_detached_head_as_fatal(repo, capsys):
    sh("git", "checkout", "-q", "--detach", cwd=repo)
    sh("git", "commit", "-q", "--allow-empty", "-m", "lepas", cwd=repo)
    assert main(["doctor", "--json"]) == 1
    head = {c["name"]: c for c in json.loads(capsys.readouterr().out)}["HEAD"]
    assert head["fatal"] and not head["ok"]


@pytest.mark.parametrize(("key", "value"), [
    ("remote.origin.mirror", "true"),
    ("remote.origin.push", "+refs/*:refs/*"),
    ("remote.origin.push", "refs/gitclaim/*:refs/gitclaim/*"),
])
def test_mirror_remote_is_flagged(repo, key, value):
    sh("git", "remote", "add", "origin", "https://example.com/x.git", cwd=repo)
    sh("git", "config", key, value, cwd=repo)
    assert doctor.mirror_remotes() == ["origin"]
    check = by_name(doctor.run(Rules.load()))["push mirror"]
    assert not check.ok and not check.fatal and "origin" in check.detail


def test_normal_push_refspec_is_not_a_mirror(repo):
    sh("git", "remote", "add", "gh.mirror", "https://example.com/x.git", cwd=repo)
    sh("git", "config", "remote.gh.mirror.push", "refs/heads/main:refs/heads/main", cwd=repo)
    sh("git", "config", "remote.gh.mirror.mirror", "false", cwd=repo)
    assert doctor.mirror_remotes() == []
    assert by_name(doctor.run(Rules.load()))["push mirror"].ok


def test_sha1_repo_passes_the_hash_check(repo):
    check = by_name(doctor.run(Rules.load()))["format hash"]
    assert check.ok and check.detail == "SHA-1"


def test_sha256_repo_is_flagged(repo, monkeypatch):
    monkeypatch.setattr(doctor, "object_format", lambda: "sha256")
    check = by_name(doctor.run(Rules.load()))["format hash"]
    assert not check.ok and check.fatal
    assert "SHA-256" in check.detail


def test_head_on_an_orphan_branch_passes_with_a_note(repo):
    sh("git", "checkout", "-q", "--orphan", "kosong", cwd=repo)
    sh("git", "rm", "-rqf", ".", cwd=repo)
    head = by_name(doctor.run(Rules.load()))["HEAD"]
    assert head.ok
    assert head.detail == "di branch kosong yang belum punya commit (branch lain tetap di-rewrite)"
