"""Tests of `arras --docker` (`arras.editor.container`), `ARRAS_TOKEN`, and
`ARRAS_EDITOR_PORTS` (decision 16.31; fast, no network, no Docker)"""

import os
import socket
import doctest
import threading
import subprocess

import pytest

import arras.editor.cli
import arras.editor.servers
import arras.editor.container
from arras.editor.container import docker_command, ContainerError, CONTAINER_ROOT
from arras.editor.servers import editor_ports, free_port, EditorServers
from arras.editor import EditorError

def test_doctest_container():
    for module in (arras.editor.container, arras.editor.servers):
        result = doctest.testmod(module)
        assert result.failed == 0 and result.attempted > 0

def test_docker_command():
    """The container gets the token from the environment, the projects folder, the
    page and editor ports (same numbers on both sides), and the server options"""
    cmd = docker_command("/p", 9000, image="img:1", project="ieee13", debug=True, user="501:20")
    assert cmd[:4] == ["docker", "run", "--rm", "--init"]
    assert cmd[cmd.index("--name")+1] == "arras-9000"
    envs = [cmd[i+1] for i, x in enumerate(cmd) if x == "-e"]
    assert envs == ["ARRAS_TOKEN", "ARRAS_EDITOR_PORTS=9001-9020"] # no token value on the command line
    assert cmd[cmd.index("-v")+1] == f"/p:{CONTAINER_ROOT}"
    assert [cmd[i+1] for i, x in enumerate(cmd) if x == "-p"] == ["127.0.0.1:9000:9000", "127.0.0.1:9001-9020:9001-9020"]
    assert cmd[cmd.index("--user")+1] == "501:20"
    rest = cmd[cmd.index("img:1")+1:]
    assert rest == ["--host", "0.0.0.0", "--remote", "--no-browser", "--port", "9000", "--root", CONTAINER_ROOT,
        "--debug", "--project", "ieee13"]

def test_docker_command_remote():
    cmd = docker_command("/p", 8070, remote=True)
    assert [cmd[i+1] for i, x in enumerate(cmd) if x == "-p"] == ["8070:8070", "8071-8090:8071-8090"]
    assert "--user" not in cmd and "--project" not in cmd and "--debug" not in cmd

def test_host_user(monkeypatch):
    if not hasattr(os, "getuid"):
        assert arras.editor.container.host_user() is None
        return
    monkeypatch.setattr(os, "getuid", lambda: 1234)
    monkeypatch.setattr(os, "getgid", lambda: 99)
    assert arras.editor.container.host_user() == "1234:99"
    monkeypatch.setattr(os, "getuid", lambda: 0)
    assert arras.editor.container.host_user() is None

def test_run_errors(tmp_path, monkeypatch):
    """`run()` refuses a mask, ports out of range, a missing docker, and a busy port"""
    root = str(tmp_path / "root")
    with pytest.raises(ContainerError, match="does not accept a --remote mask"):
        arras.editor.container.run(root, 8070, remote="10.0.0.0/8")
    with pytest.raises(ContainerError, match="choose a port up to 65515"):
        arras.editor.container.run(root, 65530)
    monkeypatch.setattr(arras.editor.container.shutil, "which", lambda name: None)
    with pytest.raises(ContainerError, match="docker command is not on the PATH"):
        arras.editor.container.run(root, 8070)
    monkeypatch.setattr(arras.editor.container.shutil, "which", lambda name: "/usr/bin/docker")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        with pytest.raises(ContainerError, match="is in use"):
            arras.editor.container.run(root, sock.getsockname()[1])
    assert not os.path.exists(root)

def test_run_pull_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(arras.editor.container.shutil, "which", lambda name: "/usr/bin/docker")
    calls = []
    monkeypatch.setattr(arras.editor.container.subprocess, "run",
        lambda cmd, **kw: calls.append(cmd) or subprocess.CompletedProcess(cmd, 1))
    with pytest.raises(ContainerError, match="cannot pull img:9"):
        arras.editor.container.run(str(tmp_path / "root"), free_port(), image="img:9")
    assert calls == [["/usr/bin/docker", "pull", "img:9"]]

def test_run(tmp_path, monkeypatch, capsys):
    """`run()` starts docker with the token in its environment, waits for the
    server, prints the URL, opens the browser, and returns docker's exit code"""
    monkeypatch.setattr(arras.editor.container.shutil, "which", lambda name: "/usr/bin/docker")
    started, opened, done = {}, [], threading.Event()
    class Proc:
        def __init__(self, cmd, env):
            started.update(cmd=cmd, env=env)
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def poll(self):
            return None
        def wait(self, timeout=None):
            done.wait(5)
            return 0
    monkeypatch.setattr(arras.editor.container.subprocess, "Popen", Proc)
    monkeypatch.setattr(arras.editor.container, "wait_for_server", lambda port, token, proc: True)
    monkeypatch.setattr(arras.editor.container.webbrowser, "open", lambda url: opened.append(url) or done.set())
    root = tmp_path / "root"
    port = free_port()
    assert arras.editor.container.run(str(root), port, "ieee13", image="img:2", pull=False) == 0
    assert root.is_dir()
    token = started["env"]["ARRAS_TOKEN"]
    assert len(token) >= 16 and token not in " ".join(started["cmd"])
    assert started["cmd"][0] == "/usr/bin/docker" and "img:2" in started["cmd"]
    assert opened == [f"http://localhost:{port}/?token={token}#ieee13"]
    assert f"URL........ http://localhost:{port}/?token={token}#ieee13" in capsys.readouterr().out

def test_wait_for_server_exited():
    class Exited:
        def poll(self):
            return 1
    assert arras.editor.container.wait_for_server(free_port(), "x"*16, Exited(), timeout=5) is False
    assert arras.editor.container.wait_for_server(free_port(), "x"*16, None, timeout=0.6) is False

def test_cli_docker(tmp_path, monkeypatch, capsys):
    """`arras --docker` calls `container.run()`; `--host` with it, and `--image`
    or `--no-pull` without it, are refused"""
    calls = []
    monkeypatch.setattr(arras.editor.container, "run", lambda *args: calls.append(args) or 0)
    root = str(tmp_path / "root")
    assert arras.editor.cli.main(["--docker", "-r", root, "ieee13", "-p", "9000", "--no-browser",
        "--image", "img:3", "--no-pull"]) == 0
    assert arras.editor.cli.main(["--docker", "-r", root, "--remote"]) == 0
    assert calls == [(root, 9000, "ieee13", False, None, "img:3", False, False),
        (root, 8070, None, True, "any", None, True, False)]
    assert arras.editor.cli.main(["--docker", "--host", "0.0.0.0"]) == 1
    assert "--docker does not accept --host" in capsys.readouterr().err
    assert arras.editor.cli.main(["-r", root, "--no-pull"]) == 1
    assert "--image and --no-pull need --docker" in capsys.readouterr().err
    monkeypatch.setattr(arras.editor.container, "run",
        lambda *args: (_ for _ in ()).throw(ContainerError("no docker here")))
    assert arras.editor.cli.main(["--docker", "-r", root]) == 1
    assert "ERROR [arras]: no docker here" in capsys.readouterr().err

def test_session_token(monkeypatch):
    """`ARRAS_TOKEN` gives the session token of a new server (16.31)"""
    monkeypatch.delenv("ARRAS_TOKEN", raising=False)
    first, second = arras.editor.cli.session_token(), arras.editor.cli.session_token()
    assert first != second and len(first) >= 16
    monkeypatch.setenv("ARRAS_TOKEN", "abcdefghijklmnopqrstuvwxyz")
    assert arras.editor.cli.session_token() == "abcdefghijklmnopqrstuvwxyz"
    monkeypatch.setenv("ARRAS_TOKEN", "short")
    with pytest.raises(ValueError, match="at least 16 characters"):
        arras.editor.cli.session_token()

def test_editor_ports(monkeypatch):
    """`ARRAS_EDITOR_PORTS` limits the module editor ports (16.31)"""
    monkeypatch.delenv("ARRAS_EDITOR_PORTS", raising=False)
    assert editor_ports() is None
    monkeypatch.setenv("ARRAS_EDITOR_PORTS", " 8071-8073 ")
    assert editor_ports() == range(8071, 8074)
    for bad in ("x", "9000-8000", "0-10", "1-70000", "8071-x", "-5"):
        with pytest.raises(ValueError, match="is not a port or a range"):
            editor_ports(bad)

def test_free_port_range():
    """`free_port()` takes the first free port of the range, and fails when none is"""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        busy = sock.getsockname()[1]
        if busy < 65535 - 50:
            assert busy < free_port("127.0.0.1", range(busy, busy + 50)) < busy + 50
        with pytest.raises(OSError, match="no free port"):
            free_port("127.0.0.1", range(busy, busy + 1))

def test_editor_servers_no_port(tmp_path, monkeypatch):
    """With no free port in `ARRAS_EDITOR_PORTS`, opening an editor fails with `EditorError`"""
    class Never(arras.editor.Editor):
        module = "never"
        formats = ("glm",)
        def command(self, path, host, port, token):
            raise AssertionError("not started")
    path = tmp_path / "m.glm"
    path.write_text("")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        busy = sock.getsockname()[1]
        monkeypatch.setenv("ARRAS_EDITOR_PORTS", str(busy))
        with pytest.raises(EditorError, match="cannot start: no free port"):
            EditorServers().open(str(path), Never())
    monkeypatch.setenv("ARRAS_EDITOR_PORTS", "bad")
    with pytest.raises(EditorError, match="is not a port or a range"):
        EditorServers().open(str(path), Never())
