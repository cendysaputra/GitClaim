"""Deteksi jejak AI di commit dan transformasi metadata (dipakai scan, dry-run, dan rewrite)."""

from __future__ import annotations

import difflib
import re
import tomllib
from dataclasses import dataclass, field, replace
from importlib import resources
from pathlib import Path
from typing import Any

TRAILER_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9-]*)\s*:\s*(.+?)\s*$")
DEFAULT_TRAILER_KEYS = ("co-authored-by",)


class PatternError(ValueError):
    """File pola tidak bisa dibaca atau berisi regex yang tidak valid."""


def _load_toml(path: Path) -> dict[str, Any]:
    try:
        return tomllib.loads(Path(path).read_text("utf-8"))
    except FileNotFoundError:
        raise PatternError(f"File pola tidak ditemukan: {path}") from None
    except tomllib.TOMLDecodeError as e:
        raise PatternError(f"File pola {path} bukan TOML yang valid: {e}") from None


FLAT_TOOL = "lainnya"  # label untuk pola di section [ai] lama yang tidak menyebut nama tool


@dataclass
class Rules:
    ai_ids: list[tuple[str, re.Pattern[str]]]
    bot_ids: list[re.Pattern[str]]
    message_lines: list[tuple[str, re.Pattern[str]]]
    include_bots: bool = False
    trailer_keys: frozenset[str] = frozenset(DEFAULT_TRAILER_KEYS)
    subject_prefixes: list[tuple[str, re.Pattern[str]]] = field(default_factory=list)
    fix_identities: bool = True  # ganti author/committer/tagger AI
    fix_messages: bool = True  # bersihkan trailer, baris, dan prefix di pesan

    @classmethod
    def load(cls, extra: list[Path] | None = None, include_bots: bool = False) -> Rules:
        data = [tomllib.loads(resources.files("gitclaim").joinpath("patterns.toml").read_text("utf-8"))]
        sources = ["patterns.toml (bawaan)"]
        for p in extra or []:
            data.append(_load_toml(p))
            sources.append(str(p))

        def compile_(pat: str, src: str, where: str) -> re.Pattern[str]:
            try:
                return re.compile(pat, re.IGNORECASE)
            except re.error as e:
                raise PatternError(f"Regex tidak valid di {src} [{where}: {pat!r} ({e})") from None

        def collect(key: str) -> list[tuple[str, re.Pattern[str]]]:
            """Pola AI dari [ai] (format lama) dan [tools.<nama>] (format baru), diberi label tool."""
            out: list[tuple[str, re.Pattern[str]]] = []
            for d, src in zip(data, sources, strict=True):
                out.extend((FLAT_TOOL, compile_(pat, src, f"ai].{key}")) for pat in d.get("ai", {}).get(key, []))
                for tool, section in d.get("tools", {}).items():
                    out.extend((tool, compile_(pat, src, f"tools.{tool}].{key}")) for pat in section.get(key, []))
            return out

        bots = [compile_(pat, src, "bots].identities")
                for d, src in zip(data, sources, strict=True)
                for pat in d.get("bots", {}).get("identities", [])]
        return cls(
            ai_ids=collect("identities"),
            bot_ids=bots,
            message_lines=collect("message_lines"),
            subject_prefixes=collect("subject_prefixes"),
            include_bots=include_bots,
            trailer_keys=frozenset(
                k.lower() for d in data
                for section in [d.get("ai", {}), *d.get("tools", {}).values()]
                for k in section.get("trailer_keys", [])
            ) or frozenset(DEFAULT_TRAILER_KEYS),
        )

    @property
    def tool_names(self) -> list[str]:
        return sorted({t for t, _ in self.ai_ids + self.message_lines + self.subject_prefixes})

    def restrict(self, only: list[str] | None = None, exclude: list[str] | None = None) -> Rules:
        """Batasi ke tool tertentu (`only`) atau buang tool tertentu (`exclude`)."""
        known = set(self.tool_names)
        folded = {t.lower(): t for t in known}  # --only Claude sama dengan --only claude

        def canonical(names: list[str] | None) -> list[str] | None:
            return None if names is None else [t if t in known else folded.get(t.lower(), t) for t in names]

        only, exclude = canonical(only), canonical(exclude)
        unknown = sorted({t for t in (only or []) + (exclude or []) if t not in known})
        if unknown:
            hints = [f"{u} → {m[0]}" for u in unknown if (m := difflib.get_close_matches(u, known, n=1))]
            hint = f" Mungkin maksudnya: {', '.join(hints)}." if hints else ""
            raise PatternError(
                f"Tool tidak dikenal: {', '.join(unknown)}.{hint} Pilihan: {', '.join(sorted(known))}"
            )

        def keep(tool: str) -> bool:
            return (not only or tool in only) and tool not in (exclude or [])

        if not any(keep(t) for t in known):
            raise PatternError("--only dan --exclude tidak menyisakan satu tool pun; tidak ada yang bisa dideteksi.")

        return replace(
            self,
            ai_ids=[x for x in self.ai_ids if keep(x[0])],
            message_lines=[x for x in self.message_lines if keep(x[0])],
            subject_prefixes=[x for x in self.subject_prefixes if keep(x[0])],
        )

    def tool_of(self, name: str, email: str) -> str | None:
        """Nama tool AI yang cocok dengan identitas ini, atau None."""
        ident = f"{name} <{email}>"
        for tool, p in self.ai_ids:
            if p.search(ident):
                return tool
        return None

    def classify(self, name: str, email: str) -> str | None:
        """Return 'ai', 'bot' (kalau include_bots), atau None."""
        if self.tool_of(name, email):
            return "ai"
        ident = f"{name} <{email}>"
        if self.include_bots and any(p.search(ident) for p in self.bot_ids):
            return "bot"
        return None

    def identity_matches(self, value: str) -> bool:
        """True kalau string "Nama <email>" (atau nama saja) termasuk identitas yang diproses."""
        return self.classify(*split_ident(value)) is not None


HEADER_BREAKERS = "<>\n\r\0"


def header_breakers(value: str) -> list[str]:
    """Karakter di nama/email yang merusak baris `author Nama <email> waktu` di commit (urut, unik)."""
    return sorted({ch for ch in value if ch in HEADER_BREAKERS})


def split_ident(value: str) -> tuple[str, str]:
    m = re.match(r"^(.*?)\s*<([^>]*)>\s*$", value)
    return (m.group(1), m.group(2)) if m else (value, "")


@dataclass
class Meta:
    author_name: str
    author_email: str
    committer_name: str
    committer_email: str
    message: str


@dataclass(frozen=True)
class Reason:
    """Satu alasan kenapa commit/tag diubah."""

    kind: str  # author, committer, tagger, trailer, baris, prefix subject
    tool: str | None  # nama tool AI, None untuk bot non-AI
    text: str  # identitas atau baris yang dihapus

    def __str__(self) -> str:
        return f"{self.kind} ({self.tool or 'bot'}): {self.text}"

    @property
    def is_identity(self) -> bool:
        return self.kind in ("author", "committer", "tagger")


@dataclass
class Change:
    new: Meta
    reasons: list[Reason] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(self.reasons)

    @property
    def tools(self) -> list[str]:
        """Tool AI (atau 'bot') yang memicu perubahan, urut alfabet."""
        return sorted({r.tool or "bot" for r in self.reasons})


def _is_blank(line: str) -> bool:
    return not line.strip()


BOM = "\ufeff"


def clean_message(message: str, rules: Rules) -> tuple[str, list[Reason]]:
    """Hapus atribusi AI dari pesan. BOM di awal (dari editor Windows) disisihkan dulu supaya baris
    pertama tetap dikenali, lalu dipasang lagi."""
    if message.startswith(BOM):
        new, reasons = _clean_message(message[1:], rules)
        return (BOM + new if reasons else message), reasons
    return _clean_message(message, rules)


def _clean_message(message: str, rules: Rules) -> tuple[str, list[Reason]]:
    reasons: list[Reason] = []
    kept: list[str] = []
    removed_at: set[int] = set()  # index di `kept` tempat baris dihapus
    lines = message.split("\n")
    for tool, p in rules.subject_prefixes:
        m = p.match(lines[0])
        if m and lines[0][m.end():].strip():
            reasons.append(Reason("prefix subject", tool, m.group(0).strip()))
            lines[0] = lines[0][m.end():]
            break
    for line in lines:
        m = TRAILER_RE.match(line)
        if m and m.group(1).lower() in rules.trailer_keys and rules.identity_matches(m.group(2)):
            reasons.append(Reason("trailer", rules.tool_of(*split_ident(m.group(2))), line.strip()))
            removed_at.add(len(kept))
            continue
        line_tool = next((t for t, p in rules.message_lines if p.match(line)), None)
        if line_tool:
            reasons.append(Reason("baris", line_tool, line.strip()))
            removed_at.add(len(kept))
            continue
        kept.append(line)
    if not reasons:
        return message, reasons
    if len(reasons) == 1 and reasons[0].kind == "prefix subject":
        return "\n".join(lines), reasons

    # Rapikan baris kosong hanya di titik penghapusan, spasi lain milik user tidak disentuh.
    out: list[str] = []
    for i, line in enumerate(kept):
        if _is_blank(line) and out and _is_blank(out[-1]) and _gap_from_removal(i, removed_at, kept):
            continue
        out.append(line)
    while out and _is_blank(out[-1]):
        out.pop()
    if 0 in removed_at:  # yang dihapus ada di awal pesan: jangan sisakan baris kosong sebelum subject
        while out and _is_blank(out[0]):
            out.pop(0)

    eol = "\r\n" if "\r\n" in message else "\n"
    new = "\n".join(out)
    if not new.strip():  # jangan sampai pesan kosong
        new = "(no message)" + ("\r" if eol == "\r\n" else "")
    if message.endswith("\n"):
        new += "\n"
    return new, reasons


def _gap_from_removal(i: int, removed_at: set[int], kept: list[str]) -> bool:
    """True kalau deretan baris kosong yang memuat index i berbatasan dengan baris yang dihapus."""
    j = i
    while j > 0 and _is_blank(kept[j - 1]):
        j -= 1
    k = i
    while k < len(kept) and _is_blank(kept[k]):
        k += 1
    return any(j <= r <= k for r in removed_at)


def transform(meta: Meta, rules: Rules, me_name: str, me_email: str) -> Change:
    new = Meta(**vars(meta))
    reasons: list[Reason] = []

    for role in ("author", "committer"):
        name, email = getattr(meta, f"{role}_name"), getattr(meta, f"{role}_email")
        if rules.fix_identities and rules.classify(name, email):
            reasons.append(Reason(role, rules.tool_of(name, email), f"{name} <{email}>"))
            setattr(new, f"{role}_name", me_name)
            setattr(new, f"{role}_email", me_email)

    if rules.fix_messages:
        new.message, msg_reasons = clean_message(meta.message, rules)
        reasons.extend(msg_reasons)
    return Change(new=new, reasons=reasons)


def transform_tag(tagger_name: str, tagger_email: str, message: str, rules: Rules,
                  me_name: str, me_email: str) -> Change:
    """Sama seperti transform(), tapi untuk tag annotated (hanya tagger + pesan)."""
    meta = Meta(tagger_name, tagger_email, tagger_name, tagger_email, message)
    new = Meta(**vars(meta))
    reasons: list[Reason] = []
    if rules.fix_identities and (tagger_name or tagger_email) and rules.classify(tagger_name, tagger_email):
        reasons.append(Reason("tagger", rules.tool_of(tagger_name, tagger_email), f"{tagger_name} <{tagger_email}>"))
        new.author_name = new.committer_name = me_name
        new.author_email = new.committer_email = me_email
    if rules.fix_messages:
        new.message, msg_reasons = clean_message(message, rules)
        reasons.extend(msg_reasons)
    return Change(new=new, reasons=reasons)
