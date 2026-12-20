"""Tests of the QSTS runs of the Arras Energy page (`arras.editor._qsts`, decision 16.35; fast, no network)"""
# pylint: disable=missing-function-docstring,line-too-long

import io
import os
import json
import time

import pytest

from arras.editor.server import create_app
from arras.editor.servers import EditorServers
from arras.editor import _qsts
from arras import exitcodes

HEADERS = {"X-Arras": "1"}

MODEL = """clock {
    starttime "2020-01-01 00:00:00 UTC";
    stoptime "2020-01-01 03:00:00 UTC";
}
class thing { double x; }
object thing { name "a"; on_sync "python:qsts_handlers.hourly"; }
"""

HANDLERS = """def hourly(name, t):
    print("sync", name, t)
    return t + 3600
"""

@pytest.fixture(name="app")
def fixture_app(tmp_path):
    servers = EditorServers()
    app = create_app(str(tmp_path / "root"), shutdown=lambda: None, servers=servers)
    app.config["EDITORS"] = dict
    yield app
    app.config["RUNS"].stop_all(wait=5)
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

def project(post, name="p1", model=MODEL):
    post("/api/projects/new", {"name": name})
    post(f"/api/projects/{name}/models/new", {"file": "m.glm"})
    assert post(f"/api/projects/{name}/text/save", {"folder": "models", "file": "m.glm", "text": model})[0] == 200
    assert post(f"/api/projects/{name}/text/save", {"folder": "models", "file": "qsts_handlers.py", "text": HANDLERS})[0] == 200

def wait_for(client, name, until, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        run = client.get(f"/api/projects/{name}/qsts").get_json()["run"]
        if until(run):
            return run
        time.sleep(0.1)
    raise AssertionError(f"run of {name} did not reach the state: {run}")

def test_timeseries(app, client, post):
    project(post)
    assert client.get("/api/projects/p1/qsts").get_json() == {"run": None}
    status, data = post("/api/projects/p1/qsts", {"mode": "timeseries"})
    assert status == 200 and data["run"]["status"] == "running" and data["run"]["mode"] == "timeseries"
    run = wait_for(client, "p1", lambda r: r["status"] != "running")
    assert run["status"] == "done" and run["returncode"] == 0
    assert run["steps"] == 4 and run["percent"] == 100.0 and run["clock"] == "2020-01-01 03:00:00 UTC"
    assert run["model"] == "m.glm" and run["output"] == "m_timeseries.json"
    assert "sync a 1577836800" in run["stdout"]
    out = os.path.join(app.config["WORKSPACE"].root, "p1", "runs", "m_timeseries.json")
    with open(out, encoding="utf-8") as fh:
        assert "a" in json.load(fh)["objects"]
    # the record stays until the next run
    assert post("/api/projects/p1/qsts/stop", {}) == (200, {"stopped": False, "run": run})

def test_realtime_stop(client, post):
    project(post)
    status, data = post("/api/projects/p1/qsts", {"mode": "realtime"})
    assert status == 200
    run = wait_for(client, "p1", lambda r: r["steps"] >= 2)
    now = time.time()
    assert run["status"] == "running" and abs(run["timestamp"] - now) < 3  # the clock is the wall clock
    status, data = post("/api/projects/p1/qsts", {"mode": "timeseries"})
    assert status == 409 and "running" in data["error"]
    assert post("/api/projects/p1/qsts/stop", {})[1]["stopped"] is True
    run = wait_for(client, "p1", lambda r: r["status"] != "running")
    assert run["status"] == "stopped" and run["returncode"] != 0
    assert any("simulation stopped" in x for x in run["stderr"])
    assert 0 <= run["metric"] <= 1

def test_failed_run(client, post):
    project(post, model=MODEL.replace("hourly", "missing"))
    post("/api/projects/p1/qsts", {"mode": "timeseries"})
    run = wait_for(client, "p1", lambda r: r["status"] != "running")
    assert run["status"] == "fail" and run["returncode"] != 0
    assert any(x.startswith("ERROR") for x in run["stderr"])

def test_errors(post):
    post("/api/projects/new", {"name": "p1"})
    status, data = post("/api/projects/p1/qsts", {"mode": "timeseries"})
    assert status == 400 and "no model to run" in data["error"]
    project(post, "p2")
    status, data = post("/api/projects/p2/qsts", {"mode": "fast"})
    assert status == 400 and "unknown QSTS mode 'fast'" in data["error"]
    assert post("/api/projects/none/qsts", {"mode": "timeseries"})[0] == 400

def test_delete_stops_run(app, client, post):
    project(post)
    post("/api/projects/p1/qsts", {"mode": "realtime"})
    wait_for(client, "p1", lambda r: r["steps"] >= 1)
    runs = app.config["RUNS"]
    assert runs.running("p1")
    assert post("/api/projects/p1/delete", {"confirm": "p1"})[0] == 200
    assert not runs.running("p1") and runs.status("p1") is None

def test_run_process_protocol(tmp_path):
    """The run process writes protocol lines: init, steps, done, then end"""
    model = tmp_path / "m.glm"
    model.write_text(MODEL.replace('on_sync "python:qsts_handlers.hourly";', ""), encoding="utf-8")
    out = io.StringIO()
    code = _qsts.run_model("timeseries", str(tmp_path / "o.json"), str(model), out=out)
    lines = out.getvalue().splitlines()
    assert code == 0 and all(x.startswith(_qsts.MARKER) for x in lines)
    msgs = [json.loads(x[len(_qsts.MARKER):]) for x in lines]
    assert [m["stage"] for m in msgs] == ["init", "step", "done", "end"]
    assert msgs[-1] == {"stage": "end", "returncode": 0, "stopped": False, "steps": 1}
    assert msgs[1]["clock"] == "2020-01-01 00:00:00 UTC"

def test_unknown_mode():
    with pytest.raises(ValueError, match="unknown QSTS mode"):
        _qsts.QstsRuns().start("p", "/tmp/m.glm", "fast", "/tmp/o.json")

class FakeModel:
    """Stand-in for `arras.model.Model` in `convert()`: writes a GLM file and counts reads"""
    reads = []
    def __init__(self, path):
        FakeModel.reads.append(path)
        with open(path, encoding="utf-8") as fh:
            if "bad" in fh.read():
                raise ValueError("unreadable case")
    def write(self, path):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(MODEL.replace('on_sync "python:qsts_handlers.hourly";', ""))

def test_convert(tmp_path, monkeypatch):
    """A model that is not .glm or .json is converted to runs/STEM.glm, again only when it changes (#157)"""
    import arras.model # pylint: disable=import-outside-toplevel
    monkeypatch.setattr(arras.model, "Model", FakeModel)
    FakeModel.reads.clear()
    case, runs = tmp_path / "case.py", tmp_path / "runs"
    case.write_text("ppc = {}\n", encoding="utf-8")
    glm = tmp_path / "m.glm"
    glm.write_text(MODEL, encoding="utf-8")
    assert _qsts.convert(str(glm), str(runs)) == (str(glm), False)
    assert _qsts.convert(str(case), str(runs)) == (str(runs / "case.glm"), True)
    assert _qsts.convert(str(case), str(runs)) == (str(runs / "case.glm"), False)  # up to date: kept
    assert len(FakeModel.reads) == 1
    os.utime(case, (time.time() + 10, time.time() + 10))  # the model was edited
    assert _qsts.convert(str(case), str(runs)) == (str(runs / "case.glm"), True)
    assert len(FakeModel.reads) == 2 and sorted(os.listdir(runs)) == ["case.glm"]
    os.utime(runs / "case.glm", (time.time() + 15, time.time() + 15))  # written after the edit
    # the run converts, then runs the GLM file
    monkeypatch.undo()
    out = io.StringIO()
    assert _qsts.run_model("timeseries", str(runs / "case_timeseries.json"), str(case), out=out) == 0
    msgs = [json.loads(x[len(_qsts.MARKER):]) for x in out.getvalue().splitlines()]
    assert msgs[0]["stage"] == "convert" and msgs[0]["runfile"] == "case.glm" and msgs[0]["converted"] is False
    assert msgs[-1]["returncode"] == 0
    # a model that cannot be read fails the run with LDERR
    case.write_text("bad\n", encoding="utf-8")
    os.utime(case, (time.time() + 20, time.time() + 20))
    out = io.StringIO()
    assert _qsts.run_model("timeseries", str(runs / "x.json"), str(case), out=out) == exitcodes.LDERR
    msgs = [json.loads(x[len(_qsts.MARKER):]) for x in out.getvalue().splitlines()]
    assert "cannot convert case.py" in msgs[0]["stderr"][0] and msgs[-1]["returncode"] == exitcodes.LDERR

def test_pypower_case(client, post):
    """A project whose active model is a PYPOWER case runs through runs/STEM.glm (#157)"""
    pytest.importorskip("pypower")
    import pypower.editor # pylint: disable=import-outside-toplevel
    cases = os.path.join(os.path.dirname(pypower.editor.__file__), "cases")
    post("/api/projects/new", {"name": "p1"})
    with open(os.path.join(cases, "case14.py"), encoding="utf-8") as fh:
        text = fh.read()
    assert post("/api/projects/p1/text/save", {"folder": "models", "file": "case14.py", "text": text})[0] == 200
    assert post("/api/projects/p1/active", {"model": "case14.py"})[0] == 200
    assert post("/api/projects/p1/qsts", {"mode": "timeseries"})[0] == 200
    run = wait_for(client, "p1", lambda r: r["status"] != "running", timeout=120)
    assert run["status"] == "done" and run["runfile"] == "case14.glm" and run["output"] == "case14_timeseries.json"
    files = [x["name"] for x in client.get("/api/projects/p1").get_json()["folders"]["runs"]]
    assert files == ["case14.glm", "case14_timeseries.json"]

def test_convert_overrides(tmp_path, monkeypatch):
    """The globals set for a model are applied whenever it is converted (#157)"""
    import arras.model # pylint: disable=import-outside-toplevel
    real = arras.model.Model
    glm = tmp_path / "base.glm"
    glm.write_text(MODEL.replace('on_sync "python:qsts_handlers.hourly";', ""), encoding="utf-8")
    monkeypatch.setattr(arras.model, "Model", lambda path=None: real(str(glm)) if path else real())
    case, runs = tmp_path / "case.xyz", tmp_path / "runs"
    case.write_text("x\n", encoding="utf-8")
    sets = {"arras": {"starttime": "2020-08-01 00:00:00 UTC", "stoptime": "2020-08-01 02:00:00 UTC"}}
    target, written = _qsts.convert(str(case), str(runs), sets)
    assert written and target == str(runs / "case.glm")
    monkeypatch.undo()
    model = real(target)
    assert model.globals.get("starttime") == "2020-08-01 00:00:00 UTC"
    assert model.globals.get("stoptime") == "2020-08-01 02:00:00 UTC"
    with pytest.raises(ValueError, match="'nothing' is not a global of arras"):
        os.utime(case, (time.time() + 10, time.time() + 10))
        monkeypatch.setattr(arras.model, "Model", lambda path=None: real(str(glm)) if path else real())
        _qsts.convert(str(case), str(runs), {"arras": {"nothing": "1"}})

def test_pypower_case_globals(app, client, post):
    """The Settings globals of a PYPOWER case are those of runs/STEM.glm; changes go there and into
    the record, and survive a new conversion after the model changes (#157)"""
    pytest.importorskip("pypower")
    import pypower.editor # pylint: disable=import-outside-toplevel
    cases = os.path.join(os.path.dirname(pypower.editor.__file__), "cases")
    post("/api/projects/new", {"name": "p1"})
    with open(os.path.join(cases, "case14.py"), encoding="utf-8") as fh:
        text = fh.read()
    post("/api/projects/p1/text/save", {"folder": "models", "file": "case14.py", "text": text})
    post("/api/projects/p1/active", {"model": "case14.py"})
    data = client.get("/api/projects/p1/globals?module=arras").get_json()
    assert data["runfile"] == "case14.glm"
    assert {g["name"]: g["value"] for g in data["globals"]}["starttime"] == "2000-01-01 00:00:00 UTC"
    status, data = post("/api/projects/p1/globals", {"module": "arras",
        "values": {"starttime": "2020-08-01 00:00:00 UTC", "stoptime": "2020-08-01 03:00:00 UTC"}})
    assert status == 200, data
    assert {g["name"]: g["value"] for g in data["globals"]}["stoptime"] == "2020-08-01 03:00:00 UTC"
    status, data = post("/api/projects/p1/globals", {"module": "pypower", "values": {"maximum_timestep": "3600"}})
    assert status == 200, data
    record = client.get("/api/projects/p1").get_json()
    root = app.config["WORKSPACE"].root
    with open(os.path.join(root, "p1", "arras-project.json"), encoding="utf-8") as fh:
        kept = json.load(fh)["globals"]["case14.py"]
    assert kept["arras"]["starttime"] == "2020-08-01 00:00:00 UTC" and kept["pypower"]["maximum_timestep"] == "3600"
    assert record["name"] == "p1"
    # the model is edited (saved later than the GLM): a new conversion keeps the settings
    later = time.time() + 5
    os.utime(os.path.join(root, "p1", "models", "case14.py"), (later, later))
    data = client.get("/api/projects/p1/globals?module=arras").get_json()
    assert {g["name"]: g["value"] for g in data["globals"]}["stoptime"] == "2020-08-01 03:00:00 UTC"
    # the run follows them: hourly steps from starttime to stoptime
    assert post("/api/projects/p1/qsts", {"mode": "timeseries"})[0] == 200
    run = wait_for(client, "p1", lambda r: r["status"] != "running", timeout=120)
    assert run["status"] == "done", run["stderr"][-5:]
    assert run["clock"] == "2020-08-01 03:00:00 UTC" and run["steps"] == 4
    # a refused value changes neither the file nor the record
    status, data = post("/api/projects/p1/globals", {"module": "arras", "values": {"nothing": "1"}})
    assert status == 400
    with open(os.path.join(root, "p1", "arras-project.json"), encoding="utf-8") as fh:
        assert "nothing" not in json.load(fh)["globals"]["case14.py"]["arras"]
