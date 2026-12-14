import pytest

from gitclaim import config


def test_read_file_accepts_known_keys(tmp_path):
    f = tmp_path / "c.toml"
    f.write_text('name = "Budi"\nemail = "budi@example.com"\ninclude_bots = true\nonly = ["claude"]\n')
    assert config.read_file(f) == {"name": "Budi", "email": "budi@example.com", "include_bots": True,
                                   "only": ["claude"]}


@pytest.mark.parametrize("body,msg", [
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
    assert config.user_config_path() == tmp_path / "gitclaim" / "config.toml"
