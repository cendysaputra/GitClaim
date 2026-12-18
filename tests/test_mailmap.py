from gitclaim import mailmap
from gitclaim.cli import main
from gitclaim.detect import Meta, Rules
from gitclaim.gitutil import Commit, read_commits

from .helpers import ME, commit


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


def test_committer_identities_are_collected_once():
    def cm(author, committer):
        return Commit(sha="0" * 40, meta=Meta(*author, *committer, "x\n"), committed_at=0, signed=False)

    claude = ("Claude", "noreply@anthropic.com")
    ani = ("Ani", "ani@example.com")
    commits = [cm(ani, claude), cm(claude, claude), cm(ani, ani)]
    assert mailmap.ai_identities(commits, Rules.load()) == [claude]


def test_merge_into_creates_the_file(tmp_path):
    f = tmp_path / ".mailmap"
    assert mailmap.merge_into(f, ["A <a@x> B <b@x>"]) == ["A <a@x> B <b@x>"]
    assert f.read_text() == "A <a@x> B <b@x>\n"
    assert mailmap.merge_into(tmp_path / "kosong", []) == []
    assert not (tmp_path / "kosong").exists()


def test_mailmap_output_has_no_escape_sequences(repo, capsys):
    commit(repo, "esc.txt", "x", author=("Claude \x1b[2J", "noreply@anthropic.com"))
    capsys.readouterr()
    main(["mailmap"])
    main(["mailmap", "--check"])
    out = capsys.readouterr().out
    assert "noreply@anthropic.com" in out and "\x1b" not in out


def test_merge_into_keeps_latin1_bytes_and_crlf(tmp_path):
    f = tmp_path / ".mailmap"
    f.write_bytes(b"Jos\xe9 <j@x> Jose <j@y>\r\n# komentar\r\n")
    assert mailmap.merge_into(f, ["A <a@x> B <b@x>"]) == ["A <a@x> B <b@x>"]
    assert f.read_bytes() == b"Jos\xe9 <j@x> Jose <j@y>\r\n# komentar\r\nA <a@x> B <b@x>\r\n"


def test_merge_into_adds_a_missing_final_newline(tmp_path):
    f = tmp_path / ".mailmap"
    f.write_bytes(b"A <a@x> B <b@x>")
    mailmap.merge_into(f, ["A <a@x> C <c@x>"])
    assert f.read_bytes() == b"A <a@x> B <b@x>\nA <a@x> C <c@x>\n"


def test_check_reads_a_mailmap_that_is_not_utf8(repo, capsys):
    (repo / ".mailmap").write_bytes(b"Jos\xe9 <j@x> Jose <j@y>\n")
    assert main(["mailmap", "--check"]) == 1
    assert "Copilot" in capsys.readouterr().out


LINE = "Budi <budi@example.com> Claude <noreply@anthropic.com>"


def test_existing_entry_with_other_spacing_or_case_counts(tmp_path):
    f = tmp_path / ".mailmap"
    f.write_text("Budi  <budi@example.com>   claude <NoReply@Anthropic.com>  # dari tim\n")
    assert mailmap.missing(f, [LINE]) == []
    assert mailmap.merge_into(f, [LINE]) == []


def test_entry_without_a_commit_name_covers_every_name(tmp_path):
    f = tmp_path / ".mailmap"
    f.write_text("Budi <budi@example.com> <noreply@anthropic.com>\n")
    assert mailmap.missing(f, [LINE, "Budi <budi@example.com> Claude Code <noreply@anthropic.com>"]) == []


def test_name_only_entry_and_other_names_are_still_missing(tmp_path):
    f = tmp_path / ".mailmap"
    # satu email = cuma nama yang diganti, email AI tetap tampil
    f.write_text("Budi <noreply@anthropic.com>\nBudi <budi@example.com> Claude Code <noreply@anthropic.com>\n")
    assert mailmap.missing(f, [LINE]) == [LINE]


def test_hash_inside_a_name_is_part_of_the_name(tmp_path):
    """git check-mailmap memetakan "Bot#1 <bot@x>" lewat baris ini; jangan sampai ditambah lagi."""
    f = tmp_path / ".mailmap"
    f.write_text("Me <me@x> Bot#1 <bot@x>\n")
    assert mailmap.missing(f, ["Me <me@x> Bot#1 <BOT@x>"]) == []


def test_commented_out_entry_does_not_count(tmp_path):
    f = tmp_path / ".mailmap"
    f.write_text("# Me <me@x> Bot <bot@x>\n")
    assert mailmap.missing(f, ["Me <me@x> Bot <bot@x>"]) == ["Me <me@x> Bot <bot@x>"]
