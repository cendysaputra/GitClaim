"""Helper untuk bikin repo git sementara di test."""

import os
import subprocess

ME = ("Budi", "budi@example.com")
CLAUDE = ("Claude", "noreply@anthropic.com")
COPILOT = ("Copilot", "198982749+Copilot@users.noreply.github.com")
DEPENDABOT = ("dependabot[bot]", "49699333+dependabot[bot]@users.noreply.github.com")


def sh(*args, cwd, env=None):
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, **(env or {})}).stdout.strip()


def commit(repo, fname, msg, author=None, committer=None, date=None):
    (repo / fname).write_text(fname)
    sh("git", "add", fname, cwd=repo)
    env = {}
    if author:
        env.update(GIT_AUTHOR_NAME=author[0], GIT_AUTHOR_EMAIL=author[1])
    if committer:
        env.update(GIT_COMMITTER_NAME=committer[0], GIT_COMMITTER_EMAIL=committer[1])
    if date:
        env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    sh("git", "commit", "-q", "-m", msg, cwd=repo, env=env)


def log(repo):
    return sh("git", "log", "--format=%an|%ae|%cn|%ce|%B%x00", cwd=repo)


def init_repo(path):
    sh("git", "init", "-q", "-b", "main", cwd=path)
    sh("git", "config", "user.name", ME[0], cwd=path)
    sh("git", "config", "user.email", ME[1], cwd=path)
    sh("git", "config", "commit.gpgsign", "false", cwd=path)
    sh("git", "config", "tag.gpgsign", "false", cwd=path)
    return path
