"""Tests of `arras.editor.server`, the Arras Energy page server (fast, no network)"""

import io
import sys

import pytest

from arras.editor import Editor
from arras.editor.server import create_app
from arras.editor.servers import EditorServers, python_command
from arras.model import Model

class FakeEditor(Editor):
    """An editor whose server is Python's `http.server`"""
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

HEADERS = {"X-Arras": "1"}

@pytest.fixture(name="app")
def fixture_app(tmp_path):
    servers = EditorServers()
    stopped = []
    app = create_app(str(tmp_path / "root"), shutdown=lambda: stopped.append(True), servers=servers)
    app.config["EDITORS"] = lambda: {"fake": FakeEditor()}
    app.config["STOPPED"] = stopped
    yield app
    servers.stop_all()

@pytest.fixture(name="client")
def fixture_client(app):
    return app.test_client()

@pytest.fixture(name="post")
def fixture_post(client):
    def post(path, data):
        res = client.post(path, json=data, headers=HEADERS)
        return res.status_code, res.get_json()
    return post

def test_meta(client):
    data = client.get("/api/meta").get_json()
    assert data["application"] == "arras"
    assert [t["name"] for t in data["tools"]] == ["model", "data", "run", "output"]
    assert list(data["folders"]) == ["models", "data", "runs", "outputs"]
    assert data["model_formats"] == ["glm", "json", "fake"]
    assert data["editors"][0]["title"] == "Fake editor"
    assert data["installs"] is False # conftest.py turns installs off

def test_pages(client):
    assert b"Arras" in client.get("/").data
    assert b"Text editor" in client.get("/text/").data
    for name in ("app.js", "style.css", "text.js"):
        assert client.get(f"/static/{name}").status_code == 200
    assert b"planned" in client.get("/run/").data
    assert b"not found" in client.get("/data/?project=none").data

def test_guards(client):
    assert client.post("/api/projects/new", json={"name": "a"}).status_code == 403
    res = client.post("/api/projects/new", data="name=a", headers={**HEADERS,
        "Content-Type": "application/x-www-form-urlencoded"})
    assert res.status_code == 403
    assert client.get("/api/meta", headers={"Host": "example.com"}).status_code == 403
    assert client.get("/api/meta", headers={"Host": "[::1]:8070"}).status_code == 200

def test_project_lifecycle(client, post):
    status, data = post("/api/projects/new", {"name": "s1", "description": "first"})
    assert status == 200 and data["name"] == "s1"
    assert set(data["folders"]) == {"models", "data", "runs", "outputs"}
    assert client.get("/api/projects").get_json()["projects"][0]["description"] == "first"
    status, data = post("/api/projects/s1/update", {"description": "changed"})
    assert data["description"] == "changed"
    assert post("/api/projects/s1/delete", {})[0] == 400
    assert post("/api/projects/s1/delete", {"confirm": "s1"})[1] == {"deleted": "s1"}
    assert client.get("/api/projects/s1").status_code == 400
    assert post("/api/projects/new", {})[1] == {"error": "missing field 'name'"}

def test_files(client, post, monkeypatch):
    import arras.editor.server # pylint: disable=import-outside-toplevel
    monkeypatch.setattr(arras.editor.server, "_module_installed", lambda name: name == "powerflow")
    post("/api/projects/new", {"name": "s1"})
    res = client.post("/api/projects/s1/upload", headers=HEADERS,
        data={"folder": "models", "file": (io.BytesIO(b"module fake;\nmodule tape;\n"), "m.glm")})
    assert res.status_code == 200
    item = res.get_json()["folders"]["models"][0]
    assert item["name"] == "m.glm" and item["modules"] == ["fake", "tape"]
    assert item["editors"] == ["fake"] and item["missing"] == ["fake", "tape"]
    res = client.post("/api/projects/s1/upload", headers=HEADERS,
        data={"folder": "models", "file": (io.BytesIO(b"x"), "m.glm")})
    assert res.status_code == 400
    assert client.post("/api/projects/s1/upload", headers=HEADERS, data={"folder": "models"}).status_code == 400
    assert client.get("/api/projects/s1/file/models/m.glm").data.startswith(b"module fake;")
    assert client.get("/api/projects/s1/file/models/none.glm").status_code == 404
    status, data = post("/api/projects/s1/rename", {"folder": "models", "file": "m.glm", "new": "n.glm"})
    assert [f["name"] for f in data["folders"]["models"]] == ["n.glm"]
    status, data = post("/api/projects/s1/remove", {"folder": "models", "file": "n.glm"})
    assert data["folders"]["models"] == []

def test_new_model(post):
    post("/api/projects/new", {"name": "s1"})
    status, data = post("/api/projects/s1/models/new", {"file": "a.glm", "editor": "fake", "template": "blank"})
    assert status == 200 and data["folders"]["models"][0]["editors"] == ["fake"]
    assert post("/api/projects/s1/models/new", {"file": "a.glm"})[0] == 400 # exists
    assert post("/api/projects/s1/models/new", {"file": "b.json", "editor": "fake"})[0] == 400
    assert post("/api/projects/s1/models/new", {"file": "b.glm", "editor": "none"})[0] == 400
    assert post("/api/projects/s1/models/new", {"file": "b.json"})[0] == 400
    status, data = post("/api/projects/s1/models/new", {"file": "b.glm"})
    assert [f["name"] for f in data["folders"]["models"]] == ["a.glm", "b.glm"]

def test_text(client, post):
    post("/api/projects/new", {"name": "s1"})
    post("/api/projects/s1/models/new", {"file": "t.glm"})
    data = client.get("/api/projects/s1/text/models/t.glm").get_json()
    assert data["text"].startswith("// t: Arras Energy model") and data["modules"] == []
    text = 'class test { double x[MW]; }\nobject test { name "a"; x 2 kW; }\n'
    assert post("/api/projects/s1/text/save", {"folder": "models", "file": "t.glm", "text": text})[0] == 200
    status, data = post("/api/projects/s1/text/check", {"folder": "models", "file": "t.glm"})
    assert status == 200 and data["ok"] and data["objects"] == 1 and data["error"] is None
    post("/api/projects/s1/text/save", {"folder": "models", "file": "t.glm", "text": "object nothing { }\n"})
    status, data = post("/api/projects/s1/text/check", {"folder": "models", "file": "t.glm"})
    assert not data["ok"] and "nothing" in data["error"]
    assert post("/api/projects/s1/text/save", {"folder": "data", "file": "x.bin", "text": ""})[0] == 400
    assert post("/api/projects/s1/text/save", {"folder": "data", "file": "x.csv", "text": 3})[0] == 400
    assert post("/api/projects/s1/text/save", {"folder": "data", "file": "x.csv", "text": "a,b\n"})[0] == 200
    assert post("/api/projects/s1/text/check", {"folder": "data", "file": "x.csv"})[0] == 400
    assert client.get("/api/projects/s1/text/models/none.glm").status_code == 400

def test_module_install(post, monkeypatch):
    assert post("/api/modules/install", {"module": "fake"}) == (400, {"error": "module installs are turned off"})
    monkeypatch.setattr(Model, "module_installer", lambda name: name == "fake")
    assert post("/api/modules/install", {"module": "fake"})[1]["installed"] is True
    assert post("/api/modules/install", {"module": "tape"})[1]["installed"] is False

def test_editor_open_stop(client, post):
    post("/api/projects/new", {"name": "s1"})
    post("/api/projects/s1/models/new", {"file": "a.glm", "editor": "fake"})
    post("/api/projects/s1/models/new", {"file": "b.glm"})
    status, data = post("/api/editor/open", {"project": "s1", "file": "a.glm", "module": "fake"})
    assert status == 200 and data["url"].startswith(f"http://localhost:{data['port']}/?token=")
    running = client.get("/api/editor").get_json()["running"]
    assert [(x["project"], x["file"], x["module"], x["title"]) for x in running] == [("s1", "a.glm", "fake", "Fake editor")]
    status, data = post("/api/editor/open", {"project": "s1", "file": "b.glm", "module": "fake"})
    assert status == 400 and "no editor of module 'fake'" in data["error"]
    assert post("/api/editor/open", {"project": "s1", "file": "c.glm", "module": "fake"})[0] == 400
    assert post("/api/editor/stop", {"project": "s1", "file": "a.glm", "module": "fake"})[1] == {"stopped": True}
    assert client.get("/api/editor").get_json()["running"] == []
    post("/api/editor/open", {"project": "s1", "file": "a.glm", "module": "fake"})
    assert post("/api/projects/s1/delete", {"confirm": "s1"})[0] == 200
    assert client.get("/api/editor").get_json()["running"] == []

def test_exit(app, post):
    assert post("/api/exit", {}) == (200, {"exit": True})
    import time # pylint: disable=import-outside-toplevel
    time.sleep(0.4)
    assert app.config["STOPPED"] == [True]

def test_check_module_runs(tmp_path):
    """`arras.editor._check` prints the check of a model as JSON"""
    import json, subprocess # pylint: disable=import-outside-toplevel,multiple-imports
    path = tmp_path / "m.glm"
    path.write_text('class test { double x; }\nobject test { name "a"; }\n', encoding="utf-8")
    out = subprocess.run([sys.executable, "-m", "arras.editor._check", str(path)], capture_output=True,
        text=True, check=True).stdout
    assert json.loads(out) == {"ok": True, "objects": 1, "modules": [], "problems": [], "error": None}
