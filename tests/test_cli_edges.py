"""Jalur jarang: repo bersih, identitas kosong, batal, restore yang salah."""

import io
import sys

from gitclaim.cli import main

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
