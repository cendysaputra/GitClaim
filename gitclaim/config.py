"""File konfigurasi: ~/.config/gitclaim/config.toml (user) dan .gitclaim.toml (repo)."""

from __future__ import annotations

import os
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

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
}


class ConfigError(ValueError):
    pass


def user_config_path() -> Path:
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "gitclaim" / "config.toml"
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "gitclaim" / "config.toml"


@dataclass
class Config:
    values: dict = field(default_factory=dict)
    sources: dict[str, Path] = field(default_factory=dict)  # key -> file asalnya


def read_file(path: Path) -> dict:
    try:
        data = tomllib.loads(path.read_text("utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"Config {path} bukan TOML yang valid: {e}") from None
    for key, value in data.items():
        if key not in KEYS:
            raise ConfigError(f"Config {path}: key '{key}' tidak dikenal. Pilihan: {', '.join(KEYS)}")
        if not isinstance(value, KEYS[key]):
            raise ConfigError(f"Config {path}: '{key}' harus bertipe {KEYS[key].__name__}")
        if isinstance(value, list) and not all(isinstance(item, str) for item in value):
            raise ConfigError(f"Config {path}: semua isi '{key}' harus string")
    return data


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
                # path pola relatif terhadap file config-nya
                value = [str((path.parent / p).resolve()) if not Path(p).is_absolute() else p for p in value]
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
"""


def init(path: Path) -> bool:
    """Tulis template config. Return False kalau file sudah ada (tidak ditimpa)."""
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(TEMPLATE, "utf-8")
    return True
