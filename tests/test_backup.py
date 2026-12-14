from gitclaim import backup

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
