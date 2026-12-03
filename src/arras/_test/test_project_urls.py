"""Tests of projects, project files, and project modules from URLs
(decisions 16.27, 16.28): `Workspace.download()`, `Project.import_url()`,
their page server API, and `arras -P URL`. The files are served by the
`web` fixture (`conftest.py`) on 127.0.0.1, so no network is used."""
# pylint: disable=missing-function-docstring,line-too-long,consider-using-with

import io
import os
import json
import tarfile
import zipfile

import pytest

import arras.urls
import arras.editor.cli
import arras.editor.project
import arras.editor.server
from arras.editor.project import Workspace, ProjectError, safe_name, RECORD
from arras.editor.server import create_app
from arras.editor.servers import EditorServers
from arras.model import Model

MODEL = "// study\nclock { starttime \"2020-01-01 00:00:00 UTC\"; }\n"

def zip_bytes(files:dict, links:dict|None=None) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
        for name, target in (links or {}).items():
            info = zipfile.ZipInfo(name)
            info.external_attr = 0o120777 << 16
            zf.writestr(info, target)
    return buffer.getvalue()

def tar_bytes(files:dict, mode:str="w:gz", links:dict|None=None) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode=mode) as tf:
        for name, data in files.items():
            data = data.encode() if isinstance(data, str) else data
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
        for name, target in (links or {}).items():
            info = tarfile.TarInfo(name)
            info.type = tarfile.SYMTYPE
            info.linkname = target
            tf.addfile(info)
    return buffer.getvalue()

@pytest.fixture(name="ws")
def fixture_ws(tmp_path):
    return Workspace(str(tmp_path / "root"))

def listing(project):
    return {folder: [x["name"] for x in project.files(folder)] for folder in project.folders()}

def test_safe_name():
    assert safe_name("IEEE 13 bus (v2)") == "IEEE-13-bus-v2"
    assert safe_name("..hidden") == "hidden"
    assert safe_name("***") == "project"
    assert safe_name("x" * 80) == "x" * 64

def test_download_zip(ws, web):
    url = web.write("studies/ieee13.zip", zip_bytes({
        "ieee13-main/ieee13.glm": MODEL,
        "ieee13-main/README.md": "notes",
        "ieee13-main/data/load.csv": "1,2\n",
        "ieee13-main/data/deep/skip.csv": "x",
        "ieee13-main/other/skip.txt": "x",
        "ieee13-main/.hidden": "x",
        "ieee13-main/bad name.glm": "x",
    }))
    project = ws.download(url)
    assert project.name == "ieee13"
    assert listing(project) == {"models": ["ieee13.glm"], "data": ["load.csv", "README.md"], "runs": [], "outputs": []}
    record = project.record
    assert record["source"] == url and record["model"] == "ieee13.glm"
    assert record["description"] == f"Downloaded from {url}"
    assert [p.name for p in ws.projects()] == ["ieee13"] # no download folder left
    assert not [x for x in os.listdir(ws.root) if x.startswith(".")]
    with pytest.raises(ProjectError, match="'ieee13' already exists"):
        ws.download(url)
    assert ws.download(url, reuse=True).path == project.path
    other = ws.download(url, "copy2", "Second copy")
    assert other.record["description"] == "Second copy"

def test_download_tar_project(ws, web):
    record = {"application": "arras", "name": "orig", "description": "Original", "created": "2026-01-01T00:00:00Z",
        "modules": ["fake"], "model": "b.glm"}
    for mode, ext in (("w:gz", "tgz"), ("w:bz2", "tar.bz2"), ("w", "tar")):
        url = web.write(f"p/orig.{ext}", tar_bytes({"orig/" + RECORD: json.dumps(record), "orig/models/a.glm": MODEL,
            "orig/models/b.glm": MODEL, "orig/runs/deep/kept.txt": "kept"}, mode))
        project = ws.download(url, f"t-{ext.replace('.', '-')}")
        data = project.record
        assert (data["name"], data["description"], data["created"], data["model"], data["source"]) == (
            project.name, "Original", "2026-01-01T00:00:00Z", "b.glm", url)
        assert listing(project)["models"] == ["a.glm", "b.glm"]
        assert os.path.isfile(os.path.join(project.path, "runs", "deep", "kept.txt")) # copied whole
    url = web.write("p/orig2.tgz", tar_bytes({"orig/" + RECORD: json.dumps(record)}))
    assert ws.download(url, "t2", "New text").record["description"] == "New text"

def test_download_model(ws, web):
    web.write("models/feeder A.json", '{"application": "gridlabd"}')
    project = ws.download(web.url("models/feeder%20A.json?raw=true"))
    assert project.name == "feeder-A"
    assert listing(project)["models"] == ["feeder-A.json"]
    assert project.record["model"] == "feeder-A.json"
    with pytest.raises(ProjectError, match="HTTP 404"):
        ws.download(web.url("none.glm"))
    assert [p.name for p in ws.projects()] == ["feeder-A"]

def test_download_github(ws, web, monkeypatch):
    archive = web.write("archive/main.zip", zip_bytes({"repo-main/studies/ieee13/ieee13.glm": MODEL, "repo-main/README.md": "x"}))
    real = arras.urls.github_archive
    def github(url):
        found = real(url)
        return None if found is None else (archive, found[1], found[2])
    monkeypatch.setattr(arras.urls, "github_archive", github)
    project = ws.download("https://github.com/o/repo/tree/main/studies/ieee13")
    assert project.name == "ieee13" and listing(project)["models"] == ["ieee13.glm"]
    whole = ws.download("https://github.com/o/repo")
    assert whole.name == "repo" and listing(whole)["data"] == ["README.md"]
    with pytest.raises(ProjectError, match="has no folder 'studies/none'"):
        ws.download("https://github.com/o/repo/tree/main/studies/none")
    assert sorted(p.name for p in ws.projects()) == ["ieee13", "repo"]

@pytest.mark.parametrize("data,message", [
    (zip_bytes({"../evil.glm": "x"}), "member '../evil.glm' is outside the archive folder"),
    (zip_bytes({"/abs.glm": "x"}), "member '/abs.glm' is outside the archive folder"),
    (tar_bytes({"a/../../evil.glm": "x"}), "member 'a/../../evil.glm' is outside the archive folder"),
    (tar_bytes({"a/ok.glm": "x"}, links={"a/link": "/etc/passwd"}), "cannot be extracted"),
    (b"<html>not an archive</html>", "is not a zip or tar archive, a GitHub repository, or a .glm or .json model"),
])
def test_download_unsafe(ws, web, data, message):
    url = web.write("bad/archive", data)
    with pytest.raises(ProjectError, match=message):
        ws.download(url, "bad")
    assert not os.listdir(ws.root)

def test_download_limits(ws, web, monkeypatch):
    url = web.write("many.zip", zip_bytes({f"f{n}.csv": "x" for n in range(5)}))
    monkeypatch.setattr(arras.editor.project, "MAX_FILES", 4)
    with pytest.raises(ProjectError, match="more than 4 files"):
        ws.download(url)
    url = web.write("many.tgz", tar_bytes({f"f{n}.csv": "x" for n in range(5)}))
    with pytest.raises(ProjectError, match="more than 4 files"):
        ws.download(url)
    monkeypatch.setattr(arras.editor.project, "MAX_FILES", 10000)
    monkeypatch.setenv("ARRAS_URL_MAXSIZE", "5000")
    url = web.write("big.zip", zip_bytes({"big.csv": "0" * 100000}))
    with pytest.raises(ProjectError, match="holds more than 5000 bytes"):
        ws.download(url)
    url = web.write("big.tgz", tar_bytes({"big.csv": "0" * 100000}))
    with pytest.raises(ProjectError, match="holds more than 5000 bytes"):
        ws.download(url)
    assert not os.listdir(ws.root)

def test_download_zip_links(ws, web):
    url = web.write("links.zip", zip_bytes({"p/a.glm": MODEL}, links={"p/data/link.csv": "/etc/passwd"}))
    assert listing(ws.download(url))["data"] == []

def test_download_errors(ws, web):
    with pytest.raises(ProjectError, match="is not an http or https URL"):
        ws.download("ieee13.zip")
    with pytest.raises(ProjectError, match="invalid project name"):
        ws.download(web.url("x.zip"), "../x")
    url = web.write("p.tgz", tar_bytes({"p/" + RECORD: "not json"}))
    with pytest.raises(ProjectError, match="unreadable arras-project.json"):
        ws.download(url)
    assert not os.listdir(ws.root)

def test_import_url(ws, web):
    project = ws.create("s1")
    url = web.write("weather/site.tmy3", "tmy")
    assert project.import_url("data", url) == project.resolve("data", "site.tmy3")
    assert listing(project)["data"] == ["site.tmy3"]
    with pytest.raises(ProjectError, match="'data/site.tmy3' already exists"):
        project.import_url("data", url)
    web.write("weather/site.tmy3", "new")
    project.import_url("data", url, overwrite=True)
    assert open(project.resolve("data", "site.tmy3"), encoding="utf-8").read() == "new"
    project.import_url("models", url, "m.glm")
    assert listing(project)["models"] == ["m.glm"]
    with pytest.raises(ProjectError, match="does not name a file"):
        project.import_url("data", web.url())
    with pytest.raises(ProjectError, match="is not an http or https URL"):
        project.import_url("data", "site.tmy3")
    with pytest.raises(ProjectError, match="HTTP 404"):
        project.import_url("data", web.url("none.csv"))
    with pytest.raises(ProjectError, match="unknown project folder"):
        project.import_url("other", url)

#
# Page server API
#
HEADERS = {"X-Arras": "1"}

@pytest.fixture(name="post")
def fixture_post(tmp_path):
    servers = EditorServers()
    app = create_app(str(tmp_path / "root"), shutdown=lambda: None, servers=servers)
    app.config["EDITORS"] = dict
    client = app.test_client()
    def post(path, data=None):
        res = client.post(path, json=data, headers=HEADERS) if data is not None else client.get(path)
        return res.status_code, res.get_json()
    yield post
    servers.stop_all()

def test_api_download_import(post, web, monkeypatch):
    assert post("/api/meta")[1]["urls"] is True
    url = web.write("m/feeder.glm", MODEL)
    status, data = post("/api/projects/download", {"url": url, "name": "", "description": ""})
    assert status == 200 and data["name"] == "feeder" and data["model"] == "feeder.glm"
    assert post("/api/projects/download", {"url": url})[0] == 400
    assert post("/api/projects/download", {"url": url, "reuse": True})[1]["name"] == "feeder"
    status, data = post("/api/projects/download", {"url": url, "name": "f2", "description": "Mine"})
    assert data["description"] == "Mine"
    csv = web.write("d/load.csv", "1,2\n")
    status, data = post("/api/projects/feeder/import", {"folder": "data", "url": csv})
    assert status == 200 and [x["name"] for x in data["folders"]["data"]] == ["load.csv"]
    status, data = post("/api/projects/feeder/import", {"folder": "data", "url": csv})
    assert status == 400 and "already exists" in data["error"]
    status, data = post("/api/projects/feeder/import", {"folder": "models", "url": url, "file": "feeder.glm", "overwrite": True})
    assert status == 200
    monkeypatch.setenv(arras.urls.URL_ACCESS, "0")
    assert post("/api/meta")[1]["urls"] is False
    status, data = post("/api/projects/feeder/import", {"folder": "data", "url": csv, "file": "x.csv"})
    assert status == 400 and "URL access is turned off" in data["error"]

def test_api_module_urls(post, monkeypatch):
    installed, calls = set(), []
    monkeypatch.setattr(arras.editor.server, "_module_installed", lambda name: name in installed)
    def installer(name, url=None):
        calls.append((name, url))
        installed.add(name)
        return True
    monkeypatch.setattr(Model, "module_installer", installer)
    post("/api/projects/new", {"name": "s1"})
    url = "https://github.com/example/arras-demo/tree/dev"
    status, data = post("/api/projects/s1/modules/add", {"module": "demo", "url": url})
    assert status == 200, data
    assert calls == [("demo", url)] and data["module_urls"] == {"demo": url}
    installed.clear()
    post("/api/projects/s1/modules/import", {"module": "demo"})
    assert calls[-1] == ("demo", url) # installed again from the recorded URL
    status, data = post("/api/projects/s1/modules/remove", {"module": "demo", "confirm": True})
    assert status == 200 and data["module_urls"] == {}
    assert post("/api/modules/install", {"module": "other", "url": url})[1]["installed"] is True
    assert calls[-1] == ("other", url)
    status, data = post("/api/projects/s1/modules/add", {"module": "pymod", "url": "https://example.com/pymod.py"})
    assert status == 400 and "is a Python file" in data["error"]
    status, data = post("/api/projects/s1/modules/add", {"module": "demo", "url": "demo"})
    assert status == 400 and "is not an http, https, or git+ URL" in data["error"]
    monkeypatch.setattr(Model, "module_installer", lambda name, url=None: False)
    status, data = post("/api/projects/s1/modules/add", {"module": "none", "url": url})
    assert status == 400 and f"no distribution of module 'none' was found (from {url})" in data["error"]

#
# arras -P URL
#
def test_cli_download(tmp_path, web, capsys):
    url = web.write("m/feeder.glm", MODEL)
    root = str(tmp_path / "root")
    assert arras.editor.cli.download_project(url, root, "http://127.0.0.1:1/", None) == "feeder"
    assert arras.editor.cli.download_project(url, root, "http://127.0.0.1:1/", None) == "feeder" # reused
    assert f"is from {url}" in capsys.readouterr().out
    meta = {"token": "t", "root": root}
    with pytest.raises(ValueError, match="cannot download the project at"):
        arras.editor.cli.download_project(url, root, web.url(), meta) # not an Arras Energy server
    with pytest.raises(ValueError, match="cannot download the project at"):
        arras.editor.cli.download_project(url, root, "http://127.0.0.1:1/", meta)
    assert arras.editor.cli.main(["-P", web.url("none.glm"), "-r", root, "-p", "1", "--no-browser"]) == 1
    assert "HTTP 404" in capsys.readouterr().err
