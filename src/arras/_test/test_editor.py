"""Tests of `arras.editor`: the module editor API, projects, editor servers,
and `arras --edit` (fast, no network)"""

import os
import sys
import json
import doctest
import urllib.error
import importlib.metadata

import pytest

import arras.editor
import arras.editor.cli
import arras.editor.project
import arras.editor.servers
from arras.editor import Editor, EditorError, model_modules, editors_for, get_editor, editors
from arras.editor.project import Workspace, Project, ProjectError, check_name
from arras.editor.servers import EditorServers, python_command
from arras.main import main

class FakeEditor(Editor):
    """An editor whose server is Python's `http.server` (no token check)"""
    module = "fake"
    title = "Fake editor"
    formats = ("glm", "fake")
    new_formats = ("glm",)
    def command(self, path, host, port, token):
        return python_command("http.server", str(port), "--bind", host)
    def templates(self):
        return ["blank"]
    def new_model(self, path, template=None):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(f"module fake;\n// {template}\n")

class OtherEditor(FakeEditor):
    module = "other"
    title = "Other editor"
    formats = ("glm",)

class BadEditor(FakeEditor):
    def command(self, path, host, port, token):
        return [sys.executable, "-c", "import sys; print('no license'); sys.exit(3)"]

def test_doctest():
    for module in (arras.editor, arras.editor.project, arras.editor.servers):
        result = doctest.testmod(module)
        assert result.failed == 0 and result.attempted > 0

def write(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return str(path)

def test_model_modules_glm(tmp_path):
    path = write(tmp_path / "m.glm", """// module ignored;
module pypower
{
    version 2;
}
module tape;
object powerflow.node { name "a//b"; } // object residential.house
class test { double x; }
object test { }
module pypower;
#set x="module fake;"
""")
    assert model_modules(path) == ["pypower", "tape", "powerflow"]

def test_model_modules_other(tmp_path):
    assert model_modules(write(tmp_path / "m.json", json.dumps({"modules": {"pypower": {}, "tape": {}}}))) == ["pypower", "tape"]
    assert model_modules(write(tmp_path / "bad.json", "{")) == []
    assert model_modules(write(tmp_path / "list.json", "[]")) == []
    assert model_modules(write(tmp_path / "case.py", "module pypower;")) == []
    assert model_modules("x.glm", "module a; module b;\nmodule a;") == ["a", "b"]
    with pytest.raises(EditorError):
        model_modules(str(tmp_path / "missing.glm"))

def test_editor_base():
    editor = Editor()
    with pytest.raises(NotImplementedError):
        editor.command("x.glm", "localhost", 1, "t")
    with pytest.raises(EditorError):
        editor.new_model("x.glm")
    assert editor.templates() == []
    assert FakeEditor().to_dict() == {"module": "fake", "title": "Fake editor", "formats": ["glm", "fake"], "embeds": False,
        "templates": ["blank"], "new_formats": ["glm"]}

class _Entry:
    """Stand-in for an `importlib.metadata.EntryPoint`"""
    def __init__(self, name, value):
        self.name, self.value, self._obj = name, f"tests:{name}", value
    def load(self):
        if isinstance(self._obj, Exception):
            raise self._obj
        return self._obj

@pytest.fixture(name="entries")
def fixture_entries(monkeypatch):
    """Replace the `arras.editors` entry points with stand-ins (and provide no
    `arras.modules` entry points, so no module gets a default editor)"""
    table = []
    def entry_points(group=None, name=None):
        if group == "arras.modules":
            return []
        assert group == arras.editor.ENTRY_POINTS
        return [x for x in table if name in (None, x.name)]
    monkeypatch.setattr(importlib.metadata, "entry_points", entry_points)
    return table

def test_entry_points(entries):
    entries += [_Entry("fake", FakeEditor), _Entry("other", OtherEditor()),
        _Entry("func", lambda: OtherEditor()), _Entry("broken", ImportError("nope")),
        _Entry("wrong", 42)]
    assert isinstance(get_editor("fake"), FakeEditor)
    assert isinstance(get_editor("other"), OtherEditor)
    assert get_editor("none") is None
    with pytest.raises(EditorError, match="cannot be loaded"):
        get_editor("broken")
    with pytest.raises(EditorError, match="not an arras.editor.Editor"):
        get_editor("wrong")
    with pytest.raises(EditorError, match="edits module 'other'"):
        get_editor("func")
    assert list(editors()) == ["fake", "other"]

def test_editors_for(tmp_path):
    available = {"fake": FakeEditor(), "other": OtherEditor()}
    glm = write(tmp_path / "m.glm", "module other;\nmodule fake;\nmodule tape;\n")
    assert [x.module for x in editors_for(glm, available=available)] == ["other", "fake"]
    assert [x.module for x in editors_for(write(tmp_path / "n.glm", "module tape;"), available=available)] == []
    assert [x.module for x in editors_for(str(tmp_path / "x.fake"), available=available)] == ["fake"]
    assert editors_for(str(tmp_path / "x.raw"), available=available) == []
    json_model = write(tmp_path / "m.json", json.dumps({"modules": {"fake": {}}}))
    assert editors_for(json_model, available=available) == [] # fake does not open .json
    class JsonEditor(FakeEditor):
        module = "json"
        formats = ("json",)
        def opens(self, path):
            return "refuse" not in path
    available = {"json": JsonEditor(), "fake": FakeEditor()}
    case = write(tmp_path / "case.json", json.dumps({"baseMVA": 100})) # no modules: by format
    assert [x.module for x in editors_for(case, available=available)] == ["json"]
    assert editors_for(write(tmp_path / "refuse.json", "{}"), available=available) == []
    assert editors_for(json_model, available=available) == [] # gridlabd JSON: by module

def test_project(tmp_path):
    ws = Workspace(str(tmp_path / "root"))
    project = ws.create("p1", "first")
    assert project.record["application"] == "arras"
    assert os.path.isfile(os.path.join(project.path, "arras-project.json"))
    assert project.folders() == ["models", "data", "runs", "outputs"]
    with pytest.raises(ProjectError):
        ws.create("p1")
    with pytest.raises(ProjectError):
        project.resolve("sims", "x")
    for bad in ("../x", ".hidden", "a/b", "", "x"*65):
        with pytest.raises(ProjectError):
            check_name(bad)
    os.makedirs(tmp_path / "root" / "not-a-project")
    assert [p.name for p in ws.projects()] == ["p1"]
    with pytest.raises(ProjectError):
        Project(str(tmp_path / "root" / "not-a-project"))
    project.write("models", "a.glm", b"module tape;")
    with pytest.raises(ProjectError):
        project.write("models", "a.glm", b"")
    project.rename("models", "a.glm", "b.glm")
    assert [f["name"] for f in project.files("models")] == ["b.glm"]
    project.delete("models", "b.glm")
    with pytest.raises(ProjectError):
        project.update(name="x")
    ws.delete("p1")
    assert not ws.projects()

def test_editor_servers(tmp_path):
    path = write(tmp_path / "m.glm", "module fake;")
    servers = EditorServers()
    try:
        first = servers.open(path, FakeEditor())
        assert servers.open(path, FakeEditor()) == first # reused
        other = servers.open(path, OtherEditor())
        assert other["port"] != first["port"]
        running = servers.running()
        assert sorted(x["module"] for x in running) == ["fake", "other"]
        assert servers.stop(path, "other")
        assert not servers.stop(path, "other")
        assert [x["module"] for x in servers.running()] == ["fake"]
    finally:
        servers.stop_all()
    assert not servers.running()

def test_editor_servers_failure(tmp_path):
    path = write(tmp_path / "m.glm", "module fake;")
    with pytest.raises(EditorError, match="no license"):
        EditorServers().open(path, BadEditor())
    class Raises(FakeEditor):
        def command(self, path, host, port, token):
            raise RuntimeError("broken")
    with pytest.raises(EditorError, match="broken"):
        EditorServers().open(path, Raises())

def test_main_edit_dispatch(monkeypatch):
    calls = []
    monkeypatch.setattr(arras.editor.cli, "main", lambda argv: calls.append(argv) or 7)
    assert main(["--edit", "-P", "x"]) == 7
    assert main(["-P", "y"]) == 7 # the editor is the default (2.1)
    assert main([]) == 7
    assert calls == [["-P", "x"], ["-P", "y"], []]
    assert main(["--edit", "--run", "m.glm"]) == 1 # ARGERR

def test_main_help(capsys):
    """`arras -h` shows the editor's options and how to run a simulation"""
    assert main(["-h"]) == 0
    out = capsys.readouterr().out
    assert "usage: arras" in out and "--run FILE|PROJECT" in out

def test_run_project(tmp_path, monkeypatch, capsys):
    """`arras --run PROJECT` checks and runs the project's active model from its models/
    folder; a project that is not ready is refused (2.1)"""
    from arras.editor.project import Workspace # pylint: disable=import-outside-toplevel
    import arras.main # pylint: disable=import-outside-toplevel
    root = tmp_path / "root"
    project = Workspace(str(root)).create("p1")
    monkeypatch.chdir(tmp_path)
    assert main(["--run", "p1", "--root", str(root)]) == 1
    assert "project 'p1' is not ready to run: it has no model" in capsys.readouterr().err
    assert main(["--run", "nosuch", "--root", str(root)]) == 1
    assert "project 'nosuch' not found" in capsys.readouterr().err
    assert main(["--run", "p1", "--root", str(tmp_path / "none")]) == 1
    assert "does not exist" in capsys.readouterr().err
    project.write("models", "case.py", b"# a PYPOWER case\n")
    project.update(model="case.py")
    assert main(["--run", "p1", "--root=" + str(root)]) == 1
    assert "is not a .glm or .json file" in capsys.readouterr().err
    project.write("models", "m.glm", b'clock { starttime "2020-01-01 00:00:00 UTC"; stoptime "2020-01-01 00:00:00 UTC"; }\n')
    project.update(model="m.glm")
    seen = {}
    class FakeRunner: # pylint: disable=too-few-public-methods
        def __init__(self, *args, progress=None):
            seen["args"], seen["cwd"], self.returncode = args, os.getcwd(), 0
    monkeypatch.setattr(arras.runner, "Runner", FakeRunner)
    assert main(["--run", "-D", "x=1", "p1", "-o", "out.json", "--root", str(root)]) == 0
    models = project.resolve("models")
    assert seen["args"] == ("-D", "x=1", "--check", os.path.join(models, "m.glm"), "-o", str(tmp_path / "out.json"))
    assert seen["cwd"] == models
    monkeypatch.chdir(tmp_path)
    assert main(["--run", "p1", "p2", "--root", str(root)]) == 1
    assert "runs one project" in capsys.readouterr().err
    assert arras.main.run_arguments(["a.glm", "-D", "x=1"]) == (["a.glm", "-D", "x=1"], None) # files as they are

def test_cli_errors(monkeypatch, tmp_path, capsys):
    """`arras FILE` is refused: module editors open only in the page (16.1)"""
    model = write(tmp_path / "m.glm", "module fake;\n")
    assert arras.editor.cli.main([model, "--no-browser"]) == 1
    assert "does not open" in capsys.readouterr().err
    assert arras.editor.cli.main(["-P", "missing", "-r", str(tmp_path / "root"), "-p", "1", "--no-browser"]) == 1
    assert "project 'missing' not found" in capsys.readouterr().err

def test_cli_project_argument(monkeypatch, tmp_path, capsys):
    """`arras PROJECT` opens a project as `arras -P PROJECT` does; a model file
    in its place, or a different `-P`, is refused (16.1, 16.29)"""
    calls = []
    monkeypatch.setattr(arras.editor.cli, "serve",
        lambda root, host, port, project, browser, remote=None: calls.append((project, browser)) or 0)
    root = str(tmp_path / "root")
    assert arras.editor.cli.main(["ieee13", "-r", root, "--no-browser"]) == 0
    assert arras.editor.cli.main(["-P", "ieee13", "-r", root]) == 0
    assert arras.editor.cli.main(["ieee13", "-P", "ieee13", "-r", root]) == 0
    url = "https://github.com/OWNER/REPO/tree/main/ieee13.glm"
    assert arras.editor.cli.main([url, "-r", root]) == 0 # a URL names a project to download
    assert calls == [("ieee13", False), ("ieee13", True), ("ieee13", True), (url, True)]
    assert arras.editor.cli.main(["a", "-P", "b", "-r", root]) == 1
    assert "opens one project, not a and b" in capsys.readouterr().err
    for name in ("m.glm", "M.JSON", write(tmp_path / "case.txt", "x")):
        assert arras.editor.cli.main([name, "-r", root]) == 1
        assert "does not open" in capsys.readouterr().err
    assert len(calls) == 4
    assert arras.editor.cli.is_model_file("m.glm") and not arras.editor.cli.is_model_file("ieee13")
    monkeypatch.setattr(arras.editor.cli, "main", lambda argv: calls.append(argv) or 0)
    assert main(["ieee13"]) == 0 and calls[-1] == ["ieee13"] # through arras.main (2.1)

def test_cli_project_argument_opens(tmp_path, capsys):
    """`arras PROJECT` reaches `serve()`: an unknown project is refused"""
    assert arras.editor.cli.main(["missing", "-r", str(tmp_path / "root"), "-p", "1", "--no-browser"]) == 1
    assert "project 'missing' not found" in capsys.readouterr().err

class FakeDist:
    name = "arras-tape"
    version = "0.0.0"

class FakeEntry:
    def __init__(self, name, dist):
        self.name = name
        self.dist = dist

def test_without_editor(monkeypatch):
    """A module whose installed distribution has no editor is named, with the upgrade command (#118)"""
    entries = [FakeEntry("tape", FakeDist()), FakeEntry("fake", None), FakeEntry("other", None)]
    monkeypatch.setattr(arras.editor.cli.importlib.metadata, "entry_points", lambda group: entries)
    monkeypatch.delenv("ARRAS_MODULE_REPOSITORY", raising=False)
    upgrade = 'python -m pip install --upgrade --force-reinstall --no-deps "arras-tape @ git+https://github.com/arras-energy/arras-tape"'
    hint = arras.editor.cli.without_editor(["tape"], {"fake": FakeEditor()})
    assert "the installed arras-tape 0.0.0 (module tape) provides no editor" in hint and upgrade in hint
    hint = arras.editor.cli.without_editor(None, {"fake": FakeEditor()})
    assert "the installed arras-other (module other), arras-tape 0.0.0 (module tape) provide no editor" in hint
    assert arras.editor.cli.without_editor(["unknown"], {}) is None
    monkeypatch.setenv("ARRAS_MODULE_REPOSITORY", "https://example.org/{name}.git")
    assert arras.editor.cli.without_editor(["tape"], {}).endswith('"arras-tape @ git+https://example.org/tape.git"')
    assert arras.editor.cli.without_editor(["fake"], {"fake": FakeEditor()}) is None

def test_embed_url():
    """`embed_url()` adds the page origin to `url()` (16.16)"""
    class Custom(FakeEditor):
        def url(self, host, port, token):
            return f"http://{host}:{port}/edit"
    assert FakeEditor().embed_url("h", 1, "t", "http://h:2") == "http://h:1/?token=t&embed=http%3A%2F%2Fh%3A2"
    assert Custom().embed_url("h", 1, "t", "o") == "http://h:1/edit?embed=o"
    assert FakeEditor().to_dict()["embeds"] is False

def test_workspace_rename_copy(tmp_path):
    ws = Workspace(str(tmp_path))
    ws.create("a", "first").write("models", "m.glm", b"// m\n")
    renamed = ws.rename("a", "b")
    assert renamed.record["name"] == "b" and renamed.record["description"] == "first"
    copy = ws.copy("b", "c")
    assert [x["name"] for x in copy.files("models")] == ["m.glm"] and copy.record["name"] == "c"
    for bad in (("b", "c"), ("missing", "d"), ("b", "../x")):
        with pytest.raises(ProjectError):
            ws.rename(*bad)
    with pytest.raises(ProjectError):
        ws.copy("b", "c")

def test_module_info_and_globals(tmp_path, fakemod):
    """`module_info()` lists a module's globals and units; `set_globals()` changes them (16.18)"""
    path = write(tmp_path / "m.glm", "module fakemod { gain 2; }\n")
    info = arras.editor.module_info(path, "fakemod")
    assert [g["name"] for g in info["globals"]] == ["gain", "mode", "status"]
    assert info["globals"][0]["value"] == "+2 V" and info["globals"][1]["keywords"] == ["A", "B"]
    assert info["units"] == ["V"] and info["classes"] == ["thing"]
    assert arras.editor.module_info(None, "fakemod")["globals"][0]["value"] == "+1 V"
    arras.editor.set_globals(path, "fakemod", {"gain": "3 V", "mode": "B"})
    values = {g["name"]: g["value"] for g in arras.editor.module_info(path, "fakemod")["globals"]}
    assert values["gain"] == "+3 V" and values["mode"] == "B"
    with pytest.raises(EditorError, match="not a global"):
        arras.editor.set_globals(path, "fakemod", {"nothing": "1"})
    with pytest.raises(EditorError, match="cannot be changed"):
        arras.editor.set_globals(path, "fakemod", {"status": "1"})
    with pytest.raises(EditorError, match="no installed distribution provides module .nomodule."):
        arras.editor.module_info(path, "nomodule")

def test_module_info_unreadable(tmp_path, fakemod):
    """A model that arras.model refuses gives the defaults with a warning, for every tab"""
    path = write(tmp_path / "m.glm", "module fakemod { gain 2; }\nobject nosuchclass { }\n")
    for module in ("fakemod", "arras"):
        info = arras.editor.module_info(path, module)
        assert info["warning"] and "cannot read the model" in info["warning"] and info["globals"]
    assert arras.editor.module_info(path, "fakemod")["globals"][0]["value"] == "+1 V" # the default
    assert arras.editor.module_info(write(tmp_path / "ok.glm", "module fakemod;\n"), "fakemod")["warning"] is None

def test_remove_module(tmp_path, fakemod):
    """`remove_module()` lists, then deletes, the objects that need a module and their dependents (16.17)"""
    from arras.model import Model # pylint: disable=import-outside-toplevel
    path = write(tmp_path / "m.glm", """class node { double V; object ref; }
module fakemod;
object fakemod.thing { name "p1"; }
object node { name "n1"; ref "p1"; }
object node { name "n2"; parent "n1"; }
object node { name "n3"; }
""")
    listed = arras.editor.remove_module(path, "fakemod")
    assert listed == {"objects": ["p1", "n1", "n2"], "uses": True, "removed": False, "error": None}
    assert arras.editor.remove_module(path, "fakemod", confirm=True)["removed"]
    text = open(path, encoding="utf-8").read()
    assert "module fakemod" not in text and "fakemod::" not in text and '"n3"' in text and '"n1"' not in text
    model = Model(path)
    assert list(model.objects) == ["n3"] and "fakemod" not in model.modules
    assert arras.editor.remove_module(path, "fakemod", confirm=True)["removed"] is False

def test_cli_remote(monkeypatch, tmp_path, capsys):
    """`--remote [MASK]` sets the default `--host` to every interface and passes the
    mask; a loopback `--host` or an invalid mask is refused (16.30)"""
    calls = []
    real = arras.editor.cli.serve
    monkeypatch.setattr(arras.editor.cli, "serve",
        lambda root, host, port, project, browser, remote=None: calls.append((host, remote)) or 0)
    root = str(tmp_path / "root")
    assert arras.editor.cli.main(["-r", root]) == 0
    assert arras.editor.cli.main(["-r", root, "--remote"]) == 0
    assert arras.editor.cli.main(["-r", root, "--remote", "192.168.1.0/24,10.0.0.5"]) == 0
    assert arras.editor.cli.main(["-r", root, "--host", "10.1.2.3", "--remote", "10.0.0.0/8"]) == 0
    assert arras.editor.cli.main(["-r", root, "--host", "10.1.2.3"]) == 0
    assert calls == [("127.0.0.1", None), ("0.0.0.0", "any"), ("0.0.0.0", "192.168.1.0/24,10.0.0.5"),
        ("10.1.2.3", "10.0.0.0/8"), ("10.1.2.3", None)]
    monkeypatch.setattr(arras.editor.cli, "serve", real)
    port = str(arras.editor.servers.free_port())
    assert arras.editor.cli.main(["-r", root, "-p", port, "--no-browser", "--host", "127.0.0.1", "--remote"]) == 1
    assert "--remote accepts connections from other machines" in capsys.readouterr().err
    assert arras.editor.cli.main(["-r", root, "-p", port, "--no-browser", "--remote", "10.0.0.300"]) == 1
    assert "invalid client address mask '10.0.0.300'" in capsys.readouterr().err

def test_remote_url(monkeypatch):
    """`remote_url()` names the machine when the server listens on every interface (16.30)"""
    monkeypatch.setattr(arras.editor.cli.socket, "gethostname", lambda: "myhost")
    assert arras.editor.cli.remote_url("0.0.0.0", 8070) == "http://myhost:8070/"
    assert arras.editor.cli.remote_url("::", 8070) == "http://myhost:8070/"
    assert arras.editor.cli.remote_url("10.1.2.3", 8070) == "http://10.1.2.3:8070/"
    assert arras.editor.cli.remote_url("fd00::1", 8070) == "http://[fd00::1]:8070/"
    assert EditorServers("0.0.0.0").probe_host() == "127.0.0.1"
    assert EditorServers("::").probe_host() == "::1"
    assert EditorServers("10.1.2.3").probe_host() == "10.1.2.3"

def test_running_server_none():
    assert arras.editor.cli.running_server("127.0.0.1", arras.editor.servers.free_port()) is None

def test_serve_token(tmp_path, monkeypatch, capsys):
    """`arras --edit` prints the URL with the session token, keeps the token in its
    token file while it runs, and a second `arras --edit` opens the page with it (16.23)"""
    import threading, time, urllib.request # pylint: disable=import-outside-toplevel,multiple-imports
    monkeypatch.setenv("ARRAS_USERDIR", str(tmp_path / "user"))
    cli = arras.editor.cli
    port = arras.editor.servers.free_port()
    stop = {}
    import arras.editor.server as server_module # pylint: disable=import-outside-toplevel
    made = server_module.create_app
    def create_app(*args, **kwargs):
        app = made(*args, **kwargs)
        stop["app"] = app
        return app
    monkeypatch.setattr(server_module, "create_app", create_app)
    thread = threading.Thread(target=cli.serve, args=(str(tmp_path / "root"), "127.0.0.1", port), kwargs={"browser": False}, daemon=True)
    thread.start()
    for _ in range(50):
        if cli.running_server("127.0.0.1", port):
            break
        time.sleep(0.1)
    meta = cli.running_server("127.0.0.1", port)
    token = meta["token"]
    assert token and oct(os.stat(cli.token_file(port)).st_mode & 0o777) == "0o600"
    out = capsys.readouterr().out
    assert f"?token={token}" in out
    with pytest.raises(urllib.error.HTTPError) as err: # no token: refused
        urllib.request.urlopen(f"http://127.0.0.1:{port}/api/meta", timeout=2)
    assert err.value.code == 403
    assert cli.serve(str(tmp_path / "root"), "127.0.0.1", port, browser=False) == 0 # reuses it
    assert f"?token={token}" in capsys.readouterr().out
    os.remove(cli.token_file(port)) # a server whose token is unknown is reported
    with pytest.raises(OSError, match="session token is unknown"):
        cli.running_server("127.0.0.1", port)
    stop["app"].config["SHUTDOWN"]()
    thread.join(5)

SOURCE = """class node { double V; }
class meter { object node; double P; }
object node { name "n1"; V 1.0; }
object node { name "n2"; V 2.0; }
object meter { name "m1"; parent "n1"; node "n2"; P 5; }
object meter { name "m2"; parent "n2"; P 6; }
"""

def test_save_model(tmp_path):
    """`save_model()` replaces the owned objects and keeps the others and their references"""
    from arras.model import Model # pylint: disable=import-outside-toplevel
    path = write(tmp_path / "m.glm", SOURCE)
    text = 'class node { double V; }\nobject node { name "n1"; V 1.5; }\nobject node { name "n3"; V 3.0; }\n'
    notes = arras.editor.save_model(path, text, ["node"])
    assert notes == ["m1.node: object 'n2' was deleted, so the reference is removed",
        "m2.parent: object 'n2' was deleted, so the reference is removed"]
    model = Model(path)
    assert sorted(model.objects) == ["m1", "m2", "n1", "n3"]
    assert model.objects["n1"]["V"] == "1.5" and model.objects["m1"]["parent"] == "n1"
    assert not model.objects["m1"].get("node") and model.objects["m2"]["P"] == "6"

def test_save_model_other_source(tmp_path):
    """The source may be another file; JSON is written by extension; no source writes the text"""
    from arras.model import Model # pylint: disable=import-outside-toplevel
    source = write(tmp_path / "m.glm", SOURCE)
    text = 'class node { double V; }\nobject node { name "n1"; }\nobject node { name "n2"; }\n'
    out = str(tmp_path / "out.json")
    assert arras.editor.save_model(out, text, ["node"], source) == []
    assert len(Model(out).objects) == 4 and json.load(open(out, encoding="utf-8"))["objects"]
    new = str(tmp_path / "new.glm")
    assert arras.editor.save_model(new, text, ["node"]) == []
    assert open(new, encoding="utf-8").read() == text
    assert arras.editor.save_model(new, "// edited\n", ["node"], str(tmp_path / "case.py")) == []

def test_save_model_errors(tmp_path):
    source = write(tmp_path / "bad.glm", "object nothing { }\n")
    with pytest.raises(EditorError, match="cannot read"):
        arras.editor.save_model(str(tmp_path / "x.glm"), "", ["node"], source)
    source = write(tmp_path / "m.glm", SOURCE)
    with pytest.raises(EditorError, match="cannot merge"):
        arras.editor.save_model(source, "object nothing { }\n", ["node"])
    with pytest.raises(EditorError, match="cannot write"):
        arras.editor.save_model(str(tmp_path / "none" / "x.glm"), "x", ["node"])
