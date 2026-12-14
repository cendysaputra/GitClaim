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
    return data
