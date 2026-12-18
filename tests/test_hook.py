import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from gitclaim import hook
from gitclaim.cli import main

from .helpers import commit, log, sh


def test_install_and_uninstall(empty_repo):
    assert hook.status() == "absent"
    path = hook.install()
    assert hook.status() == "installed"
    assert hook.MARKER in path.read_text()
    assert hook.uninstall()
    assert hook.status() == "absent"
    assert not hook.uninstall()


def test_foreign_hook_is_kept_unless_forced(empty_repo):
    path = hook.hooks_dir() / "commit-msg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\necho mine\n")
    with pytest.raises(FileExistsError):
        hook.install()
    hook.install(force=True)
    assert (path.parent / "commit-msg.bak").read_text() == "#!/bin/sh\necho mine\n"
    hook.uninstall()
    assert path.read_text() == "#!/bin/sh\necho mine\n"


def test_second_forced_install_never_overwrites_an_older_backup(empty_repo, capsys):
    path = hook.hooks_dir() / "commit-msg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\necho first\n")
    hook.install(force=True)
    path.write_text("#!/bin/sh\necho second\n")
    assert main(["hook", "install", "--force"]) == 0
    assert "commit-msg.bak.1" in capsys.readouterr().out
    assert (path.parent / "commit-msg.bak").read_text() == "#!/bin/sh\necho first\n"
    assert (path.parent / "commit-msg.bak.1").read_text() == "#!/bin/sh\necho second\n"
    hook.uninstall()
    assert path.read_text() == "#!/bin/sh\necho first\n"


def test_core_hooks_path_is_respected(empty_repo):
    sh("git", "config", "core.hooksPath", ".githooks", cwd=empty_repo)
    assert hook.install() == empty_repo / ".githooks" / "commit-msg"


def test_core_hooks_path_with_a_tilde_points_into_home(empty_repo, tmp_path_factory, monkeypatch):
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    sh("git", "config", "core.hooksPath", "~/myhooks", cwd=empty_repo)
    path = hook.install()
    assert path.resolve() == (home / "myhooks" / "commit-msg").resolve()
    assert not (empty_repo / "~").exists()


def test_hook_cleans_real_commits(empty_repo):
    hook.install()
    commit(empty_repo, "a.txt", "feat: a\n\nCo-authored-by: Claude <noreply@anthropic.com>")
    assert "anthropic" not in log(empty_repo)


def test_check_mode_rejects_the_commit(empty_repo):
    hook.install(mode="check")
    (empty_repo / "a.txt").write_text("a")
    sh("git", "add", "a.txt", cwd=empty_repo)
    p = subprocess.run(["git", "commit", "-q", "-m", "feat: a\n\nCo-authored-by: Claude <noreply@anthropic.com>"],
                       cwd=empty_repo, capture_output=True, text=True)
    assert p.returncode != 0
    assert "Co-authored-by" in p.stderr


@pytest.mark.skipif(sys.platform == "win32", reason="PATH minimal hanya dites di Unix")
def test_missing_python_does_not_block_commits(empty_repo):
    path = hook.install()
    current = f"PY={hook.sh_quote(Path(sys.executable).as_posix())}"
    path.write_text(path.read_text().replace(current, "PY='/nonexistent/python'"))
    env = {"PATH": os.pathsep.join([os.path.dirname(shutil.which("git")), "/usr/bin", "/bin"])}
    (empty_repo / "a.txt").write_text("a")
    sh("git", "add", "a.txt", cwd=empty_repo)
    p = subprocess.run(["git", "commit", "-q", "-m", "feat: a"], cwd=empty_repo, capture_output=True, text=True,
                       env={**os.environ, **env})
    assert p.returncode == 0
    assert "gitclaim: tidak ditemukan" in p.stderr


@pytest.mark.skipif(sys.platform == "win32", reason="PATH minimal hanya dites di Unix")
def test_python_without_gitclaim_does_not_block_commits(empty_repo, tmp_path):
    fake = tmp_path / "python"
    fake.write_text("#!/bin/sh\necho 'No module named gitclaim' >&2\nexit 1\n")
    fake.chmod(0o755)
    path = hook.install()
    current = f"PY={hook.sh_quote(Path(sys.executable).as_posix())}"
    path.write_text(path.read_text().replace(current, f"PY={hook.sh_quote(fake.as_posix())}"))
    assert not hook.python_missing()
    env = {"PATH": os.pathsep.join([os.path.dirname(shutil.which("git")), "/usr/bin", "/bin"])}
    (empty_repo / "a.txt").write_text("a")
    sh("git", "add", "a.txt", cwd=empty_repo)
    p = subprocess.run(["git", "commit", "-q", "-m", "feat: a"], cwd=empty_repo, capture_output=True, text=True,
                       env={**os.environ, **env})
    assert p.returncode == 0, p.stderr
    assert "gitclaim: tidak ditemukan" in p.stderr


@pytest.mark.parametrize(
    "path", ["/opt/py/bin/python", "/tmp/a b/python", "/tmp/$HOME/`x`/\"q\"/python", "/tmp/it's/python"]
)
def test_sh_quote_round_trips(path):
    assert hook.sh_unquote(hook.sh_quote(path)) == path


@pytest.mark.skipif(sys.platform == "win32", reason="sh hanya dites di Unix")
@pytest.mark.parametrize("path", ["/tmp/$HOME/python", "/tmp/`touch pwned`/python", "/tmp/it's \"q\"/python"])
def test_hook_python_path_is_not_expanded_by_sh(tmp_path, path):
    p = subprocess.run(["sh", "-c", f"PY={hook.sh_quote(path)}; printf %s \"$PY\""], cwd=tmp_path,
                       capture_output=True, text=True, check=True)
    assert p.stdout == path
    assert not (tmp_path / "pwned").exists()


def test_old_double_quoted_hook_is_still_understood(empty_repo):
    path = hook.install()
    path.write_text(path.read_text().replace(f"PY={hook.sh_quote(Path(sys.executable).as_posix())}",
                                             'PY="/nonexistent/python"'))
    assert hook.python_missing()
    assert hook.sh_unquote("plain") is None


def test_hook_status_json(empty_repo, capsys):
    assert main(["hook", "status", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["status"] == "absent"
    assert data["mode"] is None
    hook.install(mode="check")
    assert main(["hook", "status", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert (data["status"], data["mode"], data["python_missing"]) == ("installed", "check", False)
    assert data["python_lacks_gitclaim"] is False
    assert data["path"].endswith("commit-msg")


def test_hook_show_prints_the_script(empty_repo, capsys):
    assert main(["hook", "show", "--mode", "check"]) == 0
    out = capsys.readouterr().out
    assert out == hook.script("check")
    assert "clean-msg --check" in out
    assert hook.status() == "absent"


def test_reinstall_switches_mode(empty_repo):
    hook.install(mode="clean")
    assert hook.installed_mode() == "clean"
    hook.install(mode="check")
    assert hook.installed_mode() == "check"
    assert not (hook.hooks_dir() / "commit-msg.bak").exists()


@pytest.mark.parametrize("mode", sorted(hook.MODES))
def test_script_shape(mode):
    text = hook.script(mode)
    assert text.startswith("#!/bin/sh\n" + hook.MARKER + "\n")
    assert text.endswith("exit 0\n")
    assert hook.MODES[mode][0] in text


@pytest.mark.skipif(sys.platform == "win32", reason="izin eksekusi hanya berarti di Unix")
def test_saved_python_that_cannot_run_counts_as_lacking_gitclaim(repo, tmp_path):
    broken = tmp_path / "python"
    broken.write_text("bukan program")
    path = hook.install()
    path.write_text(path.read_text().replace(Path(sys.executable).as_posix(), broken.as_posix()))
    assert hook.saved_python() == broken
    assert hook.python_lacks_gitclaim()


def test_saved_python_ignores_an_unquoted_py_line(repo):
    path = hook.install()
    lines = path.read_text().splitlines(keepends=True)
    lines = ["PY=/usr/bin/python3\n" if line.startswith("PY=") else line for line in lines]
    path.write_text("".join(lines))
    assert hook.saved_python() is None
    assert not hook.python_missing()


def test_saved_python_is_none_without_a_gitclaim_hook(repo):
    assert hook.saved_python() is None
    assert not hook.python_lacks_gitclaim()


@pytest.mark.skipif(sys.platform == "win32", reason="Python palsu berupa script sh")
def test_hook_status_warns_when_the_python_lost_gitclaim(repo, tmp_path, capsys):
    fake = tmp_path / "python"
    fake.write_text("#!/bin/sh\nexit 1\n")
    fake.chmod(0o755)
    path = hook.install()
    path.write_text(path.read_text().replace(Path(sys.executable).as_posix(), fake.as_posix()))
    assert main(["hook", "status"]) == 0
    out = capsys.readouterr()
    assert "gitclaim sudah tidak terpasang" in out.out + out.err
