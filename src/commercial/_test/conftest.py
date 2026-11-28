"""Fixtures for the `commercial` module tests (helpers are in
`commercial_helpers.py`)"""

import pytest

from arras.oclass import Class
from arras.module import Module

collect_ignore = ["data"]
"""The data folder holds the autotests and a script, not tests"""

@pytest.fixture(autouse=True)
def reset(tmp_path, monkeypatch):
    """Start each test in an empty folder with empty class and module
    registries"""
    monkeypatch.chdir(tmp_path)
    Class.reset()
    Module.reset()
    yield
    Class.reset()
    Module.reset()
