"""File konfigurasi: ~/.config/gitclaim/config.toml (user) dan .gitclaim.toml (repo)."""

from __future__ import annotations

import difflib
import os
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from gitclaim.dates import parse_since, parse_until

REPO_FILE = ".gitclaim.toml"

# key -> tipe yang diterima
KEYS: dict[str, type] = {
    "name": str,
    "email": str,
    "patterns": list,
    "include_bots": bool,
    "only": list,
    "exclude": list,
    "no_tags": bool,
    "identities_only": bool,
    "messages_only": bool,
    "since": str,
    "until": str,
    "color": str,
}
COLOR_CHOICES = ("auto", "always", "never")


class ConfigError(ValueError):
    pass


def user_config_path() -> Path:
    if os.environ.get("GITCLAIM_CONFIG"):  # mis. config khusus CI
        return Path(os.environ["GITCLAIM_CONFIG"])
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "gitclaim" / "config.toml"
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "gitclaim" / "config.toml"


@dataclass
class Config:
    values: dict[str, Any] = field(default_factory=dict)
    sources: dict[str, Path] = field(default_factory=dict)  # key -> file asalnya


def read_file(path: Path) -> dict[str, Any]:
    try:
        data = tomllib.loads(path.read_text("utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"Config {path} bukan TOML yang valid: {e}") from None
    except UnicodeDecodeError:
        raise ConfigError(f"Config {path} harus berupa teks UTF-8.") from None
    except OSError as e:
        raise ConfigError(f"Config {path} tidak bisa dibaca: {e.strerror or e}") from None
    for key, value in data.items():
        if key not in KEYS:
            close = difflib.get_close_matches(key, KEYS, n=1)
            hint = f" Mungkin maksudnya '{close[0]}'?" if close else ""
            raise ConfigError(f"Config {path}: key '{key}' tidak dikenal.{hint} Pilihan: {', '.join(KEYS)}")
        if not isinstance(value, KEYS[key]):
            raise ConfigError(f"Config {path}: '{key}' harus bertipe {KEYS[key].__name__}")
        if isinstance(value, str) and not value.strip():
            raise ConfigError(f"Config {path}: '{key}' kosong. Isi nilainya atau hapus baris itu.")
        if isinstance(value, list) and not all(isinstance(item, str) for item in value):
            raise ConfigError(f"Config {path}: semua isi '{key}' harus string")
    if data.get("identities_only") and data.get("messages_only"):
        raise ConfigError(f"Config {path}: identities_only dan messages_only tidak bisa dipakai bersamaan")
    if "color" in data and data["color"] not in COLOR_CHOICES:
        raise ConfigError(f"Config {path}: 'color' harus salah satu dari {', '.join(COLOR_CHOICES)}")
    for key, parse in (("since", parse_since), ("until", parse_until)):
        if key in data:
            try:
                parse(data[key])
            except ValueError as e:
                raise ConfigError(f"Config {path}: {e}") from None
    return data


def _pattern_path(config_file: Path, value: str) -> str:
    """Path pola: ~ ke folder home, path relatif dihitung dari folder file config-nya."""
    if Path(value).is_absolute():
        return value  # ditulis apa adanya, termasuk garis miring biasa di Windows
    p = Path(value).expanduser()
    return str(p if p.is_absolute() else (config_file.parent / p).resolve())


def load(repo_root: str | Path | None) -> Config:
    """Gabungkan config user lalu config repo (repo menang kalau key-nya sama)."""
    cfg = Config()
    files = [user_config_path()]
    if repo_root:
        files.append(Path(repo_root) / REPO_FILE)
    for path in files:
        if not path.is_file():
            continue
        for key, value in read_file(path).items():
            if key == "patterns":
                value = [_pattern_path(path, p) for p in value]
            cfg.values[key] = value
            cfg.sources[key] = path
    return cfg


TEMPLATE = """\
# Config GitClaim. Semua key opsional; opsi command line selalu menang.
# name = "Nama Kamu"
# email = "kamu@example.com"
# patterns = ["pola-tambahan.toml"]   # relatif terhadap file ini
# include_bots = false
# only = ["claude", "copilot"]
# exclude = []
# no_tags = false
# identities_only = false
# messages_only = false
# since = "2026-01-01"
# until = "2026-06-30"
# color = "auto"                       # auto, always, atau never
"""


def init(path: Path) -> bool:
    """Tulis template config. Return False kalau file sudah ada (tidak ditimpa)."""
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(TEMPLATE, "utf-8")
    return True
