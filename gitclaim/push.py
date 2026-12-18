"""Bantuan untuk `gitclaim push`: rencana push dan teks yang aman dicetak."""

from __future__ import annotations

import re
import urllib.parse

from gitclaim.gitutil import git

# flag baris `git push --porcelain`
PUSH_FLAGS = {" ": "fast-forward", "+": "ditimpa", "-": "dihapus", "*": "baru", "=": "sudah sama", "!": "ditolak"}


def push_plan(remote: str, branches: list[str], tags: bool) -> list[dict[str, str]]:
    """Apa yang akan terjadi pada tiap ref kalau di-push, dari `git push --dry-run --porcelain`."""
    # check=False: ref yang ditolak membuat git keluar non-zero, tapi porcelain-nya tetap berguna
    out = git("push", "--dry-run", "--porcelain", "--force-with-lease", remote, *branches, check=False)
    if tags:
        out += git("push", "--dry-run", "--porcelain", "--force", remote, "--tags", check=False)
    plan = []
    for line in out.decode(errors="replace").splitlines():
        flag, _, rest = line.partition("\t")
        if len(flag) == 1 and flag in PUSH_FLAGS and rest:
            ref, _, reason = rest.partition("\t")
            plan.append({"ref": ref, "status": PUSH_FLAGS[flag], "reason": reason})
    return plan


def redact_url(url: str) -> str:
    """Sembunyikan user/token di URL http(s) remote (https://token@host/...) sebelum dicetak ke layar atau log CI."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or "@" not in parts.netloc:
        return url
    host = parts.netloc.rsplit("@", 1)[1]
    return urllib.parse.urlunsplit(parts._replace(netloc=f"***@{host}"))


_URL_USERINFO = re.compile(r"\b(https?://)[^/\s@]+@", re.IGNORECASE)


def redact_text(text: str) -> str:
    """Sembunyikan user/token di setiap URL http(s) dalam teks bebas, mis. pesan error git."""
    return _URL_USERINFO.sub(r"\1***@", text)


def stale_lease_message(remote: str) -> str:
    return (f"Remote {remote} sudah berubah sejak fetch terakhir, jadi push dibatalkan supaya "
            f"commit orang lain tidak tertimpa. Jalankan git fetch {remote}, cek perubahannya, "
            "lalu putuskan sebelum push lagi.")
