"""Tests of the module installs of arras.model (decisions 1.14, 6.17):
`install_module()` and how `Model.load_module()` calls
`Model.module_installer`. `git` and `pip` are replaced by a stand-in for
`subprocess.run`, so nothing is installed and no network is used."""
# pylint: disable=missing-function-docstring,protected-access

import sys
import types
import logging

import pytest

import arras.model
from arras.oclass import Class
from arras.model import Model, ModelError, install_module

@pytest.fixture(autouse=True)
def clean(monkeypatch):
    """Empty class registry and install results; no install settings from
    the environment"""
    Class.reset()
    monkeypatch.setattr(arras.model, "_installs", {})
    monkeypatch.delenv("ARRAS_MODULE_INSTALL", raising=False)
    monkeypatch.delenv("ARRAS_MODULE_REPOSITORY", raising=False)
    yield
    Class.reset()

class Commands:
    """Stand-in for `subprocess.run` that records the commands and answers
    `git ls-remote` with `found` and `pip install` with `installed`"""

    def __init__(self, found:bool|Exception=True, installed:bool|Exception=True, stderr:str=""):
        self.found = found
        self.installed = installed
        self.stderr = stderr
        self.calls = []

    def __call__(self, args, **kwargs):
        self.calls.append((args, kwargs))
        answer = self.found if args[0] == "git" else self.installed
        if isinstance(answer, Exception):
            raise answer
        return types.SimpleNamespace(returncode=0 if answer else 2, stdout="",
            stderr="" if answer else self.stderr)

@pytest.fixture
def commands(monkeypatch):
    def use(**kwargs):
        stand_in = Commands(**kwargs)
        monkeypatch.setattr(arras.model.subprocess, "run", stand_in)
        return stand_in
    return use

def test_install(commands, caplog):
    run = commands()
    with caplog.at_level(logging.WARNING):
        assert install_module("demo") is True
    url = "https://github.com/arras-energy/arras-demo"
    assert [args for args, _ in run.calls] == [
        ["git", "ls-remote", "--exit-code", url, "HEAD"],
        [sys.executable, "-m", "pip", "install", "--quiet", "--no-deps", f"arras-demo @ git+{url}"],
    ]
    assert all(kwargs["env"]["GIT_TERMINAL_PROMPT"] == "0" for _, kwargs in run.calls)
    assert run.calls[0][1]["timeout"] == arras.model.MODULE_SEARCH_TIMEOUT
    assert run.calls[1][1]["timeout"] == arras.model.MODULE_INSTALL_TIMEOUT
    assert f"module 'demo' is not installed; installing arras-demo from {url}" in caplog.text
    assert install_module("demo") is True and len(run.calls) == 2 # looked for once

def test_repository_setting(commands, monkeypatch):
    monkeypatch.setenv("ARRAS_MODULE_REPOSITORY", "https://example.org/mods/{name}.git")
    run = commands()
    assert install_module("demo") is True
    assert run.calls[0][0][3] == "https://example.org/mods/demo.git"
    assert run.calls[1][0][-1] == "arras-demo @ git+https://example.org/mods/demo.git"

def test_not_found(commands):
    run = commands(found=False)
    assert install_module("nothere") is False
    assert install_module("nothere") is False
    assert len(run.calls) == 1

@pytest.mark.parametrize("error", [FileNotFoundError("git"), arras.model.subprocess.TimeoutExpired("git", 60)])
def test_no_search(commands, error):
    run = commands(found=error)
    assert install_module("demo") is False and len(run.calls) == 1

@pytest.mark.parametrize("value", ["0", "no", "False", " off "])
def test_turned_off(commands, monkeypatch, value):
    monkeypatch.setenv("ARRAS_MODULE_INSTALL", value)
    run = commands()
    assert install_module("demo") is False and not run.calls

@pytest.mark.parametrize("name", ["", "9lives", "a-b", "a b", "../x", "x;rm"])
def test_name_not_valid(commands, name):
    run = commands()
    assert install_module(name) is False and not run.calls

def test_pip_fails(commands):
    run = commands(installed=False, stderr="Collecting x\nERROR: no matching distribution\n")
    message = "module 'demo': cannot install arras-demo from https://github.com/arras-energy/arras-demo: ERROR: no matching distribution"
    with pytest.raises(ModelError, match=message):
        install_module("demo")
    with pytest.raises(ModelError, match=message):
        install_module("demo")
    assert len(run.calls) == 2
    commands(installed=False)
    arras.model._installs.clear()
    with pytest.raises(ModelError, match="demo: pip failed$"):
        install_module("demo")

def test_pip_not_run(commands):
    commands(installed=arras.model.subprocess.TimeoutExpired("pip", 600))
    with pytest.raises(ModelError, match="cannot install arras-demo .*: TimeoutExpired:"):
        install_module("demo")

@pytest.fixture
def installed(monkeypatch):
    """Stand-in installed metadata: `requires` maps a distribution to its
    requirements once `pip` has installed it; `present` lists
    distributions installed before"""
    state = {"requires": {}, "present": set(), "done": set()}
    def requires(name):
        if name not in state["done"]:
            raise arras.model.importlib.metadata.PackageNotFoundError(name)
        return state["requires"].get(name)
    def distribution(name):
        if name not in state["present"] | state["done"]:
            raise arras.model.importlib.metadata.PackageNotFoundError(name)
        return name
    monkeypatch.setattr(arras.model.importlib.metadata, "requires", requires)
    monkeypatch.setattr(arras.model.importlib.metadata, "distribution", distribution)
    return state

def pip_stand_in(installed, calls, fails=None):
    """Stand-in for `subprocess.run`: `git` finds the repository, and
    `pip install --no-deps REQ` marks the distribution of REQ installed;
    `pip` fails for the requirement `fails`"""
    def run(args, **_):
        calls.append(args)
        if args[0] != "git" and args[5] == "--no-deps":
            installed["done"].add(arras.model._requirement_name(args[6]))
        failed = fails is not None and fails in args
        return types.SimpleNamespace(returncode=1 if failed else 0, stdout="",
            stderr=f"ERROR: no {fails}\n" if failed else "")
    return run

def test_install_dependencies(monkeypatch, installed):
    calls = []
    monkeypatch.setattr(arras.model.subprocess, "run", pip_stand_in(installed, calls))
    installed["present"] = {"arras-tape"}
    installed["requires"] = {
        "arras-demo": ["arras @ git+https://github.com/arras-energy/arras",
            "arras-other @ git+https://github.com/arras-energy/arras-other",
            "arras-tape @ git+https://github.com/arras-energy/arras-tape",
            "numpy", "pytest; extra == 'test'", "tzdata; sys_platform == 'win32'"],
        "arras-other": ["arras @ git+https://github.com/arras-energy/arras", "scipy>=1.13",
            "arras-demo @ git+https://github.com/arras-energy/arras-demo"],
    }
    assert install_module("demo") is True
    pip = [sys.executable, "-m", "pip", "install", "--quiet"]
    assert calls[1:] == [
        pip + ["--no-deps", "arras-demo @ git+https://github.com/arras-energy/arras-demo"],
        pip + ["--no-deps", "arras-other @ git+https://github.com/arras-energy/arras-other"],
        pip + ["scipy>=1.13"],
        pip + ["numpy", "tzdata; sys_platform == 'win32'"],
    ] # arras is kept, the installed arras-tape is kept, the extra is skipped, no cycle

def test_install_dependency_fails(monkeypatch, installed):
    calls = []
    monkeypatch.setattr(arras.model.subprocess, "run", pip_stand_in(installed, calls, fails="numpy"))
    installed["requires"] = {"arras-demo": ["numpy"]}
    with pytest.raises(ModelError, match="cannot install arras-demo .*: ERROR: no numpy$"):
        install_module("demo")
    assert len(calls) == 3

@pytest.mark.parametrize("requirement,name", [("arras-Demo @ git+https://x", "arras-demo"),
    ("Py_Power.x>=1", "py-power-x"), ("numpy; python_version>'3'", "numpy"), ("", ""), ("@x", "")])
def test_requirement_name(requirement, name):
    assert arras.model._requirement_name(requirement) == name

def test_default_installer(monkeypatch):
    assert Model.module_installer is None # turned off for the tests by conftest.py
    monkeypatch.undo()
    assert Model.module_installer is install_module

def demo_module(model):
    """Entry point of a stand-in module package"""
    if Class.find("gadget", module="demo") is None:
        Class("gadget", module="demo").publish("size", "double")
    if not model.globals.isdefined("demo::level"):
        model.globals.create("demo::level", "1", ptype="int32")

@pytest.fixture
def installer(monkeypatch):
    """`Model.module_installer` stand-in: the `demo` entry point appears
    once it is called with `demo` (when `provides` is true)"""
    state = {"calls": [], "installed": False, "provides": True, "result": True}
    def install(name):
        state["calls"].append(name)
        state["installed"] = state["result"]
        return state["result"]
    def entry_point(name):
        return demo_module if name == "demo" and state["installed"] and state["provides"] else None
    monkeypatch.setattr(Model, "module_installer", install)
    monkeypatch.setattr(arras.model, "module_entry_point", entry_point)
    return state

def test_load_installs(installer):
    m = Model()
    m.read_glm("module demo;\nobject gadget { name g; size 2; }\n")
    assert installer["calls"] == ["demo"]
    assert [oclass.name for oclass in m.classes.values()] == ["gadget"]
    assert m.get_property("g", "size") == "2" and m.globals.get("demo::level") == "1"
    m.load_module("demo")
    assert installer["calls"] == ["demo"] # the entry point is found now

def test_load_installed_without_entry_point(installer):
    installer["provides"] = False
    with pytest.raises(ModelError, match="module 'demo': the distribution installed for it has no 'arras.modules' entry point named 'demo'"):
        Model().load_module("demo")

def test_load_not_installed(installer):
    installer["result"] = False
    saved = Model.module_loader
    try:
        Model.module_loader = lambda name: {"application": "gridlabd", "classes": {"gadget": {"module": "demo", "size": {"type": "double"}}}}
        m = Model()
        m.load_module("demo")
    finally:
        Model.module_loader = saved
    assert installer["calls"] == ["demo"]
    assert Class.find("gadget", module="demo").find_property("size").ptype == "double"

def test_load_registered_classes(installer):
    Class("gadget", module="demo")
    Model().load_module("demo")
    assert not installer["calls"] # classes registered: nothing to install

def test_load_installer_off(installer, monkeypatch):
    monkeypatch.setattr(Model, "module_installer", None)
    Model().load_module("demo")
    assert not installer["calls"] and Class.find("gadget", module="demo") is None
