"""CLI GitClaim: scan, rewrite, restore, push."""

from __future__ import annotations

import argparse
import contextlib
import difflib
import json
import os
import re
import sys
import time
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import IO

from gitclaim import __version__, argparse_id, backup, completion, doctor, hook, mailmap, message, rewrite
from gitclaim import config as cfgmod
from gitclaim.dates import ago, parse_since, parse_until
from gitclaim.detect import (
    Change,
    PatternError,
    Rules,
    clean_message,
    header_breakers,
    split_ident,
    transform,
    transform_tag,
)
from gitclaim.gitutil import (
    Commit,
    GitError,
    commit_refs,
    config,
    current_branch,
    detached_head_unreferenced,
    explain,
    git,
    git_text,
    head_is_born,
    in_progress_operation,
    is_clean,
    is_shallow,
    local_refs,
    object_format,
    other_worktrees,
    read_commit,
    read_commits,
    read_tags,
    remote_reachable,
    symbolic_refs,
    toplevel,
    unrewritten_refs,
)
from gitclaim.push import push_plan, redact_text, redact_url, stale_lease_message
from gitclaim.report import (
    CommitHits,
    TagHits,
    human_size,
    ident,
    iso_date,
    markdown_report,
    message_diff,
    scan_items,
    subject,
    summarize,
    terminal_safe,
    write_csv,
)


def use_color(stream: IO[str] | None = None, env: Mapping[str, str] | None = None) -> bool:
    """Warna aktif di terminal; NO_COLOR mematikan, FORCE_COLOR memaksa (lihat no-color.org)."""
    env = os.environ if env is None else env
    if env.get("NO_COLOR"):
        return False
    if env.get("FORCE_COLOR"):
        return True
    stream = sys.stdout if stream is None else stream
    return hasattr(stream, "isatty") and stream.isatty() and env.get("TERM") != "dumb"


C = use_color()


def c(code: str, s: str) -> str:
    return f"\033[{code}m{s}\033[0m" if C else s


def diff_line(line: str) -> str:
    """Satu baris unified diff, diwarnai: merah untuk dihapus, hijau untuk ditambah, redup untuk konteks."""
    return c("31" if line.startswith("-") else "32" if line.startswith("+") else "2", terminal_safe(line))


def emit_json(data: object) -> None:
    """Cetak JSON yang rapi; teks non-ASCII dibiarkan apa adanya."""
    print(json.dumps(data, ensure_ascii=False, indent=2))


def warn(s: str) -> None:
    print(c("33", "! " + s))


# Exit code: 0 = beres, 1 = ada temuan (--check, doctor) atau dibatalkan, 2 = error.
EXIT_OK, EXIT_FOUND, EXIT_ERROR = 0, 1, 2


class CliError(Exception):
    """Kesalahan yang dilaporkan ke pengguna dengan exit code 2."""


def die(s: str) -> int:
    print(c("31", "✗ " + s), file=sys.stderr)
    return EXIT_ERROR


YES = {"ya", "y", "yes", "iya"}


def confirm(prompt: str, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        print("Butuh konfirmasi tapi stdin bukan terminal. Pakai --yes.")
        return False
    try:
        answer = input(f"{prompt} Ketik 'ya' untuk lanjut: ")
    except EOFError:
        return False
    return answer.strip().lower() in YES


def short_list(items: list[str], limit: int = 5) -> str:
    """'a, b, c' atau 'a, b, c, d, e, dan 3 lainnya' untuk daftar panjang."""
    if len(items) <= limit:
        return ", ".join(items)
    return f"{', '.join(items[:limit])}, dan {len(items) - limit} lainnya"


def split_csv(values: list[str] | None) -> list[str]:
    return [v.strip() for item in values or [] for v in item.split(",") if v.strip()]


def load_rules(args: argparse.Namespace) -> Rules:
    rules = Rules.load(args.patterns, args.include_bots)
    if args.only or args.exclude:
        rules = rules.restrict(split_csv(args.only), split_csv(args.exclude))
    if getattr(args, "identities_only", False):
        rules = replace(rules, fix_messages=False)
    if getattr(args, "messages_only", False):
        rules = replace(rules, fix_identities=False)
    return rules


def scope_of(args: argparse.Namespace) -> list[str]:
    if not args.range:
        refs = commit_refs()
        if detached_head_unreferenced():
            refs.append("HEAD")  # commit lepas di HEAD ikut dipindai, jangan sampai luput tanpa kabar
        if not refs:
            raise CliError("Repo ini belum punya commit, belum ada yang bisa diproses.")
        return refs
    if len(args.range) > 1 and any(".." in r or r.startswith("^") for r in args.range):
        # git menggabungkan semua batas bawah, jadi `a..b c..d` tidak sama dengan gabungan dua range.
        raise CliError("--range berkali-kali hanya untuk nama branch/ref. Pakai satu --range untuk rentang a..b.")
    for rev in args.range:
        check_range(rev)
    return list(args.range)


RANGE_SPLIT_RE = re.compile(r"\.\.\.?")


def check_range(rev: str) -> None:
    """Pastikan tiap ujung --range (main, a..b, a...b, ^a) ada, supaya salah ketik dijawab dengan pesan yang jelas."""
    for part in RANGE_SPLIT_RE.split(rev.removeprefix("^")):
        if part and not git_text("rev-parse", "--verify", "--quiet", f"{part}^{{commit}}", check=False):
            raise CliError(f"--range {rev}: '{part}' bukan commit, branch, atau tag di repo ini.")


def identity(args: argparse.Namespace, rules: Rules) -> tuple[str, str]:
    for flag, given in (("--name", args.name), ("--email", args.email)):
        if given is not None and not given.strip():
            raise CliError(f"{flag} kosong. Isi nilainya atau jangan pakai {flag} supaya git config yang dipakai.")
    name = args.name or config("user.name")
    email = args.email or config("user.email")
    if not name or not email:
        raise CliError("Identitas kosong. Set git config user.name/user.email atau pakai --name/--email.")
    for label, value in (("Nama", name), ("Email", email)):
        if bad := header_breakers(value):
            shown = ", ".join(repr(ch) for ch in bad)
            raise CliError(f"{label} {value!r} memuat karakter yang merusak header commit ({shown}). "
                           "Tulis nama dan email tanpa < > atau baris baru, "
                           "mis. --name 'Budi' --email budi@example.com")
    if rules.classify(name, email):
        raise CliError(f"Identitas target '{name} <{email}>' sendiri cocok dengan pola AI. "
                       "Pakai --name/--email dengan identitas kamu.")
    return name, email


def preview_identity(args: argparse.Namespace) -> tuple[str, str]:
    """Identitas pengganti untuk perintah read-only; boleh kosong karena tidak ada yang ditulis."""
    return args.name or config("user.name") or "you", args.email or config("user.email") or "you@example.com"


def commits_in_scope(args: argparse.Namespace) -> list[Commit]:
    """Commit dari --range (atau semua ref lokal), dibatasi --since/--until kalau ada."""
    return [cm for cm in read_commits(scope_of(args)) if in_window(args, cm.committed_at)]


def in_window(args: argparse.Namespace, when: int) -> bool:
    """True kalau `when` ada di antara --since dan --until (keduanya inklusif)."""
    since, until = args.since, getattr(args, "until", None)
    return (since is None or when >= since) and (until is None or when <= until)


def analyze(args: argparse.Namespace, rules: Rules, me: tuple[str, str]) -> tuple[list[Commit], CommitHits]:
    commits = commits_in_scope(args)
    hits = []
    for cm in commits:
        ch = transform(cm.meta, rules, *me)
        if ch.changed:
            hits.append((cm, ch))
    return commits, hits


def tags_in_scope(args: argparse.Namespace) -> bool:
    return not args.range and not args.no_tags


def analyze_tags(args: argparse.Namespace, rules: Rules, me: tuple[str, str]) -> TagHits:
    if not tags_in_scope(args):
        return []
    hits = []
    for t in read_tags():
        if not in_window(args, t.tagged_at):
            continue
        ch = transform_tag(t.tagger_name, t.tagger_email, t.message, rules, *me)
        if ch.changed:
            hits.append((t, ch))
    return hits


# ---------- commands ----------

def print_summary(hits: CommitHits, tag_hits: TagHits) -> None:
    """Ringkasan per tool: berapa commit/tag dan jenis jejaknya."""
    per_tool = summarize(hits, tag_hits)
    if not per_tool:
        print("Tidak ada jejak AI.")
        return
    width = max(len(t) for t in per_tool)
    for tool, row in per_tool.items():
        detail = ", ".join(f"{k} {v}" for k, v in sorted(row.items()) if k != "item")
        print(f"  {c('1', tool.ljust(width))}  {row['item']:>4} commit/tag  ({detail})")


def print_details(hits: CommitHits, tag_hits: TagHits, loose_head: bool = False) -> None:
    for cm, ch in hits:
        print(f"{c('36', cm.sha[:10])}  {terminal_safe(subject(cm.meta.message, 70))}")
        for r in ch.reasons:
            print(f"    - {terminal_safe(str(r))}")
    if tag_hits:
        print(f"\n{len(tag_hits)} tag annotated ada jejak AI:")
        for t, ch in tag_hits:
            print(c("36", terminal_safe(t.name)))
            for r in ch.reasons:
                print(f"    - {terminal_safe(str(r))}")
    if hits and loose_head:
        # rewrite menolak HEAD di commit lepas, jadi sebut langkah yang benar-benar bisa dijalankan
        print("\nHEAD ada di commit yang belum masuk branch. "
              "Lanjut: git switch -c NAMA, lalu gitclaim rewrite --dry-run")
    elif hits or tag_hits:
        print("\nLanjut: gitclaim rewrite --dry-run")


def cmd_scan(args: argparse.Namespace) -> int:
    if args.output is None:
        return scan_report(args)
    global C
    color, C = C, False  # kode warna tidak ikut masuk ke file
    try:
        with open(args.output, "w", encoding="utf-8", newline="") as f, contextlib.redirect_stdout(f):
            code = scan_report(args)
    except OSError as e:
        raise CliError(f"Tidak bisa menulis {args.output}: {e.strerror}") from None
    finally:
        C = color
    if not args.quiet:
        print(f"Laporan ditulis ke {args.output}", file=sys.stderr)
    return code


def scan_report(args: argparse.Namespace) -> int:
    rules = load_rules(args)
    me = preview_identity(args)
    commits, hits = analyze(args, rules, me)
    tag_hits = analyze_tags(args, rules, me)
    fmt = "json" if args.json else args.format
    if args.quiet:
        pass
    elif fmt == "json" and args.summary:
        summary = {"commits": len(commits), "commits_with_traces": len(hits), "tags_with_traces": len(tag_hits),
                   "tools": summarize(hits, tag_hits)}
        emit_json(summary)
    elif fmt == "json":
        emit_json(scan_items(hits, tag_hits))
    elif fmt == "markdown":
        print(markdown_report(commits, hits, tag_hits))
    elif fmt == "csv":
        write_csv(scan_items(hits, tag_hits), sys.stdout)
    else:
        tags = f" (plus {len(tag_hits)} tag annotated)" if tag_hits else ""
        print(f"Dicek {len(commits)} commit, {c('1', str(len(hits)))} ada jejak AI{tags}.\n")
        if args.summary:
            print_summary(hits, tag_hits)
        else:
            print_details(hits, tag_hits, loose_head=not args.range and detached_head_unreferenced())
    return EXIT_FOUND if args.check and (hits or tag_hits) else EXIT_OK


def show_json(cm: Commit, ch: Change) -> dict[str, object]:
    return {"sha": cm.sha, "subject": subject(cm.meta.message), "changed": ch.changed,
            "tools": ch.tools, "reasons": [str(r) for r in ch.reasons],
            "author": [ident(cm.meta, "author"), ident(ch.new, "author")],
            "committer": [ident(cm.meta, "committer"), ident(ch.new, "committer")],
            "message": ch.new.message}


def print_show(cm: Commit, ch: Change) -> None:
    print(c("36", cm.sha[:10]), terminal_safe(subject(cm.meta.message, 70)))
    if not ch.changed:
        print("Tidak ada jejak AI di commit ini.")
        return
    for role in ("author", "committer"):
        before, after = ident(cm.meta, role), ident(ch.new, role)
        if before != after:
            print(f"  {role + ':':<10} {terminal_safe(before)}  →  {terminal_safe(after)}")
    diff = message_diff(cm.meta.message, ch.new.message)
    if diff:
        print("  pesan:")
        for line in diff:
            print("    " + diff_line(line))
    print(f"  tool: {', '.join(ch.tools)}")


def cmd_show(args: argparse.Namespace) -> int:
    rules = load_rules(args)
    me = preview_identity(args)
    revs = args.rev or ["HEAD"]
    shown = [(cm, transform(cm.meta, rules, *me)) for cm in map(read_commit, revs)]
    if args.json:
        data = [show_json(cm, ch) for cm, ch in shown]
        emit_json(data[0] if len(data) == 1 else data)
        return 0
    for i, (cm, ch) in enumerate(shown):
        if i:
            print()
        print_show(cm, ch)
    if any(ch.changed for _, ch in shown):
        print("\nLihat semua commit yang akan diubah: gitclaim rewrite --dry-run")
    return 0


def print_plan(hits: CommitHits, tag_hits: TagHits) -> None:
    """Before/after per commit dan tag untuk rewrite."""
    for cm, ch in hits:
        o, n = cm.meta, ch.new
        print(c("36", cm.sha[:10]), terminal_safe(subject(o.message, 70)))
        for role in ("author", "committer"):
            before, after = ident(o, role), ident(n, role)
            if before != after:
                print(f"    {role + ':':<10} {terminal_safe(before)}  →  {terminal_safe(after)}")
        for r in ch.reasons:
            if not r.is_identity:
                print(f"    hapus {terminal_safe(str(r))}")
    for t, ch in tag_hits:
        print(c("36", f"tag {terminal_safe(t.name)}"))
        for r in ch.reasons:
            print(f"    {terminal_safe(str(r))}" if r.is_identity else f"    hapus {terminal_safe(str(r))}")


def plan_items(hits: CommitHits, tag_hits: TagHits) -> list[dict[str, object]]:
    """Rencana rewrite --dry-run --json: identitas sebelum/sesudah dan pesan baru per commit/tag."""
    items: list[dict[str, object]] = []
    for cm, ch in hits:
        items.append({"kind": "commit", "sha": cm.sha, "subject": subject(cm.meta.message), "tools": ch.tools,
                      "author": [ident(cm.meta, "author"), ident(ch.new, "author")],
                      "committer": [ident(cm.meta, "committer"), ident(ch.new, "committer")],
                      "removed": [str(r) for r in ch.reasons if not r.is_identity], "message": ch.new.message})
    for t, ch in tag_hits:
        items.append({"kind": "tag", "name": t.name, "sha": t.sha, "tools": ch.tools,
                      "tagger": [f"{t.tagger_name} <{t.tagger_email}>", ident(ch.new, "author")],
                      "removed": [str(r) for r in ch.reasons if not r.is_identity], "message": ch.new.message})
    return items


def stuck_tags_message(names: list[str]) -> str:
    """Tag annotated ke tree/blob: git-filter-repo hanya bisa me-rewrite tag yang ujungnya commit."""
    return (f"{len(names)} tag dengan jejak AI menunjuk ke tree/blob, bukan commit, jadi tidak bisa di-rewrite: "
            f"{short_list([terminal_safe(n) for n in names])}. Buat ulang tag itu manual "
            "(git tag -f -a NAMA OBJEK) kalau pesannya perlu dibersihkan.")


def pending_operation_message(op: str) -> str:
    """Pesan untuk merge/rebase/cherry-pick yang belum selesai; bisect diakhiri dengan reset, bukan --abort."""
    how = "git bisect reset" if op == "bisect" else f"git {op.split('/')[0]} --abort"
    return f"Ada {op} yang belum selesai. Selesaikan atau batalkan dulu ({how})."


def rewrite_blockers(scoped: bool = False) -> list[str]:
    """Kondisi repo yang membuat rewrite sungguhan ditolak; --dry-run cukup memperingatkannya.

    `scoped`: --range dipakai, jadi commit lepas di HEAD memang di luar yang diminta dan tidak menghalangi.
    """
    blockers = []
    if object_format() == "sha256":
        blockers.append("Repo ini memakai hash SHA-256, sedangkan git-filter-repo baru mendukung SHA-1. "
                        "Rewrite belum bisa dijalankan di repo ini; scan tetap bisa.")
    op = in_progress_operation()
    if op:
        blockers.append(pending_operation_message(op))
    if is_shallow():
        blockers.append("Repo ini shallow clone. Rewrite di history yang terpotong bisa merusak. "
                        "Jalankan `git fetch --unshallow` dulu.")
    if not is_clean():
        blockers.append("Working tree tidak bersih. Commit atau stash dulu.")
    if not scoped and detached_head_unreferenced():
        blockers.append("HEAD detached di commit yang tidak ada di branch atau tag mana pun, jadi commit itu tidak "
                        "ikut di-rewrite maupun di-backup. Buat branch dulu: `git switch -c NAMA`.")
    busy = [f"{branch} ({path})" for path, branch in other_worktrees()]
    if busy:
        blockers.append("Branch berikut sedang di-checkout di worktree lain dan working tree-nya akan tertinggal: "
                        f"{', '.join(busy)}. Tutup dulu dengan `git worktree remove`, atau checkout detached di sana.")
    return blockers


def cmd_rewrite(args: argparse.Namespace) -> int:
    if args.json and not args.dry_run:
        return die("--json hanya bisa dipakai bersama --dry-run.")
    rules = load_rules(args)
    me = identity(args, rules)
    blockers = rewrite_blockers(scoped=bool(args.range))
    if blockers and not args.dry_run:
        return die(blockers[0])
    commits, hits = analyze(args, rules, me)
    tag_hits = analyze_tags(args, rules, me)
    stuck = [t.name for t, _ in tag_hits if not t.on_commit]
    tag_hits = [(t, ch) for t, ch in tag_hits if t.on_commit]
    if args.json:
        emit_json(plan_items(hits, tag_hits))
        return 0
    if stuck:
        warn(stuck_tags_message(stuck))
    if not hits and not tag_hits:
        print("Tidak ada jejak AI yang bisa diubah." if stuck else "Tidak ada jejak AI. Tidak ada yang diubah.")
        return EXIT_FOUND if stuck else 0

    if args.summary:
        print_summary(hits, tag_hits)
    else:
        print_plan(hits, tag_hits)
    print(f"\n{len(hits)} dari {len(commits)} commit akan diubah. Hash commit setelahnya ikut berubah.")
    if tag_hits:
        print(f"{len(tag_hits)} tag annotated akan diubah.")

    pushed = remote_reachable()
    published = sum(cm.sha in pushed for cm, _ in hits)
    if published:
        warn(f"{published} commit yang akan diubah sudah ada di remote. Setelah rewrite perlu force-push.")
    signed = sum(cm.signed for cm in commits)
    if signed:
        warn(f"{signed} commit ber-signature (GPG/SSH) di scope. Signature-nya akan hilang setelah rewrite.")
    humans = {cm.meta.author_email for cm in commits
              if not rules.classify(cm.meta.author_name, cm.meta.author_email) and cm.meta.author_email != me[1]}
    if humans:
        warn(f"Ada {len(humans)} contributor manusia lain: {short_list(sorted(humans))}. "
             "Setelah force-push mereka harus clone ulang / rebase.")
    left_behind = unrewritten_refs()
    if "notes" in left_behind:
        warn("Ada git notes. Notes tetap menempel di commit lama dan tidak ikut pindah ke commit hasil rewrite.")
    if "stash" in left_behind:
        warn(f"Ada {left_behind['stash']} entri stash. Stash tetap berbasis commit lama (dengan jejak AI-nya); "
             "apply dulu sebelum rewrite, atau buang setelahnya.")

    if args.dry_run:
        for blocker in blockers:
            warn(f"Rewrite sungguhan akan ditolak: {blocker}")
        print("\n(dry-run: tidak ada yang diubah)")
        return 0
    rewrite.ensure_available()  # sebelum konfirmasi, supaya "ya" tidak berakhir dengan error instalasi
    if not confirm("\nRewrite history lokal?", args.yes):
        print("Batal.")
        return 1

    ts = backup.create()
    print(f"Backup dibuat: {ts}  (balikin: gitclaim restore {ts})")
    repo = toplevel()
    detached_head = None if current_branch() else git_text("rev-parse", "HEAD")
    changed, changed_tags = rewrite.run(repo, scope_of(args), rules, *me, tags=tags_in_scope(args),
                                        since=args.since, until=args.until)
    if detached_head:
        new_head = rewrite.move_detached_head(repo, detached_head)
        if new_head:
            print(f"HEAD (detached) dipindah ke versi barunya: {new_head[:10]}")
    if head_is_born():  # branch orphan yang belum punya commit tidak punya working tree untuk disegarkan
        git("reset", "--hard", "-q", "HEAD")
    backup.mark_after(ts)  # commit hasil rewrite ini bukan kerja baru kalau nanti di-restore

    _, left = analyze(args, rules, me)
    left_tags = [(t, ch) for t, ch in analyze_tags(args, rules, me) if t.on_commit]
    skipped = f" {len(stuck)} tag ke tree/blob dilewati." if stuck else ""
    print(c("32", f"✓ {changed} commit dan {changed_tags} tag di-rewrite."),
          f"Sisa jejak AI: {len(left) + len(left_tags)}.{skipped}")
    if args.range:
        _, everywhere = analyze(argparse.Namespace(**{**vars(args), "range": None}), rules, me)
        if outside := len(everywhere) - len(left):
            warn(f"Di luar --range masih ada {outside} commit dengan jejak AI, dipegang branch atau tag lain. "
                 "Lihat: gitclaim scan")
    print("Cek dulu (git log), lalu: gitclaim push")
    return EXIT_OK if not left and not left_tags and not stuck else EXIT_FOUND


def print_backups(names: list[str]) -> None:
    """Satu baris per backup: nama, jumlah ref, ukuran bundle."""
    for ts in names:
        bundle = backup.bundle_path(ts)
        kb = human_size(bundle.stat().st_size) if bundle.exists() else "tanpa bundle"
        made = backup.created_at(ts)
        age = f", {ago(time.time() - made)}" if made is not None else ""
        print(f"{ts}  {len(backup.saved_refs(ts))} ref, {kb}{age}")
    if not names:
        print("Belum ada backup.")


def print_restore_plan(plan: list[tuple[str, str | None, str]]) -> None:
    """Satu baris per ref: sha sekarang (atau 'tidak ada') -> sha di backup."""
    for ref, now, saved in plan:
        print(f"  {ref}: {(now or 'tidak ada')[:10]} -> {saved[:10]}")


def worktrees_left_behind(plan: list[tuple[str, str | None, str]]) -> list[str]:
    """Branch yang dipindah restore padahal di-checkout di worktree lain dengan isi file yang berbeda.

    Restore hanya memindah ref; working tree di sana tidak ikut berubah. Kalau tree-nya sama (rewrite hanya
    mengubah pesan dan identitas), tidak ada yang tertinggal.
    """
    busy = {f"refs/heads/{branch}": path for path, branch in other_worktrees()}
    stale = []
    for ref, now, saved in plan:
        if ref in busy and now:
            trees = git_text("rev-parse", f"{now}^{{tree}}", f"{saved}^{{tree}}", check=False).split()
            if len(trees) != 2 or trees[0] != trees[1]:
                stale.append(f"{ref.removeprefix('refs/heads/')} ({busy[ref]})")
    return stale


def warn_worktrees(plan: list[tuple[str, str | None, str]]) -> None:
    if stale := worktrees_left_behind(plan):
        warn(f"Isi file berbeda di branch yang di-checkout worktree lain: {short_list(stale)}. "
             "Working tree di sana tidak ikut berubah; cek dengan git status di sana, lalu git reset --hard "
             "kalau memang mau menyamakan.")


def warn_new_work(work: list[tuple[str, str]]) -> None:
    if not work:
        return
    warn(f"{len(work)} commit dibuat setelah backup ini dan akan lepas dari branch kalau di-restore:")
    for sha, subj in work[:10]:
        print(f"  {sha[:10]}  {terminal_safe(subj)}")
    if len(work) > 10:
        print(f"  ... dan {len(work) - 10} lagi")


def unknown_backup(name: str, names: list[str]) -> int:
    """Pesan yang sama untuk restore dan backup show/verify/drop: sebut backup yang ada."""
    if not names:
        return die(f"Backup '{name}' tidak ada. Repo ini belum punya backup.")
    return die(f"Backup '{name}' tidak ada. Pilihan: {', '.join(names)}")


def detached_head_origin() -> str | None:
    """Commit asal HEAD yang detached di commit hasil rewrite, supaya restore bisa memindahkannya balik."""
    if current_branch():
        return None
    return rewrite.original_of(toplevel(), git_text("rev-parse", "HEAD"))


def cmd_restore(args: argparse.Namespace) -> int:
    backups = backup.list_backups()
    if args.backup and not backups and not args.list:
        return unknown_backup(args.backup, backups)
    if args.list or not backups:
        print_backups(backups)
        return 0
    ts = args.backup or backups[-1]
    if ts not in backups:
        return unknown_backup(ts, backups)
    if args.json and not args.dry_run:
        return die("--json hanya untuk restore --dry-run.")
    if args.dry_run and args.json:
        refs = [{"ref": ref, "now": now, "backup": saved} for ref, now, saved in backup.plan_restore(ts)]
        emit_json({"backup": ts, "refs": refs, "untouched": backup.extra_refs(ts),
                   "new_work": [{"sha": sha, "subject": subj} for sha, subj in backup.new_work(ts)],
                   "new_work_by": "reachability" if backup.after_refs(ts) else "date",
                   "detached_head": detached_head_origin()})
        return 0
    if args.dry_run:
        plan = backup.plan_restore(ts)
        print_restore_plan(plan)
        print(f"{len(plan)} ref akan dikembalikan dari backup {ts}." if plan else "Semua ref sudah sama dengan backup.")
        extra = backup.extra_refs(ts)
        if extra:
            print(f"Tidak diubah (tidak ada di backup): {short_list(extra)}")
        warn_new_work(backup.new_work(ts))
        warn_worktrees(plan)
        if old_head := detached_head_origin():
            print(f"HEAD (detached) akan dikembalikan ke commit sebelum rewrite: {old_head[:10]}")
        if plan and not backup.after_refs(ts):
            warn("Backup ini dibuat versi lama gitclaim, jadi commit baru dikenali dari tanggalnya saja. "
                 "Commit bertanggal lebih tua dari backup bisa tidak terlihat; cek dulu dengan git log.")
        return 0
    op = in_progress_operation()
    if op:
        return die(pending_operation_message(op))
    if not is_clean():
        return die("Working tree tidak bersih. Commit atau stash dulu.")
    backup.recover(ts)  # isi backup harus ada di repo supaya commit baru bisa dihitung
    if (work := backup.new_work(ts)) and not args.yes:
        warn_new_work(work)
        return die("Restore dibatalkan supaya commit itu tidak lepas dari branch. Simpan dulu, "
                   "mis. git branch simpanan, lalu ulangi, atau pakai --yes kalau memang mau dibuang.")
    plan = backup.plan_restore(ts)
    backup.restore(ts)
    print_restore_plan(plan)
    if not plan:
        print("  Semua ref sudah sama dengan backup.")
    if current_branch():
        if head_is_born():
            git("reset", "--hard", "-q", "HEAD")
    elif old_head := detached_head_origin():
        git("update-ref", "--no-deref", "HEAD", old_head)
        git("reset", "--hard", "-q", "HEAD")
        print(f"HEAD (detached) dikembalikan ke commit sebelum rewrite: {old_head[:10]}")
    print(c("32", f"✓ Refs dikembalikan dari backup {ts}."))
    warn_worktrees(plan)
    extra = backup.extra_refs(ts)
    if extra:
        warn(f"{len(extra)} ref dibuat setelah backup ini dan tidak diubah: {short_list(extra)}")
    return 0


def cmd_mailmap(args: argparse.Namespace) -> int:
    rules = load_rules(args)
    me = identity(args, rules)
    ids = mailmap.ai_identities(commits_in_scope(args), rules)
    lines = mailmap.entries(ids, *me)
    if args.json:
        unmapped = set(mailmap.missing(Path(toplevel()) / ".mailmap", lines))
        emit_json([{"from": f"{name} <{email}>", "to": f"{me[0]} <{me[1]}>", "line": line,
                    "mapped": line not in unmapped}
                   for (name, email), line in zip(ids, lines, strict=True)])
        return 0
    if not lines:
        print("Tidak ada identitas AI di author/committer.")
        return 0
    if args.check:
        todo = mailmap.missing(Path(toplevel()) / ".mailmap", lines)
        for line in todo:
            print(terminal_safe(line))
        if todo:
            print(f"\n{len(todo)} identitas AI belum ada di .mailmap. Tambahkan: gitclaim mailmap --write",
                  file=sys.stderr)
            return EXIT_FOUND
        print(c("32", "✓ Semua identitas AI sudah dipetakan di .mailmap."))
        return 0
    if not args.write:
        print(terminal_safe("\n".join(lines)))
        print("\n# Simpan ke .mailmap: gitclaim mailmap --write", file=sys.stderr)
        return 0
    path = Path(toplevel()) / ".mailmap"
    added = mailmap.merge_into(path, lines)
    print(c("32", f"✓ {len(added)} baris ditambahkan ke {path}"))
    print("History tidak diubah. Cek: git shortlog -sne")
    return 0


def read_message_file(path: Path) -> str:
    """Isi file pesan commit; file yang tidak bisa dibaca jadi error yang jelas, bukan traceback."""
    try:
        return message.read_file(path)
    except OSError as e:
        raise CliError(f"Tidak bisa membaca {path}: {e.strerror}") from None


def cmd_clean_msg(args: argparse.Namespace) -> int:
    rules = load_rules(args)
    text = message.read_stdin() if str(args.file) == "-" else read_message_file(args.file)
    # `git commit -v` menaruh diff di bawah garis gunting; bagian itu dibuang git, jangan disentuh.
    comment = config("core.commentString") or config("core.commentChar") or "#"
    head, tail = message.split_scissors(text, comment)
    new, reasons = clean_message(head, rules)
    if args.diff:
        for line in message_diff(head, new):
            print(diff_line(line))
        return EXIT_FOUND if reasons else EXIT_OK
    new += tail
    if str(args.file) == "-":
        message.write_stdout(new)
    elif reasons and not args.check:
        message.write_file(args.file, new)
    verb = "ditemukan" if args.check else "hapus"
    for r in reasons:
        print(f"gitclaim: {verb} {terminal_safe(str(r))}", file=sys.stderr)
    if args.check and reasons:
        print("gitclaim: pesan commit masih memuat atribusi AI. Hapus baris di atas lalu commit lagi.",
              file=sys.stderr)
        return EXIT_FOUND
    return EXIT_OK


def cmd_hook(args: argparse.Namespace) -> int:
    if args.action == "install":
        backup = hook.backup_name(hook.hooks_dir() / "commit-msg") if hook.status() == "foreign" else None
        try:
            path = hook.install(force=args.force, mode=args.mode)
        except FileExistsError as e:
            return die(f"Sudah ada hook commit-msg lain di {e}. Pakai --force (hook lama disimpan sebagai .bak).")
        print(c("32", f"✓ Hook dipasang: {path}"))
        if backup:
            print(f"Hook lama disimpan sebagai {backup.name}.")
        print("Commit baru otomatis dibersihkan dari atribusi AI." if args.mode == "clean"
              else "Commit yang pesannya memuat atribusi AI akan ditolak.")
        return 0
    if args.action == "show":
        print(hook.script(args.mode), end="")
        return 0
    if args.action == "uninstall":
        if hook.uninstall():
            print(c("32", "✓ Hook GitClaim dilepas."))
        else:
            print("Hook GitClaim tidak terpasang.")
        return 0
    labels = {"installed": "terpasang", "foreign": "ada hook commit-msg lain (bukan GitClaim)", "absent": "tidak ada"}
    mode = hook.installed_mode()
    if args.json:
        emit_json({"status": hook.status(), "mode": mode, "path": str(hook.hooks_dir() / "commit-msg"),
                   "python_missing": hook.python_missing(), "python_lacks_gitclaim": hook.python_lacks_gitclaim()})
        return 0
    label = labels[hook.status()] + (f", mode {mode}" if mode else "")
    print(f"Hook commit-msg: {label} ({hook.hooks_dir() / 'commit-msg'})")
    if hook.python_missing():
        warn("Python yang dipakai hook ini sudah tidak ada. Pasang ulang: gitclaim hook install")
    elif hook.python_lacks_gitclaim():
        warn("gitclaim sudah tidak terpasang di Python yang dipakai hook ini. Pasang ulang: gitclaim hook install")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    checks = doctor.run(load_rules(args), args.name, args.email)
    failed = [ch for ch in checks if not ch.ok and ch.fatal]
    if args.json:
        emit_json([vars(ch) for ch in checks])
        return EXIT_FOUND if failed else EXIT_OK
    width = max(len(ch.name) for ch in checks)
    for ch in checks:
        if args.quiet and ch.ok:
            continue
        mark = c("32", "✓") if ch.ok else (c("31", "✗") if ch.fatal else c("33", "!"))
        print(f"{mark} {ch.name.ljust(width)}  {ch.detail}")
    if failed:
        print(c("31", f"\n{len(failed)} masalah perlu dibereskan sebelum rewrite."))
        return EXIT_FOUND
    if not args.quiet:
        print(c("32", "\nSiap untuk rewrite."))
    return EXIT_OK


def explain_match(text: str, rules: Rules) -> list[str]:
    """Kenapa `text` (identitas "Nama <email>", trailer, atau satu baris pesan) dianggap jejak AI."""
    found = []
    name, email = split_ident(text)
    kind = rules.classify(name, email)
    if kind:
        found.append(f"identitas {kind} ({rules.tool_of(name, email) or 'bot'})")
    for tool, p in rules.message_lines:
        if p.match(text):
            found.append(f"baris pesan ({tool}): {p.pattern}")
    for tool, p in rules.subject_prefixes:
        if p.match(text):
            found.append(f"prefix subject ({tool}): {p.pattern}")
    _, reasons = clean_message(f"x\n\n{text}\n", rules)
    found += [f"trailer ({r.tool or 'bot'})" for r in reasons if r.kind == "trailer"]
    return found


def cmd_patterns(args: argparse.Namespace) -> int:
    rules = load_rules(args)
    if args.tools:
        print("\n".join(rules.tool_names))
        return 0
    if args.match == "-":
        hits = 0
        for raw in sys.stdin.read().splitlines():
            if not raw.strip():
                continue
            found = explain_match(raw, rules)
            hits += bool(found)
            print(f"{c('32', '✓') if found else c('2', '·')} {terminal_safe(raw)}"
                  + (f"  ({terminal_safe('; '.join(found))})" if found else ""))
        return EXIT_OK if hits else EXIT_FOUND
    if args.match is not None:
        found = explain_match(args.match, rules)
        for line in found:
            print(c("32", "✓ ") + line)
        if not found:
            print("Tidak cocok dengan pola mana pun.")
        return EXIT_OK if found else EXIT_FOUND
    groups = {"identities": rules.ai_ids, "message_lines": rules.message_lines,
              "subject_prefixes": rules.subject_prefixes}
    if args.json:
        out = {t: {k: [p.pattern for tool, p in v if tool == t] for k, v in groups.items()} for t in rules.tool_names}
        out = {t: {k: v for k, v in d.items() if v} for t, d in out.items()}
        emit_json({"tools": out, "trailer_keys": sorted(rules.trailer_keys),
                   "bots": [p.pattern for p in rules.bot_ids]})
        return 0
    for tool in rules.tool_names:
        print(c("1", tool))
        for key, items in groups.items():
            for t, p in items:
                if t == tool:
                    print(f"    {key:<17} {p.pattern}")
    print(c("1", "trailer"), ", ".join(sorted(rules.trailer_keys)))
    print(c("1", "bot") + (" (aktif)" if rules.include_bots else " (pakai --include-bots)"),
          ", ".join(p.pattern for p in rules.bot_ids))
    return 0


def cmd_config(args: argparse.Namespace) -> int:
    root = repo_root_or_none()
    if args.action == "path":
        print(f"user: {cfgmod.user_config_path()}")
        print(f"repo: {Path(root) / cfgmod.REPO_FILE if root else '(tidak di dalam repo git)'}")
        return 0
    if args.action == "init":
        if not args.user and not root:
            return die("Tidak di dalam repo git. Pakai --user untuk config user.")
        path = cfgmod.user_config_path() if args.user else Path(str(root)) / cfgmod.REPO_FILE
        if not cfgmod.init(path):
            return die(f"{path} sudah ada, tidak ditimpa.")
        print(c("32", f"✓ Template config ditulis ke {path}"))
        return 0
    cfg = cfgmod.load(root)
    if args.action == "get":
        if not args.key:
            return die("Sebutkan key-nya, mis. gitclaim config get since")
        if args.key not in cfgmod.KEYS:
            close = difflib.get_close_matches(args.key, cfgmod.KEYS, n=1)
            hint = f" Mungkin maksudnya '{close[0]}'?" if close else ""
            return die(f"Key tidak dikenal: {args.key}.{hint}")
        if args.key not in cfg.values:
            return EXIT_FOUND
        value = cfg.values[args.key]
        print(json.dumps(value) if args.json else ",".join(map(str, value)) if isinstance(value, list) else
              str(value).lower() if isinstance(value, bool) else value)
        return 0
    if args.json:
        emit_json({k: {"value": v, "source": str(cfg.sources[k])} for k, v in cfg.values.items()})
        return 0
    if not cfg.values:
        files = [p for p in (cfgmod.user_config_path(), Path(root) / cfgmod.REPO_FILE if root else None)
                 if p is not None and p.is_file()]
        if files:
            print(f"Config ada di {', '.join(map(str, files))}, tapi belum ada key yang aktif. "
                  "Hapus tanda # di depan key yang mau dipakai.")
        else:
            print("Tidak ada config. Buat dengan: gitclaim config init")
    for key, value in cfg.values.items():
        print(f"{key} = {value!r}    # {cfg.sources[key]}")
    return 0


def cmd_completion(args: argparse.Namespace) -> int:
    make = {"bash": completion.bash, "zsh": completion.zsh, "fish": completion.fish}[args.shell]
    print(make(build_parser(), Rules.load().tool_names), end="")
    return 0


def backup_list(args: argparse.Namespace) -> int:
    names = backup.list_backups()
    if not args.json:
        print_backups(names)
        return 0
    items = []
    for ts in names:
        bundle = backup.bundle_path(ts)
        made = backup.created_at(ts)
        items.append({"name": ts, "created_at": iso_date(made) if made is not None else None,
                      "refs": backup.saved_refs(ts),
                      # ujung ref sesudah backup/rewrite; null = backup lama, restore memakai tanggal commit
                      "after": backup.after_refs(ts) or None,
                      "bundle": str(bundle) if bundle.exists() else None,
                      "bundle_bytes": bundle.stat().st_size if bundle.exists() else None})
    emit_json(items)
    return 0


def backup_create(args: argparse.Namespace) -> int:
    if not local_refs():
        return die("Repo ini belum punya commit, tidak ada yang bisa di-backup.")
    ts = backup.create()
    print(c("32", f"✓ Backup {ts} dibuat ({len(backup.saved_refs(ts))} ref)."))
    if detached_head_unreferenced():
        warn("HEAD ada di commit yang tidak dipegang branch atau tag mana pun, jadi tidak ikut backup. "
             "Simpan dengan git switch -c NAMA, lalu buat backup lagi.")
    return 0


def backup_show(args: argparse.Namespace) -> int:
    if args.backup not in (names := backup.list_backups()):
        return unknown_backup(args.backup, names)
    if args.json:
        emit_json(backup.saved_refs(args.backup))
        return 0
    saved = backup.saved_refs(args.backup)
    for ref, sha in saved.items():
        print(f"{sha[:12]}  {ref}")
    after = backup.after_refs(args.backup)
    if after and after != saved:
        print("Sesudah rewrite (restore memakai ini untuk mengenali commit baru):")
        for ref, sha in after.items():
            print(f"{sha[:12]}  {ref}")
    return 0


def backup_verify(args: argparse.Namespace) -> int:
    names = backup.list_backups()
    if args.backup and args.backup not in names:
        return unknown_backup(args.backup, names)
    if args.json:
        report = {ts: backup.verify(ts) for ts in ([args.backup] if args.backup else names)}
        emit_json(report)
        return EXIT_FOUND if any(report.values()) else EXIT_OK
    broken = 0
    for ts in [args.backup] if args.backup else names:
        problems = backup.verify(ts)
        broken += bool(problems)
        mark = c("31", "✗") if problems else c("32", "✓")
        print(f"{mark} {ts}  {'; '.join(problems) or 'utuh'}")
    if not names:
        print("Belum ada backup.")
    return EXIT_FOUND if broken else EXIT_OK


def backup_prune(args: argparse.Namespace) -> int:
    planned = backup.prune(args.keep, dry_run=True, before=args.older_than)
    for ts in planned:
        print(f"akan dihapus: {ts}")
    if args.dry_run:
        print(f"{len(planned)} backup akan dihapus, {len(backup.list_backups()) - len(planned)} tersisa.")
        return 0
    if not planned:
        print(f"0 backup dihapus, {len(backup.list_backups())} tersisa.")
        return 0
    if not confirm(f"Hapus {len(planned)} backup? Ini tidak bisa dibatalkan.", args.yes):
        print("Batal.")
        return 1
    removed = backup.prune(args.keep, before=args.older_than)
    print(f"{len(removed)} backup dihapus, {len(backup.list_backups())} tersisa.")
    return 0


def backup_drop(args: argparse.Namespace) -> int:
    if args.backup not in (names := backup.list_backups()):
        return unknown_backup(args.backup, names)
    if not confirm(f"Hapus backup {args.backup}? Ini tidak bisa dibatalkan.", args.yes):
        print("Batal.")
        return 1
    backup.delete(args.backup)
    print(c("32", f"✓ Backup {args.backup} dihapus."))
    return 0


BACKUP_ACTIONS = {"list": backup_list, "create": backup_create, "show": backup_show,
                  "verify": backup_verify, "prune": backup_prune, "drop": backup_drop}


def cmd_backup(args: argparse.Namespace) -> int:
    return BACKUP_ACTIONS[args.action](args)


def cmd_push(args: argparse.Namespace) -> int:
    if args.all:
        links = symbolic_refs()  # alias ke branch lain jangan sampai jadi branch baru di remote
        branches = [r.removeprefix("refs/heads/") for r in local_refs()
                    if r.startswith("refs/heads/") and r not in links]
        if not branches:
            return die("Belum ada branch lokal untuk di-push.")
    else:
        branches = args.branch or [current_branch()]
    if not all(branches):
        return die("HEAD tidak di branch. Pakai --branch atau --all.")
    local = [r.removeprefix("refs/heads/") for r in local_refs() if r.startswith("refs/heads/")]
    unknown = [b for b in branches if b not in local]
    if unknown:
        return die(f"Branch lokal tidak ada: {', '.join(unknown)}. "
                   f"Branch yang ada: {', '.join(local) or '(belum ada)'}")
    remotes = git_text("remote").split()
    if args.remote not in remotes:
        return die(f"Remote '{args.remote}' tidak ada. Remote yang ada: {', '.join(remotes) or '(belum ada)'}")
    if args.json:
        if not args.dry_run:
            return die("--json hanya untuk push --dry-run.")
        plan = push_plan(args.remote, branches, args.tags)
        emit_json(plan)
        return EXIT_FOUND if any(item["status"] == "ditolak" for item in plan) else EXIT_OK
    url = redact_url(git_text("remote", "get-url", args.remote))
    print(f"Force-push {', '.join(branches)}{' + tags' if args.tags else ''} ke {args.remote} ({url}).")
    warn("Ini menimpa history di remote. Collaborator harus clone ulang.")
    # tampilkan rencana juga sebelum push sungguhan, supaya ref yang akan ditolak ketahuan sebelum konfirmasi
    plan = push_plan(args.remote, branches, args.tags)
    for item in plan:
        reason = f": {item['reason']}" if item["status"] == "ditolak" and item["reason"] else ""
        print(terminal_safe(f"  {item['ref']}  ({item['status']}{reason})"))
    rejected = sum(item["status"] == "ditolak" for item in plan)
    if args.dry_run:
        print("(dry-run: remote tidak diubah)")
        if rejected:
            warn(f"{rejected} ref akan ditolak remote. Biasanya remote sudah berubah sejak fetch terakhir: "
                 f"git fetch {args.remote}, cek perubahannya, lalu coba lagi.")
            return EXIT_FOUND
        return 0
    if rejected:
        return die(stale_lease_message(args.remote))
    if not confirm("", args.yes):
        print("Batal.")
        return 1
    try:
        git("push", "--force-with-lease", args.remote, *branches)
    except GitError as e:
        if "stale info" not in str(e):
            raise
        return die(stale_lease_message(args.remote))
    if args.tags:
        git("push", "--force", args.remote, "--tags")
    print(c("32", "✓ Push selesai."))
    print("Catatan: commit lama di refs/pull/* GitHub tidak bisa dihapus dari sisi kamu, "
          "dan sidebar Contributors bisa butuh waktu buat update.")
    return 0


# ---------- parser ----------

def since_date(value: str) -> int:
    try:
        return parse_since(value)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None


def until_date(value: str) -> int:
    try:
        return parse_until(value)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None


def non_negative(value: str) -> int:
    n = int(value)
    if n < 0:
        raise argparse.ArgumentTypeError("harus 0 atau lebih")
    return n


def build_parser() -> argparse.ArgumentParser:
    argparse_id.install()
    # Opsi dibagi per kelompok supaya tiap perintah hanya menerima opsi yang benar-benar dipakainya.
    rules_opts = argparse.ArgumentParser(add_help=False)
    rules_opts.add_argument("--patterns", action="append", type=Path, default=[],
                            help="file .toml pola tambahan (bisa berkali-kali)")
    rules_opts.add_argument("--include-bots", action="store_true",
                            help="ikut proses bot non-AI (dependabot, github-actions, dll)")
    rules_opts.add_argument("--only", action="append", metavar="TOOL",
                            help="hanya proses tool ini (koma atau berkali-kali), mis. --only claude,copilot")
    rules_opts.add_argument("--exclude", action="append", metavar="TOOL", help="lewati tool ini")
    scope_opts = argparse.ArgumentParser(add_help=False)
    scope_opts.add_argument("--range", action="append", metavar="REV",
                            help="batasi ke rev-range (mis. main~20..main) atau ke branch tertentu; nama branch boleh "
                                 "berkali-kali, mis. --range main --range dev (default: semua branch & tag lokal)")
    scope_opts.add_argument("--since", type=since_date, metavar="TANGGAL",
                            help="hanya commit/tag sejak tanggal ini: ISO 8601 (2026-01-31), @unix, "
                                 "umur relatif (12h, 30d, 2w, 1y), atau today/yesterday")
    scope_opts.add_argument("--until", type=until_date, metavar="TANGGAL",
                            help="hanya commit/tag sampai tanggal ini (inklusif); tanggal tanpa jam berarti "
                                 "sampai akhir hari itu")
    tags_opts = argparse.ArgumentParser(add_help=False)
    tags_opts.add_argument("--no-tags", action="store_true",
                           help="jangan ubah tagger/pesan tag annotated (target tag tetap ikut commit baru)")
    part_opts = argparse.ArgumentParser(add_help=False)
    part = part_opts.add_mutually_exclusive_group()
    part.add_argument("--identities-only", action="store_true",
                      help="hanya ganti author/committer/tagger AI, pesan commit tidak disentuh")
    part.add_argument("--messages-only", action="store_true",
                      help="hanya bersihkan pesan (trailer, baris, prefix), identitas tidak diganti")
    ident_opts = argparse.ArgumentParser(add_help=False)
    ident_opts.add_argument("--name", help="nama pengganti (default: git config user.name)")
    ident_opts.add_argument("--email", help="email pengganti (default: git config user.email)")
    history = [rules_opts, scope_opts, tags_opts, part_opts, ident_opts]

    p = argparse.ArgumentParser(prog="gitclaim", description="Hapus jejak AI contributor dari history git.")
    p.add_argument("--version", action="version", version=f"gitclaim {__version__}",
                   help="tampilkan versi gitclaim lalu keluar")
    p.add_argument("--no-config", action="store_true", help="abaikan .gitclaim.toml dan config user")
    p.add_argument("--color", choices=["auto", "always", "never"], default=None,
                   help="warna output (default auto: hanya di terminal, NO_COLOR dihormati)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("scan", parents=history, help="lapor commit yang ada jejak AI (read-only)")
    s.add_argument("--format", choices=["text", "json", "markdown", "csv"], default="text", help="format output")
    s.add_argument("--json", action="store_true", help="sama dengan --format json")
    s.add_argument("--summary", action="store_true", help="ringkasan per tool AI saja")
    s.add_argument("--check", action="store_true", help="exit code 1 kalau ada jejak AI (untuk CI)")
    s.add_argument("-o", "--output", type=Path, metavar="FILE", help="tulis laporan ke file, bukan ke layar")
    s.add_argument("-q", "--quiet", action="store_true", help="tanpa output; pakai bersama --check")
    s.set_defaults(func=cmd_scan)

    sw = sub.add_parser("show", parents=[rules_opts, part_opts, ident_opts],
                        help="tampilkan perubahan untuk satu commit (read-only)")
    sw.add_argument("rev", nargs="*", help="commit yang dicek, boleh lebih dari satu (default: HEAD)")
    sw.add_argument("--json", action="store_true", help="output dalam format JSON")
    sw.set_defaults(func=cmd_show)

    r = sub.add_parser("rewrite", parents=history, help="rewrite history lokal (dengan backup)")
    r.add_argument("--dry-run", action="store_true", help="tampilkan perubahan saja")
    r.add_argument("--json", action="store_true", help="rencana --dry-run dalam format JSON")
    r.add_argument("--summary", action="store_true", help="ringkasan per tool, bukan daftar per commit")
    r.add_argument("-y", "--yes", action="store_true", help="lewati konfirmasi")
    r.set_defaults(func=cmd_rewrite)

    rs = sub.add_parser("restore", help="kembalikan refs dari backup")
    rs.add_argument("backup", nargs="?", help="timestamp backup (default: terbaru)")
    rs.add_argument("--list", action="store_true", help="daftar backup yang ada lalu keluar")
    rs.add_argument("--dry-run", action="store_true", help="tampilkan ref yang akan berubah tanpa mengubahnya")
    rs.add_argument("--json", action="store_true", help="rencana --dry-run dalam format JSON")
    rs.add_argument("-y", "--yes", action="store_true",
                    help="tetap kembalikan walau ada commit baru setelah backup yang akan lepas dari branch")
    rs.set_defaults(func=cmd_restore)

    mm = sub.add_parser("mailmap", parents=[rules_opts, scope_opts, ident_opts],
                        help="buat .mailmap (tanpa rewrite history)")
    mmx = mm.add_mutually_exclusive_group()
    mmx.add_argument("--write", action="store_true", help="tulis/tambahkan ke .mailmap di root repo")
    mmx.add_argument("--check", action="store_true", help="exit 1 kalau ada identitas AI yang belum dipetakan")
    mmx.add_argument("--json", action="store_true", help="identitas AI dan pemetaannya dalam format JSON")
    mm.set_defaults(func=cmd_mailmap)

    cm_ = sub.add_parser("clean-msg", parents=[rules_opts],
                         help="bersihkan satu pesan commit (file atau - untuk stdin)")
    cm_.add_argument("file", type=Path, help="file pesan commit, mis. .git/COMMIT_EDITMSG, atau - untuk stdin")
    cmx = cm_.add_mutually_exclusive_group()
    cmx.add_argument("--check", action="store_true", help="jangan ubah file, exit 1 kalau ada jejak AI")
    cmx.add_argument("--diff", action="store_true", help="tampilkan baris yang akan dihapus tanpa mengubah file")
    cm_.set_defaults(func=cmd_clean_msg)

    hk = sub.add_parser("hook", help="pasang/lepas hook commit-msg untuk commit baru")
    hk.add_argument("action", choices=["install", "uninstall", "status", "show"],
                    help="show: cetak isi hook yang akan dipasang tanpa memasangnya")
    hk.add_argument("--mode", choices=sorted(hook.MODES), default="clean",
                    help="clean: bersihkan pesan otomatis (default); check: tolak commit-nya")
    hk.add_argument("--force", action="store_true", help="ganti hook commit-msg lain (disimpan sebagai .bak)")
    hk.add_argument("--json", action="store_true", help="status dalam format JSON")
    hk.set_defaults(func=cmd_hook)

    dr = sub.add_parser("doctor", parents=[rules_opts, ident_opts], help="cek apakah lingkungan siap untuk rewrite")
    dr.add_argument("--json", action="store_true", help="output dalam format JSON")
    dr.add_argument("-q", "--quiet", action="store_true", help="hanya tampilkan masalah dan peringatan")
    dr.set_defaults(func=cmd_doctor)

    pt = sub.add_parser("patterns", parents=[rules_opts], help="tampilkan pola deteksi yang aktif")
    pt.add_argument("--json", action="store_true", help="output dalam format JSON")
    pt.add_argument("--tools", action="store_true", help="nama tool saja, satu per baris (untuk script)")
    pt.add_argument("--match", metavar="TEKS",
                    help="cek apakah identitas ('Nama <email>'), trailer, atau baris pesan cocok dengan pola;"
                    " - untuk banyak baris dari stdin")
    pt.set_defaults(func=cmd_patterns)

    cf = sub.add_parser("config", help="lihat atau buat file config")
    cf.add_argument("action", nargs="?", choices=["show", "get", "path", "init"], default="show")
    cf.add_argument("key", nargs="?", help="key untuk `config get`")
    cf.add_argument("--user", action="store_true", help="init di config user, bukan repo")
    cf.add_argument("--json", action="store_true", help="show dalam format JSON")
    cf.set_defaults(func=cmd_config)

    b = sub.add_parser("backup", help="kelola backup (list, create, show, verify, prune, drop)")
    bsub = b.add_subparsers(dest="action", required=True)
    bl = bsub.add_parser("list", help="daftar backup")
    bl.add_argument("--json", action="store_true", help="output dalam format JSON")
    bsub.add_parser("create", help="buat backup sekarang tanpa rewrite")
    bs = bsub.add_parser("show", help="daftar ref di satu backup")
    bs.add_argument("backup", help="timestamp backup")
    bs.add_argument("--json", action="store_true", help="output dalam format JSON")
    bv = bsub.add_parser("verify", help="cek bundle dan commit di backup masih utuh")
    bv.add_argument("backup", nargs="?", help="timestamp backup (default: semua)")
    bv.add_argument("--json", action="store_true", help="masalah per backup dalam format JSON")
    bp = bsub.add_parser("prune", help="hapus backup lama")
    bp.add_argument("--keep", type=non_negative, default=3, help="jumlah backup terbaru yang disisakan (default 3)")
    bp.add_argument("--dry-run", action="store_true", help="tampilkan backup yang akan dihapus saja")
    bp.add_argument("--older-than", type=since_date, metavar="TANGGAL",
                    help="hanya hapus backup yang lebih tua dari ini (mis. 30d atau 2026-01-01)")
    bp.add_argument("-y", "--yes", action="store_true", help="lewati konfirmasi")
    bd = bsub.add_parser("drop", help="hapus satu backup")
    bd.add_argument("backup", help="timestamp backup")
    bd.add_argument("-y", "--yes", action="store_true", help="lewati konfirmasi")
    b.set_defaults(func=cmd_backup)

    co = sub.add_parser("completion", help="cetak script tab-completion shell")
    co.add_argument("shell", choices=["bash", "zsh", "fish"], help="shell tujuan")
    co.set_defaults(func=cmd_completion)

    pu = sub.add_parser("push", help="force-push hasil rewrite")
    pu.add_argument("--remote", default="origin", help="remote tujuan (default: origin)")
    pu.add_argument("--branch", action="append", help="branch yang di-push (default: branch aktif)")
    pu.add_argument("--all", action="store_true", help="push semua branch lokal")
    pu.add_argument("--dry-run", action="store_true", help="cek push tanpa benar-benar mengirim")
    pu.add_argument("--tags", action="store_true", help="ikut force-push semua tag")
    pu.add_argument("--json", action="store_true", help="hasil --dry-run dalam format JSON")
    pu.add_argument("-y", "--yes", action="store_true", help="lewati konfirmasi")
    pu.set_defaults(func=cmd_push)
    return p


def apply_config(args: argparse.Namespace, cfg: cfgmod.Config) -> None:
    """Isi opsi yang tidak diberikan di command line dari file config."""
    v = cfg.values
    for key in ("name", "email"):
        if hasattr(args, key) and getattr(args, key) is None and key in v:
            setattr(args, key, v[key])
    if hasattr(args, "patterns") and "patterns" in v:
        args.patterns = [Path(p) for p in v["patterns"]] + list(args.patterns)
    exclusive = ("identities_only", "messages_only")
    given = [k for k in exclusive if getattr(args, k, False)]
    for key in ("include_bots", "no_tags", *exclusive):
        if key in exclusive and given:
            continue  # pilihan di command line menang atas config
        if hasattr(args, key) and v.get(key):
            setattr(args, key, True)
    if hasattr(args, "since") and args.since is None and "since" in v:
        args.since = parse_since(v["since"])
    if hasattr(args, "until") and args.until is None and "until" in v:
        args.until = parse_until(v["until"])
    for key in ("only", "exclude"):
        if hasattr(args, key) and getattr(args, key) is None and key in v:
            setattr(args, key, list(v[key]))


def ensure_utf8_output() -> None:
    """Konsol Windows lama pakai cp1252; simbol seperti ✓ dan 🤖 bisa bikin UnicodeEncodeError."""
    for stream in (sys.stdout, sys.stderr):
        enc = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
        if enc != "utf8" and hasattr(stream, "reconfigure"):
            with contextlib.suppress(ValueError, OSError):
                stream.reconfigure(errors="replace")


def repo_root_or_none() -> str | None:
    """Root repo kalau sedang di dalam repo git; None di luar (perintah seperti `patterns` tetap jalan)."""
    try:
        return toplevel()
    except GitError:
        return None


def main(argv: list[str] | None = None) -> int:
    ensure_utf8_output()
    args = build_parser().parse_args(argv)
    global C
    C = {"always": True, "never": False}.get(args.color or "auto", use_color())
    try:
        if not args.no_config:
            cfg = cfgmod.load(repo_root_or_none())
            apply_config(args, cfg)
            if args.color is None and "color" in cfg.values:
                C = {"always": True, "never": False}.get(cfg.values["color"], use_color())
        since, until = getattr(args, "since", None), getattr(args, "until", None)
        if since is not None and until is not None and until < since:
            raise CliError("--until lebih awal dari --since, tidak ada commit yang bisa masuk rentang itu.")
        result: int = args.func(args)
        sys.stdout.flush()  # supaya pipe yang sudah ditutup ketahuan di sini, bukan saat interpreter keluar
        return result
    except GitError as e:
        if hint := explain(e):
            return die(hint)
        # pesan git bisa memuat teks dari server remote dan URL bertoken
        return die(terminal_safe(redact_text(str(e))))
    except (CliError, PatternError, cfgmod.ConfigError) as e:
        return die(str(e))
    except KeyboardInterrupt:
        return 130
    except BrokenPipeError:
        # `gitclaim scan | head`: pembaca berhenti duluan. Diam saja, seperti perintah Unix lain.
        with contextlib.suppress(OSError, ValueError):
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 141
