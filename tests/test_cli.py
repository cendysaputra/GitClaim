import csv
import io
import json
import re
import time

import pytest

from gitclaim import backup
from gitclaim.cli import main

from .helpers import CLAUDE, COPILOT, commit, log, sh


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
    assert main(["restore"]) == 0  # kedua kalinya tidak ada yang berubah
    assert sh("git", "rev-parse", "HEAD", cwd=repo) == before


def test_restore_prints_old_and_new_sha(repo, capsys):
    before = sh("git", "rev-parse", "HEAD", cwd=repo)
    assert main(["rewrite", "--yes"]) == 0
    after = sh("git", "rev-parse", "HEAD", cwd=repo)
    capsys.readouterr()
    assert main(["restore"]) == 0
    out = capsys.readouterr().out
    assert f"refs/heads/main: {after[:10]} -> {before[:10]}" in out
    assert main(["restore"]) == 0
    assert "Semua ref sudah sama dengan backup." in capsys.readouterr().out


def test_refuses_ai_identity(repo):
    sh("git", "config", "user.name", "Claude", cwd=repo)
    sh("git", "config", "user.email", "noreply@anthropic.com", cwd=repo)
    assert main(["rewrite", "--yes"]) == 2


def test_refuses_dirty_tree(repo):
    (repo / "a.txt").write_text("dirty")
    assert main(["rewrite", "--yes"]) == 2


def test_outside_git_repo_fails_cleanly(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    assert main(["scan"]) == 2
    assert "bukan repo git" in capsys.readouterr().err


def test_invalid_regex_in_patterns_file(repo, capsys):
    (repo / "bad.toml").write_text("[ai]\nidentities = ['(unclosed']\n")
    assert main(["scan", "--patterns", "bad.toml"]) == 2
    err = capsys.readouterr().err
    assert "Regex tidak valid" in err and "bad.toml" in err


def test_invalid_toml_patterns_file(repo, capsys):
    (repo / "bad.toml").write_text("[ai\n")
    assert main(["scan", "--patterns", "bad.toml"]) == 2
    assert "bukan TOML yang valid" in capsys.readouterr().err


def test_missing_patterns_file(repo, capsys):
    assert main(["scan", "--patterns", "nope.toml"]) == 2
    assert "tidak ditemukan" in capsys.readouterr().err


def test_extra_patterns_file_adds_identities(repo, capsys):
    commit(repo, "f.txt", "feat: f", author=("Robo", "robo@internal.example"))
    (repo / "extra.toml").write_text("[ai]\nidentities = ['robo@internal\\.example']\n")
    main(["scan", "--json"])
    base = {h["sha"] for h in json.loads(capsys.readouterr().out)}
    main(["scan", "--json", "--patterns", "extra.toml"])
    extra = {h["sha"] for h in json.loads(capsys.readouterr().out)}
    assert len(extra - base) == 1


def ai_tag(repo, name="v2"):
    sh("git", "tag", "-a", name, "-m", f"{name}\n\nCo-authored-by: Claude <noreply@anthropic.com>", cwd=repo,
       env={"GIT_COMMITTER_NAME": "Claude", "GIT_COMMITTER_EMAIL": "noreply@anthropic.com"})


def test_scan_includes_a_loose_commit_under_detached_head(repo, capsys):
    sh("git", "checkout", "-q", "--detach", cwd=repo)
    commit(repo, "lepas.txt", "lepas\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
    assert main(["scan"]) == 0
    out = capsys.readouterr().out
    assert "4 ada jejak AI" in out
    assert "git switch -c NAMA" in out


def test_scan_on_a_detached_branch_commit_counts_it_once(repo, capsys):
    sh("git", "checkout", "-q", "--detach", cwd=repo)
    assert main(["scan"]) == 0
    out = capsys.readouterr().out
    assert "3 ada jejak AI" in out
    assert "Lanjut: gitclaim rewrite --dry-run" in out
    assert "git switch -c" not in out


def test_backup_create_warns_about_a_loose_detached_head(repo, capsys):
    sh("git", "checkout", "-q", "--detach", cwd=repo)
    sh("git", "commit", "-q", "--allow-empty", "-m", "lepas", cwd=repo)
    assert main(["backup", "create"]) == 0
    assert "tidak ikut backup" in capsys.readouterr().out


def test_backup_create_on_a_branch_has_no_head_warning(repo, capsys):
    assert main(["backup", "create"]) == 0
    assert "tidak ikut backup" not in capsys.readouterr().out


def test_scan_reports_annotated_tags(repo, capsys):
    ai_tag(repo)
    assert main(["scan"]) == 0
    out = capsys.readouterr().out
    assert "1 tag annotated ada jejak AI" in out and "tagger (claude)" in out


def test_rewrite_dry_run_json_lists_annotated_tags(repo, capsys):
    ai_tag(repo)
    assert main(["rewrite", "--dry-run", "--json", "--name", "Budi", "--email", "budi@example.com"]) == 0
    tags = [item for item in json.loads(capsys.readouterr().out) if item["kind"] == "tag"]
    assert [t["name"] for t in tags] == ["v2"]
    assert tags[0]["tagger"] == ["Claude <noreply@anthropic.com>", "Budi <budi@example.com>"]
    assert "anthropic" not in tags[0]["message"]
    assert any("Co-authored-by" in r for r in tags[0]["removed"])


def test_scan_no_tags_skips_tags(repo, capsys):
    ai_tag(repo)
    main(["scan", "--no-tags"])
    assert "tag annotated" not in capsys.readouterr().out


def test_scan_json_has_kind_and_identities(repo, capsys):
    ai_tag(repo)
    main(["scan", "--json"])
    items = json.loads(capsys.readouterr().out)
    kinds = [i["kind"] for i in items]
    assert kinds.count("commit") == 3 and kinds.count("tag") == 1
    copilot = next(i for i in items if i["subject"] == "fix: c")
    assert copilot["author"].startswith("Copilot <")
    assert copilot["tools"] == ["copilot"]
    assert next(i for i in items if i["kind"] == "tag")["name"] == "v2"


def test_rewrite_cleans_annotated_tags(repo):
    ai_tag(repo)
    assert main(["rewrite", "--yes"]) == 0
    raw = sh("git", "cat-file", "tag", "v2", cwd=repo)
    assert "tagger Budi <budi@example.com>" in raw
    assert "anthropic" not in raw
    assert sh("git", "rev-parse", "v2^{commit}", cwd=repo) == sh("git", "rev-parse", "HEAD", cwd=repo)


def test_rewrite_no_tags_keeps_tag_object_metadata(repo):
    ai_tag(repo)
    assert main(["rewrite", "--yes", "--no-tags"]) == 0
    raw = sh("git", "cat-file", "tag", "v2", cwd=repo)
    assert "tagger Claude <noreply@anthropic.com>" in raw
    assert sh("git", "rev-parse", "v2^{commit}", cwd=repo) == sh("git", "rev-parse", "HEAD", cwd=repo)


def test_refuses_during_unfinished_merge(repo, capsys):
    git_dir = repo / ".git"
    (git_dir / "MERGE_HEAD").write_text(sh("git", "rev-parse", "HEAD", cwd=repo) + "\n")
    assert main(["rewrite", "--yes"]) == 2
    assert "merge yang belum selesai" in capsys.readouterr().err


def test_refuses_shallow_clone(repo, tmp_path_factory, monkeypatch, capsys):
    dest = tmp_path_factory.mktemp("shallow") / "r"
    sh("git", "clone", "-q", "--depth", "1", repo.as_uri(), str(dest), cwd=repo)
    monkeypatch.chdir(dest)
    sh("git", "config", "user.name", "Budi", cwd=dest)
    sh("git", "config", "user.email", "budi@example.com", cwd=dest)
    assert main(["rewrite", "--yes"]) == 2
    assert "shallow" in capsys.readouterr().err


def test_rewrite_warns_about_published_commits(repo, remote, capsys):
    assert main(["rewrite", "--dry-run"]) == 0
    assert "3 commit yang akan diubah sudah ada di remote" in capsys.readouterr().out


def test_backup_command_list_prune_drop(repo, capsys):
    main(["rewrite", "--yes"])
    main(["restore"])
    capsys.readouterr()
    assert main(["backup", "list"]) == 0
    listing = capsys.readouterr().out
    assert re.search(r"\d+(\.\d)? (B|KB|MB)", listing)
    first = listing.split()[0]
    assert main(["backup", "drop", "nope", "--yes"]) == 2
    assert main(["backup", "drop", first, "--yes"]) == 0
    assert main(["backup", "prune", "--keep", "0"]) == 0
    assert "0 backup dihapus" in capsys.readouterr().out.splitlines()[-1]


def test_push_unknown_remote(repo, capsys):
    assert main(["push", "--remote", "nope", "--yes"]) == 2
    assert "Remote 'nope' tidak ada" in capsys.readouterr().err


def test_push_all_branches(repo, remote):
    sh("git", "branch", "feature", cwd=repo)
    assert main(["rewrite", "--yes"]) == 0
    assert main(["push", "--all", "--yes"]) == 0
    for b in ("main", "feature"):
        assert sh("git", "rev-parse", b, cwd=repo) == sh("git", "rev-parse", b, cwd=remote)


def test_push_all_skips_symbolic_branches(repo, remote, capsys):
    sh("git", "symbolic-ref", "refs/heads/alias", "refs/heads/main", cwd=repo)
    assert main(["rewrite", "--yes"]) == 0
    capsys.readouterr()
    assert main(["push", "--all", "--yes"]) == 0
    assert "alias" not in capsys.readouterr().out
    assert sh("git", "for-each-ref", "--format=%(refname)", "refs/heads", cwd=remote) == "refs/heads/main"


def test_push_dry_run_leaves_remote_alone(repo, remote):
    before = sh("git", "rev-parse", "main", cwd=remote)
    assert main(["rewrite", "--yes"]) == 0
    assert main(["push", "--dry-run"]) == 0
    assert sh("git", "rev-parse", "main", cwd=remote) == before


def test_scan_summary_groups_by_tool(repo, capsys):
    assert main(["scan", "--summary"]) == 0
    out = capsys.readouterr().out
    lines = [ln.split() for ln in out.splitlines() if ln.startswith("  ")]
    tools = {ln[0]: int(ln[1]) for ln in lines}
    assert tools == {"claude": 2, "copilot": 1}
    assert "author 1, committer 1" in out


def test_only_limits_rewrite_to_one_tool(repo):
    assert main(["rewrite", "--yes", "--only", "copilot"]) == 0
    out = log(repo)
    assert "Copilot" not in out
    assert "Co-authored-by: Claude <noreply@anthropic.com>" in out


def test_exclude_skips_a_tool(repo, capsys):
    main(["scan", "--json", "--exclude", "claude,umum"])
    items = json.loads(capsys.readouterr().out)
    assert [i["tools"] for i in items] == [["copilot"]]


def test_unknown_tool_is_an_error(repo, capsys):
    assert main(["scan", "--only", "nope"]) == 2
    assert "Tool tidak dikenal" in capsys.readouterr().err


def test_patterns_command_lists_tools(repo, capsys):
    assert main(["patterns"]) == 0
    out = capsys.readouterr().out
    assert "claude" in out and "noreply@anthropic" in out and "co-authored-by" in out


def test_patterns_json_respects_only(repo, capsys):
    assert main(["patterns", "--json", "--only", "aider"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert list(data["tools"]) == ["aider"]
    assert data["tools"]["aider"]["subject_prefixes"] == ["^aider:\\s*"]


def test_scan_check_exit_code(repo, capsys):
    assert main(["scan", "--check"]) == 1
    assert main(["scan", "--check", "--range", "HEAD~2..HEAD~1"]) == 0  # cuma commit dependabot


def test_scan_markdown_table(repo, capsys):
    assert main(["scan", "--format", "markdown"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("**GitClaim:** 3 dari 5 commit ada jejak AI.")
    rows = [ln for ln in out.splitlines() if ln.startswith("| `")]
    assert len(rows) == 3
    assert any("copilot" in r for r in rows)
    assert "| Commit | Tanggal | Subject | Tool | Jejak |" in out
    assert all(re.match(r"\| `[0-9a-f]{10}` \| \d{4}-\d{2}-\d{2} \|", r) for r in rows)


def test_scan_markdown_counts_tags(repo, capsys):
    sh("git", "tag", "-a", "v2", "-m", "rilis\n\nCo-authored-by: Claude <noreply@anthropic.com>", cwd=repo)
    assert main(["scan", "--format", "markdown"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("**GitClaim:** 3 dari 5 commit ada jejak AI, juga 1 tag annotated.")
    assert re.search(r"\| tag `v2` \| \d{4}-\d{2}-\d{2} \|", out)
    assert main(["scan"]) == 0
    assert "3 ada jejak AI (plus 1 tag annotated)." in capsys.readouterr().out


def test_repo_config_supplies_identity_and_filters(repo, capsys):
    (repo / ".gitclaim.toml").write_text('name = "Cfg"\nemail = "cfg@example.com"\nonly = ["copilot"]\n')
    sh("git", "add", ".gitclaim.toml", cwd=repo)
    sh("git", "commit", "-q", "-m", "chore: gitclaim config", cwd=repo)
    assert main(["rewrite", "--yes"]) == 0
    out = log(repo)
    assert "Cfg|cfg@example.com" in out
    assert "Co-authored-by: Claude <noreply@anthropic.com>" in out  # bukan copilot, tidak disentuh


def test_command_line_beats_config(repo, capsys):
    (repo / ".gitclaim.toml").write_text('only = ["copilot"]\n')
    main(["scan", "--json", "--only", "claude"])
    assert {t for i in json.loads(capsys.readouterr().out) for t in i["tools"]} == {"claude"}


def test_tool_names_in_config_and_flags_ignore_case(repo, capsys):
    (repo / ".gitclaim.toml").write_text('only = ["Claude"]\n')
    main(["scan", "--json"])
    assert {t for i in json.loads(capsys.readouterr().out) for t in i["tools"]} == {"claude"}
    main(["scan", "--json", "--only", "COPILOT"])
    assert {t for i in json.loads(capsys.readouterr().out) for t in i["tools"]} == {"copilot"}


def test_bad_config_is_reported(repo, capsys):
    (repo / ".gitclaim.toml").write_text("oops = 1\n")
    assert main(["scan"]) == 2
    assert "tidak dikenal" in capsys.readouterr().err


def test_fresh_template_is_not_reported_as_missing(repo, capsys, isolated_user_config):
    assert main(["config", "init"]) == 0
    capsys.readouterr()
    assert main(["config"]) == 0
    out = capsys.readouterr().out
    assert "Tidak ada config" not in out
    assert ".gitclaim.toml" in out and "Hapus tanda #" in out


def test_config_init_show_and_path(repo, capsys, isolated_user_config):
    assert main(["config"]) == 0
    assert "Tidak ada config" in capsys.readouterr().out
    assert main(["config", "init"]) == 0
    assert (repo / ".gitclaim.toml").exists()
    assert main(["config", "init"]) == 2  # tidak menimpa
    (repo / ".gitclaim.toml").write_text('email = "x@example.com"\n')
    capsys.readouterr()
    main(["config"])
    assert "email = 'x@example.com'" in capsys.readouterr().out
    main(["config", "path"])
    assert str(isolated_user_config) in capsys.readouterr().out
    assert main(["config", "init", "--user"]) == 0
    assert isolated_user_config.exists()


def test_config_show_json(repo, capsys):
    assert main(["config", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {}
    (repo / ".gitclaim.toml").write_text('only = ["claude"]\nno_tags = true\n')
    assert main(["config", "show", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["only"]["value"] == ["claude"] and data["no_tags"]["value"] is True
    assert data["only"]["source"].endswith(".gitclaim.toml")


def test_mailmap_check(repo, capsys):
    assert main(["mailmap", "--check"]) == 1
    assert "Copilot <" in capsys.readouterr().out
    assert main(["mailmap", "--write"]) == 0
    capsys.readouterr()
    assert main(["mailmap", "--check"]) == 0
    assert "sudah dipetakan" in capsys.readouterr().out


def test_mailmap_prints_and_writes(repo, capsys):
    head = sh("git", "rev-parse", "HEAD", cwd=repo)
    assert main(["mailmap"]) == 0
    assert "Budi <budi@example.com> Copilot <" in capsys.readouterr().out
    assert main(["mailmap", "--write"]) == 0
    assert (repo / ".mailmap").read_text().startswith("Budi <budi@example.com> Copilot <")
    assert sh("git", "rev-parse", "HEAD", cwd=repo) == head
    assert "Copilot" not in sh("git", "shortlog", "-sne", "HEAD", cwd=repo)


def test_mailmap_respects_the_date_window(empty_repo, capsys):
    r = empty_repo
    commit(r, "old.txt", "old", author=COPILOT, date="2020-01-01T00:00:00+00:00")
    commit(r, "new.txt", "new", author=CLAUDE, date="2025-01-01T00:00:00+00:00")
    assert main(["mailmap", "--until", "2021-01-01"]) == 0
    out = capsys.readouterr().out
    assert "Copilot <" in out and "Claude <" not in out
    assert main(["mailmap", "--since", "2021-01-01"]) == 0
    out = capsys.readouterr().out
    assert "Claude <" in out and "Copilot <" not in out


def test_clean_msg_file_in_place(repo, capsys):
    f = repo / "MSG"
    f.write_text("feat: x\n\nCo-authored-by: Claude <noreply@anthropic.com>\n")
    assert main(["clean-msg", "--check", str(f)]) == 1
    assert "Co-authored-by" in f.read_text()
    assert main(["clean-msg", str(f)]) == 0
    assert f.read_text() == "feat: x\n"
    assert "hapus trailer (claude)" in capsys.readouterr().err


def test_clean_msg_stdin(repo, capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("aider: fix bug\n"))
    assert main(["clean-msg", "-"]) == 0
    assert capsys.readouterr().out == "fix bug\n"


def test_hook_command(repo, capsys):
    assert main(["hook", "status"]) == 0
    assert "tidak ada" in capsys.readouterr().out
    assert main(["hook", "install"]) == 0
    assert main(["hook", "status"]) == 0
    assert "terpasang, mode clean" in capsys.readouterr().out
    assert main(["hook", "install", "--mode", "check"]) == 0
    assert main(["hook", "status"]) == 0
    assert "terpasang, mode check" in capsys.readouterr().out
    assert main(["hook", "uninstall"]) == 0
    assert "dilepas" in capsys.readouterr().out


def test_doctor_ok_and_failing(repo, capsys):
    assert main(["doctor"]) == 0
    assert "Siap untuk rewrite" in capsys.readouterr().out
    (repo / "a.txt").write_text("dirty")
    assert main(["doctor"]) == 1
    assert "working tree" in capsys.readouterr().out


def test_restore_dry_run_changes_nothing(repo, capsys):
    assert main(["rewrite", "--yes"]) == 0
    head = sh("git", "rev-parse", "HEAD", cwd=repo)
    capsys.readouterr()
    assert main(["restore", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "refs/heads/main" in out and "akan dikembalikan" in out
    assert sh("git", "rev-parse", "HEAD", cwd=repo) == head


def test_backup_prune_rejects_negative_keep(repo):
    with pytest.raises(SystemExit) as e:
        main(["backup", "prune", "--keep", "-1"])
    assert e.value.code == 2


def test_backup_list_shows_ref_count(repo, capsys):
    assert main(["rewrite", "--yes"]) == 0
    capsys.readouterr()
    main(["backup", "list"])
    out = capsys.readouterr().out
    assert " ref, " in out
    assert out.rstrip().endswith(("baru saja", "menit lalu"))


def test_backup_prune_dry_run_keeps_everything(repo, capsys):
    assert main(["rewrite", "--yes"]) == 0
    assert main(["rewrite", "--yes", "--include-bots"]) == 0
    first, second = backup.list_backups()
    capsys.readouterr()
    assert main(["backup", "prune", "--keep", "1", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert f"akan dihapus: {first}" in out and second not in out
    assert "1 backup akan dihapus, 1 tersisa." in out
    assert backup.list_backups() == [first, second]


def test_backup_create_and_show(repo, capsys):
    assert main(["backup", "create"]) == 0
    [ts] = backup.list_backups()
    assert ts in capsys.readouterr().out
    head = sh("git", "rev-parse", "HEAD", cwd=repo)
    assert main(["backup", "show", ts]) == 0
    out = capsys.readouterr().out
    assert f"{head[:12]}  refs/heads/main" in out and "refs/tags/v1" in out
    assert main(["backup", "show", "nope"]) == 2


def test_backup_list_json(repo, capsys):
    assert main(["backup", "list", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == []
    assert main(["rewrite", "--yes"]) == 0
    capsys.readouterr()
    assert main(["backup", "list", "--json"]) == 0
    [item] = json.loads(capsys.readouterr().out)
    assert set(item["refs"]) == {"refs/heads/main", "refs/tags/v1"}
    assert item["bundle"].endswith(item["name"] + ".bundle") and item["bundle_bytes"] > 0
    assert item["created_at"].endswith("Z")
    # sesudah rewrite, catatan "after" menunjuk ke commit hasil rewrite, bukan isi backup
    assert item["after"]["refs/heads/main"] == sh("git", "rev-parse", "HEAD", cwd=repo)
    assert item["after"]["refs/heads/main"] != item["refs"]["refs/heads/main"]


def test_push_dry_run_lists_refs_including_tags(repo, remote, capsys):
    assert main(["rewrite", "--yes"]) == 0
    capsys.readouterr()
    assert main(["push", "--dry-run", "--tags"]) == 0
    out = capsys.readouterr().out
    assert "refs/heads/main:refs/heads/main" in out
    assert "refs/tags/v1:refs/tags/v1" in out
    assert sh("git", "ls-remote", "--tags", str(remote), cwd=repo) == ""


def test_push_all_without_branches_is_an_error(empty_repo, capsys):
    assert main(["push", "--all", "--yes"]) == 2
    assert "Belum ada branch" in capsys.readouterr().err


def test_push_detached_head_needs_branch(repo, remote, capsys):
    sh("git", "checkout", "-q", "--detach", "HEAD", cwd=repo)
    assert main(["push", "--yes"]) == 2
    assert "--branch" in capsys.readouterr().err


def test_push_unknown_branch_is_an_error_before_anything_is_sent(repo, remote, capsys):
    for extra in ([], ["--dry-run"], ["--dry-run", "--json"]):
        assert main(["push", "--branch", "nope", "--yes", *extra]) == 2
        err = capsys.readouterr().err
        assert "Branch lokal tidak ada: nope" in err and "main" in err


def test_rewrite_refuses_branches_checked_out_elsewhere(repo, tmp_path_factory, capsys):
    wt = tmp_path_factory.mktemp("wt") / "feature"
    sh("git", "worktree", "add", "-q", "-b", "feature", str(wt), cwd=repo)
    assert main(["rewrite", "--yes"]) == 2
    assert "worktree" in capsys.readouterr().err


def test_doctor_json(repo, capsys):
    assert main(["doctor", "--json"]) == 0
    checks = json.loads(capsys.readouterr().out)
    assert {"name", "ok", "detail", "fatal"} <= set(checks[0])
    assert any(ch["name"] == "git-filter-repo" for ch in checks)


def test_patterns_works_outside_a_repo(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["patterns"]) == 0
    assert "claude" in capsys.readouterr().out


def test_scan_outside_a_repo_still_fails_cleanly(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["scan"]) == 2
    assert "bukan repo git" in capsys.readouterr().err


def test_since_limits_scan_and_rewrite(empty_repo, capsys):
    r = empty_repo
    trailer = "\n\nCo-authored-by: Claude <noreply@anthropic.com>"
    commit(r, "old.txt", "old" + trailer, date="2020-01-01T00:00:00+00:00")
    commit(r, "new.txt", "new" + trailer, date="2025-01-01T00:00:00+00:00")
    assert main(["scan", "--json", "--since", "2024-01-01T00:00+00:00"]) == 0
    assert [i["subject"] for i in json.loads(capsys.readouterr().out)] == ["new"]
    assert main(["rewrite", "--yes", "--since", "2024-01-01T00:00+00:00"]) == 0
    bodies = sh("git", "log", "--format=%s|%b", cwd=r)
    assert "old|Co-authored-by: Claude" in bodies
    assert "new|Co-authored-by" not in bodies


def test_until_limits_scan_and_rewrite(empty_repo, capsys):
    r = empty_repo
    trailer = "\n\nCo-authored-by: Claude <noreply@anthropic.com>"
    commit(r, "old.txt", "old" + trailer, date="2020-01-01T00:00:00+00:00")
    commit(r, "new.txt", "new" + trailer, date="2025-01-01T00:00:00+00:00")
    assert main(["scan", "--json", "--until", "2024-01-01T00:00+00:00"]) == 0
    assert [i["subject"] for i in json.loads(capsys.readouterr().out)] == ["old"]
    assert main(["rewrite", "--yes", "--until", "2024-01-01T00:00+00:00"]) == 0
    bodies = sh("git", "log", "--format=%s|%b", cwd=r)
    assert "old|Co-authored-by" not in bodies
    assert "new|Co-authored-by: Claude" in bodies


def test_since_and_until_make_a_window(empty_repo, capsys):
    r = empty_repo
    trailer = "\n\nCo-authored-by: Claude <noreply@anthropic.com>"
    for year in (2020, 2022, 2024):
        commit(r, f"{year}.txt", f"y{year}" + trailer, date=f"{year}-06-01T00:00:00+00:00")
    sh("git", "tag", "-a", "t2022", "-m", "rilis" + trailer, "HEAD~1", cwd=r,
       env={"GIT_COMMITTER_DATE": "2022-06-02T00:00:00+00:00"})
    assert main(["scan", "--json", "--since", "2021-01-01T00:00+00:00", "--until", "2023-01-01T00:00+00:00"]) == 0
    items = json.loads(capsys.readouterr().out)
    assert [(i["kind"], i["subject"]) for i in items] == [("commit", "y2022"), ("tag", "rilis")]


def test_until_before_since_is_an_error(repo, capsys):
    assert main(["scan", "--since", "2024-01-01", "--until", "2023-01-01"]) == 2
    assert "--until lebih awal" in capsys.readouterr().err


def test_config_until_applies_when_flag_is_missing(empty_repo, capsys):
    r = empty_repo
    trailer = "\n\nCo-authored-by: Claude <noreply@anthropic.com>"
    commit(r, "old.txt", "old" + trailer, date="2020-01-01T00:00:00+00:00")
    commit(r, "new.txt", "new" + trailer, date="2025-01-01T00:00:00+00:00")
    (r / ".gitclaim.toml").write_text("until = '2024-01-01T00:00+00:00'\n")
    assert main(["scan", "--json"]) == 0
    assert [i["subject"] for i in json.loads(capsys.readouterr().out)] == ["old"]
    assert main(["scan", "--json", "--until", "2026-01-01"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 2


def test_scan_json_and_csv_carry_the_date(empty_repo, capsys):
    r = empty_repo
    commit(r, "a.txt", "a\n\nCo-authored-by: Claude <noreply@anthropic.com>", date="2025-03-04T05:06:07+07:00")
    assert main(["scan", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["date"] == "2025-03-03T22:06:07Z"
    assert main(["scan", "--format", "csv"]) == 0
    rows = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert rows[0]["date"] == "2025-03-03T22:06:07Z"


def test_until_rejects_bad_dates(repo, capsys):
    with pytest.raises(SystemExit) as e:
        main(["scan", "--until", "besok"])
    assert e.value.code == 2
    assert "tidak dikenali" in capsys.readouterr().err


def test_since_skips_older_annotated_tags(empty_repo, capsys):
    r = empty_repo
    trailer = "\n\nCo-authored-by: Claude <noreply@anthropic.com>"
    commit(r, "a.txt", "a", date="2020-01-01T00:00:00+00:00")
    sh("git", "tag", "-a", "lama", "-m", "rilis lama" + trailer, cwd=r,
       env={"GIT_COMMITTER_DATE": "2020-01-02T00:00:00+00:00"})
    sh("git", "tag", "-a", "baru", "-m", "rilis baru" + trailer, cwd=r,
       env={"GIT_COMMITTER_DATE": "2025-01-02T00:00:00+00:00"})
    assert main(["scan", "--json", "--since", "2024-01-01"]) == 0
    assert [i.get("name") for i in json.loads(capsys.readouterr().out)] == ["baru"]


def test_since_rejects_bad_dates(repo):
    with pytest.raises(SystemExit) as e:
        main(["scan", "--since", "lusa"])
    assert e.value.code == 2


def test_identities_only_and_messages_only_are_exclusive(repo):
    with pytest.raises(SystemExit) as e:
        main(["scan", "--identities-only", "--messages-only"])
    assert e.value.code == 2


def test_messages_only_rewrite_keeps_ai_authors(repo):
    assert main(["rewrite", "--yes", "--messages-only"]) == 0
    out = sh("git", "log", "--format=%an|%B", cwd=repo)
    assert "Copilot|" in out
    assert "noreply@anthropic.com" not in out


def test_config_messages_only_and_since(repo, capsys):
    (repo / ".gitclaim.toml").write_text("messages_only = true\nsince = '2000-01-01'\n")
    sh("git", "add", ".gitclaim.toml", cwd=repo)
    sh("git", "commit", "-qm", "config", cwd=repo)
    assert main(["scan", "--json"]) == 0
    items = json.loads(capsys.readouterr().out)
    assert all(not r.startswith(("author", "committer")) for i in items for r in i["reasons"])
    assert main(["scan", "--json", "--identities-only"]) == 0
    items = json.loads(capsys.readouterr().out)
    assert any(r.startswith("author") for i in items for r in i["reasons"])


def test_scan_quiet_check(repo, capsys):
    assert main(["scan", "--check", "--quiet"]) == 1
    assert capsys.readouterr().out == ""


def test_rewrite_dry_run_summary(repo, capsys):
    assert main(["rewrite", "--dry-run", "--summary"]) == 0
    out = capsys.readouterr().out
    assert "commit/tag" in out and "→" not in out


def test_clean_msg_leaves_the_verbose_diff_alone(tmp_path):
    f = tmp_path / "COMMIT_EDITMSG"
    diff = (" # ------------------------ >8 ------------------------\n").lstrip()
    f.write_text("feat: x\n\nCo-authored-by: Claude <noreply@anthropic.com>\n"
                 + diff + "diff --git a/x b/x\n Co-authored-by: Claude <noreply@anthropic.com>\n")
    assert main(["clean-msg", str(f)]) == 0
    text = f.read_text()
    assert text.startswith("feat: x\n#")
    assert text.endswith(" Co-authored-by: Claude <noreply@anthropic.com>\n")


def test_clean_msg_check_explains_what_to_do(tmp_path, capsys):
    f = tmp_path / "MSG"
    f.write_text("feat: x\n\nCo-authored-by: Claude <noreply@anthropic.com>\n")
    assert main(["clean-msg", "--check", str(f)]) == 1
    err = capsys.readouterr().err
    assert "ditemukan trailer" in err and "commit lagi" in err


def test_scan_summary_as_json(repo, capsys):
    assert main(["scan", "--summary", "--format", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["commits"] == 5 and data["commits_with_traces"] == 3 and data["tags_with_traces"] == 0
    assert data["tools"]["claude"]["item"] == 2


def test_scan_csv(repo, capsys):
    assert main(["scan", "--format", "csv"]) == 0
    rows = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert len(rows) == 3
    assert {r["kind"] for r in rows} == {"commit"}
    claude = next(r for r in rows if r["tools"] == "claude")
    assert " | " in claude["reasons"]


def test_range_can_name_several_branches(repo, capsys):
    sh("git", "checkout", "-q", "-b", "side", "HEAD~3", cwd=repo)
    commit(repo, "s.txt", "side\n\nCo-authored-by: Claude <noreply@anthropic.com>")
    sh("git", "checkout", "-q", "main", cwd=repo)
    sh("git", "branch", "other", "HEAD~4", cwd=repo)
    assert main(["scan", "--json", "--range", "other", "--range", "side"]) == 0
    subjects = sorted(i["subject"] for i in json.loads(capsys.readouterr().out))
    assert subjects == ["feat: b", "side"]


def test_several_ranges_with_dots_are_refused(repo, capsys):
    assert main(["scan", "--range", "main~1..main", "--range", "main~3..main~2"]) == 2
    assert "rentang" in capsys.readouterr().err


def test_patterns_match_explains_hits(repo, capsys):
    assert main(["patterns", "--match", "Claude <noreply@anthropic.com>"]) == 0
    assert "identitas ai (claude)" in capsys.readouterr().out
    assert main(["patterns", "--match", "Co-authored-by: Cursor Agent <cursoragent@cursor.com>"]) == 0
    assert "trailer (cursor)" in capsys.readouterr().out
    assert main(["patterns", "--match", "aider: fix the thing"]) == 0
    assert "prefix subject (aider)" in capsys.readouterr().out
    assert main(["patterns", "--match", "Budi <budi@example.com>"]) == 1


def test_restore_mentions_refs_created_after_the_backup(repo, capsys):
    assert main(["rewrite", "--yes"]) == 0
    sh("git", "branch", "later", cwd=repo)
    capsys.readouterr()
    assert main(["restore", "--dry-run"]) == 0
    assert "Tidak diubah (tidak ada di backup): refs/heads/later" in capsys.readouterr().out
    assert main(["restore"]) == 0
    out = capsys.readouterr().out
    assert "1 ref dibuat setelah backup ini dan tidak diubah: refs/heads/later" in out
    assert sh("git", "rev-parse", "--verify", "later", cwd=repo)


def test_restore_keeps_work_committed_after_the_rewrite(repo, capsys):
    assert main(["rewrite", "--yes"]) == 0
    later = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() + 120))
    commit(repo, "baru.txt", "feat: kerja baru setelah rewrite", date=later)
    head = sh("git", "rev-parse", "HEAD", cwd=repo)
    capsys.readouterr()
    assert main(["restore", "--dry-run"]) == 0
    assert "kerja baru setelah rewrite" in capsys.readouterr().out
    assert main(["restore", "--dry-run", "--json"]) == 0
    work = json.loads(capsys.readouterr().out)["new_work"]
    assert [w["subject"] for w in work] == ["feat: kerja baru setelah rewrite"]
    assert main(["restore"]) == 2
    out, err = capsys.readouterr()
    assert "1 commit dibuat setelah backup ini" in out and "--yes" in err
    assert sh("git", "rev-parse", "HEAD", cwd=repo) == head
    assert main(["restore", "--yes"]) == 0
    assert sh("git", "rev-parse", "HEAD", cwd=repo) != head


@pytest.mark.parametrize("date", ["2020-01-01T00:00:00", None], ids=["tanggal-lama", "detik-yang-sama"])
def test_restore_sees_new_work_whatever_its_date(repo, capsys, date):
    """Commit sesudah rewrite tetap terdeteksi walau tanggalnya lebih tua (mis. hasil fetch) atau di detik yang sama."""
    assert main(["rewrite", "--yes"]) == 0
    commit(repo, "lama.txt", "feat: kerja baru bertanggal lama", date=date)
    head = sh("git", "rev-parse", "HEAD", cwd=repo)
    capsys.readouterr()
    assert main(["restore", "--dry-run", "--json"]) == 0
    work = json.loads(capsys.readouterr().out)["new_work"]
    assert [w["subject"] for w in work] == ["feat: kerja baru bertanggal lama"]
    assert main(["restore"]) == 2
    assert sh("git", "rev-parse", "HEAD", cwd=repo) == head


def test_restore_does_not_count_the_rewritten_commits_as_new_work(repo, capsys):
    assert main(["rewrite", "--yes"]) == 0
    capsys.readouterr()
    assert main(["restore", "--dry-run", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["new_work"] == []
    assert main(["restore"]) == 0


def test_restore_of_a_manual_backup_sees_old_dated_commits(repo, capsys):
    assert main(["backup", "create"]) == 0
    commit(repo, "lama.txt", "feat: fetch dari mesin lain", date="2020-01-01T00:00:00")
    capsys.readouterr()
    assert main(["restore", "--dry-run", "--json"]) == 0
    assert [w["subject"] for w in json.loads(capsys.readouterr().out)["new_work"]] == ["feat: fetch dari mesin lain"]


def test_clean_msg_diff_does_not_touch_the_file(tmp_path, capsys):
    f = tmp_path / "MSG"
    original = "fix: a\n\nCo-authored-by: Claude <noreply@anthropic.com>\n"
    f.write_text(original)
    assert main(["--color", "never", "clean-msg", "--diff", str(f)]) == 1
    out = capsys.readouterr().out
    assert "-Co-authored-by: Claude <noreply@anthropic.com>" in out
    assert f.read_text() == original


def test_clean_msg_diff_on_a_clean_message(tmp_path, capsys):
    f = tmp_path / "MSG"
    f.write_text("fix: a\n")
    assert main(["clean-msg", "--diff", str(f)]) == 0
    assert capsys.readouterr().out == ""


def test_config_get_prints_one_value(repo, capsys):
    (repo / ".gitclaim.toml").write_text('since = "30d"\nonly = ["claude", "copilot"]\nno_tags = true\n')
    assert main(["config", "get", "since"]) == 0
    assert capsys.readouterr().out == "30d\n"
    assert main(["config", "get", "only"]) == 0
    assert capsys.readouterr().out == "claude,copilot\n"
    assert main(["config", "get", "no_tags"]) == 0
    assert capsys.readouterr().out == "true\n"
    assert main(["config", "get", "only", "--json"]) == 0
    assert capsys.readouterr().out == '["claude", "copilot"]\n'


def test_config_get_missing_and_unknown_keys(repo, capsys):
    assert main(["config", "get", "email"]) == 1
    assert capsys.readouterr().out == ""
    assert main(["config", "get", "sinse"]) == 2
    assert "Mungkin maksudnya 'since'" in capsys.readouterr().err
    assert main(["config", "get"]) == 2


def test_scan_markdown_escapes_identities(repo, capsys):
    assert main(["scan", "--format", "markdown"]) == 0
    out = capsys.readouterr().out
    assert "Claude &lt;noreply@anthropic.com&gt;" in out
    assert "<noreply@anthropic.com>" not in out
    assert "<br>" in out or out.count("| `") == 3  # pemisah antar alasan tetap HTML


def test_restore_dry_run_json(repo, capsys):
    assert main(["rewrite", "--yes"]) == 0
    capsys.readouterr()
    assert main(["restore", "--dry-run", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["backup"] and data["untouched"] == []
    main_ref = next(r for r in data["refs"] if r["ref"] == "refs/heads/main")
    assert main_ref["now"] != main_ref["backup"]
    assert main(["restore", "--json"]) == 2


def test_backup_show_json(repo, capsys):
    assert main(["backup", "create"]) == 0
    [ts] = backup.list_backups()
    capsys.readouterr()
    assert main(["backup", "show", ts, "--json"]) == 0
    refs = json.loads(capsys.readouterr().out)
    assert refs["refs/heads/main"] == sh("git", "rev-parse", "main", cwd=repo)


def test_mailmap_json(repo, capsys):
    assert main(["mailmap", "--json"]) == 0
    [item] = json.loads(capsys.readouterr().out)
    assert item["from"].startswith("Copilot <") and item["to"] == "Budi <budi@example.com>"
    assert item["mapped"] is False
    assert main(["mailmap", "--write"]) == 0
    capsys.readouterr()
    assert main(["mailmap", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["mapped"] is True


def test_color_from_config_and_command_line_wins(repo, capsys):
    (repo / ".gitclaim.toml").write_text('color = "always"\n')
    assert main(["scan"]) == 0
    assert "\x1b[" in capsys.readouterr().out
    assert main(["--color", "never", "scan"]) == 0
    assert "\x1b[" not in capsys.readouterr().out
    (repo / ".gitclaim.toml").write_text('color = "pelangi"\n')
    assert main(["scan"]) == 2
    assert "'color' harus salah satu" in capsys.readouterr().err


def test_backup_prune_older_than_cli(repo, capsys):
    assert main(["backup", "create"]) == 0
    capsys.readouterr()
    assert main(["backup", "prune", "--keep", "0", "--older-than", "30d", "--dry-run"]) == 0
    assert "0 backup akan dihapus, 1 tersisa." in capsys.readouterr().out
    assert main(["backup", "prune", "--keep", "0", "--older-than", "@" + str(2**40), "--yes"]) == 0
    assert backup.list_backups() == []


def test_backup_prune_asks_before_deleting(repo, capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert main(["backup", "create"]) == 0
    assert main(["backup", "create"]) == 0
    capsys.readouterr()
    assert main(["backup", "prune", "--keep", "1"]) == 1
    out = capsys.readouterr().out
    assert "akan dihapus:" in out and "--yes" in out and "Batal." in out
    assert len(backup.list_backups()) == 2
    assert main(["backup", "prune", "--keep", "1", "--yes"]) == 0
    assert "1 backup dihapus, 1 tersisa." in capsys.readouterr().out
    assert len(backup.list_backups()) == 1


def test_push_dry_run_labels_each_ref(repo, remote, capsys):
    (repo / "b.txt").write_text("b")
    sh("git", "add", "b.txt", cwd=repo)
    sh("git", "commit", "-qm", "tambah b", cwd=repo)
    capsys.readouterr()
    assert main(["push", "--dry-run"]) == 0
    assert "refs/heads/main:refs/heads/main  (fast-forward)" in capsys.readouterr().out
    assert main(["rewrite", "--yes"]) == 0
    capsys.readouterr()
    assert main(["push", "--dry-run"]) == 0
    assert "refs/heads/main:refs/heads/main  (ditimpa)" in capsys.readouterr().out


def make_lease_stale(repo, remote, tmp_path_factory):
    """Remote maju dari clone lain, tapi origin/main di repo masih menunjuk commit lama."""
    other = tmp_path_factory.mktemp("other") / "clone"
    sh("git", "clone", "-q", "-b", "main", str(remote), str(other), cwd=repo)
    sh("git", "config", "user.name", "Sari", cwd=other)
    sh("git", "config", "user.email", "sari@example.com", cwd=other)
    sh("git", "commit", "-q", "--allow-empty", "-m", "dari clone lain", cwd=other)
    sh("git", "push", "-q", "origin", "main", cwd=other)
    sh("git", "fetch", "-q", "origin", cwd=repo)
    sh("git", "update-ref", "refs/remotes/origin/main", "main", cwd=repo)
    return sh("git", "rev-parse", "main", cwd=remote)


def test_push_dry_run_reports_a_stale_lease(repo, remote, tmp_path_factory, capsys):
    make_lease_stale(repo, remote, tmp_path_factory)
    assert main(["rewrite", "--yes"]) == 0
    capsys.readouterr()
    assert main(["push", "--dry-run"]) == 1
    out = capsys.readouterr().out
    assert "(ditolak" in out
    assert "akan ditolak remote" in out


def test_push_dry_run_json(repo, remote, capsys):
    assert main(["rewrite", "--yes"]) == 0
    capsys.readouterr()
    assert main(["push", "--dry-run", "--json", "--tags"]) == 0
    plan = {item["ref"]: item for item in json.loads(capsys.readouterr().out)}
    assert plan["refs/heads/main:refs/heads/main"]["status"] == "ditimpa"
    assert plan["refs/tags/v1:refs/tags/v1"]["status"] == "baru"


def test_push_json_needs_dry_run(repo, remote, capsys):
    assert main(["push", "--json", "--yes"]) == 2
    assert "--dry-run" in capsys.readouterr().err


def test_push_refuses_to_overwrite_newer_remote_commits(repo, remote, tmp_path_factory, capsys):
    theirs = make_lease_stale(repo, remote, tmp_path_factory)
    assert main(["rewrite", "--yes"]) == 0
    capsys.readouterr()
    assert main(["push", "--yes"]) == 2
    assert "sudah berubah sejak fetch terakhir" in capsys.readouterr().err
    assert sh("git", "rev-parse", "main", cwd=remote) == theirs


def test_push_shows_each_ref_before_pushing(repo, remote, capsys):
    assert main(["rewrite", "--yes"]) == 0
    capsys.readouterr()
    assert main(["push", "--yes"]) == 0
    out = capsys.readouterr().out
    assert "refs/heads/main:refs/heads/main  (ditimpa)" in out
    assert out.index("(ditimpa)") < out.index("Push selesai")


def test_push_with_tags_lists_new_tags_in_the_plan(repo, remote, capsys):
    assert main(["rewrite", "--yes"]) == 0
    capsys.readouterr()
    assert main(["push", "--tags", "--yes"]) == 0
    assert "refs/tags/v1:refs/tags/v1  (baru)" in capsys.readouterr().out
    assert sh("git", "rev-parse", "v1^{}", cwd=remote) == sh("git", "rev-parse", "v1^{}", cwd=repo)


@pytest.mark.parametrize("cmd", [["backup", "show"], ["backup", "verify"], ["backup", "drop", "--yes"], ["restore"]])
def test_unknown_backup_name_lists_the_existing_ones(repo, capsys, cmd):
    assert main(["backup", "create"]) == 0
    name = backup.list_backups()[0]
    capsys.readouterr()
    assert main([*cmd, "bukan-backup"]) == 2
    err = capsys.readouterr().err
    assert "'bukan-backup' tidak ada" in err and name in err


def test_unknown_backup_name_without_any_backup(repo, capsys):
    assert main(["backup", "show", "bukan-backup"]) == 2
    assert "belum punya backup" in capsys.readouterr().err


@pytest.mark.parametrize("flag", ["--name", "--email"])
def test_empty_identity_flag_is_refused(repo, capsys, flag):
    assert main(["rewrite", "--dry-run", flag, ""]) == 2
    assert f"{flag} kosong" in capsys.readouterr().err


def test_restore_dry_run_flags_a_backup_without_an_after_record(repo, capsys):
    assert main(["rewrite", "--yes"]) == 0
    ts = backup.list_backups()[0]
    for ref in backup.after_refs(ts):
        sh("git", "update-ref", "-d", f"{backup.AFTER}/{ts}/{ref.removeprefix('refs/')}", cwd=repo)
    capsys.readouterr()
    assert main(["restore", "--dry-run"]) == 0
    assert "versi lama gitclaim" in capsys.readouterr().out
    assert main(["restore", "--dry-run", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["new_work_by"] == "date"


def test_restore_dry_run_json_says_new_work_is_found_by_reachability(repo, capsys):
    assert main(["rewrite", "--yes"]) == 0
    capsys.readouterr()
    assert main(["restore", "--dry-run", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["new_work_by"] == "reachability"
    assert main(["restore", "--dry-run"]) == 0
    assert "versi lama gitclaim" not in capsys.readouterr().out


def test_backup_show_lists_the_rewritten_tips(repo, capsys):
    assert main(["backup", "create"]) == 0
    manual = backup.list_backups()[0]
    capsys.readouterr()
    assert main(["backup", "show", manual]) == 0
    assert "Sesudah rewrite" not in capsys.readouterr().out  # backup manual: sesudahnya sama dengan isinya
    assert main(["rewrite", "--yes"]) == 0
    ts = backup.list_backups()[-1]
    capsys.readouterr()
    assert main(["backup", "show", ts]) == 0
    out = capsys.readouterr().out
    head = sh("git", "rev-parse", "HEAD", cwd=repo)
    assert "Sesudah rewrite" in out and f"{head[:12]}  refs/heads/main" in out.split("Sesudah rewrite")[1]
