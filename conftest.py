"""Settings for every test of the repository

The tests use no network (decision 1.9), so `arras.model.Model` does not
install the distribution `arras-NAME` of a module that no installed package
provides (decision 6.17): `Model.module_installer` is `None` during each
test. The tests of `arras.model.install_module()` call it directly.

The `fakemod` fixture provides a module distribution for the tests of the
model editor's helper processes (`arras.editor.module_info()`, ...).
"""

import os

import pytest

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
