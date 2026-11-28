"""Settings for every test of the repository

The tests use no network (decision 1.9), so `arras.model.Model` does not
install the distribution `arras-NAME` of a module that no installed package
provides (decision 6.17): `Model.module_installer` is `None` during each
test. The tests of `arras.model.install_module()` call it directly.
"""

import pytest

from arras.model import Model

@pytest.fixture(autouse=True)
def no_module_installs(monkeypatch):
    """Turn off module installs"""
    monkeypatch.setattr(Model, "module_installer", None)
