"""Jalur jarang: repo bersih, identitas kosong, batal, restore yang salah."""
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

from gitclaim import backup, hook
from gitclaim.cli import main
from gitclaim.gitutil import GitError, explain
from gitclaim.push import redact_text, redact_url

from .helpers import commit, sh


def test_clean_history_reports_nothing(empty_repo, capsys):
    commit(empty_repo, "a.txt", "feat: plain human commit")
    assert main(["scan", "--summary"]) == 0
    assert "Tidak ada jejak AI." in capsys.readouterr().out
    assert main(["rewrite", "--yes"]) == 0
    assert "Tidak ada yang diubah" in capsys.readouterr().out
    assert main(["mailmap"]) == 0
    assert "Tidak ada identitas AI" in capsys.readouterr().out


def test_rewrite_without_identity_is_an_error(repo, monkeypatch, capsys):
    sh("git", "config", "--unset", "user.name", cwd=repo)
    sh("git", "config", "--unset", "user.email", cwd=repo)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(repo / "nope"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    assert main(["rewrite", "--yes"]) == 2
    assert "Identitas kosong" in capsys.readouterr().err


@pytest.mark.parametrize(("name", "email"), [
    ("Budi <budi@example.com>", "budi@example.com"),
    ("Budi", "budi@example.com>"),
    ("Budi\nCommitter: x", "budi@example.com"),
])
def test_identity_that_would_break_commit_headers_is_refused(repo, capsys, name, email):
    head = sh("git", "rev-parse", "HEAD", cwd=repo)
    assert main(["rewrite", "--yes", "--name", name, "--email", email]) == 2
    assert "merusak header commit" in capsys.readouterr().err
    assert sh("git", "rev-parse", "HEAD", cwd=repo) == head


def test_rewrite_without_a_terminal_needs_yes(repo, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    head = sh("git", "rev-parse", "HEAD", cwd=repo)
    assert main(["rewrite"]) == 1
    out = capsys.readouterr().out
    assert "Pakai --yes" in out and "Batal." in out
    assert sh("git", "rev-parse", "HEAD", cwd=repo) == head


def test_restore_unknown_backup_and_dirty_tree(repo, capsys):
    assert main(["restore"]) == 0
    assert "Belum ada backup." in capsys.readouterr().out
    assert main(["rewrite", "--yes"]) == 0
    assert main(["restore", "nope"]) == 2
    assert "tidak ada" in capsys.readouterr().err
    (repo / "a.txt").write_text("dirty")
    assert main(["restore"]) == 2
    assert "tidak bersih" in capsys.readouterr().err


def test_hook_install_refuses_a_foreign_hook(repo, capsys):
    path = hook.hooks_dir() / "commit-msg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\nexit 0\n")
    assert main(["hook", "install"]) == 2
    assert "--force" in capsys.readouterr().err
    assert main(["hook", "uninstall"]) == 0
    assert "tidak terpasang" in capsys.readouterr().out
    assert path.read_text() == "#!/bin/sh\nexit 0\n"


def test_backup_list_and_drop_cancelled(repo, monkeypatch, capsys):
    assert main(["backup", "list"]) == 0
    assert "Belum ada backup." in capsys.readouterr().out
    assert main(["rewrite", "--yes"]) == 0

    [ts] = backup.list_backups()
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    assert main(["backup", "drop", ts]) == 1
    assert backup.list_backups() == [ts]


def test_push_with_tags_and_cancelled_push(repo, remote, monkeypatch):
    assert main(["rewrite", "--yes"]) == 0
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    assert main(["push"]) == 1
    assert main(["push", "--tags", "--yes"]) == 0
    assert "refs/tags/v1" in sh("git", "ls-remote", "--tags", str(remote), cwd=repo)


def test_repo_without_commits_is_a_clear_error(empty_repo, capsys):
    assert main(["scan"]) == 2
    err = capsys.readouterr().err
    assert "belum punya commit" in err
    assert "usage: git rev-list" not in err


def test_config_works_outside_a_repo(tmp_path, monkeypatch, capsys, isolated_user_config):
    monkeypatch.chdir(tmp_path)
    assert main(["config", "path"]) == 0
    out = capsys.readouterr().out
    assert str(isolated_user_config) in out and "tidak di dalam repo git" in out
    assert main(["config", "init"]) == 2
    assert "--user" in capsys.readouterr().err
    assert main(["config"]) == 0
    assert "Tidak ada config" in capsys.readouterr().out.splitlines()[-1]
    assert main(["config", "init", "--user"]) == 0
    assert main(["config"]) == 0
    last = capsys.readouterr().out.splitlines()[-1]
    assert str(isolated_user_config) in last and "belum ada key yang aktif" in last


def test_backup_create_needs_a_commit(empty_repo, capsys):
    assert main(["backup", "create"]) == 2
    assert "belum punya commit" in capsys.readouterr().err


def test_no_config_ignores_config_files(repo, capsys):
    (repo / ".gitclaim.toml").write_text('only = ["copilot"]\n')
    assert main(["scan", "--summary"]) == 0
    assert "claude" not in capsys.readouterr().out
    assert main(["--no-config", "scan", "--summary"]) == 0
    assert "claude" in capsys.readouterr().out


def test_hook_status_warns_about_a_deleted_python(repo, capsys):
    path = hook.install()
    path.write_text(path.read_text().replace(Path(sys.executable).as_posix(), "/nonexistent/python"))
    assert main(["hook", "status"]) == 0
    assert "sudah tidak ada" in capsys.readouterr().out


def test_restore_list_matches_backup_list(repo, capsys):
    assert main(["rewrite", "--yes"]) == 0
    capsys.readouterr()
    main(["restore", "--list"])
    from_restore = capsys.readouterr().out
    main(["backup", "list"])
    assert from_restore == capsys.readouterr().out
    assert " ref, " in from_restore


def test_backup_verify_reports_each_backup(repo, capsys):
    assert main(["backup", "verify"]) == 0
    assert "Belum ada backup." in capsys.readouterr().out
    good = backup.create()
    sh("git", "commit", "-q", "--allow-empty", "-m", "lagi", cwd=repo)
    bad = backup.create()
    backup.bundle_path(bad).unlink()
    assert main(["backup", "verify"]) == 1
    out = capsys.readouterr().out
    assert f"✓ {good}  utuh" in out
    assert f"✗ {bad}  bundle tidak ada" in out
    assert main(["backup", "verify", good]) == 0
    assert main(["backup", "verify", "19990101-000000"]) == 2


def test_scan_output_writes_the_report_to_a_file(repo, tmp_path, capsys):
    target = tmp_path / "laporan.json"
    assert main(["--color", "always", "scan", "--format", "json", "-o", str(target)]) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert f"Laporan ditulis ke {target}" in captured.err
    assert len(json.loads(target.read_text("utf-8"))) == 3
    text = tmp_path / "laporan.txt"
    assert main(["--color", "always", "scan", "--output", str(text)]) == 0
    assert "\033[" not in text.read_text("utf-8")


def test_scan_output_to_a_missing_folder_is_a_clean_error(repo, tmp_path, capsys):
    assert main(["scan", "-o", str(tmp_path / "tidak-ada" / "x.md")]) == 2
    assert "Tidak bisa menulis" in capsys.readouterr().err


def test_show_explains_one_commit(repo, capsys):
    assert main(["show", "HEAD~3"]) == 0
    out = capsys.readouterr().out
    assert "feat: b" in out
    assert "-Co-authored-by: Claude <noreply@anthropic.com>" in out
    assert "Co-authored-by: Ani" in out  # trailer manusia ikut sebagai konteks, tidak dihapus
    assert "tool: claude" in out
    assert main(["show", "HEAD~2"]) == 0
    out = capsys.readouterr().out
    assert "author:    Copilot" in out and "→  Budi <budi@example.com>" in out
    assert main(["show", "HEAD~4"]) == 0
    assert "Tidak ada jejak AI" in capsys.readouterr().out


def test_show_json_and_unknown_rev(repo, capsys):
    assert main(["show", "--json", "HEAD"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["changed"] and data["tools"] == ["claude"]
    assert data["message"] == "docs: e\n"
    assert main(["show", "bukan-rev"]) == 2
    assert "bukan commit" in capsys.readouterr().err


def test_patterns_tools_lists_names_only(capsys):
    assert main(["patterns", "--tools"]) == 0
    names = capsys.readouterr().out.split()
    assert names == sorted(names)
    assert {"claude", "copilot", "umum"} <= set(names)
    assert main(["patterns", "--tools", "--exclude", "claude"]) == 0
    assert "claude" not in capsys.readouterr().out.split()


def test_second_rewrite_is_a_no_op(repo, capsys):
    assert main(["rewrite", "--yes"]) == 0
    head = sh("git", "rev-parse", "HEAD", cwd=repo)
    backups = backup.list_backups()
    capsys.readouterr()
    assert main(["rewrite", "--yes"]) == 0
    assert "Tidak ada jejak AI" in capsys.readouterr().out
    assert sh("git", "rev-parse", "HEAD", cwd=repo) == head
    assert backup.list_backups() == backups  # tidak ada backup baru kalau tidak ada yang diubah


def test_rewrite_dry_run_json_plan(repo, capsys):
    head = sh("git", "rev-parse", "HEAD", cwd=repo)
    assert main(["rewrite", "--dry-run", "--json"]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert sh("git", "rev-parse", "HEAD", cwd=repo) == head
    by_subject = {item["subject"]: item for item in plan}
    assert by_subject["fix: c"]["author"] == ["Copilot <198982749+Copilot@users.noreply.github.com>",
                                              "Budi <budi@example.com>"]
    assert by_subject["feat: b"]["removed"][0].startswith("trailer (claude)")
    assert "Co-authored-by: Ani <ani@example.com>" in by_subject["feat: b"]["message"]
    assert main(["rewrite", "--json"]) == 2
    assert "hanya bisa dipakai bersama --dry-run" in capsys.readouterr().err


def test_scan_check_with_output_keeps_the_exit_code(repo, tmp_path, capsys):
    target = tmp_path / "laporan.md"
    assert main(["scan", "--check", "--format", "markdown", "-o", str(target)]) == 1
    assert target.read_text("utf-8").startswith("**GitClaim:** 3 dari 5 commit")
    assert capsys.readouterr().out == ""
    assert main(["scan", "--check", "--quiet", "-o", str(target)]) == 1
    assert capsys.readouterr().err == ""  # --quiet juga membisukan catatan "Laporan ditulis"


def test_patterns_match_reads_many_lines_from_stdin(capsys, monkeypatch):
    lines = "Claude <noreply@anthropic.com>\n\nAlice <alice@example.com>\nGenerated with Crush\n"
    monkeypatch.setattr("sys.stdin", io.StringIO(lines))
    assert main(["--color", "never", "patterns", "--match", "-"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 3
    assert out[0].startswith("✓ Claude <noreply@anthropic.com>  (identitas ai (claude)")
    assert out[1] == "· Alice <alice@example.com>"


def test_patterns_match_stdin_without_hits(capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("Alice <alice@example.com>\n"))
    assert main(["patterns", "--match", "-"]) == 1


def test_show_takes_several_commits(repo, capsys):
    assert main(["show", "HEAD~3", "HEAD~4"]) == 0
    out = capsys.readouterr().out
    assert "feat: b" in out and "Tidak ada jejak AI" in out
    assert out.count("gitclaim rewrite --dry-run") == 1
    assert main(["show", "--json", "HEAD~3", "HEAD~4"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert [d["changed"] for d in data] == [True, False]


def test_show_without_traces_has_no_rewrite_hint(repo, capsys):
    assert main(["show", "HEAD~4"]) == 0
    assert "rewrite --dry-run" not in capsys.readouterr().out


def test_backup_verify_json(repo, capsys):
    assert main(["backup", "verify", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {}
    good = backup.create()
    sh("git", "commit", "-q", "--allow-empty", "-m", "lagi", cwd=repo)
    bad = backup.create()
    backup.bundle_path(bad).unlink()
    assert main(["backup", "verify", "--json"]) == 1
    assert json.loads(capsys.readouterr().out) == {good: [], bad: ["bundle tidak ada"]}
    assert main(["backup", "verify", good, "--json"]) == 0


def test_escape_sequences_in_subjects_do_not_reach_the_terminal(repo, capsys):
    commit(repo, "esc.txt", "\x1b]0;judul palsu\x07\x1b[31mmerah\n\nCo-authored-by: Claude <noreply@anthropic.com>")
    capsys.readouterr()
    assert main(["scan"]) == 0
    out = capsys.readouterr().out
    assert "merah" in out
    assert "\x1b" not in out and "\x07" not in out


def test_escape_sequences_in_trailers_do_not_reach_the_terminal(repo, capsys):
    commit(repo, "esc2.txt", "biasa\n\nCo-authored-by: Claude \x1b[8m<noreply@anthropic.com>")
    capsys.readouterr()
    assert main(["scan"]) == 0
    assert main(["rewrite", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "noreply@anthropic.com" in out and "\x1b" not in out


def test_show_keeps_escape_sequences_out_of_the_diff(repo, capsys):
    commit(repo, "esc3.txt", "judul \x1b[5m\n\nisi \x1b[31m\nCo-authored-by: Claude <noreply@anthropic.com>",
           author=("Claude \x1b[1m", "noreply@anthropic.com"))
    capsys.readouterr()
    assert main(["show", "HEAD", "--name", "Budi", "--email", "budi@example.com"]) == 0
    out = capsys.readouterr().out
    assert "isi" in out and "Co-authored-by" in out
    assert "\x1b" not in out


def test_json_output_keeps_the_original_text(repo, capsys):
    commit(repo, "esc4.txt", "judul \x1b[31m\n\nCo-authored-by: Claude <noreply@anthropic.com>")
    capsys.readouterr()
    assert main(["scan", "--json"]) == 0
    items = json.loads(capsys.readouterr().out)
    assert any(item.get("subject") == "judul \x1b[31m" for item in items)


@pytest.mark.skipif(sys.platform == "win32", reason="pipe yang ditutup berperilaku lain di Windows")
def test_closed_pipe_does_not_print_a_traceback(repo):
    proc = subprocess.Popen([sys.executable, "-m", "gitclaim", "--no-config", "patterns", "--json"],
                            cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    proc.stdout.close()  # pembaca berhenti sebelum output pertama, seperti `| head -0`
    err = proc.stderr.read().decode()
    proc.wait(timeout=60)
    proc.stderr.close()
    assert "Traceback" not in err and "BrokenPipeError" not in err
    assert proc.returncode == 141


def test_escape_sequences_in_identities_stay_out_of_the_rewrite_plan(repo, capsys):
    commit(repo, "esc3.txt", "biasa", author=("Claude\x1b[8m", "noreply@anthropic.com"))
    capsys.readouterr()
    assert main(["rewrite", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "author:" in out and "Claude" in out
    assert "\x1b" not in out


def test_restore_named_backup_without_any_backups(repo, capsys):
    assert main(["restore", "20200101-000000"]) == 2
    assert "belum punya backup" in capsys.readouterr().err
    assert main(["restore"]) == 0
    assert "Belum ada backup." in capsys.readouterr().out


def test_patterns_match_stdin_strips_escape_sequences(capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("Claude \x1b[2J<noreply@anthropic.com>\nbiasa\x1b[31m\n"))
    assert main(["--color", "never", "patterns", "--match", "-"]) == 0
    out = capsys.readouterr().out
    assert "\x1b" not in out
    assert "noreply@anthropic.com" in out


def test_restore_refuses_during_an_unfinished_merge(repo, capsys):
    assert main(["backup", "create"]) == 0
    git_dir = Path(sh("git", "rev-parse", "--absolute-git-dir", cwd=repo))
    (git_dir / "MERGE_HEAD").write_text(sh("git", "rev-parse", "HEAD", cwd=repo) + "\n")
    capsys.readouterr()
    assert main(["restore"]) == 2
    assert "git merge --abort" in capsys.readouterr().err


def test_unfinished_bisect_points_to_bisect_reset(repo, capsys):
    git_dir = Path(sh("git", "rev-parse", "--absolute-git-dir", cwd=repo))
    (git_dir / "BISECT_LOG").write_text("")
    assert main(["rewrite"]) == 2
    err = capsys.readouterr().err
    assert "git bisect reset" in err and "--abort" not in err


@pytest.mark.parametrize(("marker", "how"), [
    ("applying", "git am --abort"),
    ("rebasing", "git rebase --abort"),
    (None, "git rebase --abort"),  # git lama tanpa penanda: tetap sarankan sesuatu yang masuk akal
])
def test_unfinished_am_and_apply_rebase_point_to_the_right_abort(repo, capsys, marker, how):
    git_dir = Path(sh("git", "rev-parse", "--absolute-git-dir", cwd=repo))
    (git_dir / "rebase-apply").mkdir()
    if marker:
        (git_dir / "rebase-apply" / marker).write_text("")
    assert main(["rewrite"]) == 2
    assert how in capsys.readouterr().err


@pytest.mark.parametrize(("url", "shown"), [
    ("https://ghp_rahasia@github.com/a/b.git", "https://***@github.com/a/b.git"),
    ("https://user:pass@example.com:8443/r.git", "https://***@example.com:8443/r.git"),
    ("https://github.com/a/b.git", "https://github.com/a/b.git"),
    ("git@github.com:a/b.git", "git@github.com:a/b.git"),
    ("ssh://git@example.com/r.git", "ssh://git@example.com/r.git"),
])
def test_redact_url(url, shown):
    assert redact_url(url) == shown


def test_redact_text_hides_every_url_credential():
    text = "fatal: unable to access 'https://ghp_a@github.com/x.git/' and HTTP://u:p@h/y\nremote: ok"
    assert redact_text(text) == "fatal: unable to access 'https://***@github.com/x.git/' and HTTP://***@h/y\nremote: ok"


def test_git_errors_are_printed_without_tokens_or_escape_codes(repo, capsys, monkeypatch):
    def fail(_args):
        raise GitError("remote: \x1b[2Jhalo\nfatal: unable to access 'https://ghp_rahasia@example.invalid/r.git/'")

    monkeypatch.setattr("gitclaim.cli.cmd_doctor", fail)
    assert main(["doctor"]) == 2
    err = capsys.readouterr().err
    assert "ghp_rahasia" not in err and "\x1b[2J" not in err
    assert "https://***@example.invalid" in err


def test_push_does_not_print_a_token_from_the_remote_url(repo, remote, capsys):
    # URL fetch memuat token (yang dicetak), push tetap ke remote lokal supaya test tidak butuh jaringan
    sh("git", "remote", "set-url", "origin", "https://ghp_rahasia@example.invalid/r.git", cwd=repo)
    sh("git", "remote", "set-url", "--push", "origin", str(remote), cwd=repo)
    capsys.readouterr()
    main(["push", "--dry-run"])
    out = capsys.readouterr().out
    assert "ghp_rahasia" not in out


@pytest.mark.parametrize("rev", ["mian", "main..mian", "mian...main", "^mian"])
def test_unknown_range_is_explained(repo, capsys, rev):
    assert main(["scan", "--range", rev]) == 2
    err = capsys.readouterr().err
    assert "'mian' bukan commit, branch, atau tag" in err
    assert "fatal:" not in err


@pytest.mark.parametrize("rev", ["main", "HEAD~2..main", "HEAD~2..", "v1...main"])
def test_valid_ranges_still_work(repo, rev):
    assert main(["scan", "--range", rev]) == 0


@pytest.mark.parametrize("argv", [
    ["clean-msg", "--range", "main", "MSG"],
    ["clean-msg", "--name", "Budi", "MSG"],
    ["patterns", "--since", "30d"],
    ["show", "--range", "main"],
    ["doctor", "--no-tags"],
    ["mailmap", "--messages-only"],
])
def test_options_a_command_does_not_use_are_rejected(argv, capsys):
    with pytest.raises(SystemExit) as e:
        main(argv)
    assert e.value.code == 2
    assert "argumen tidak dikenal" in capsys.readouterr().err


def test_shared_options_still_reach_the_commands_that_use_them(repo, capsys):
    assert main(["scan", "--range", "main", "--since", "30d", "--no-tags", "--identities-only"]) == 0
    assert main(["show", "--only", "claude", "--messages-only", "--name", "Budi", "--email", "b@example.com"]) == 0
    assert main(["mailmap", "--range", "main", "--json"]) == 0
    assert main(["patterns", "--only", "claude", "--tools"]) == 0
    capsys.readouterr()


@pytest.mark.parametrize("argv", [
    ["scan"],
    ["rewrite", "--dry-run", "--name", "Budi", "--email", "budi@example.com"],
    ["hook", "install"],
    ["backup", "list"],
])
def test_outside_a_repo_the_error_says_so(argv, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    assert main(argv) == 2
    err = capsys.readouterr().err
    assert "bukan repo git" in err
    assert "fatal:" not in err


@pytest.mark.parametrize("argv", [
    ["rewrite", "--yes", "--name", "Budi", "--email", "budi@example.com"],
    ["restore", "--yes"],
])
def test_inside_the_git_dir_the_error_names_the_work_tree(repo, monkeypatch, capsys, argv):
    if argv[0] == "restore":
        backup.create()
    monkeypatch.chdir(repo / ".git")
    assert main(argv) == 2
    err = capsys.readouterr().err
    assert "butuh working tree" in err
    assert "fatal:" not in err


def test_bare_repo_rewrite_names_the_work_tree(repo, tmp_path, monkeypatch, capsys):
    bare = tmp_path / "bare.git"
    sh("git", "clone", "-q", "--bare", str(repo), str(bare), cwd=tmp_path)
    monkeypatch.chdir(bare)
    assert main(["rewrite", "--yes", "--name", "Budi", "--email", "budi@example.com"]) == 2
    assert "repo bare" in capsys.readouterr().err


def test_explain_leaves_unknown_git_errors_alone():
    assert explain(GitError("git push gagal:\nremote rejected")) is None
