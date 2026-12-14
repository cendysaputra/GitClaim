from gitclaim import mailmap
from gitclaim.detect import Rules
from gitclaim.gitutil import read_commits

from .helpers import ME


def test_ai_identities_and_entries(repo):
    ids = mailmap.ai_identities(read_commits(["main"]), Rules.load())
    assert ids == [("Copilot", "198982749+Copilot@users.noreply.github.com")]
    assert mailmap.entries(ids, *ME) == [
        "Budi <budi@example.com> Copilot <198982749+Copilot@users.noreply.github.com>"
    ]


def test_merge_into_is_idempotent(tmp_path):
    f = tmp_path / ".mailmap"
    f.write_text("A <a@x> B <b@x>\n")
    assert mailmap.merge_into(f, ["A <a@x> B <b@x>", "A <a@x> C <c@x>"]) == ["A <a@x> C <c@x>"]
    assert mailmap.merge_into(f, ["A <a@x> C <c@x>"]) == []
    assert f.read_text().splitlines() == ["A <a@x> B <b@x>", "A <a@x> C <c@x>"]


def test_missing_lines(tmp_path):
    path = tmp_path / ".mailmap"
    assert mailmap.missing(path, ["a", "b"]) == ["a", "b"]
    path.write_text("a\n")
    assert mailmap.missing(path, ["a", "b"]) == ["b"]
