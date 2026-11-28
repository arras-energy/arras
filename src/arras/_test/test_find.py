"""Tests of arras._find, the find-language subset that the `assert` module
(`arras-assert`) and the `tape` module use for group expressions
(decisions 1.15, 8.6, 10.8)"""
# pylint: disable=missing-function-docstring,redefined-outer-name

import pytest

from arras.oclass import Class
from arras.model import Model
from arras.exceptions import ArrasException
from arras._find import find, FindError

@pytest.fixture
def model():
    Class.reset()
    base = Class("base", module="demo")
    base.publish("x", "double")
    Class("derived", module="demo").set_parent(base)
    m = Model()
    m.load_module("demo")
    m.read_glm("""
class other { double x; }
object base { name p; groupid special; object derived { x 2; rank 5; }; }
object base { name q; }
object other { name r; }
""")
    yield m
    Class.reset()

@pytest.mark.parametrize("spec,names", [
    ("class=base", ["p", "q"]),
    ("class!=base", ["derived:1", "r"]),
    ("isa=base", ["p", "derived:1", "q"]),
    ("module=demo", ["p", "derived:1", "q"]),
    ("groupid=special", ["p"]),
    ("name!=q; class=base", ["p"]),
    ("parent=p", ["derived:1"]),
    ("parent=root", ["p", "q", "r"]),
    ("rank>=5", ["derived:1"]),
    ("rank<5 AND class=base", ["p", "q"]),
    ("id>0 and id<=2", ["derived:1", "q"]),
    ("name='r'", ["r"]),
    ("name=nobody", []),
])
def test_find(model, spec, names):
    assert find(model, spec) == names

@pytest.mark.parametrize("spec,message", [
    ("class=nosuch", "class 'nosuch' not found"),
    ("module=nosuch", "module 'nosuch' not found"),
    ("parent=nosuch", "parent 'nosuch' not found"),
    ("flags=1", "find expression refers to unknown or unsupported property 'flags'"),
    ("name~x", "find operator 'LIKE' is not supported"),
    ("!!", "find expression syntax error at '!!'"),
    ("id=-1", "id -1 is invalid"),
    ("", "find expression '' is not valid"),
    ("   ", "find expression '   ' is not valid"),
])
def test_find_errors(model, spec, message):
    with pytest.raises(FindError, match=message):
        find(model, spec)
    assert issubclass(FindError, ArrasException)
