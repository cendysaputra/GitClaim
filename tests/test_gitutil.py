from pathlib import Path

import pytest

from gitclaim import gitutil
from gitclaim.gitutil import GitError, other_worktrees, parse_raw_commit, read_commit, read_commits, read_tags

from .helpers import CLAUDE, commit, sh


def test_read_tags_only_returns_annotated_tags(empty_repo):
    commit(empty_repo, "a.txt", "init")
    sh("git", "tag", "light", cwd=empty_repo)
    sh("git", "tag", "-a", "v1", "-m", "release 1\n\nCo-authored-by: Claude <noreply@anthropic.com>",
       cwd=empty_repo, env={"GIT_COMMITTER_NAME": CLAUDE[0], "GIT_COMMITTER_EMAIL": CLAUDE[1]})
    tags = read_tags()
    assert [t.name for t in tags] == ["v1"]
    assert (tags[0].tagger_name, tags[0].tagger_email) == CLAUDE
    assert "Co-authored-by: Claude" in tags[0].message
    assert not tags[0].signed


def test_read_commits_oldest_first(empty_repo):
    commit(empty_repo, "a.txt", "one")
    commit(empty_repo, "b.txt", "two")
    commits = read_commits(["main"])
    assert [c.meta.message.strip() for c in commits] == ["one", "two"]


def test_parse_raw_commit_detects_signature():
    raw = (b"tree 4b825dc642cb6eb9a060e54bf8d69288fbee4904\n"
           b"author A <a@x> 1700000000 +0000\ncommitter B <b@x> 1700000000 +0700\n"
           b"gpgsig -----BEGIN SSH SIGNATURE-----\n abc\n -----END SSH SIGNATURE-----\n\nmsg\n")
    c = parse_raw_commit("deadbeef", raw)
    assert c.signed
    assert (c.meta.author_name, c.meta.committer_email) == ("A", "b@x")
    assert c.meta.message == "msg\n"


def test_other_worktrees_lists_linked_checkouts(repo, tmp_path_factory):
    assert other_worktrees() == []
    wt = tmp_path_factory.mktemp("wt") / "feature"
    sh("git", "worktree", "add", "-q", "-b", "feature", str(wt), cwd=repo)
    [(path, branch)] = other_worktrees()
    assert Path(path).resolve() == wt.resolve() and branch == "feature"


def test_parse_raw_commit_keeps_committer_timestamp():
    raw = (b"tree 4b825dc642cb6eb9a060e54bf8d69288fbee4904\n"
           b"author A <a@x> 1700000000 +0700\n"
           b"committer C <c@x> 1700000123 +0000\n\nmsg\n")
    assert parse_raw_commit("abc", raw).committed_at == 1700000123


def test_parse_raw_commit_honours_the_encoding_header():
    raw = (b"tree 4b825dc642cb6eb9a060e54bf8d69288fbee4904\n"
           b"author A <a@x> 1700000000 +0700\n"
           b"committer A <a@x> 1700000000 +0700\n"
           b"encoding ISO-8859-1\n\ncaf\xe9\n")
    assert parse_raw_commit("abc", raw).meta.message == "café\n"


def test_unknown_encoding_falls_back_to_utf8():
    raw = (b"tree 4b825dc642cb6eb9a060e54bf8d69288fbee4904\n"
           b"author A <a@x> 1700000000 +0700\n"
           b"committer A <a@x> 1700000000 +0700\n"
           b"encoding x-nope\n\ncaf\xc3\xa9\n")
    assert parse_raw_commit("abc", raw).meta.message == "café\n"


def test_read_tags_reads_many_annotated_tags_at_once(repo):
    for i in range(5):
        sh("git", "tag", "-a", f"t{i}", "-m", f"release {i}", cwd=repo)
    tags = {t.name: t for t in gitutil.read_tags()}
    assert set(tags) == {f"t{i}" for i in range(5)}  # v1 lightweight, tidak dibaca
    assert tags["t3"].message.strip() == "release 3"


def test_cat_batch_of_nothing():
    assert gitutil.cat_batch([]) == []


def test_read_commit_accepts_any_rev(repo):
    head = read_commit("HEAD")
    assert head.sha == sh("git", "rev-parse", "HEAD", cwd=repo)
    assert read_commit("v1").sha == head.sha
    assert read_commit("HEAD~4").meta.message.startswith("init")
    with pytest.raises(GitError, match="bukan commit"):
        read_commit("tidak-ada")


def test_invalid_utf8_message_round_trips():
    raw = (b"tree 4b825dc642cb6eb9a060e54bf8d69288fbee4904\n"
           b"author A <a@x> 1700000000 +0700\n"
           b"committer A <a@x> 1700000000 +0700\n\nbad \xff byte\n")
    msg = parse_raw_commit("abc", raw).meta.message
    assert msg.encode("utf-8", errors="surrogateescape") == b"bad \xff byte\n"


def test_commit_without_a_message():
    raw = (b"tree 4b825dc642cb6eb9a060e54bf8d69288fbee4904\n"
           b"author A <a@x> 1700000000 +0700\n"
           b"committer B <b@x> 1700000001 +0700\n")
    cm = parse_raw_commit("abc", raw)
    assert cm.meta.message == ""
    assert (cm.meta.committer_name, cm.committed_at) == ("B", 1700000001)


def test_cat_batch_reports_a_missing_object(repo):
    head = gitutil.git_text("rev-parse", "HEAD")
    with pytest.raises(gitutil.GitError, match="tidak bisa dibaca"):
        gitutil.cat_batch([head, "0" * 40])


def test_object_format_defaults_to_sha1(empty_repo):
    assert gitutil.object_format() == "sha1"


def test_object_format_reports_sha256(tmp_path, monkeypatch):
    sh("git", "init", "-q", "--object-format=sha256", cwd=tmp_path)
    monkeypatch.chdir(tmp_path)
    assert gitutil.object_format() == "sha256"


def test_commit_refs_skips_tags_of_trees_and_blobs(empty_repo):
    commit(empty_repo, "a.txt", "init")
    sh("git", "tag", "v1", cwd=empty_repo)
    sh("git", "tag", "-a", "nested", "-m", "tag of a tag", "v1", cwd=empty_repo)
    sh("git", "tag", "blob", "HEAD:a.txt", cwd=empty_repo)
    sh("git", "tag", "-a", "tree", "-m", "tag of a tree", "HEAD^{tree}", cwd=empty_repo)
    assert gitutil.commit_refs() == ["refs/heads/main", "refs/tags/nested", "refs/tags/v1"]
    assert gitutil.peels_to_commit(["blob", "tree", "v1", "nope"]) == [False, False, True, False]
    assert gitutil.peels_to_commit([]) == []


def test_read_tags_marks_tags_that_do_not_end_at_a_commit(empty_repo):
    commit(empty_repo, "a.txt", "init")
    sh("git", "tag", "-a", "v1", "-m", "release", cwd=empty_repo)
    sh("git", "tag", "-a", "tree", "-m", "tag of a tree", "HEAD^{tree}", cwd=empty_repo)
    sh("git", "tag", "-a", "deep", "-m", "tag of a tag of a tree", "tree", cwd=empty_repo)
    tags = {t.name: t.on_commit for t in read_tags()}
    assert tags == {"v1": True, "tree": False, "deep": False}


def test_head_is_born(empty_repo):
    assert not gitutil.head_is_born()
    commit(empty_repo, "a.txt", "init")
    assert gitutil.head_is_born()


def test_symbolic_refs(empty_repo):
    commit(empty_repo, "a.txt", "init")
    assert gitutil.symbolic_refs() == set()
    sh("git", "symbolic-ref", "refs/heads/alias", "refs/heads/main", cwd=empty_repo)
    assert gitutil.symbolic_refs() == {"refs/heads/alias"}
