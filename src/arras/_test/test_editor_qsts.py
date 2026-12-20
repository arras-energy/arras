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
    assert status == 400 and "no .glm or .json model" in data["error"]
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
