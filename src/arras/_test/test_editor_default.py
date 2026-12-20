"""Tests of the default module editor (`arras.editor.DefaultEditor` and
`arras.editor.default`, decision 16.37; fast, no network)"""

import os
import json
import time
import doctest
import urllib.request

import pytest

import arras.editor
import arras.editor.default
import arras.editor.server
from arras.editor import DefaultEditor, Editor, editors, get_editor, editors_for
from arras.editor.default import Session, create_app
from arras.editor.servers import EditorServers
from arras.oclass import Class

class OwnEditor(Editor):
    """A module editor of module `own`"""
    module = "own"
    title = "Own editor"
    def command(self, path, host, port, token):
        return []

@pytest.fixture(name="demo")
def fixture_demo():
    """Module `demo` with classes `meter` (all property kinds) and `line`"""
    Class.reset()
    meter = Class("meter", module="demo")
    meter.publish("voltage[V]", "double", description="voltage")
    meter.publish("power[W]", "complex")
    meter.publish("phases", "set", keywords={"A": 1, "B": 2, "C": 4})
    meter.publish("status", "enumeration", keywords={"OFF": 0, "ON": 1})
    meter.publish("closed", "bool")
    meter.publish("count", "int32")
    meter.publish("label", "char32")
    meter.publish("peer", "object")
    meter.publish("shape", "loadshape")
    meter.publish("measured[W]", "double", flags="OUTPUT")
    meter.publish("serial", "int32", access="PROTECTED")
    meter.publish("secret", "int32", access="PRIVATE")
    meter.publish("rating[W]", "double", flags="REQUIRED")
    line = Class("line", module="demo")
    line.publish("length[m]", "double")
    yield
    Class.reset()

def write(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return str(path)

def test_doctest():
    result = doctest.testmod(arras.editor.default)
    assert result.failed == 0 and result.attempted > 0
    Class.reset()

#
# DefaultEditor and the editor lists
#
def test_default_editor(tmp_path):
    editor = DefaultEditor("demo")
    assert editor.module == "demo" and editor.embeds and editor.default and editor.formats == ("glm", "json")
    assert editor.to_dict() == {"module": "demo", "title": "demo (default editor)", "formats": ["glm", "json"],
        "templates": [], "embeds": True, "default": True}
    cmd = editor.command("/x/m.glm", "127.0.0.1", 8123, "-tok")
    assert cmd[1:5] == ["-m", "arras.editor.default", "demo", "/x/m.glm"] and cmd[-1] == "--token=-tok"
    assert "default" not in OwnEditor().to_dict()
    assert editor.opens(write(tmp_path / "m.glm", "module demo;\n"))
    assert editor.opens(write(tmp_path / "m.json", json.dumps({"application": "gridlabd", "modules": {"demo": {}}})))
    assert not editor.opens(write(tmp_path / "case.json", json.dumps({"bus": []})))

def test_editors_add_default(monkeypatch):
    monkeypatch.setattr(arras.editor, "installed_modules", lambda: ["demo", "own"])
    monkeypatch.setattr(arras.editor.importlib.metadata, "entry_points", lambda group, name=None: [])
    found = editors()
    assert sorted(found) == ["demo", "own"] and all(isinstance(x, DefaultEditor) for x in found.values())
    assert editors(default=False) == {}
    assert isinstance(get_editor("demo"), DefaultEditor)
    assert get_editor("demo", default=False) is None
    assert get_editor("missing") is None

def test_editors_keep_own(monkeypatch):
    monkeypatch.setattr(arras.editor, "installed_modules", lambda: ["demo", "own"])
    monkeypatch.setattr(arras.editor, "_load", lambda entry: OwnEditor())
    class Entry: # pylint: disable=too-few-public-methods
        name = "own"
    monkeypatch.setattr(arras.editor.importlib.metadata, "entry_points",
        lambda group, name=None: [Entry()] if group == arras.editor.ENTRY_POINTS and name in (None, "own") else [])
    found = editors()
    assert isinstance(found["own"], OwnEditor) and isinstance(found["demo"], DefaultEditor)
    assert isinstance(get_editor("own"), OwnEditor)

def test_editors_for_default(tmp_path):
    available = {"demo": DefaultEditor("demo"), "own": OwnEditor()}
    path = write(tmp_path / "m.glm", "module demo;\nmodule own;\n")
    assert [x.module for x in editors_for(path, available=available)] == ["demo", "own"]
    case = write(tmp_path / "case.json", json.dumps({"bus": []}))
    assert editors_for(case, available=available) == []

#
# Session
#
def test_classes(demo, tmp_path): # pylint: disable=unused-argument
    s = Session(str(tmp_path / "m.glm"), "demo")
    classes = s.classes()
    assert [c["name"] for c in classes] == ["meter", "line"]
    meter = classes[0]
    assert meter["header"][0]["name"] == "name" and {"id", "class"}.isdisjoint(p["name"] for p in meter["header"])
    names = [p["name"] for p in meter["properties"]]
    assert names == sorted(names, key=str.lower)
    assert "secret" not in names
    props = {p["name"]: p for p in meter["properties"]}
    assert not props["serial"]["editable"] and not props["serial"]["input"]
    assert props["measured"]["editable"] and not props["measured"]["input"]
    assert props["voltage"]["input"] and props["voltage"]["unit"] == "V"
    assert props["rating"]["required"]
    assert props["phases"]["keywords"] == ["A", "B", "C"]
    assert props["closed"]["default"] == "FALSE"

def test_update_statuses(demo, tmp_path): # pylint: disable=unused-argument
    s = Session(str(tmp_path / "m.glm"), "demo")
    a = s.new("meter")
    b = s.new("meter")
    assert (a, b) == ("meter_1", "meter_2")
    r = s.update("meter", a, {"voltage": "120 V", "phases": "A|C", "status": "ON", "closed": "true",
        "count": "3", "label": "x", "peer": b, "rating": "5 kW", "power": "1+2j W"})
    assert r["status"] == {}
    values = s.model.objects[a]
    assert values["closed"] == "TRUE" and values["rating"] == "5000.0 W" and values["peer"] == b
    r = s.update("meter", a, {"voltage": "abc", "phases": "A|D", "status": "MAYBE", "count": "1.5",
        "label": "x" * 40, "peer": "nobody", "closed": "perhaps"})
    assert {k: v["level"] for k, v in r["status"].items()} == dict.fromkeys(
        ["voltage", "phases", "status", "count", "label", "peer", "closed"], "invalid")
    assert values["voltage"] == "abc" and values["peer"] == "nobody"   # saved anyway
    r = s.update("meter", a, {"voltage": f"{b}.voltage*2", "shape": "anything", "status": "1", "power": "x.y"})
    assert {k: v["level"] for k, v in r["status"].items()} == {"voltage": "unverifiable", "shape": "unverifiable",
        "status": "unverifiable", "power": "invalid"}
    r = s.update("meter", a, {"rating": ""})
    assert r["status"]["rating"]["level"] == "invalid" and "rating" not in values
    r = s.update("meter", a, {"count": ""})
    assert "count" not in values and "count" not in r["status"]
    with pytest.raises(ValueError):
        s.update("line", a, {"length": "1"})

def test_parent_and_names(demo, tmp_path): # pylint: disable=unused-argument
    s = Session(str(tmp_path / "m.glm"), "demo")
    a, b = s.new("meter"), s.new("meter")
    assert s.update("meter", b, {"parent": a})["status"] == {}
    assert s.update("meter", a, {"parent": b})["status"]["parent"]["level"] == "invalid"
    r = s.update("meter", a, {"name": "m1", "voltage": "1"})
    assert r["name"] == "m1" and s.model.objects[b]["parent"] == "m1"
    r = s.update("meter", "m1", {"name": b})
    assert r["name"] == "m1" and r["status"]["name"]["level"] == "invalid"
    r = s.update("meter", "m1", {"name": "bad name"})
    assert r["name"] == "m1" and "name" in s.status["m1"]
    assert s.new("meter", {"name": "given", "count": "x"}) == "given"
    assert s.status["given"]["count"]["level"] == "invalid"

def test_check_and_issues(demo, tmp_path): # pylint: disable=unused-argument
    path = write(tmp_path / "m.glm", "module demo;\nobject demo.meter { name m1; rating 1 W; voltage 3; }\n"
        "object demo.meter { name m2; }\nobject demo.line { name l1; length 2; }\n")
    s = Session(path, "demo")
    assert s.issues() == []
    issues = s.check("meter")
    assert [(i["level"], i["goto"]) for i in issues] == [("error", {"class": "meter", "name": "m2", "property": "rating"})]
    s.model.objects["m1"]["voltage"] = "oops"
    issues = s.check("meter", ["m1"])
    assert {i["goto"]["name"] for i in issues} == {"m1", "m2"}
    s.update("meter", "m2", {"rating": "2"})
    s.model.objects["m1"]["voltage"] = "4"
    assert s.check() == []

def test_delete_undo_redo(demo, tmp_path): # pylint: disable=unused-argument
    s = Session(str(tmp_path / "m.glm"), "demo")
    a, b = s.new("meter"), s.new("meter")
    s.update("meter", b, {"peer": a, "voltage": "bad"})
    assert s.state()["can_undo"] and s.state()["dirty"]
    assert s.delete([a]) == [a]
    assert "peer" not in s.model.objects[b] and a not in s.model.objects
    assert s.undo() and s.model.objects[b]["peer"] == a and a in s.model.objects
    assert s.objects("meter")[1]["status"]["voltage"]["level"] == "invalid"
    assert s.redo() and a not in s.model.objects
    while s.undo():
        pass
    assert not s.model.objects and not s.state()["can_undo"] and s.state()["can_redo"]
    assert s.new("meter") == "meter_1" and not s.state()["can_redo"]

def test_import_export(demo, tmp_path): # pylint: disable=unused-argument
    s = Session(str(tmp_path / "m.glm"), "demo")
    s.new("line", {"name": "l1"})
    r = s.import_text("meter", "csv", "name,voltage,phases,rating\nm1,120,A|B,1\nm2,abc,,2\n,1,,3\nl1,1,,1\n")
    assert r["added"] == ["m1", "m2", "meter_3"] and r["changed"] == [] and len(r["refused"]) == 1
    assert r["status"]["m2"]["voltage"]["level"] == "invalid" and s.model.objects["m2"]["voltage"] == "abc"
    r = s.import_text("meter", "json", json.dumps([{"name": "m1", "voltage": 99}]))
    assert r["changed"] == ["m1"] and s.model.objects["m1"]["voltage"] == "99"
    r = s.import_text("meter", "json", json.dumps({"m4": {"count": 2}}))
    assert r["added"] == ["m4"]
    gld = {"application": "gridlabd", "objects": {"m5": {"class": "meter", "id": "9", "rating": "1"},
        "x": {"class": "line", "length": "1"}}}
    r = s.import_text("meter", "json", json.dumps(gld))
    assert r["added"] == ["m5"]
    with pytest.raises(ValueError):
        s.import_text("meter", "xlsx", "")
    with pytest.raises(ValueError):
        s.import_text("meter", "json", "[1,2]")
    text = s.export_csv("meter", ["name", "voltage", "phases"], ["m1", "m2"])
    assert text == "name,voltage,phases\nm1,99,A|B\nm2,abc,\n"
    assert s.export_csv("meter", ["rating"]).splitlines()[0] == "name,rating"
    other = Session(str(tmp_path / "n.glm"), "demo")
    assert other.import_text("meter", "csv", text)["added"] == ["m1", "m2"]

def test_save_and_reopen(demo, tmp_path): # pylint: disable=unused-argument
    path = write(tmp_path / "m.glm", "module demo;\nobject demo.line { name l1; length 2; }\n")
    s = Session(path, "demo")
    assert s.needs_confirm() is None
    name = s.new("meter")
    s.update("meter", name, {"voltage": "abc", "rating": "3"})
    s.save()
    assert not s.state()["dirty"]
    again = Session(path, "demo")
    assert again.model.objects[name]["voltage"] == "abc" and again.model.objects["l1"]["length"].startswith("2")
    assert again.check("meter")[0]["goto"]["property"] == "voltage"

def test_save_confirm(demo, tmp_path): # pylint: disable=unused-argument
    path = write(tmp_path / "m.glm", "// a comment\nmodule demo;\n")
    s = Session(path, "demo")
    assert "comments" in s.needs_confirm()
    s.confirmed = True
    s.save()
    assert s.needs_confirm() is None and "a comment" not in open(path, encoding="utf-8").read()
    path = write(tmp_path / "n.glm", '#set relax_naming_rules=1\nmodule demo;\nobject demo.line { name "a//b"; }\n')
    assert "macros" in Session(path, "demo").needs_confirm()
    path = write(tmp_path / "o.glm", 'module demo;\nobject demo.meter { name m; label "a//b"; }\n')
    assert Session(path, "demo").needs_confirm() is None

#
# HTTP routes
#
@pytest.fixture(name="client")
def fixture_client(demo, tmp_path): # pylint: disable=unused-argument
    app = create_app(str(tmp_path / "m.glm"), "demo", "tok")
    return app.test_client()

def call(client, path, data=None, token="tok"):
    headers = {"X-Arras-Token": token} if token else {}
    res = client.post(path, json=data, headers=headers) if data is not None else client.get(path, headers=headers)
    return res.status_code, res.get_json()

def test_routes_token(client):
    assert client.get("/").status_code == 403
    assert client.get("/?token=bad").status_code == 403
    page = client.get("/?token=tok")
    assert page.status_code == 200 and b"default.js" in page.data
    assert client.get("/static/default.js").status_code == 200
    assert client.get("/static/app.js").status_code == 404
    assert call(client, "/api/meta", token=None)[0] == 403
    assert call(client, "/api/meta", token="bad")[0] == 403
    assert client.post("/api/new", data="x", headers={"X-Arras-Token": "tok"}).status_code == 400

def test_routes(client, tmp_path):
    code, meta = call(client, "/api/meta")
    assert code == 200 and meta["module"] == "demo" and meta["file"] == "m.glm"
    assert [c["name"] for c in meta["classes"]] == ["meter", "line"] and meta["state"]["dirty"] is False
    code, r = call(client, "/api/new", {"class": "meter"})
    assert code == 200 and r["name"] == "meter_1" and r["state"]["dirty"]
    code, r = call(client, "/api/update", {"class": "meter", "name": "meter_1", "values": {"voltage": "x", "rating": "1"}})
    assert r["status"]["voltage"]["level"] == "invalid" and r["issues"][0]["goto"]["property"] == "voltage"
    code, r = call(client, "/api/objects?class=meter")
    assert r["objects"][0]["values"]["voltage"] == "x" and r["names"] == ["meter_1"]
    code, r = call(client, "/api/update", {"class": "nope", "name": "meter_1", "values": {}})
    assert code == 400 and "nope" in r["error"]
    code, r = call(client, "/api/check", {"class": "meter"})
    assert len(r["issues"]) == 1
    code, r = call(client, "/api/export", {"class": "meter", "properties": ["name", "voltage"]})
    assert r["text"] == "name,voltage\nmeter_1,x\n"
    code, r = call(client, "/api/import", {"class": "line", "format": "csv", "text": "name,length\nl1,3\n"})
    assert r["added"] == ["l1"]
    code, r = call(client, "/api/undo", {})
    assert r["done"] and r["state"]["can_redo"]
    code, r = call(client, "/api/redo", {})
    assert r["done"]
    code, r = call(client, "/api/delete", {"names": ["l1"]})
    assert r["deleted"] == ["l1"]
    code, r = call(client, "/api/save", {})
    assert code == 200 and r["saved"] and not r["state"]["dirty"]
    assert "object demo.meter" in (tmp_path / "m.glm").read_text(encoding="utf-8")
    code, state = call(client, "/api/state")
    assert state["name"] == "m.glm" and state["can_undo"]

def test_route_save_confirm(demo, tmp_path): # pylint: disable=unused-argument
    path = write(tmp_path / "m.glm", "// note\nmodule demo;\n")
    client = create_app(path, "demo", None).test_client()
    code, r = call(client, "/api/save", {})
    assert code == 409 and r["confirm"] and r["retry"] == {"force": True}
    code, r = call(client, "/api/save", {"force": True})
    assert code == 200 and r["saved"]

#
# The editor process
#
def test_process(fakemod, tmp_path): # pylint: disable=unused-argument
    """The page server starts the default editor of an installed module that
    has no editor (`fakemod`) as it starts any editor, and it serves its page"""
    path = write(tmp_path / "m.glm", "module fakemod;\nobject fakemod.thing { name t1; V 2; }\n")
    servers = EditorServers()
    try:
        started = servers.open(path, DefaultEditor("fakemod"))
        base = f"http://127.0.0.1:{started['port']}"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        req = urllib.request.Request(f"{base}/api/meta", headers={"X-Arras-Token": started["token"]})
        for _ in range(50):
            try:
                with opener.open(req, timeout=5) as res:
                    meta = json.load(res)
                break
            except OSError:
                time.sleep(0.1)
        assert [c["name"] for c in meta["classes"]] == ["thing"]
        req = urllib.request.Request(f"{base}/api/objects?class=thing", headers={"X-Arras-Token": started["token"]})
        with opener.open(req, timeout=5) as res:
            assert [o["name"] for o in json.load(res)["objects"]] == ["t1"]
        with opener.open(f"{base}/?token={started['token']}&embed=http%3A%2F%2Flocalhost%3A8070", timeout=5) as res:
            assert b"default.js" in res.read()
    finally:
        servers.stop_all()

def test_main_needs_token(capsys):
    assert arras.editor.default.main(["demo", "m.glm"]) == 2
    assert "--token" in capsys.readouterr().err

#
# A model that the default editor cannot edit: conversion to GLM
#
CASE14 = os.path.join(os.path.dirname(__file__), "..", "..", "..", "examples", "pypower", "case14.py")

@pytest.fixture(name="page")
def fixture_page(tmp_path):
    servers = EditorServers()
    app = arras.editor.server.create_app(str(tmp_path / "root"), servers=servers)
    app.config["EDITORS"] = lambda: {"assert": DefaultEditor("assert")}
    project = app.config["WORKSPACE"].create("wecc")
    yield app.test_client(), project
    servers.stop_all()

def page_call(client, path, data):
    res = client.post(path, json=data, headers={"X-Arras": "1"})
    return res.status_code, res.get_json()

def test_open_needs_glm(page):
    client, project = page
    project.write("models", "case.py", b"# not read\n")
    project.update(model="case.py", modules=["assert"], module="assert")
    code, r = page_call(client, "/api/editor/open", {"project": "wecc", "module": "assert"})
    assert code == 409 and r["convert"] == {"file": "case.py", "target": "case.glm", "exists": False}
    assert r["title"] == "assert (default editor)" and ".py file" in r["error"]
    project.write("models", "case.glm", b"")
    code, r = page_call(client, "/api/editor/open", {"project": "wecc", "module": "assert"})
    assert r["convert"]["exists"] is True

def test_convert_errors(page):
    client, project = page
    project.write("models", "case.py", b"this is not a case\n")
    project.write("models", "m.glm", b"")
    code, r = page_call(client, "/api/projects/wecc/models/convert", {"file": "m.glm"})
    assert code == 400 and "already" in r["error"]
    code, r = page_call(client, "/api/projects/wecc/models/convert", {"file": "none.py"})
    assert code == 400 and "not found" in r["error"]
    code, r = page_call(client, "/api/projects/wecc/models/convert", {"file": "case.py"})
    assert code == 400 and "case.py" in r["error"]
    assert not os.path.exists(project.resolve("models", "case.glm"))
    project.write("models", "case.glm", b"")
    code, r = page_call(client, "/api/projects/wecc/models/convert", {"file": "case.py"})
    assert code == 409 and r["exists"]

def test_convert_case(page):
    pytest.importorskip("pypower")
    client, project = page
    with open(CASE14, "rb") as fh:
        project.write("models", "case14.py", fh.read())
    project.update(model="case14.py", modules=["pypower", "assert"])
    code, r = page_call(client, "/api/projects/wecc/models/convert", {"file": "case14.py"})
    assert code == 200 and r["file"] == "case14.glm" and r["objects"] > 14
    assert r["project"]["model"] == "case14.glm" and os.path.exists(project.resolve("models", "case14.py"))
    assert "module pypower" in open(project.resolve("models", "case14.glm"), encoding="utf-8").read()
