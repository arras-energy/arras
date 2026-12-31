"""Tests of project archives (decision 16.33): `Project.archive()`,
`Workspace.unarchive()`, and their page server API, and of `arras FILE.zip`
(decision 16.38) (fast, no network beyond this machine)"""
# pylint: disable=missing-function-docstring,line-too-long

import io
import os
import threading
import zipfile

import pytest
from werkzeug.serving import make_server

import arras.editor.container
from arras.editor import cli
from arras.editor.project import Workspace, ProjectError, RECORD
from arras.editor.server import create_app, token_cookie
from arras.editor.servers import EditorServers

MODEL = "// study\nclock { starttime \"2020-01-01 00:00:00 UTC\"; }\n"
HEADERS = {"X-Arras": "1"}

def zip_bytes(files:dict) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buffer.getvalue()

def listing(project):
    return {folder: [x["name"] for x in project.files(folder)] for folder in project.folders()}

@pytest.fixture(name="ws")
def fixture_ws(tmp_path):
    return Workspace(str(tmp_path / "root"))

@pytest.fixture(name="study")
def fixture_study(ws):
    project = ws.create("study", "a study")
    project.write("models", "ieee13.glm", MODEL.encode())
    project.write("data", "load.csv", b"1,2\n")
    project.write("outputs", "out.csv", b"x\n")
    project.update(model="ieee13.glm", modules=["pypower"], module="pypower")
    with open(os.path.join(project.path, "models", ".hidden"), "w", encoding="utf-8") as fh:
        fh.write("x")
    os.makedirs(os.path.join(project.path, "runs", "case1"))
    with open(os.path.join(project.path, "runs", "case1", "setup.json"), "w", encoding="utf-8") as fh:
        fh.write("{}")
    os.makedirs(os.path.join(project.path, ".cache"))
    os.symlink(os.path.join(project.path, "data", "load.csv"), os.path.join(project.path, "data", "link.csv"))
    return project

def test_archive_members(study, tmp_path):
    path = str(tmp_path / "study.zip")
    names = study.archive(path)
    with zipfile.ZipFile(path) as zf:
        assert sorted(zf.namelist()) == sorted(names)
        files = sorted(x for x in names if not x.endswith("/"))
        assert files == ["study/arras-project.json", "study/data/load.csv", "study/models/ieee13.glm",
            "study/outputs/out.csv", "study/runs/case1/setup.json"]
        assert zf.read("study/models/ieee13.glm").decode() == MODEL
    assert "study/runs/" in names and "study/.cache/" not in names

def test_archive_round_trip(ws, study, tmp_path):
    path = str(tmp_path / "study.zip")
    study.archive(path)
    copy = ws.unarchive(path, "study2")
    assert copy.name == "study2"
    assert listing(copy) == {"models": ["ieee13.glm"], "data": ["load.csv"], "runs": [], "outputs": ["out.csv"]}
    assert os.path.isfile(os.path.join(copy.path, "runs", "case1", "setup.json"))
    record = copy.record
    assert record["name"] == "study2" and record["description"] == "a study"
    assert record["model"] == "ieee13.glm" and record["modules"] == ["pypower"] and record["module"] == "pypower"
    assert record["created"] == study.record["created"]
    with open(os.path.join(copy.path, "models", "ieee13.glm"), encoding="utf-8") as fh:
        assert fh.read() == MODEL

def test_unarchive_name_default_and_clash(ws, study, tmp_path):
    path = str(tmp_path / "my study (v2).zip")
    study.archive(path)
    with pytest.raises(ProjectError, match="already exists"):
        ws.unarchive(path, "study")
    project = ws.unarchive(path)
    assert project.name == "my-study-v2"
    with open(path, "rb") as fh:
        project = ws.unarchive(fh, filename="other.zip", description="given")
    assert project.name == "other" and project.record["description"] == "given"
    assert sorted(p.name for p in ws.projects()) == ["my-study-v2", "other", "study"]

def test_unarchive_plain_folder(ws):
    data = zip_bytes({"feeder/feeder.glm": MODEL, "feeder/notes.txt": "n", "feeder/data/w.csv": "1"})
    project = ws.unarchive(io.BytesIO(data), filename="feeder.zip")
    assert project.name == "feeder" and project.record["description"] == "Created from feeder.zip"
    assert listing(project) == {"models": ["feeder.glm"], "data": ["notes.txt", "w.csv"], "runs": [], "outputs": []}
    assert project.record["model"] == "feeder.glm" and "source" not in project.record

@pytest.mark.parametrize("data,message", [
    (b"not a zip", "is not a zip archive"),
    (zip_bytes({"../evil.glm": MODEL}), "not safe"),
    (zip_bytes({"p/" + RECORD: "not json"}), "unreadable"),
])
def test_unarchive_refused(ws, data, message):
    with pytest.raises(ProjectError, match=message):
        ws.unarchive(io.BytesIO(data), filename="bad.zip")
    assert os.listdir(ws.root) == []

def test_api_archive_upload(tmp_path):
    servers = EditorServers()
    app = create_app(str(tmp_path / "root"), servers=servers, token="t" * 32)
    try:
        client = app.test_client()
        assert client.get("/api/projects/s1/archive").status_code == 403
        assert client.get("/api/meta?token=" + "t" * 32).status_code == 200
        client.get("/?token=" + "t" * 32) # sets the session cookie
        assert client.get_cookie(token_cookie("t" * 32)) is not None
        res = client.post("/api/projects/new", json={"name": "s1", "description": "d"}, headers=HEADERS)
        assert res.status_code == 200, res.get_json()
        client.post("/api/projects/s1/upload", headers=HEADERS,
            data={"folder": "models", "file": (io.BytesIO(MODEL.encode()), "m.glm")})
        res = client.get("/api/projects/s1/archive")
        assert res.status_code == 200 and res.mimetype == "application/zip"
        assert "s1.zip" in res.headers["Content-Disposition"]
        data = res.data
        res.close()
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            assert "s1/models/m.glm" in zf.namelist()
        assert client.get("/api/projects/none/archive").status_code == 400
        res = client.post("/api/projects/upload", headers=HEADERS,
            data={"file": (io.BytesIO(data), "s1.zip")})
        assert res.status_code == 400 and "already exists" in res.get_json()["error"]
        res = client.post("/api/projects/upload", headers=HEADERS,
            data={"file": (io.BytesIO(data), "s1.zip"), "name": "s2"})
        assert res.status_code == 200
        body = res.get_json()
        assert body["name"] == "s2" and body["description"] == "d"
        assert [f["name"] for f in body["folders"]["models"]] == ["m.glm"]
        assert client.post("/api/projects/upload", headers=HEADERS, data={}).status_code == 400
        assert client.post("/api/projects/upload", data={"file": (io.BytesIO(data), "s1.zip")}).status_code == 403
    finally:
        servers.stop_all()

@pytest.fixture(name="archive")
def fixture_archive(tmp_path):
    """An archive of project `study`, outside the projects folder"""
    project = Workspace(str(tmp_path / "source")).create("study", "a study")
    project.write("models", "ieee13.glm", MODEL.encode())
    path = str(tmp_path / "study.zip")
    project.archive(path)
    return path

@pytest.fixture(name="server")
def fixture_server(tmp_path):
    """A running page server: its base URL, `running_server()` result, and workspace"""
    servers, token = EditorServers(), "t" * 32
    app = create_app(str(tmp_path / "served"), servers=servers, token=token)
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    workspace = app.config["WORKSPACE"]
    yield f"http://127.0.0.1:{server.server_port}/", {"token": token, "root": workspace.root}, workspace
    server.shutdown()
    thread.join(5)
    server.server_close()
    servers.stop_all()

def test_is_archive_file(archive, tmp_path, monkeypatch):
    assert cli.is_archive_file(archive) and not cli.is_model_file(archive)
    assert cli.is_archive_file(str(tmp_path / "missing.zip")) # a path is not a project name
    assert not cli.is_archive_file("https://example.com/study.zip")
    assert not cli.is_archive_file("study") and not cli.is_archive_file(str(tmp_path / "m.glm"))
    monkeypatch.chdir(tmp_path / "source")
    assert not cli.is_archive_file("study.zip") # no such file here: a project name
    monkeypatch.chdir(tmp_path)
    assert cli.is_archive_file("study.zip")

def test_open_archive(ws, archive, capsys):
    assert cli.open_archive(archive, ws.root) == "study"
    project = ws.get("study")
    assert listing(project)["models"] == ["ieee13.glm"] and project.record["description"] == "a study"
    assert f"project study in {ws.root} is from {archive}" in capsys.readouterr().out
    project.write("data", "new.csv", b"1")
    with pytest.raises(ValueError, match="already exists.*use arras study;"):
        cli.open_archive(archive, ws.root)
    assert listing(ws.get("study"))["data"] == ["new.csv"] # not replaced

def test_open_archive_running_server(server, archive, tmp_path):
    base, meta, workspace = server
    unused = str(tmp_path / "unused")
    assert cli.open_archive(archive, unused, base, meta) == "study"
    assert listing(workspace.get("study"))["models"] == ["ieee13.glm"] and not os.path.exists(unused)
    with pytest.raises(ValueError, match="already exists.*use arras study;"):
        cli.open_archive(archive, unused, base, meta)
    odd = str(tmp_path / "\u00e9t\u00fcde 2.zip")
    os.rename(archive, odd)
    assert cli.open_archive(odd, unused, base, meta) == Workspace(unused).unarchive(odd).name
    with pytest.raises(ValueError, match="cannot open the project archive"):
        cli.open_archive(odd, unused, "http://127.0.0.1:1/", meta) # no server there

def test_open_archive_refused(ws, server, tmp_path):
    base, meta, workspace = server
    with pytest.raises(ValueError, match="not found"):
        cli.open_archive(str(tmp_path / "missing.zip"), ws.root)
    path = tmp_path / "bad.zip"
    path.write_bytes(b"not a zip")
    with pytest.raises(ValueError, match="is not a zip archive"):
        cli.open_archive(str(path), ws.root)
    path.write_bytes(zip_bytes({"../evil.glm": MODEL}))
    for args in ((ws.root,), (ws.root, base, meta)):
        with pytest.raises(ValueError, match="not safe"):
            cli.open_archive(str(path), *args)
    assert os.listdir(ws.root) == [] and os.listdir(workspace.root) == []

@pytest.mark.parametrize("option", [[], ["-P"]])
def test_cli_archive(server, archive, monkeypatch, capsys, option):
    """`arras FILE.zip` and `arras -P FILE.zip` open the page on the new project"""
    base, meta, workspace = server
    opened = []
    monkeypatch.setattr(cli, "running_server", lambda host, port: meta)
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    args = [*option, archive, "-p", base.rstrip("/").rsplit(":", 1)[1]]
    assert cli.main(args) == 0
    assert opened[0].endswith("#study") and workspace.get("study")
    capsys.readouterr()
    assert cli.main(args) == 1
    assert "already exists" in capsys.readouterr().err and len(opened) == 1

def test_docker_archive(ws, archive, monkeypatch):
    """`arras --docker FILE.zip` unpacks the archive on the host and gives the
    container the project name"""
    class Started(Exception):
        """Raised in place of running docker"""
    commands = []
    def popen(cmd, env): # pylint: disable=unused-argument
        commands.append(cmd)
        raise Started()
    monkeypatch.setattr(arras.editor.container.shutil, "which", lambda name: "/usr/bin/docker")
    monkeypatch.setattr(arras.editor.container, "port_free", lambda port: True)
    monkeypatch.setattr(arras.editor.container.subprocess, "Popen", popen)
    with pytest.raises(Started):
        arras.editor.container.run(ws.root, 8070, archive, pull=False)
    assert commands[0][-2:] == ["--project", "study"] and ws.get("study")
