import builtins
import json
import subprocess

import git_filter_repo as fr
import pytest

from gitclaim import cli, rewrite
from gitclaim.cli import main
from gitclaim.detect import Rules
from gitclaim.gitutil import GitError

from .helpers import commit, init_repo, sh


def test_git_version_parses_platform_suffix(monkeypatch):
    monkeypatch.setattr(rewrite, "git_text", lambda *a: "git version 2.45.1.windows.1")
    assert rewrite.git_version() == (2, 45, 1)


def test_old_git_is_rejected(monkeypatch):
    monkeypatch.setattr(rewrite, "git_text", lambda *a: "git version 2.20.1")
    with pytest.raises(GitError, match="terlalu lama"):
        rewrite.ensure_available()


def test_missing_filter_repo_is_reported(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "git_filter_repo":
            raise ImportError(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(GitError, match="pip install git-filter-repo"):
        rewrite.ensure_available()


def test_restore_remotes_puts_back_a_dropped_origin(empty_repo):
    sh("git", "remote", "add", "origin", "https://example.com/a.git", cwd=empty_repo)
    sh("git", "remote", "add", "fork", "https://example.com/b.git", cwd=empty_repo)
    before = rewrite._remote_config()
    sh("git", "remote", "remove", "origin", cwd=empty_repo)
    assert rewrite._restore_remotes(before) == ["origin"]
    assert sh("git", "remote", "get-url", "origin", cwd=empty_repo) == "https://example.com/a.git"
    assert sh("git", "config", "--get", "remote.origin.fetch", cwd=empty_repo) == "+refs/heads/*:refs/remotes/origin/*"


def test_restore_remotes_handles_names_with_dots(empty_repo):
    sh("git", "remote", "add", "gh", "https://example.com/a.git", cwd=empty_repo)
    sh("git", "remote", "add", "gh.mirror", "https://example.com/b.git", cwd=empty_repo)
    before = rewrite._remote_config()
    sh("git", "remote", "remove", "gh.mirror", cwd=empty_repo)
    assert rewrite._restore_remotes(before) == ["gh.mirror"]
    assert sh("git", "remote", "get-url", "gh.mirror", cwd=empty_repo) == "https://example.com/b.git"
    assert rewrite._remote_name("remote.gh.mirror.fetch") == "gh.mirror"


def test_latin1_commit_is_cleaned_and_reencoded(empty_repo):
    r = empty_repo
    sh("git", "config", "i18n.commitEncoding", "ISO-8859-1", cwd=r)
    (r / "a.txt").write_text("a")
    sh("git", "add", "a.txt", cwd=r)
    (r / "MSG").write_bytes(b"caf\xe9\n\nCo-authored-by: Claude <noreply@anthropic.com>\n")
    sh("git", "commit", "-q", "-F", "MSG", cwd=r)
    (r / "MSG").unlink()
    assert main(["rewrite", "--yes"]) == 0
    raw = subprocess.run(["git", "cat-file", "commit", "HEAD"], cwd=r, capture_output=True).stdout
    assert raw.endswith("café\n".encode())
    assert b"anthropic" not in raw


def test_missing_filter_repo_stops_before_the_confirmation(repo, monkeypatch, capsys):
    def missing():
        raise GitError("Modul git-filter-repo tidak ditemukan. Install: pip install git-filter-repo")

    asked = []
    monkeypatch.setattr(rewrite, "ensure_available", missing)
    monkeypatch.setattr(cli, "confirm", lambda *a: asked.append(a) or True)
    assert cli.main(["rewrite"]) == 2
    assert asked == []
    assert "pip install git-filter-repo" in capsys.readouterr().err


def test_detached_head_follows_its_rewritten_commit(repo, capsys):
    sh("git", "checkout", "-q", "--detach", "HEAD~3", cwd=repo)  # commit dengan trailer Claude
    assert cli.main(["rewrite", "--yes"]) == 0
    assert "HEAD (detached) dipindah" in capsys.readouterr().out
    assert "anthropic" not in sh("git", "log", "-1", "--format=%B", "HEAD", cwd=repo)
    assert sh("git", "status", "--porcelain", cwd=repo) == ""


def test_restore_moves_detached_head_back(repo, capsys):
    sh("git", "checkout", "-q", "--detach", "HEAD~3", cwd=repo)
    before = sh("git", "rev-parse", "HEAD", cwd=repo)
    assert cli.main(["rewrite", "--yes"]) == 0
    assert sh("git", "rev-parse", "HEAD", cwd=repo) != before
    capsys.readouterr()
    assert cli.main(["restore", "--yes"]) == 0
    assert "HEAD (detached) dikembalikan" in capsys.readouterr().out
    assert sh("git", "rev-parse", "HEAD", cwd=repo) == before
    assert sh("git", "status", "--porcelain", cwd=repo) == ""


def test_restore_dry_run_reports_where_detached_head_goes(repo, capsys):
    sh("git", "checkout", "-q", "--detach", "HEAD~3", cwd=repo)
    before = sh("git", "rev-parse", "HEAD", cwd=repo)
    assert cli.main(["rewrite", "--yes"]) == 0
    capsys.readouterr()
    assert cli.main(["restore", "--dry-run"]) == 0
    assert f"HEAD (detached) akan dikembalikan ke commit sebelum rewrite: {before[:10]}" in capsys.readouterr().out
    assert cli.main(["restore", "--dry-run", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["detached_head"] == before
    assert sh("git", "rev-parse", "HEAD", cwd=repo) != before  # dry-run tidak memindahkan apa pun


def test_restore_dry_run_json_on_a_branch_has_no_detached_head(repo, capsys):
    assert cli.main(["rewrite", "--yes"]) == 0
    capsys.readouterr()
    assert cli.main(["restore", "--dry-run", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["detached_head"] is None


def test_original_of_unknown_commit_is_none(repo):
    assert rewrite.original_of(str(repo), sh("git", "rev-parse", "HEAD", cwd=repo)) is None


def test_detached_head_on_unreferenced_commits_is_refused(repo, capsys):
    sh("git", "checkout", "-q", "--detach", cwd=repo)
    (repo / "lepas.txt").write_text("x")
    sh("git", "add", "lepas.txt", cwd=repo)
    sh("git", "commit", "-q", "-m", "lepas\n\nCo-Authored-By: Claude <noreply@anthropic.com>", cwd=repo)
    head = sh("git", "rev-parse", "HEAD", cwd=repo)
    assert cli.main(["rewrite", "--yes"]) == cli.EXIT_ERROR
    assert "git switch -c" in capsys.readouterr().err
    assert sh("git", "rev-parse", "HEAD", cwd=repo) == head
    assert cli.main(["rewrite", "--dry-run"]) == 0
    assert "tidak ada di branch atau tag" in capsys.readouterr().out


def test_loose_detached_head_does_not_block_a_range_rewrite(repo, capsys):
    sh("git", "checkout", "-q", "--detach", cwd=repo)
    sh("git", "commit", "-q", "--allow-empty", "-m", "lepas", cwd=repo)
    head = sh("git", "rev-parse", "HEAD", cwd=repo)
    assert cli.main(["rewrite", "--yes", "--range", "main"]) == 0
    assert sh("git", "rev-parse", "HEAD", cwd=repo) == head
    assert "anthropic" not in sh("git", "log", "--format=%B", "main", cwd=repo)


def test_commit_map_is_empty_before_any_rewrite(repo):
    assert rewrite.commit_map(str(repo)) == {}
    assert rewrite.move_detached_head(str(repo), sh("git", "rev-parse", "HEAD", cwd=repo)) is None


def test_plan_warns_about_notes_and_stash(repo, capsys):
    sh("git", "notes", "add", "-m", "catatan", "HEAD", cwd=repo)
    (repo / "a.txt").write_text("diubah")
    sh("git", "stash", "-q", cwd=repo)
    assert cli.main(["rewrite", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "git notes" in out
    assert "1 entri stash" in out


def test_plan_without_notes_or_stash_has_no_such_warning(repo, capsys):
    assert cli.main(["rewrite", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "notes" not in out and "stash" not in out


def test_filter_repo_timing_line_is_not_shown(repo, capsys):
    assert cli.main(["rewrite", "--yes"]) == 0
    out = capsys.readouterr().out
    assert "Completely finished" not in out
    assert "di-rewrite" in out


def test_filter_repo_output_is_shown_when_it_fails(repo, monkeypatch, capsys):
    class Broken:
        def __init__(self, *args, **kwargs):
            pass

        def run(self):
            print("fast-import gagal di commit x")
            raise SystemExit(1)

    monkeypatch.setattr(fr, "RepoFilter", Broken)
    with pytest.raises(SystemExit):
        rewrite.run(str(repo), ["refs/heads/main"], Rules.load(), "Budi", "budi@example.com")
    assert "fast-import gagal" in capsys.readouterr().err


def test_dry_run_previews_a_dirty_tree_and_warns(repo, capsys):
    (repo / "a.txt").write_text("belum di-commit")
    assert cli.main(["rewrite", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "akan diubah" in out
    assert "Rewrite sungguhan akan ditolak: Working tree tidak bersih" in out
    assert cli.main(["rewrite", "--yes"]) == 2
    assert "Working tree tidak bersih" in capsys.readouterr().err


def test_dry_run_json_stays_valid_on_a_dirty_tree(repo, capsys):
    (repo / "a.txt").write_text("belum di-commit")
    assert cli.main(["rewrite", "--dry-run", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)


def test_sha256_repo_is_refused_before_any_backup(tmp_path, monkeypatch, capsys):
    sh("git", "init", "-q", "--object-format=sha256", cwd=tmp_path)
    init_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    commit(tmp_path, "a.txt", "a\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
    head = sh("git", "rev-parse", "HEAD", cwd=tmp_path)
    assert main(["rewrite", "--yes", "--name", "Budi", "--email", "budi@example.com"]) == cli.EXIT_ERROR
    assert "SHA-256" in capsys.readouterr().err
    assert sh("git", "rev-parse", "HEAD", cwd=tmp_path) == head
    assert sh("git", "for-each-ref", "refs/gitclaim", cwd=tmp_path) == ""
    assert main(["rewrite", "--dry-run", "--name", "Budi", "--email", "budi@example.com"]) == 0
    assert "SHA-256" in capsys.readouterr().out


def test_tags_of_blobs_stay_out_of_the_rewrite(repo, capfd):
    sh("git", "tag", "readme-blob", "HEAD:a.txt", cwd=repo)
    blob = sh("git", "rev-parse", "readme-blob", cwd=repo)
    assert main(["rewrite", "--yes"]) == 0
    out = capfd.readouterr()
    assert "Unexpected object" not in out.err and "Sisa jejak AI: 0" in out.out
    assert sh("git", "rev-parse", "readme-blob", cwd=repo) == blob


def tag_tree(repo, name="pohon"):
    sh("git", "tag", "-a", name, "-m", "snapshot\n\nGenerated with Claude Code", "HEAD^{tree}", cwd=repo)


def test_tag_of_a_tree_is_left_out_of_the_plan_and_reported(repo, capsys):
    tag_tree(repo)
    assert main(["rewrite", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "tag pohon" not in out and "tag annotated akan diubah" not in out
    assert "menunjuk ke tree/blob" in out and "pohon" in out
    assert main(["rewrite", "--dry-run", "--json"]) == 0
    assert all(item.get("name") != "pohon" for item in json.loads(capsys.readouterr().out))


def test_rewrite_counts_a_skipped_tree_tag_apart(repo, capfd):
    tag_tree(repo)
    assert main(["rewrite", "--yes"]) == cli.EXIT_FOUND
    out = capfd.readouterr()
    assert "Sisa jejak AI: 0. 1 tag ke tree/blob dilewati." in out.out
    assert "tags of trees" not in out.err


def test_only_a_tree_tag_left_means_nothing_to_rewrite(empty_repo, capsys):
    commit(empty_repo, "a.txt", "init")
    tag_tree(empty_repo)
    assert main(["rewrite", "--yes"]) == cli.EXIT_FOUND
    out = capsys.readouterr().out
    assert "Tidak ada jejak AI yang bisa diubah." in out
    assert sh("git", "for-each-ref", "refs/gitclaim", cwd=empty_repo) == ""


def test_rewrite_and_restore_on_an_unborn_orphan_branch(repo, capsys):
    before = sh("git", "rev-parse", "main", cwd=repo)
    sh("git", "checkout", "-q", "--orphan", "kosong", cwd=repo)
    sh("git", "rm", "-rqf", ".", cwd=repo)
    assert main(["rewrite", "--yes"]) == 0
    assert "Sisa jejak AI: 0" in capsys.readouterr().out
    rewritten = sh("git", "rev-parse", "main", cwd=repo)
    assert rewritten != before
    [ts] = cli.backup.list_backups()
    assert cli.backup.new_work(ts) == []  # hasil rewrite tercatat, bukan dianggap kerja baru
    assert main(["restore", "--yes"]) == 0
    assert sh("git", "rev-parse", "main", cwd=repo) == before
    assert sh("git", "symbolic-ref", "--short", "HEAD", cwd=repo) == "kosong"


def test_restore_warns_about_a_worktree_whose_files_now_differ(repo, tmp_path_factory, capsys):
    sh("git", "branch", "feature", cwd=repo)
    assert main(["rewrite", "--yes"]) == 0
    wt = tmp_path_factory.mktemp("wt") / "feature"
    sh("git", "worktree", "add", "-q", str(wt), "feature", cwd=repo)
    capsys.readouterr()
    assert main(["restore", "--dry-run"]) == 0
    assert "worktree lain" not in capsys.readouterr().out  # pesan saja yang berubah, isi file sama
    (wt / "baru.txt").write_text("x")
    sh("git", "add", "baru.txt", cwd=wt)
    sh("git", "commit", "-q", "-m", "kerja di worktree", cwd=wt)
    assert main(["restore", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "worktree lain: feature (" in out
    assert main(["restore", "--yes"]) == 0
    assert "worktree lain: feature (" in capsys.readouterr().out


def test_range_rewrite_mentions_traces_left_on_other_refs(repo, capsys):
    sh("git", "branch", "lama", cwd=repo)
    assert main(["rewrite", "--range", "main", "--yes"]) == 0
    assert "Di luar --range masih ada 3 commit dengan jejak AI" in capsys.readouterr().out
    assert main(["rewrite", "--range", "main", "--range", "lama", "--range", "v1", "--yes"]) == 0
    assert "Di luar --range" not in capsys.readouterr().out
