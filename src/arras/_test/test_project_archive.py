"""Tests of project archives (decision 16.33): `Project.archive()`,
`Workspace.unarchive()`, and their page server API (fast, no network)"""
# pylint: disable=missing-function-docstring,line-too-long

import io
import os
import zipfile

import pytest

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
