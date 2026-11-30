"""Tests of `arras.editor`: the module editor API, projects, editor servers,
and `arras --edit` (fast, no network)"""

import os
import sys
import json
import doctest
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
    assert FakeEditor().to_dict() == {"module": "fake", "title": "Fake editor", "formats": ["glm", "fake"],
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
    """Replace the `arras.editors` entry points with stand-ins"""
    table = []
    def entry_points(group=None, name=None):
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
    assert calls == [["-P", "x"]]

def test_cli_errors(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(arras.editor.cli, "editors", lambda: {"fake": FakeEditor(), "other": OtherEditor()})
    model = write(tmp_path / "m.glm", "module fake;\nmodule other;\n")
    assert arras.editor.cli.main([model, "--no-browser"]) == 1
    assert "more than one editor" in capsys.readouterr().err
    assert arras.editor.cli.main([write(tmp_path / "t.glm", "module tape;"), "--no-browser"]) == 1
    assert "it uses tape" in capsys.readouterr().err
    assert arras.editor.cli.main([model, "--editor", "tape", "--no-browser"]) == 1
    assert "no editor of module 'tape'" in capsys.readouterr().err
    assert arras.editor.cli.main(["--editor", "fake", "--no-browser"]) == 1
    assert "--editor needs FILE" in capsys.readouterr().err
    assert arras.editor.cli.main([model, "-P", "p", "--no-browser"]) == 1
    assert arras.editor.cli.main(["-P", "missing", "-r", str(tmp_path / "root"), "-p", "1", "--no-browser"]) == 1
    assert "project 'missing' not found" in capsys.readouterr().err

def test_cli_edit_file(monkeypatch, tmp_path, capsys):
    """`arras --edit FILE` runs the editor's command until it ends"""
    class Quick(FakeEditor):
        def command(self, path, host, port, token):
            return [sys.executable, "-c", f"import sys; print('editing', {path!r}, {port}); sys.exit(0)"]
    monkeypatch.setattr(arras.editor.cli, "editors", lambda: {"fake": Quick()})
    model = str(tmp_path / "new.fake") # a new file opens in an editor of its format
    assert arras.editor.cli.main([model, "--no-browser", "-p", "8123"]) == 0
    out = capsys.readouterr().out
    assert "Fake editor: edit new.fake" in out and "token=" in out

def test_running_server_none():
    assert arras.editor.cli.running_server("127.0.0.1", arras.editor.servers.free_port()) is None
