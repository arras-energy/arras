"""Settings for every test of the repository

The tests use no network (decision 1.9), so `arras.model.Model` does not
install the distribution `arras-NAME` of a module that no installed package
provides (decision 6.17): `Model.module_installer` is `None` during each
test. The tests of `arras.model.install_module()` call it directly.

The `fakemod` fixture provides a module distribution for the tests of the
model editor's helper processes (`arras.editor.module_info()`, ...).

The `web` fixture serves a folder over HTTP on `127.0.0.1`, so that the
tests of URL access (`arras.urls`) download files without the network.
"""

import os
import threading
import http.server
import functools

import pytest

import arras.urls
from arras.model import Model

@pytest.fixture(autouse=True)
def no_module_installs(monkeypatch):
    """Turn off module installs"""
    monkeypatch.setattr(Model, "module_installer", None)

FAKE_MODULE = """
def load(model):
    model.load_classes({"application": "gridlabd", "classes": {"fakemod.thing": {
        "V": {"type": "double", "unit": "V", "access": "PUBLIC"},
        "peer": {"type": "object", "access": "PUBLIC"}}}})
    if not model.globals.isdefined("fakemod::gain"):
        model.globals.create("fakemod::gain", "+1 V", ptype="double", unit="V", description="gain")
        model.globals.create("fakemod::mode", "A", ptype="enumeration", keywords={"A": 0, "B": 1})
        model.globals.create("fakemod::status", "0", ptype="int32", access="PROTECTED")
"""

@pytest.fixture(name="fakemod")
def fixture_fakemod(tmp_path, monkeypatch):
    """A module distribution `fakemod` (classes `thing`, globals `gain`, `mode`, `status`)
    that the helper processes of `module_info()`, `set_globals()`, and `remove_module()` find"""
    site = tmp_path / "site"
    (site / "arras_fakemod").mkdir(parents=True)
    (site / "arras_fakemod" / "__init__.py").write_text(FAKE_MODULE, encoding="utf-8")
    info = site / "arras_fakemod-0.0.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Metadata-Version: 2.1\nName: arras-fakemod\nVersion: 0.0.0\n", encoding="utf-8")
    (info / "entry_points.txt").write_text("[arras.modules]\nfakemod = arras_fakemod:load\n", encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join([str(site)] + [x for x in os.environ.get("PYTHONPATH", "").split(os.pathsep) if x]))
    return site

class Web:
    """A local HTTP server for the URL tests"""

    def __init__(self, root, port):
        self.root = root
        """Folder served"""
        self.port = port
        """Port of the server on 127.0.0.1"""
        self.requests = []
        """Paths requested, in order"""

    def url(self, path=""):
        """URL of `path` in the served folder"""
        return f"http://127.0.0.1:{self.port}/{path}"

    def write(self, path, data):
        """Write a file in the served folder; returns its URL"""
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, str):
            target.write_text(data, encoding="utf-8")
        else:
            target.write_bytes(data)
        return self.url(path)

@pytest.fixture(name="web")
def fixture_web(tmp_path, monkeypatch):
    """Serve `tmp_path/web` over HTTP on 127.0.0.1 (no proxy), with the user
    folder in `tmp_path/user` and no URL copies from other tests"""
    root = tmp_path / "web"
    root.mkdir()
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    monkeypatch.setenv("ARRAS_USERDIR", str(tmp_path / "user"))
    monkeypatch.delenv(arras.urls.URL_ACCESS, raising=False)
    arras.urls._copies.clear() # pylint: disable=protected-access
    web = None
    class Handler(http.server.SimpleHTTPRequestHandler):
        """Quiet handler that records the requested paths"""
        def log_message(self, format, *args): # pylint: disable=redefined-builtin
            pass
        def do_GET(self):
            web.requests.append(self.path)
            super().do_GET()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(root)))
    web = Web(root, server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    yield web
    server.shutdown()
    server.server_close()
    arras.urls._copies.clear() # pylint: disable=protected-access
