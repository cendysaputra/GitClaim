import time

import pytest

from gitclaim import backup
from gitclaim.gitutil import GitError

from .helpers import commit, sh


def test_create_and_delete_backup(empty_repo):
    commit(empty_repo, "a.txt", "init")
    ts = backup.create()
    assert backup.list_backups() == [ts]
    assert backup.bundle_path(ts).exists()
    assert backup.delete(ts) == 1
    assert backup.list_backups() == []
    assert not backup.bundle_path(ts).exists()
    assert sh("git", "for-each-ref", "refs/gitclaim", cwd=empty_repo) == ""


def test_two_backups_in_the_same_second_do_not_collide(empty_repo, monkeypatch):
    commit(empty_repo, "a.txt", "one")
    monkeypatch.setattr(backup.time, "strftime", lambda fmt: "20260101-000000")
    first = backup.create()
    commit(empty_repo, "b.txt", "two")
    second = backup.create()
    assert first != second
    assert backup.list_backups() == [first, second]


def test_prune_keeps_newest(empty_repo, monkeypatch):
    commit(empty_repo, "a.txt", "one")
    stamps = iter(["20260101-000001", "20260101-000002", "20260101-000003"])
    monkeypatch.setattr(backup.time, "strftime", lambda fmt: next(stamps))
    made = [backup.create() for _ in range(3)]
    assert backup.prune(1) == made[:2]
    assert backup.list_backups() == made[2:]
    assert backup.prune(5) == []


def test_backups_are_listed_in_creation_order(repo):
    for ts in ["20261214-103000-10", "20261214-103000", "20261214-103000-2", "20261213-235959"]:
        sh("git", "update-ref", f"{backup.NS}/{ts}/heads/main", "HEAD", cwd=repo)
    assert backup.list_backups() == ["20261213-235959", "20261214-103000", "20261214-103000-2", "20261214-103000-10"]


def test_plan_restore_lists_only_changed_refs(repo):
    ts = backup.create()
    assert backup.plan_restore(ts) == []
    commit(repo, "z.txt", "after backup")
    plan = backup.plan_restore(ts)
    assert [ref for ref, _, _ in plan] == ["refs/heads/main"]
    assert plan[0][1] != plan[0][2]


def test_restore_falls_back_to_the_bundle(repo):
    ts = backup.create()
    head = sh("git", "rev-parse", "HEAD", cwd=repo)
    for ref in backup.saved_refs(ts):
        sh("git", "update-ref", "-d", f"{backup.NS}/{ts}/{ref.removeprefix('refs/')}", cwd=repo)
    commit(repo, "z.txt", "after backup")
    assert backup.list_backups() == [ts]
    assert "refs/heads/main" in backup.restore(ts)
    assert sh("git", "rev-parse", "main", cwd=repo) == head


def test_plan_restore_reads_a_bundle_without_importing_it(repo):
    ts = backup.create()
    for ref in backup.saved_refs(ts):
        sh("git", "update-ref", "-d", f"{backup.NS}/{ts}/{ref.removeprefix('refs/')}", cwd=repo)
    commit(repo, "z.txt", "after backup")
    assert [ref for ref, _, _ in backup.plan_restore(ts)] == ["refs/heads/main"]
    assert sh("git", "for-each-ref", backup.NS, cwd=repo) == ""


def test_restore_is_all_or_nothing(empty_repo):
    commit(empty_repo, "a.txt", "one")
    sh("git", "branch", "dev", cwd=empty_repo)
    ts = backup.create()
    commit(empty_repo, "b.txt", "two")
    sh("git", "branch", "-f", "dev", "HEAD", cwd=empty_repo)
    after = sh("git", "rev-parse", "main", cwd=empty_repo)
    lock = empty_repo / ".git" / "refs" / "heads" / "dev.lock"
    lock.write_text("")
    with pytest.raises(GitError):
        backup.restore(ts)
    lock.unlink()
    assert sh("git", "rev-parse", "main", cwd=empty_repo) == after  # main ikut tidak berubah


def test_verify_accepts_a_fresh_backup(empty_repo):
    commit(empty_repo, "a.txt", "init")
    ts = backup.create()
    assert backup.verify(ts) == []


def test_verify_reports_a_missing_or_broken_bundle(empty_repo):
    commit(empty_repo, "a.txt", "init")
    ts = backup.create()
    bundle = backup.bundle_path(ts)
    bundle.write_bytes(b"bukan bundle")
    assert any("bundle rusak" in p for p in backup.verify(ts))
    bundle.unlink()
    assert backup.verify(ts) == ["bundle tidak ada"]


def test_verify_reports_a_saved_commit_that_was_deleted(empty_repo):
    commit(empty_repo, "a.txt", "init")
    commit(empty_repo, "b.txt", "sementara")
    sha = sh("git", "rev-parse", "HEAD", cwd=empty_repo)
    ts = backup.create()
    sh("git", "reset", "-q", "--hard", "HEAD~1", cwd=empty_repo)
    obj = empty_repo / ".git" / "objects" / sha[:2] / sha[2:]
    obj.chmod(0o644)
    obj.unlink()
    assert f"objek {sha[:12]} untuk refs/heads/main hilang" in backup.verify(ts)


def test_created_at_reads_the_name():
    ts = time.strftime("%Y%m%d-%H%M%S", time.localtime(1_700_000_000))
    assert backup.created_at(ts) == 1_700_000_000
    assert backup.created_at(ts + "-2") == 1_700_000_000
    assert backup.created_at("bukan-nama") is None


def test_prune_older_than_keeps_recent_backups(repo, monkeypatch):
    names = ["20200101-000000", "20200102-000000", time.strftime("%Y%m%d-%H%M%S")]
    monkeypatch.setattr(backup, "list_backups", lambda: names)
    cutoff = int(time.time()) - 86400
    assert backup.prune(0, dry_run=True, before=cutoff) == names[:2]
    assert backup.prune(2, dry_run=True, before=cutoff) == names[:1]
    assert backup.prune(0, dry_run=True, before=0) == []


def test_verify_accepts_annotated_tags(empty_repo):
    commit(empty_repo, "a.txt", "init")
    sh("git", "tag", "-a", "v1", "-m", "rilis v1", cwd=empty_repo)
    ts = backup.create()
    assert backup.verify(ts) == []


def test_verify_reports_an_annotated_tag_whose_commit_is_gone(empty_repo):
    commit(empty_repo, "a.txt", "init")
    commit(empty_repo, "b.txt", "rilis")
    sha = sh("git", "rev-parse", "HEAD", cwd=empty_repo)
    sh("git", "tag", "-a", "v1", "-m", "rilis v1", cwd=empty_repo)
    ts = backup.create()
    sh("git", "tag", "-d", "v1", cwd=empty_repo)
    sh("git", "reset", "-q", "--hard", "HEAD~1", cwd=empty_repo)
    obj = empty_repo / ".git" / "objects" / sha[:2] / sha[2:]
    obj.chmod(0o644)
    obj.unlink()
    assert any("refs/tags/v1" in p for p in backup.verify(ts))


def test_mark_after_follows_the_current_refs(empty_repo):
    commit(empty_repo, "a.txt", "init")
    ts = backup.create()
    head = sh("git", "rev-parse", "HEAD", cwd=empty_repo)
    assert backup.after_refs(ts) == {"refs/heads/main": head}
    sh("git", "branch", "fitur", cwd=empty_repo)
    commit(empty_repo, "b.txt", "feat: b")
    backup.mark_after(ts)
    new = sh("git", "rev-parse", "HEAD", cwd=empty_repo)
    assert backup.after_refs(ts) == {"refs/heads/main": new, "refs/heads/fitur": head}
    sh("git", "branch", "-D", "fitur", cwd=empty_repo)
    backup.mark_after(ts)
    assert backup.after_refs(ts) == {"refs/heads/main": new}


def test_backup_without_an_after_record_falls_back_to_dates(empty_repo):
    """Backup dari versi lama belum punya refs/gitclaim/after; commit bertanggal lama tidak terlihat di sana."""
    commit(empty_repo, "a.txt", "init")
    ts = backup.create()
    sh("git", "update-ref", "-d", f"{backup.AFTER}/{ts}/heads/main", cwd=empty_repo)
    assert backup.after_refs(ts) == {}
    commit(empty_repo, "lama.txt", "feat: lama", date="2020-01-01T00:00:00")
    assert backup.new_work(ts) == []
    later = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() + 120))
    commit(empty_repo, "baru.txt", "feat: baru", date=later)
    assert [subj for _, subj in backup.new_work(ts)] == ["feat: baru"]


def test_delete_also_removes_the_after_record(empty_repo):
    commit(empty_repo, "a.txt", "init")
    keep, drop = backup.create(), backup.create()
    assert backup.delete(drop) == 1
    assert backup.after_refs(drop) == {}
    assert backup.after_refs(keep)  # backup lain tidak tersentuh


def test_verify_reports_a_missing_commit_in_the_after_record(empty_repo):
    commit(empty_repo, "a.txt", "init")
    ts = backup.create()
    commit(empty_repo, "b.txt", "hasil rewrite")
    sha = sh("git", "rev-parse", "HEAD", cwd=empty_repo)
    backup.mark_after(ts)
    sh("git", "reset", "-q", "--hard", "HEAD~1", cwd=empty_repo)
    obj = empty_repo / ".git" / "objects" / sha[:2] / sha[2:]
    obj.chmod(0o644)
    obj.unlink()
    assert f"catatan sesudah backup: objek {sha[:12]} untuk refs/heads/main hilang" in backup.verify(ts)


def test_recover_without_refs_or_bundle_is_an_error(empty_repo):
    commit(empty_repo, "a.txt", "init")
    with pytest.raises(FileNotFoundError):
        backup.recover("20260101-000000")


def test_new_work_for_an_oddly_named_backup_without_record_is_empty(empty_repo):
    commit(empty_repo, "a.txt", "init")
    ts = backup.create()
    sh("git", "update-ref", f"{backup.NS}/catatan-lama/heads/main", f"{backup.NS}/{ts}/heads/main", cwd=empty_repo)
    commit(empty_repo, "b.txt", "baru")
    assert backup.new_work("catatan-lama") == []


def test_verify_accepts_tags_of_trees_and_blobs(empty_repo):
    commit(empty_repo, "a.txt", "init")
    sh("git", "tag", "blob", "HEAD:a.txt", cwd=empty_repo)
    sh("git", "tag", "-a", "tree", "-m", "snapshot", "HEAD^{tree}", cwd=empty_repo)
    ts = backup.create()
    backup.mark_after(ts)
    assert backup.verify(ts) == []


def symref_repo(empty_repo):
    commit(empty_repo, "a.txt", "init")
    sh("git", "symbolic-ref", "refs/heads/alias", "refs/heads/main", cwd=empty_repo)


def test_backup_leaves_symbolic_refs_out(empty_repo):
    symref_repo(empty_repo)
    ts = backup.create()
    assert set(backup.saved_refs(ts)) == {"refs/heads/main"}
    assert backup.extra_refs(ts) == []


def test_restore_keeps_a_symbolic_ref_saved_by_an_older_backup(empty_repo):
    symref_repo(empty_repo)
    old = sh("git", "rev-parse", "HEAD", cwd=empty_repo)
    ts = backup.create()
    sh("git", "update-ref", f"{backup.NS}/{ts}/heads/alias", old, cwd=empty_repo)  # seperti backup versi lama
    commit(empty_repo, "b.txt", "baru")
    assert [ref for ref, _, _ in backup.plan_restore(ts)] == ["refs/heads/main"]
    backup.restore(ts)
    assert sh("git", "rev-parse", "main", cwd=empty_repo) == old
    assert sh("git", "symbolic-ref", "refs/heads/alias", cwd=empty_repo) == "refs/heads/main"
