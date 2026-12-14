"""Rewrite history pakai git-filter-repo sebagai library."""

from __future__ import annotations

import os

from gitclaim.detect import Meta, Rules, transform


def _d(b: bytes) -> str:
    return b.decode("utf-8", errors="surrogateescape")


def _e(s: str) -> bytes:
    return s.encode("utf-8", errors="surrogateescape")


def run(repo: str, refs: list[str], rules: Rules, me_name: str, me_email: str) -> int:
    import git_filter_repo as fr

    changed = 0

    def commit_callback(commit, _metadata):
        nonlocal changed
        meta = Meta(
            _d(commit.author_name), _d(commit.author_email),
            _d(commit.committer_name), _d(commit.committer_email),
            _d(commit.message),
        )
        ch = transform(meta, rules, me_name, me_email)
        if not ch.changed:
            return
        changed += 1
        commit.author_name, commit.author_email = _e(ch.new.author_name), _e(ch.new.author_email)
        commit.committer_name, commit.committer_email = _e(ch.new.committer_name), _e(ch.new.committer_email)
        commit.message = _e(ch.new.message)

    args = fr.FilteringOptions.parse_args(
        ["--force", "--quiet", "--replace-refs", "delete-no-add", "--refs", *refs]
    )
    cwd = os.getcwd()
    os.chdir(repo)
    try:
        fr.RepoFilter(args, commit_callback=commit_callback).run()
    finally:
        os.chdir(cwd)
    return changed
