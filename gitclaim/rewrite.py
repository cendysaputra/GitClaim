"""Rewrite history pakai git-filter-repo sebagai library."""

from __future__ import annotations

import os

from gitclaim.detect import Meta, Rules, transform, transform_tag


def _d(b: bytes) -> str:
    return b.decode("utf-8", errors="surrogateescape")


def _e(s: str) -> bytes:
    return s.encode("utf-8", errors="surrogateescape")


def run(repo: str, refs: list[str], rules: Rules, me_name: str, me_email: str, tags: bool = True) -> tuple[int, int]:
    """Rewrite commit (dan tag annotated kalau `tags`). Return (jumlah commit, jumlah tag) yang diubah."""
    import git_filter_repo as fr

    changed = 0
    changed_tags = 0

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

    def tag_callback(tag, _metadata):
        nonlocal changed_tags
        if not tags:
            return
        ch = transform_tag(_d(tag.tagger_name or b""), _d(tag.tagger_email or b""), _d(tag.message),
                           rules, me_name, me_email)
        if not ch.changed:
            return
        changed_tags += 1
        if tag.tagger_name:
            tag.tagger_name, tag.tagger_email = _e(ch.new.author_name), _e(ch.new.author_email)
        tag.message = _e(ch.new.message)

    args = fr.FilteringOptions.parse_args(
        ["--force", "--quiet", "--replace-refs", "delete-no-add", "--refs", *refs]
    )
    cwd = os.getcwd()
    os.chdir(repo)
    try:
        fr.RepoFilter(args, commit_callback=commit_callback, tag_callback=tag_callback).run()
    finally:
        os.chdir(cwd)
    return changed, changed_tags
