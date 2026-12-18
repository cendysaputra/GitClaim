import pytest

from gitclaim import config

REAL_USER_CONFIG_PATH = config.user_config_path  # conftest mengganti ini per test


def test_read_file_accepts_known_keys(tmp_path):
    f = tmp_path / "c.toml"
    f.write_text('name = "Budi"\nemail = "budi@example.com"\ninclude_bots = true\nonly = ["claude"]\n')
    assert config.read_file(f) == {"name": "Budi", "email": "budi@example.com", "include_bots": True,
                                   "only": ["claude"]}


@pytest.mark.parametrize(("body", "msg"), [
    ('nama = "x"\n', "tidak dikenal"),
    ("include_bots = 1\n", "harus bertipe bool"),
    ("name = [\n", "bukan TOML"),
])
def test_read_file_rejects_bad_config(tmp_path, body, msg):
    f = tmp_path / "c.toml"
    f.write_text(body)
    with pytest.raises(config.ConfigError, match=msg):
        config.read_file(f)


def test_user_config_path_honours_xdg(monkeypatch, tmp_path):
    monkeypatch.setattr(config.sys, "platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert REAL_USER_CONFIG_PATH() == tmp_path / "gitclaim" / "config.toml"


def test_repo_config_overrides_user_config(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setattr(config, "user_config_path", lambda: home / "config.toml")
    home.mkdir()
    (home / "config.toml").write_text('name = "User"\nemail = "user@example.com"\n')
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".gitclaim.toml").write_text('email = "repo@example.com"\npatterns = ["extra.toml"]\n')
    cfg = config.load(repo)
    assert cfg.values["name"] == "User"
    assert cfg.values["email"] == "repo@example.com"
    assert cfg.sources["email"] == repo / ".gitclaim.toml"
    assert cfg.values["patterns"] == [str((repo / "extra.toml").resolve())]


def test_load_without_any_file(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "user_config_path", lambda: tmp_path / "missing.toml")
    assert config.load(tmp_path).values == {}


def test_template_keys_are_all_valid(tmp_path):
    f = tmp_path / "c.toml"
    lines = [ln.removeprefix("# ") for ln in config.TEMPLATE.splitlines() if "=" in ln]
    f.write_text("\n".join(ln.split("  #")[0] for ln in lines) + "\n")
    data = config.read_file(f)
    assert set(data) == set(config.KEYS)


def test_list_items_must_be_strings(tmp_path):
    f = tmp_path / "c.toml"
    f.write_text("only = ['claude', 1]\n")
    with pytest.raises(config.ConfigError, match="harus string"):
        config.read_file(f)


def test_part_flags_conflict_and_since_is_validated(tmp_path):
    f = tmp_path / "c.toml"
    f.write_text("identities_only = true\nmessages_only = true\n")
    with pytest.raises(config.ConfigError, match="bersamaan"):
        config.read_file(f)
    f.write_text("since = 'lusa'\n")
    with pytest.raises(config.ConfigError, match="tidak dikenali"):
        config.read_file(f)
    f.write_text("until = 'besok'\n")
    with pytest.raises(config.ConfigError, match="tidak dikenali"):
        config.read_file(f)


def test_unknown_key_suggests_the_closest_one(tmp_path):
    path = tmp_path / "c.toml"
    path.write_text("include_bot = true\n")
    with pytest.raises(config.ConfigError, match="Mungkin maksudnya 'include_bots'"):
        config.read_file(path)


def test_gitclaim_config_env_wins(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("GITCLAIM_CONFIG", str(tmp_path / "ci.toml"))
    assert REAL_USER_CONFIG_PATH() == tmp_path / "ci.toml"


def test_user_config_path_on_windows(monkeypatch, tmp_path):
    monkeypatch.delenv("GITCLAIM_CONFIG", raising=False)
    monkeypatch.setattr(config.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert REAL_USER_CONFIG_PATH() == tmp_path / "gitclaim" / "config.toml"


def test_absolute_pattern_paths_are_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "user_config_path", lambda: tmp_path / "missing.toml")
    absolute = (tmp_path / "abs.toml").resolve().as_posix()  # garis miring biasa: aman di string TOML
    (tmp_path / ".gitclaim.toml").write_text(f'patterns = ["{absolute}"]\n')
    assert config.load(tmp_path).values["patterns"] == [absolute]


def test_init_does_not_overwrite(tmp_path):
    path = tmp_path / "sub" / "config.toml"
    assert config.init(path)
    path.write_text('name = "Mine"\n')
    assert not config.init(path)
    assert path.read_text() == 'name = "Mine"\n'


@pytest.mark.parametrize("value", ["auto", "always", "never"])
def test_color_accepts_known_modes(tmp_path, value):
    f = tmp_path / "c.toml"
    f.write_text(f'color = "{value}"\n')
    assert config.read_file(f) == {"color": value}


def test_color_rejects_other_values(tmp_path):
    f = tmp_path / "c.toml"
    f.write_text('color = "yes"\n')
    with pytest.raises(config.ConfigError, match="auto, always, never"):
        config.read_file(f)


def test_pattern_path_with_a_tilde_points_into_home(tmp_path, tmp_path_factory, monkeypatch):
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))  # expanduser di Windows
    (tmp_path / ".gitclaim.toml").write_text('patterns = ["~/pola/ekstra.toml"]\n')
    assert config.load(tmp_path).values["patterns"] == [str(home / "pola" / "ekstra.toml")]


def test_non_utf8_config_is_a_config_error(tmp_path):
    f = tmp_path / "c.toml"
    f.write_bytes(b'name = "\xff\xfe"\n')
    with pytest.raises(config.ConfigError, match="UTF-8"):
        config.read_file(f)


def test_unreadable_config_is_a_config_error(tmp_path):
    folder = tmp_path / "c.toml"
    folder.mkdir()  # bukan file: read_text gagal dengan OSError di semua OS
    with pytest.raises(config.ConfigError, match="tidak bisa dibaca"):
        config.read_file(folder)


@pytest.mark.parametrize("key", ["name", "email", "since", "until"])
def test_empty_string_values_are_refused(tmp_path, key):
    f = tmp_path / "c.toml"
    f.write_text(f'{key} = "  "\n')
    with pytest.raises(config.ConfigError, match=f"'{key}' kosong"):
        config.read_file(f)
