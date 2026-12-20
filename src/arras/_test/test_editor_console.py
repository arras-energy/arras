# pylint: disable=line-too-long
"""Tests of the terminal commands of the page server (`arras.editor.console`, decisions 16.34, 16.36)"""
# pylint: disable=missing-function-docstring,redefined-outer-name

import os
import queue
import signal
import threading
import time

import pytest

import arras.editor.cli
import arras.editor.console
import arras.editor.servers
from arras.editor.console import Commands, Console, fd_reader, shell_command
from arras.editor.server import create_app

class Page:
    """A page that polls `commands` in a thread and answers with `answer(command)`"""

    def __init__(self, commands:Commands, client:str, answer):
        self.commands = commands
        self.client = client
        self.answer = answer
        self.got = []
        self.done = threading.Event()
        commands.poll(client) # registers the page
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        after = self.commands.poll(self.client)["last"]
        while not self.done.is_set():
            data = self.commands.poll(self.client, after, timeout=0.05)
            after = data["last"]
            for command in data["commands"]:
                self.got.append(command)
                self.commands.reply(self.client, command["id"], self.answer(command))

    def stop(self):
        self.done.set()
        self.thread.join(2)

def lines(*typed):
    """A `read(timeout)` that returns `typed`, then raises `queue.Empty`"""
    items = list(typed)
    def read(_timeout):
        if not items:
            raise queue.Empty
        item = items.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item
    return read

class Output(list):
    """A `write` that keeps the lines printed"""
    def __call__(self, text="", end="\n", flush=False): # pylint: disable=unused-argument
        self.append(str(text))
    def text(self):
        return "\n".join(self)

def page_answer(project="ieee13", dirty=(), save_ok=True):
    def answer(command):
        if command["type"] == "state":
            return {"ok": True, "project": project, "dirty": list(dirty)}
        if command["type"] == "save":
            if not save_ok:
                return {"ok": False, "error": "the editor could not save"}
            return {"ok": True, "project": project} | ({"copy": command["name"]} if command.get("name") else {})
        return {"ok": True}
    return answer

@pytest.fixture
def commands():
    hub = Commands()
    yield hub
    hub.close()

def test_commands_poll_and_reply(commands):
    assert commands.poll("a") == {"commands": [], "last": 0}
    assert commands.poll("a", 0, timeout=0.01) == {"commands": [], "last": 0}
    first = commands.post("state")
    second = commands.post("save", {"name": "x"}, clients=["b"])
    assert commands.poll("a", 0, timeout=0.01) == {"commands": [{"id": first, "type": "state"}], "last": second}
    assert commands.poll("b", 0, timeout=0.01)["commands"] == [{"id": first, "type": "state"},
        {"id": second, "type": "save", "name": "x"}]
    assert commands.poll("b", first, timeout=0.01)["commands"] == [{"id": second, "type": "save", "name": "x"}]
    assert commands.pages() == ["a", "b"]
    commands.reply("a", first, {"ok": True})
    assert commands.wait(first, ["a", "b"], 0.01) == {"a": {"ok": True}} # b did not answer
    commands.reply("b", first, {"ok": False})
    assert commands.wait(first, ["a", "b"], 1) == {"a": {"ok": True}, "b": {"ok": False}}
    commands.reply("a", 999, {}) # unknown command: ignored
    commands.forget("a")
    assert commands.pages() == ["b"]

def test_commands_pages_expire():
    hub = Commands(page_timeout=0.05)
    hub.poll("a")
    assert hub.pages() == ["a"]
    time.sleep(0.1)
    assert not hub.pages()

def test_commands_poll_waits(commands):
    commands.poll("a")
    threading.Timer(0.1, commands.post, args=("exit",)).start()
    started = time.monotonic()
    got = commands.poll("a", 0, timeout=5)
    assert got["commands"] == [{"id": 1, "type": "exit"}] and time.monotonic() - started < 4

def test_commands_close_ends_poll(commands):
    threading.Timer(0.1, commands.close).start()
    started = time.monotonic()
    assert commands.poll("a", 0, timeout=5)["commands"] == []
    assert time.monotonic() - started < 4

def test_routes(tmp_path, commands):
    app = create_app(str(tmp_path), commands=commands, servers=arras.editor.servers.EditorServers())
    client = app.test_client()
    assert client.get("/api/meta").get_json()["console"] is True
    assert client.get("/api/commands?client=p1").get_json() == {"commands": [], "last": 0}
    assert client.get("/api/commands").status_code == 400
    assert client.get("/api/commands?client=p1&after=x").status_code == 400
    command = commands.post("state")
    data = client.get("/api/commands?client=p1&after=0").get_json()
    assert data == {"commands": [{"id": command, "type": "state"}], "last": command}
    res = client.post("/api/commands/reply", json={"client": "p1", "id": command, "reply": {"ok": True, "dirty": []}},
        headers={"X-Arras": "1"})
    assert res.status_code == 200
    assert commands.wait(command, ["p1"], 1) == {"p1": {"ok": True, "dirty": []}}
    assert client.post("/api/commands/reply", json={"client": "p1", "id": "x"}, headers={"X-Arras": "1"}).status_code == 400
    assert client.post("/api/commands/reply", json={"client": "p1", "id": command}).status_code == 403 # no X-Arras
    exit_token = client.get("/api/meta").get_json()["exit_token"]
    assert client.post("/api/commands/leave", json={"token": "wrong", "client": "p1"}).status_code == 403
    assert commands.pages() == ["p1"]
    assert client.post("/api/commands/leave", json={"token": exit_token, "client": "p1"}).status_code == 200 # a beacon
    assert not commands.pages()

def test_routes_without_commands(tmp_path):
    client = create_app(str(tmp_path), servers=arras.editor.servers.EditorServers()).test_client()
    assert client.get("/api/meta").get_json()["console"] is False
    res = client.get("/api/commands?client=p1")
    assert res.status_code == 404 and "no terminal commands" in res.get_json()["error"]

def test_help_open_unknown(commands):
    out, opened = Output(), []
    console = Console(commands, "http://localhost:8070/?token=t", read=lines(), write=out,
        browser=lambda url: opened.append(url) or not opened[1:])
    assert not console.execute("help") and "quit [--force|--save]" in out.text()
    assert not console.execute("open") and opened == ["http://localhost:8070/?token=t"]
    assert not console.execute("open") and "open http://localhost:8070/?token=t" in out[-1] # no browser
    assert not console.execute("frobnicate") and "unknown command 'frobnicate'" in out[-1]
    assert not console.execute("quit --now") and "unknown command" in out[-1]
    assert not console.execute("save a b") and "unknown command" in out[-1]
    assert not console.execute('save "unterminated') and "quotation" in out[-1]
    assert not console.execute("   ")
    assert not console.execute("quit --force --save") and "not both" in out[-1]

def test_no_page(commands):
    out = Output()
    console = Console(commands, "url", read=lines(), write=out)
    assert not console.execute("save") and "no page is open" in out[-1]
    assert not console.execute("close") and "no page is open" in out[-1]
    assert console.execute("quit") # nothing unsaved anywhere

def test_save(commands):
    out = Output()
    page = Page(commands, "p1", page_answer())
    try:
        console = Console(commands, "url", read=lines(), write=out)
        assert not console.execute("save") and out[-1] == "arras: saved project ieee13"
        assert not console.execute("save ieee13-v2") and out[-1] == "arras: saved project ieee13 as ieee13-v2"
        assert [c["type"] for c in page.got] == ["save", "save"] and page.got[1]["name"] == "ieee13-v2"
    finally:
        page.stop()

def test_save_as_needs_one_page(commands):
    out = Output()
    pages = [Page(commands, "p1", page_answer()), Page(commands, "p2", page_answer())]
    try:
        console = Console(commands, "url", read=lines(), write=out)
        assert not console.execute("save copy") and "2 pages are open" in out[-1]
        assert not any(page.got for page in pages)
        assert not console.execute("save") and out[-2:] == ["arras: saved project ieee13"] * 2
    finally:
        for page in pages:
            page.stop()

def test_save_fails(commands):
    out = Output()
    page = Page(commands, "p1", page_answer(save_ok=False))
    try:
        console = Console(commands, "url", read=lines(), write=out)
        assert not console.execute("save") and "not saved: the editor could not save" in out[-1]
        assert not console.execute("quit --save") and "not stopped" in out[-1] # a failed save keeps it running
        assert console.execute("quit --force")
        assert page.got[-1]["type"] == "exit"
    finally:
        page.stop()

def test_quit_asks_when_unsaved(commands):
    out = Output()
    page = Page(commands, "p1", page_answer(dirty=["PyPower (ieee13.glm)"]))
    try:
        console = Console(commands, "url", read=lines("n", "y"), write=out)
        assert not console.execute("quit") # answered n
        assert any("PyPower (ieee13.glm) has unsaved changes" in x for x in out)
        assert "exit" not in [c["type"] for c in page.got]
        assert console.execute("quit") # answered y
        assert page.got[-1]["type"] == "exit"
    finally:
        page.stop()

def test_quit_save(commands):
    page = Page(commands, "p1", page_answer(dirty=["PyPower (ieee13.glm)"]))
    try:
        console = Console(commands, "url", read=lines(), write=Output())
        assert console.execute("quit --save") # saves first, does not ask
        assert [c["type"] for c in page.got] == ["save", "exit"]
    finally:
        page.stop()

def test_close(commands):
    out = Output()
    page = Page(commands, "p1", page_answer(dirty=["PyPower (ieee13.glm)"]))
    try:
        console = Console(commands, "url", read=lines("no", "yes"), write=out)
        assert not console.execute("close") # answered no
        assert [c["type"] for c in page.got] == ["state"]
        assert not console.execute("close") # answered yes; the server keeps running
        assert page.got[-1]["type"] == "close" and "closed 1 page" in out[-1]
        assert not commands.pages() # forgotten until it polls again
    finally:
        page.stop()

def test_run_ctrl_c_twice(commands):
    out = Output()
    console = Console(commands, "url", read=lines(KeyboardInterrupt(), KeyboardInterrupt()), write=out)
    assert console.run(threading.Event()) == "interrupt"
    assert any("Ctrl-C again stops the server" in x for x in out)

def test_run_command_resets_ctrl_c(commands):
    out = Output()
    console = Console(commands, "url", read=lines(KeyboardInterrupt(), "help", KeyboardInterrupt(), "quit"), write=out)
    assert console.run(threading.Event()) == "quit"
    assert sum("Ctrl-C again" in x for x in out) == 2

def test_run_stopped(commands):
    stopped = threading.Event()
    threading.Timer(0.1, stopped.set).start()
    assert Console(commands, "url", read=lines(), write=Output()).run(stopped) == "stopped"

def test_run_end_of_input(commands):
    stopped = threading.Event()
    threading.Timer(0.3, stopped.set).start()
    console = Console(commands, "url", read=lines(None, "quit"), write=Output())
    assert console.run(stopped) == "stopped" # input ended: "quit" is not read, the server runs on
    class Interrupted(threading.Event):
        """Ctrl-C arrives while the console waits for the server"""
        def wait(self, timeout=None):
            raise KeyboardInterrupt
    console = Console(commands, "url", read=lines(None), write=Output())
    assert console.run(Interrupted()) == "interrupt" # after the input ended, one Ctrl-C stops the server

def test_serve_with_console(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ARRAS_USERDIR", str(tmp_path / "user"))
    monkeypatch.setattr(arras.editor.console, "stdin_reader", lambda: lines("help", "quit --force"))
    port = arras.editor.servers.free_port()
    assert arras.editor.cli.serve(str(tmp_path / "root"), "127.0.0.1", port, browser=False, console=True) == 0
    out = capsys.readouterr().out
    assert "Type help for the commands; Ctrl-C twice to stop server" in out
    assert "quit [--force|--save]" in out and "thanks for using Arras Energy" in out
    assert arras.editor.cli.running_server("127.0.0.1", port) is None

def test_no_input_option(monkeypatch):
    seen = {}
    def serve(*args, **kwargs): # pylint: disable=unused-argument
        seen["console"] = kwargs.get("console")
        return 0
    monkeypatch.setattr(arras.editor.cli, "serve", serve)
    assert arras.editor.cli.main(["--no-input", "--no-browser"]) == 0
    assert seen["console"] is False
    assert arras.editor.cli.main(["--no-browser"]) == 0
    assert seen["console"] is None # on when the terminal is one

posix = pytest.mark.skipif(os.name == "nt", reason="POSIX shell")

def shared(read):
    """`read` marked as sharing the standard input with `shell`"""
    read.shared = True
    return read

def test_help_lists_shell(commands):
    out = Output()
    assert not Console(commands, "url", read=lines(), write=out).execute("help")
    assert "shell [ARGS ...]" in out.text()

@posix
def test_shell_command(monkeypatch):
    monkeypatch.setenv("SHELL", "/bin/bash")
    assert shell_command() == ["/bin/bash"]
    assert shell_command("ls | wc") == ["/bin/bash", "-c", "ls | wc"]
    monkeypatch.delenv("SHELL")
    assert shell_command("ls") == ["/bin/sh", "-c", "ls"]

@posix
def test_shell_runs_command(commands, tmp_path, monkeypatch):
    monkeypatch.setenv("SHELL", "/bin/sh")
    monkeypatch.setenv("ARRAS_SHELL_TEST", "from the server")
    out = Output()
    console = Console(commands, "url", read=lines(), write=out, root=str(tmp_path))
    assert not console.execute('shell pwd > where.txt; echo "$ARRAS_SHELL_TEST" | tr a-z A-Z > env.txt')
    assert (tmp_path / "where.txt").read_text().strip() == os.path.realpath(tmp_path)
    assert (tmp_path / "env.txt").read_text().strip() == "FROM THE SERVER"
    assert not out # status 0: nothing printed
    assert console.shell("exit 3") == 3 and "command exited with status 3" in out[-1]
    assert not console.execute('SHELL echo "unterminated') and "exited with status" in out[-1] # the shell's syntax error
    assert console.shell("cat") == 0 # no shared input: the command reads none

@posix
def test_shell_interactive(commands, tmp_path, monkeypatch):
    out = Output()
    console = Console(commands, "url", read=lines(), write=out, root=str(tmp_path))
    assert not console.execute("shell") and "needs a terminal input" in out[-1] # input not shared
    monkeypatch.setenv("SHELL", "/bin/true")
    console = Console(commands, "url", read=shared(lines()), write=out, root=str(tmp_path))
    handler = signal.getsignal(signal.SIGINT)
    assert console.shell() == 0 and "exit the shell to return" in out[-1]
    assert signal.getsignal(signal.SIGINT) is handler # restored
    monkeypatch.setenv("SHELL", "/bin/false")
    assert console.shell() == 1 and "shell exited with status 1" in out[-1]
    monkeypatch.setenv("SHELL", str(tmp_path / "no-such-shell"))
    assert console.shell() is None and "cannot run" in out[-1]

@posix
def test_run_shell_then_quit(commands, tmp_path, monkeypatch):
    monkeypatch.setenv("SHELL", "/bin/sh")
    console = Console(commands, "url", read=lines("shell touch made", "quit"), write=Output(), root=str(tmp_path))
    assert console.run(threading.Event()) == "quit"
    assert (tmp_path / "made").exists()

@posix
def test_fd_reader():
    rd, wr = os.pipe()
    try:
        read = fd_reader(rd)
        assert read.shared
        with pytest.raises(queue.Empty):
            read(0.01)
        os.write(wr, b"left\n")
        assert os.read(rd, 100) == b"left\n" # not read between calls: a shell gets it
        os.write(wr, b"one\r\ntwo\npar")
        assert read(0.1) == "one" and read(0.1) == "two"
        with pytest.raises(queue.Empty):
            read(0.01) # a partial line waits
        os.write(wr, "tial \u00e9\n".encode())
        assert read(0.1) == "partial \u00e9"
        os.write(wr, b"last")
        os.close(wr)
        wr = None
        assert read(0.1) == "last" and read(0.1) is None
    finally:
        os.close(rd)
        if wr is not None:
            os.close(wr)
