"""Tests of URL access (decisions 1.20, 2.16, 6.19, 6.20): `arras.urls`,
`arras.folders.findfile()` with URLs, models, includes, and modules read
from URLs, and `arras --run URL`. The files are served by the `web`
fixture (`conftest.py`) on 127.0.0.1, so no network is used, and `pip` is
replaced by a stand-in for `subprocess.run`."""
# pylint: disable=missing-function-docstring,protected-access,line-too-long,consider-using-with

import os
import sys
import json
import types
import doctest
import logging

import pytest

import arras.urls
import arras.model
import arras.folders
import arras.main
from arras import exitcodes
from arras.oclass import Class
from arras.model import Model, ModelError, install_module, module_requirement
from arras.runner import Runner
from arras.urls import UrlError

@pytest.fixture(autouse=True)
def clean(monkeypatch):
    """Empty class registry and install results"""
    Class.reset()
    monkeypatch.setattr(arras.model, "_installs", {})
    monkeypatch.delenv("ARRAS_MODULE_INSTALL", raising=False)
    monkeypatch.delenv("ARRAS_URL_MAXSIZE", raising=False)
    monkeypatch.delenv("ARRAS_URL_TIMEOUT", raising=False)
    yield
    Class.reset()

CLOCK = 'clock { starttime "2020-01-01 00:00:00 UTC"; stoptime "2020-01-01 00:30:00 UTC"; }\n'

#
# arras.urls
#
def test_doctest():
    result = doctest.testmod(arras.urls)
    assert result.failed == 0 and result.attempted > 0

@pytest.mark.parametrize("text,expected", [
    ("https://example.com/a.glm", True),
    ("HTTP://example.com", True),
    ("http:///nohost", False),
    ("file:///tmp/a.glm", False),
    ("ftp://example.com/a.glm", False),
    ("example.com/a.glm", False),
    ("a.glm", False),
    ("", False),
    (None, False),
    (3, False),
])
def test_is_url(text, expected):
    assert arras.urls.is_url(text) is expected

def test_raw():
    assert arras.urls.raw("https://github.com/o/r/raw/v1/data/x.csv") == "https://raw.githubusercontent.com/o/r/v1/data/x.csv"
    assert arras.urls.raw("https://example.com/o/r/blob/main/x") == "https://example.com/o/r/blob/main/x"

def test_names():
    assert arras.urls.basename("https://example.com/") == ""
    assert arras.urls.basename("https://example.com/", "index") == "index"
    assert arras.urls.extension("https://example.com/m.GLM#top") == ".glm"
    assert arras.urls.extension("https://example.com/p.tgz") == ".tgz"
    assert arras.urls.extension("https://example.com/data") == ""

@pytest.mark.parametrize("url,expected", [
    ("https://github.com/o/r", ("https://github.com/o/r/archive/HEAD.zip", "", "r")),
    ("https://github.com/o/r.git", ("https://github.com/o/r/archive/HEAD.zip", "", "r")),
    ("https://github.com/o/r/", ("https://github.com/o/r/archive/HEAD.zip", "", "r")),
    ("https://github.com/o/r/tree/dev", ("https://github.com/o/r/archive/dev.zip", "", "r")),
    ("https://github.com/o/r/tree/dev/a/b/", ("https://github.com/o/r/archive/dev.zip", "a/b", "b")),
    ("https://github.com/o/r/blob/dev/a.glm", None),
    ("https://github.com/o/r/issues", None),
    ("https://github.com/o", None),
    ("https://gitlab.com/o/r", None),
])
def test_github_archive(url, expected):
    assert arras.urls.github_archive(url) == expected

def test_fetch(web):
    url = web.write("data/a.txt", "hello\n")
    assert arras.urls.fetch(url) == b"hello\n"
    assert arras.urls.fetch_text(url) == "hello\n"

def test_fetch_errors(web, monkeypatch):
    with pytest.raises(UrlError, match="HTTP 404"):
        arras.urls.fetch(web.url("missing.txt"))
    with pytest.raises(UrlError, match="'a.txt' is not an http or https URL"):
        arras.urls.fetch("a.txt")
    with pytest.raises(UrlError, match="cannot download 'http://127.0.0.1:1/x'"):
        arras.urls.fetch("http://127.0.0.1:1/x")
    url = web.write("big.bin", b"x" * 1000)
    with pytest.raises(UrlError, match="1000 bytes is more than the limit of 999 bytes"):
        arras.urls.fetch(url, limit=999)
    monkeypatch.setenv("ARRAS_URL_MAXSIZE", "100")
    assert arras.urls.maxsize() == 100
    with pytest.raises(UrlError, match="limit of 100 bytes"):
        arras.urls.fetch(url)
    with pytest.raises(UrlError, match="is not UTF-8 text"):
        arras.urls.fetch_text(web.write("bin.dat", b"\xff\xfe"))
    monkeypatch.setenv(arras.urls.URL_ACCESS, "off")
    assert arras.urls.enabled() is False
    with pytest.raises(UrlError, match="URL access is turned off"):
        arras.urls.fetch(web.write("a.txt", "a"))

def test_settings(monkeypatch):
    assert arras.urls.timeout() == arras.urls.URL_TIMEOUT
    monkeypatch.setenv("ARRAS_URL_TIMEOUT", "5")
    assert arras.urls.timeout() == 5
    monkeypatch.setenv("ARRAS_URL_TIMEOUT", "fast")
    assert arras.urls.timeout() == arras.urls.URL_TIMEOUT
    monkeypatch.setenv("ARRAS_URL_MAXSIZE", "-1")
    assert arras.urls.maxsize() == arras.urls.URL_MAXSIZE

def test_download(web, tmp_path):
    url = web.write("w.csv", "1,2\n")
    path = str(tmp_path / "out" / "w.csv")
    assert arras.urls.download(url, path) == path
    assert open(path, encoding="utf-8").read() == "1,2\n"
    with pytest.raises(UrlError, match="already exists"):
        arras.urls.download(url, path)
    web.write("w.csv", "3,4\n")
    arras.urls.download(url, path, overwrite=True)
    assert open(path, encoding="utf-8").read() == "3,4\n"
    with pytest.raises(UrlError, match="HTTP 404"):
        arras.urls.download(web.url("none.csv"), path, overwrite=True)
    assert open(path, encoding="utf-8").read() == "3,4\n" # unchanged
    assert sorted(os.listdir(tmp_path / "out")) == ["w.csv"] # no partial file

def test_localfile(web, tmp_path):
    url = web.write("weather/site.tmy3", "tmy\n")
    path = arras.urls.localfile(url)
    assert path.startswith(str(tmp_path / "user" / "tmp" / "url"))
    assert os.path.basename(path) == "site.tmy3"
    assert arras.urls.localfile(url) == path
    assert web.requests == ["/weather/site.tmy3"] # downloaded once
    web.write("weather/site.tmy3", "new\n")
    assert arras.urls.localfile(url, refresh=True) == path
    assert open(path, encoding="utf-8").read() == "new\n"
    assert os.path.basename(arras.urls.localfile(url, "mod.py")) == "mod.py"
    assert os.path.basename(arras.urls.localfile(web.url())) == "index" # a folder listing
    with pytest.raises(UrlError, match="is not a file name"):
        arras.urls.localfile(url, "../x")
    arras.urls.clear()
    assert not os.path.exists(tmp_path / "user" / "tmp" / "url")

def test_findfile(web, caplog):
    url = web.write("data/load.player", "2020-01-01 00:00:00,1\n")
    path = arras.folders.findfile(url)
    assert open(path, encoding="utf-8").read() == "2020-01-01 00:00:00,1\n"
    with caplog.at_level(logging.WARNING):
        assert arras.folders.findfile(web.url("data/none.player")) is None
    assert "HTTP 404" in caplog.text

#
# Models from URLs (decision 6.19)
#
MODEL = CLOCK + "class meter { double power[kW]; }\nobject meter { name m1; power 1.5; }\n"

def test_read_glm(web):
    url = web.write("models/m.glm", MODEL)
    assert Model(url).get_property("m1", "power") == "1.5"
    for method in ("read", "read_glm"):
        Class.reset()
        model = Model()
        getattr(model, method)(url)
        assert model.find("m1") == ["m1"]

def test_read_json(web):
    data = Model()
    data.read_glm(MODEL)
    url = web.write("models/m.json", data.write_json())
    Class.reset()
    model = Model()
    model.read(url)
    assert model.get_property("m1", "power") == "1.5"
    Class.reset()
    Model().read_json(url)
    with pytest.raises(ModelError, match="unable to read JSON.*HTTP 404"):
        Model().read_json(web.url("none.json"))

def test_read_errors(web):
    # .txt: no converter claims it (.csv is now the OpenSTEF format of converters.arras)
    with pytest.raises(ModelError, match="file type '.txt' is not supported"):
        Model().read(web.write("x.txt", "a"))
    with pytest.raises(ModelError, match=r"m\.glm: unable to download .*HTTP 404"):
        Model().read_glm(web.url("m.glm"))

def test_include_relative(web, tmp_path, monkeypatch):
    web.write("lib/classes.glm", 'class meter { double power[kW]; }\n#include "deep/objects.glm"\n')
    web.write("lib/deep/objects.glm", "object meter { name m1; power 2; }\n")
    url = web.write("models/m.glm", CLOCK + '#include "../lib/classes.glm"\n')
    monkeypatch.chdir(tmp_path)
    model = Model(url)
    assert model.get_property("m1", "power") == "2"
    assert web.requests == ["/models/m.glm", "/lib/classes.glm", "/lib/deep/objects.glm"]

def test_include_local_fallback(web, tmp_path, monkeypatch):
    (tmp_path / "local.glm").write_text("class meter { double power[kW]; }\n")
    url = web.write("m.glm", CLOCK + '#include "local.glm"\n#include <local.glm>\n')
    monkeypatch.chdir(tmp_path)
    assert "meter" in Model(url).classes
    assert web.requests == ["/m.glm", "/local.glm"] # <NAME> is not looked for at the URL
    url = web.write("n.glm", '#include "missing.glm"\n')
    with pytest.raises(ModelError, match=r"n\.glm\(1\): #include file 'missing.glm' is not found \(.*HTTP 404"):
        Model(url)

def test_include_url(web, tmp_path, monkeypatch):
    inc = web.write("inc/c.glm", "class meter { double power[kW]; }\n")
    monkeypatch.chdir(tmp_path)
    for macro in (f'#include "{inc}"', f"#include [{inc}]", f"#include {inc} // the classes"):
        Class.reset()
        model = Model()
        model.read_glm(f"{macro}\nobject meter {{ name m1; power 3; }}\n")
        assert model.get_property("m1", "power") == "3"

def test_macro_comments(web, tmp_path, monkeypatch, caplog):
    url = web.write("files/w.bin", b"\x00\x01\xff")
    monkeypatch.chdir(tmp_path)
    with caplog.at_level(logging.INFO):
        Model().read_glm(f"#wget {url}\n#curl {url} copy.bin // saved\n#print a//b // not printed\n")
    assert (tmp_path / "w.bin").read_bytes() == b"\x00\x01\xff"
    assert (tmp_path / "copy.bin").read_bytes() == b"\x00\x01\xff"
    assert "a//b" in caplog.text and "not printed" not in caplog.text
    with pytest.raises(ModelError, match="unable to save URL .*HTTP 404"):
        Model().read_glm(f"#wget {web.url('none.bin')}\n")

#
# Modules from URLs (decision 6.20)
#
PYMOD = "def on_sync(t):\n    return t + 600\n"

def test_module_python_url(web, tmp_path, monkeypatch):
    url = web.write("mods/anything.py", PYMOD)
    monkeypatch.chdir(tmp_path)
    model = Model()
    model.read_glm(CLOCK + f'module pymod_url @ "{url}";\n')
    info = model.modules["pymod_url"]
    assert info["url"] == url and os.path.basename(info["file"]) == "pymod_url.py"
    runner = Runner("-v", model=model)
    assert runner.returncode == exitcodes.SUCCESS, runner.stderr
    assert runner.steps == 4
    assert "VERBOSE [INIT]: python module 'pymod_url' loaded ok" in runner.stderr
    assert f'module pymod_url @ "{url}";' in model.write_glm()
    assert model.to_json()["modules"]["pymod_url"]["url"] == url

def test_module_python_url_missing(web):
    with pytest.raises(ModelError, match=r"\(text\)\(1\): module 'nomod': cannot download .*HTTP 404"):
        Model().read_glm(f'module nomod @ "{web.url("nomod.py")}";\n')

def test_module_installer_url(monkeypatch):
    calls = []
    def installer(name, url=None):
        calls.append((name, url))
        return False
    monkeypatch.setattr(Model, "module_installer", installer)
    model = Model()
    url = "https://github.com/example/arras-demo"
    model.read_glm(f'module demo @ "{url}" {{ gain 2; }}\nmodule other;\n')
    assert calls == [("demo", url), ("other", None)]
    assert model.modules["demo"]["url"] == url and "file" not in model.modules["demo"]
    text = model.write_glm()
    assert f'module demo @ "{url}" {{\n\tgain "2";\n}}\n' in text and "module other;\n" in text
    data = model.to_json()
    assert data["modules"]["demo"] == {"major": "0", "minor": "0", "url": url} and "url" not in data["modules"]["other"]
    calls.clear()
    again = Model()
    again.read_json(json.dumps(data))
    assert ("demo", url) in calls and again.modules["demo"]["url"] == url
    calls.clear()
    Class("thing", module="known")
    Model().load_module("known", url=url) # classes are registered: no install
    assert not calls

@pytest.mark.parametrize("glm,message", [
    ("module demo @ https://example.com/demo.py;", "module demo: expected a URL in double quotes after '@'"),
    ('module demo @ "demo.py";', "module demo: expected a URL in double quotes after '@'"),
    ('module demo @ "https://example.com/demo.py;', "missing '\"' to close string"),
])
def test_module_url_syntax(glm, message):
    with pytest.raises(ModelError, match=message):
        Model().read_glm(glm + "\n")
    with pytest.raises(ModelError, match="is not an http, https, or git"):
        Model().load_module("demo", url="ftp://example.com/demo")

@pytest.mark.parametrize("url,requirement", [
    ("git+https://example.com/demo.git@v1", "git+https://example.com/demo.git@v1"),
    ("https://github.com/o/arras-demo", "git+https://github.com/o/arras-demo"),
    ("https://github.com/o/mods/tree/v2/demo", "git+https://github.com/o/mods@v2#subdirectory=demo"),
    ("https://example.com/arras_demo-1.0.tar.gz", "https://example.com/arras_demo-1.0.tar.gz"),
    ("https://example.com/arras_demo.zip", "https://example.com/arras_demo.zip"),
    ("https://example.com/git/demo.git", "git+https://example.com/git/demo.git"),
])
def test_module_requirement(url, requirement):
    assert module_requirement("demo", url) == f"arras-demo @ {requirement}"

def test_module_requirement_errors():
    with pytest.raises(ModelError, match="is not a git\\+http or git\\+https URL"):
        module_requirement("demo", "git+ssh://host/demo")
    with pytest.raises(ModelError, match="is not an http, https, or git\\+ URL"):
        module_requirement("demo", "demo")

def test_install_module_url(monkeypatch):
    calls = []
    def run(args, **_):
        calls.append(args)
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")
    monkeypatch.setattr(arras.model.subprocess, "run", run)
    url = "https://github.com/o/arras-demo/tree/dev"
    assert install_module("demo", url) is True
    assert calls == [[sys.executable, "-m", "pip", "install", "--quiet", "--no-deps", "arras-demo @ git+https://github.com/o/arras-demo@dev"]]
    assert install_module("demo", url) is True and len(calls) == 1 # once per process
    monkeypatch.setenv(arras.urls.URL_ACCESS, "0")
    with pytest.raises(ModelError, match="URL access is turned off"):
        install_module("other", url)
    monkeypatch.setenv("ARRAS_MODULE_INSTALL", "0")
    assert install_module("third", url) is False

def test_install_module_url_fails(monkeypatch):
    monkeypatch.setattr(arras.model.subprocess, "run",
        lambda args, **kwargs: types.SimpleNamespace(returncode=1, stdout="", stderr="ERROR: no such repository"))
    with pytest.raises(ModelError, match="cannot install arras-demo from https://example.com/x.zip: ERROR: no such repository"):
        install_module("demo", "https://example.com/x.zip")
    with pytest.raises(ModelError, match="no such repository"):
        install_module("demo", "https://example.com/x.zip") # the first error again

#
# arras --run URL (decision 2.16)
#
def test_run_arguments():
    url = "https://example.com/models/m.glm?raw=1"
    assert arras.main.run_arguments(["-v", url]) == (["-v", url], None)
    with pytest.raises(arras.main.RunError, match="is not the URL of a .glm or .json model"):
        arras.main.run_arguments(["https://example.com/project.zip"])

def test_run_url(web, capsys):
    url = web.write("m.glm", CLOCK + "class meter { double power[kW]; }\nobject meter { name m1; }\n")
    assert arras.main.main(["--run", "-v", url]) == exitcodes.SUCCESS
    assert f"model file '{url}' loaded ok" in capsys.readouterr().err
    assert arras.main.main(["--run", web.url("none.glm")]) == exitcodes.LDERR
    assert "HTTP 404" in capsys.readouterr().err
