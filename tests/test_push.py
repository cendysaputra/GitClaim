from gitclaim import push


def fake_git(outputs):
    calls = []

    def run(*args, check=True):
        calls.append(args)
        return outputs.pop(0)

    return run, calls


def test_push_plan_reads_porcelain_lines(monkeypatch):
    porcelain = (b"To github.com:me/repo.git\n"
                 b"+\trefs/heads/main:refs/heads/main\tforced update\n"
                 b"*\trefs/heads/new:refs/heads/new\t[new branch]\n"
                 b"!\trefs/heads/old:refs/heads/old\t[rejected] (stale info)\n"
                 b"Done\n")
    run, calls = fake_git([porcelain])
    monkeypatch.setattr(push, "git", run)
    plan = push.push_plan("origin", ["main", "new", "old"], tags=False)
    assert [p["status"] for p in plan] == ["ditimpa", "baru", "ditolak"]
    assert plan[2]["reason"] == "[rejected] (stale info)"
    assert len(calls) == 1
    assert "--force-with-lease" in calls[0]


def test_push_plan_adds_tags_with_a_second_dry_run(monkeypatch):
    run, calls = fake_git([b"=\trefs/heads/main:refs/heads/main\t[up to date]\n",
                           b"+\trefs/tags/v1:refs/tags/v1\tforced update\n"])
    monkeypatch.setattr(push, "git", run)
    plan = push.push_plan("origin", ["main"], tags=True)
    assert [(p["ref"], p["status"]) for p in plan] == [
        ("refs/heads/main:refs/heads/main", "sudah sama"), ("refs/tags/v1:refs/tags/v1", "ditimpa")]
    assert "--tags" in calls[1]


def test_push_plan_ignores_lines_that_are_not_ref_updates(monkeypatch):
    run, _ = fake_git([b"\xff garbage\n?\tweird\n \n"])
    monkeypatch.setattr(push, "git", run)
    assert push.push_plan("origin", ["main"], tags=False) == []


def test_stale_lease_message_names_the_remote():
    msg = push.stale_lease_message("upstream")
    assert "git fetch upstream" in msg
