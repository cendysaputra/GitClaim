import builtins

import pytest

from gitclaim import rewrite
from gitclaim.gitutil import GitError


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
