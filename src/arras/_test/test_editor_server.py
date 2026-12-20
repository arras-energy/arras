"""Tests of `arras.editor.server`, the Arras Energy page server (fast, no network)"""

import io
import sys

import pytest

from arras.editor import Editor
import arras.editor.server
from arras.editor.server import create_app, parse_mask, client_allowed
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
    # Plotly for the Results plots is vendored (decision 16.19)
    assert client.get("/static/vendor/plotly-basic.min.js").status_code == 200
    assert b"planned" in client.get("/run/").data
    assert b"not found" in client.get("/data/?project=none").data

def test_start_screen(client):
    # the start screen is in the page itself, so it shows before app.js runs (decision 16.25)
    page = client.get("/").data
    assert b'id="splash"' in page and b'id="splash-status"' in page
    assert b"Copyright &copy; 2026 Arras" in page and b"MIT License" in page
    script = client.get("/static/app.js").data
    assert b"const SPLASH_MIN = 3000;" in script
    # the brand shows it again as the About box (decision 16.26)
    assert b'id="splash-about"' in page and b'id="splash-close"' in page
    assert b"openAbout()" in script

def test_globals_sort(client):
    # the Settings globals sort by name from a button beside the Global heading (#161)
    script = client.get("/static/app.js").data
    assert b"function globalsNameHeading()" in script and b"globalsNameHeading()," in script
    assert b"S.globalsSort = dir === 0 ? 1 : dir > 0 ? -1 : 0;" in script
    assert b"table.globals th .sort-button" in client.get("/static/style.css").data

def test_about_distribution(tmp_path, monkeypatch):
    # version, license, copyright, summary, and homepage come from the distribution's metadata
    import arras.editor.server # pylint: disable=import-outside-toplevel
    info = tmp_path / "arras_aboutmod-1.2.3.dist-info"
    (info / "licenses").mkdir(parents=True)
    (info / "METADATA").write_text("Metadata-Version: 2.4\nName: arras-aboutmod\nVersion: 1.2.3\n"
        "Summary: About test module\nLicense-Expression: BSD-3-Clause\nLicense-File: LICENSE\n"
        "Project-URL: Homepage, https://example.com/aboutmod\n", encoding="utf-8")
    (info / "licenses" / "LICENSE").write_text("BSD 3-Clause License\n\nCopyright (c) 2025, Example\n", encoding="utf-8")
    (info / "RECORD").write_text("arras_aboutmod-1.2.3.dist-info/METADATA,,\n"
        "arras_aboutmod-1.2.3.dist-info/licenses/LICENSE,,\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    assert arras.editor.server.about("arras-aboutmod") == {"distribution": "arras-aboutmod", "version": "1.2.3",
        "license": "BSD-3-Clause", "copyright": "Copyright (c) 2025, Example", "summary": "About test module",
        "homepage": "https://example.com/aboutmod"}
    assert arras.editor.server.about("arras-not-installed")["version"] is None
    assert arras.editor.server.about(None)["distribution"] is None

def test_about_page(client, post, monkeypatch):
    import arras.editor.server # pylint: disable=import-outside-toplevel
    monkeypatch.setattr(arras.editor.server, "_module_installed", lambda name: name == "fake")
    monkeypatch.setattr(arras.editor.server, "_distribution", lambda name: ("arras-fake", "0.0.0") if name == "fake" else (None, None))
    data = client.get("/api/about").get_json()
    assert data["application"]["distribution"] == "arras" and data["project"] is None
    assert post("/api/projects/new", {"name": "ab"})[0] == 200
    assert post("/api/projects/ab/modules/add", {"module": "fake"})[0] == 200
    data = client.get("/api/about?project=ab").get_json()
    assert data["project"] == "ab"
    assert [(x["module"], x["installed"], x["editor"], x["distribution"]) for x in data["modules"]] == [("fake", True, "Fake editor", "arras-fake")]
    assert client.get("/api/about?project=none").status_code in (400, 404)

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

def test_exit_beacon(app, client):
    """Leaving the window stops the server after a grace period,
    unless the page comes back (a reload); the beacon needs the page's token"""
    import time # pylint: disable=import-outside-toplevel
    token = client.get("/api/meta").get_json()["exit_token"]
    assert client.post("/api/exit/beacon", json={"token": "wrong"}).status_code == 403
    assert client.post("/api/exit/beacon", data="token=" + token).status_code == 403 # not JSON
    app.config["EXIT_GRACE"] = 0.3
    assert client.post("/api/exit/beacon", json={"token": token}).get_json() == {"exit": True}
    client.get("/api/meta") # a reload cancels it
    time.sleep(0.5)
    assert app.config["STOPPED"] == []
    client.post("/api/exit/beacon", json={"token": token})
    time.sleep(0.5)
    assert app.config["STOPPED"] == [True]

def test_session_token(tmp_path):
    """With a token, requests need it: the page URL's ?token= sets the cookie and is
    redirected without it; then the cookie is enough (16.23)"""
    from arras.editor.server import token_cookie # pylint: disable=import-outside-toplevel
    app = create_app(str(tmp_path / "root"), token="secret", servers=EditorServers())
    client = app.test_client()
    assert client.get("/api/meta").status_code == 403
    assert client.get("/").status_code == 403
    assert client.get("/api/meta?token=wrong").status_code == 403
    assert client.get("/api/meta?token=secret").status_code == 200
    res = client.get("/?token=secret")
    assert res.status_code == 303 and res.headers["Location"] == "/"
    assert token_cookie("secret") + "=secret" in res.headers["Set-Cookie"] and "HttpOnly" in res.headers["Set-Cookie"]
    assert client.get("/").status_code == 200 # the cookie
    assert client.post("/api/projects/new", json={"name": "t"}, headers=HEADERS).status_code == 200
    other = app.test_client() # no cookie
    assert other.post("/api/projects/new", json={"name": "u"}, headers=HEADERS).status_code == 403

def test_core_globals(client, post):
    """The Settings tab's arras globals (no module) are read and changed in the active model"""
    post("/api/projects/new", {"name": "s1"})
    post("/api/projects/s1/models/new", {"file": "a.glm"})
    data = client.get("/api/projects/s1/globals?module=arras").get_json()
    names = [g["name"] for g in data["globals"]]
    assert "starttime" in names and not any("::" in x for x in names) and data["units"] == []
    status, data = post("/api/projects/s1/globals", {"module": "arras", "values": {"stoptime": "2020-01-02 00:00:00 UTC"}})
    assert status == 200 and next(g["value"] for g in data["globals"] if g["name"] == "stoptime") == "2020-01-02 00:00:00 UTC"
    assert "2020-01-02 00:00:00 UTC" in client.get("/api/projects/s1/file/models/a.glm").data.decode()
    assert post("/api/projects/s1/globals", {"module": "arras", "values": {"x::y": "1"}})[0] == 400

def test_check_module_runs(tmp_path):
    """`arras.editor._check` prints the check of a model as JSON"""
    import json, subprocess # pylint: disable=import-outside-toplevel,multiple-imports
    path = tmp_path / "m.glm"
    path.write_text('class test { double x; }\nobject test { name "a"; }\n', encoding="utf-8")
    out = subprocess.run([sys.executable, "-m", "arras.editor._check", str(path)], capture_output=True,
        text=True, check=True).stdout
    assert json.loads(out) == {"ok": True, "objects": 1, "modules": [], "problems": [], "error": None}

def test_root_and_folders(app, client, post, tmp_path):
    """The projects folder can change while the page runs; the chooser lists folders (16.20)"""
    post("/api/projects/new", {"name": "s1"})
    status, data = post("/api/folders", {})
    assert status == 200 and data["folders"] == ["s1"] and data["projects"] == 1
    assert data["path"] == app.config["WORKSPACE"].root and data["parent"] == str(tmp_path)
    assert post("/api/folders", {"path": str(tmp_path / "none")})[0] == 400
    status, data = post("/api/root", {"root": str(tmp_path / "other")})
    assert status == 200 and data["root"] == str(tmp_path / "other")
    assert client.get("/api/meta").get_json()["root"] == str(tmp_path / "other")
    assert client.get("/api/projects").get_json()["projects"] == []
    assert post("/api/root", {"root": " "})[0] == 400
    assert client.get("/api/meta").get_json()["protocol"] == 1

def test_rename_copy_active(client, post):
    """Projects are renamed and copied; the active model and module are kept in the record (16.15, 16.21)"""
    post("/api/projects/new", {"name": "s1"})
    post("/api/projects/s1/models/new", {"file": "a.glm", "editor": "fake"})
    status, data = post("/api/projects/s1/models/new", {"file": "b.glm"})
    assert data["model"] == "b.glm" and data["module"] is None
    status, data = post("/api/projects/s1/active", {"model": "a.glm", "module": "fake"})
    assert data["model"] == "a.glm" and data["module"] == "fake"
    assert [m["name"] for m in data["modules"]] == ["fake"] and data["modules"][0]["used"]
    assert post("/api/projects/s1/active", {"model": "none.glm"})[0] == 400
    status, data = post("/api/projects/s1/rename", {"folder": "models", "file": "a.glm", "new": "c.glm"})
    assert data["model"] == "c.glm"
    status, data = post("/api/projects/s1/rename-project", {"new": "s2"})
    assert status == 200 and data["name"] == "s2" and data["model"] == "c.glm"
    assert client.get("/api/projects/s1").status_code == 400
    status, data = post("/api/projects/s2/copy", {"new": "s3"})
    assert data["name"] == "s3" and [f["name"] for f in data["folders"]["models"]] == ["b.glm", "c.glm"]
    assert post("/api/projects/s2/copy", {"new": "s3"})[0] == 400
    assert post("/api/projects/s2/rename-project", {"new": "../x"})[0] == 400
    status, data = post("/api/projects/s3/remove", {"folder": "models", "file": "c.glm"})
    assert data["model"] == "b.glm"

def test_modules(client, post, monkeypatch, fakemod):
    """Modules are added to and removed from a project, with the objects that need them (16.17)"""
    import arras.editor.server # pylint: disable=import-outside-toplevel
    monkeypatch.setattr(arras.editor.server, "_module_installed", lambda name: name == "fakemod")
    monkeypatch.setattr(arras.editor.server, "_distribution", lambda name: ("arras-fakemod", "0.0.0") if name == "fakemod" else (None, None))
    post("/api/projects/new", {"name": "s1"})
    status, data = post("/api/projects/s1/modules/add", {"module": "nomodule"})
    assert status == 400 and "module installs are turned off" in data["error"]
    status, data = post("/api/projects/s1/modules/import", {"module": "fakemod"})
    assert status == 400 and "not a module of project 's1'" in data["error"]
    status, data = post("/api/projects/s1/modules/add", {"module": "fakemod"})
    assert status == 200 and data["model"] == "s1.glm" and data["module"] == "fakemod"
    assert data["modules"][0] == {"name": "fakemod", "added": True, "used": True, "installed": True,
        "distribution": "arras-fakemod", "version": "0.0.0", "editor": False, "title": None, "embeds": False, "hint": None}
    assert "module fakemod;" in client.get("/api/projects/s1/file/models/s1.glm").data.decode()
    # globals of the active model
    data = client.get("/api/projects/s1/globals?module=fakemod").get_json()
    assert [g["name"] for g in data["globals"]] == ["gain", "mode", "status"]
    assert client.get("/api/projects/s1/globals").status_code == 400
    status, data = post("/api/projects/s1/globals", {"module": "fakemod", "values": {"gain": "5 V"}})
    assert status == 200 and data["globals"][0]["value"] == "+5 V"
    assert post("/api/projects/s1/globals", {"module": "fakemod", "values": {}})[0] == 400
    # removing a module whose objects others need asks first
    text = client.get("/api/projects/s1/file/models/s1.glm").data.decode()
    text += 'class node { object ref; }\nobject fakemod.thing { name "t1"; }\nobject node { name "n1"; ref "t1"; }\nobject node { name "n2"; }\n'
    post("/api/projects/s1/text/save", {"folder": "models", "file": "s1.glm", "text": text})
    status, data = post("/api/projects/s1/modules/remove", {"module": "fakemod"})
    assert status == 200 and data == {"confirm": True, "objects": {"s1.glm": ["t1", "n1"]}}
    status, data = post("/api/projects/s1/modules/remove", {"module": "fakemod", "confirm": True})
    assert status == 200 and data["modules"] == [] and data["module"] is None
    text = client.get("/api/projects/s1/file/models/s1.glm").data.decode()
    assert "fakemod" not in text and '"n2"' in text and '"n1"' not in text

def test_modules_import(client, post, monkeypatch):
    """Loading a project imports the modules its active model uses: a missing
    distribution is installed when installs are on, and the record and the
    active module do not change"""
    import arras.editor.server # pylint: disable=import-outside-toplevel
    installed = {"fake"}
    monkeypatch.setattr(arras.editor.server, "_module_installed", lambda name: name in installed)
    monkeypatch.setattr(arras.editor.server, "_distribution", lambda name: (f"arras-{name}", "0.0.0") if name in installed else (None, None))
    post("/api/projects/new", {"name": "s1"})
    post("/api/projects/s1/text/save", {"folder": "models", "file": "a.glm", "text": "module fake;\nmodule newmod;\n"})
    data = client.get("/api/projects/s1").get_json()
    assert data["module"] == "fake" and [(m["name"], m["installed"], m["added"]) for m in data["modules"]] == [
        ("fake", True, False), ("newmod", False, False)]
    # installs off
    status, data = post("/api/projects/s1/modules/import", {"module": "newmod"})
    assert status == 400 and "module installs are turned off" in data["error"]
    # installs on
    def installer(name):
        installed.add(name)
        return True
    monkeypatch.setattr(Model, "module_installer", installer)
    status, data = post("/api/projects/s1/modules/import", {"module": "newmod"})
    assert status == 200 and data["module"] == "fake"
    assert [(m["name"], m["installed"], m["added"]) for m in data["modules"]] == [("fake", True, False), ("newmod", True, False)]
    assert "modules" not in app_record(client, "s1") or not app_record(client, "s1")["modules"]
    # an installed module is not installed again
    monkeypatch.setattr(Model, "module_installer", lambda name: pytest.fail("installed again"))
    assert post("/api/projects/s1/modules/import", {"module": "fake"})[0] == 200
    assert post("/api/projects/s1/modules/import", {"module": "../x"})[0] == 400

def app_record(client, name):
    """The record of project `name` as `GET /api/projects` lists it"""
    return next(x for x in client.get("/api/projects").get_json()["projects"] if x["name"] == name)

class EmbedEditor(FakeEditor):
    module = "embed"
    title = "Embedded editor"
    embeds = True

def test_editor_open_embed(app, client, post):
    """The page opens the editor of the active module on the active model, in a frame (16.16)"""
    app.config["EDITORS"] = lambda: {"fake": FakeEditor(), "embed": EmbedEditor()}
    post("/api/projects/new", {"name": "s1"})
    post("/api/projects/s1/models/new", {"file": "a.glm", "editor": "fake"})
    record = app.config["WORKSPACE"].get("s1")
    record.update(modules=["embed"])
    status, data = post("/api/editor/open", {"project": "s1", "module": "embed", "parent": "http://localhost:8070"})
    assert status == 200 and data["file"] == "a.glm" and data["embeds"] is True and data["title"] == "Embedded editor"
    assert data["embed_url"].endswith("&embed=http%3A%2F%2Flocalhost%3A8070")
    assert post("/api/editor/stop", {"project": "s1"})[1] == {"stopped": True}
    assert post("/api/editor/stop", {"project": "s1"})[1] == {"stopped": False}

def test_doctest_server():
    import doctest # pylint: disable=import-outside-toplevel
    result = doctest.testmod(arras.editor.server)
    assert result.failed == 0 and result.attempted > 0

def test_parse_mask():
    """`parse_mask()` reads addresses, CIDR networks, and netmasks; `any` is every address (16.30)"""
    assert parse_mask(None) is None and parse_mask("") is None and parse_mask(" ANY ") is None
    assert [str(x) for x in parse_mask("192.168.1.20/24, 10.0.0.5,fd00::/8,10.0.0.0/255.0.0.0")] \
        == ["192.168.1.0/24", "10.0.0.5/32", "fd00::/8", "10.0.0.0/8"]
    for bad in ("10.0.0.300", "host.example.com", "10.0.0.0/33", ","):
        with pytest.raises(ValueError, match="invalid client address mask"):
            parse_mask(bad)

def test_client_allowed():
    """`client_allowed()` accepts loopback clients and addresses in the mask (16.30)"""
    nets = parse_mask("192.168.1.0/24,fd00::/8")
    assert client_allowed("10.9.9.9", None) # any address
    assert client_allowed("192.168.1.200", nets) and not client_allowed("192.168.2.1", nets)
    assert client_allowed("fd00::5", nets) and not client_allowed("fe80::1", nets)
    assert client_allowed("::ffff:192.168.1.3", nets) and not client_allowed("::ffff:10.0.0.1", nets)
    assert client_allowed("127.0.0.1", nets) and client_allowed("::1", nets)
    assert client_allowed("fd00::5%eth0", nets) # scope id dropped
    assert not client_allowed(None, nets) and not client_allowed("garbage", nets)

@pytest.mark.parametrize("mask,address,status", [
    (None, "203.0.113.9", 200),
    ("192.168.1.0/24", "192.168.1.9", 200),
    ("192.168.1.0/24", "203.0.113.9", 403),
    ("192.168.1.0/24", "127.0.0.1", 200),
    ("2001:db8::/32", "2001:db8::7", 200),
    ("2001:db8::/32", "2001:db9::7", 403),
    ])
def test_remote_mask(tmp_path, mask, address, status):
    """With remote access on, the page server answers only clients in the mask
    and loopback clients, and still needs the session token (16.23, 16.30)"""
    servers = EditorServers()
    app = create_app(str(tmp_path / "root"), allow_remote=True, servers=servers, token="tok",
        allow_from=parse_mask(mask))
    client = app.test_client()
    env = {"REMOTE_ADDR": address}
    res = client.get("/api/meta?token=tok", base_url="http://server.example:8070", environ_base=env)
    assert res.status_code == status
    if status == 403:
        assert f"connections from {address} are not allowed" in res.get_json()["error"]
    else:
        assert res.get_json()["application"] == "arras"
        assert client.get("/api/meta", base_url="http://server.example:8070", environ_base=env).status_code == 403
    servers.stop_all()

def test_remote_disabled_ignores_mask(tmp_path):
    """Without remote access, a non-loopback `Host` is refused whatever the mask"""
    app = create_app(str(tmp_path / "root"), allow_remote=False, servers=EditorServers(), allow_from=None)
    res = app.test_client().get("/api/meta", base_url="http://server.example:8070")
    assert res.status_code == 403 and "remote access is disabled" in res.get_json()["error"]
