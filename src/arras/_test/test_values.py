"""Tests of arras._values, the property value helpers that the module
packages share (decision 1.18): property values read as numbers in their
own units and written as text that reads back exactly, the conversions of
property text, and C arithmetic on doubles"""
# pylint: disable=missing-function-docstring,redefined-outer-name

import math

import pytest

from arras import _values
from arras.oclass import Class
from arras.model import Model

@pytest.fixture
def model():
    Class.reset()
    m = Model()
    m.read_glm("""
class thing {
    double power[kW];
    double plain;
    complex z[VA];
    complex w;
    enumeration {OFF=0, ON=1, STANDBY=2} status;
    set {A=1, B=2, C=4} phases;
    int32 count;
    bool ok;
    char32 label;
}
object thing { name t; power 1.5; z 3+4j; w 1+90d; status ON; phases A|C; count 7; ok TRUE; label "hello"; }
""")
    yield m
    Class.reset()

#
# C arithmetic
#
def test_fdiv():
    assert _values.fdiv(1, 2) == 0.5
    assert _values.fdiv(1, 0) == math.inf and _values.fdiv(-1, 0) == -math.inf
    assert _values.fdiv(1, -0.0) == -math.inf
    assert math.isnan(_values.fdiv(0, 0)) and math.isnan(_values.fdiv(math.nan, 0))

def test_csqrt():
    assert _values.csqrt(4) == 2 and math.isnan(_values.csqrt(-1))

#
# Text conversions
#
@pytest.mark.parametrize("text, unit, value", [
    ("1500 kW", "MW", 1.5), ("1.5", "MW", 1.5), ("2 MW", "MW", 2.0), ("-1e3", None, -1000.0),
    ("", None, 0.0), (None, None, 0.0), ("x", None, 0.0), (7, None, 7.0),
])
def test_text_to_double(text, unit, value):
    assert _values.text_to_double(text, unit) == pytest.approx(value)

@pytest.mark.parametrize("text, unit, value", [
    ("1+2j", None, complex(1, 2)), ("(1+2j)", None, complex(1, 2)), ("5", None, complex(5, 0)),
    ("2+90d", None, complex(0, 2)), ("1+0r", None, complex(1, 0)), ("1-1i", None, complex(1, -1)),
    ("1+1j kVA", "MVA", complex(0.001, 0.001)), ("1+1j VA", "VA", complex(1, 1)),
    ("", None, 0j), (None, None, 0j), ("x", None, 0j),
])
def test_text_to_complex(text, unit, value):
    assert _values.text_to_complex(text, unit) == pytest.approx(value)

def test_fmt():
    assert _values.fmt(0.1) == "0.1" and _values.fmt(1) == "1.0" and _values.fmt(-0.0) == "0.0"
    assert _values.fmt(float("nan")) == "nan"
    assert _values.fmt(float("inf")) == "inf" and _values.fmt(float("-inf")) == "-inf"
    assert float(_values.fmt(1/3)) == 1/3

def test_fmt_complex():
    assert _values.fmt_complex(complex(1, 2)) == "1.0+2.0j"
    assert _values.fmt_complex(complex(1, -1), "i") == "1.0-1.0i"
    assert _values.fmt_complex(complex(0, 2), "d") == "2.0+90.0d"
    assert _values.fmt_complex(complex(0, -1), "r") == f"1.0-{math.pi/2!r}r"

#
# Property values
#
def test_get(model):
    assert _values.get_double(model, "t", "power") == 1.5
    assert _values.get_double(model, "t", "plain") == 0.0
    assert _values.get_complex(model, "t", "z") == complex(3, 4)
    assert _values.get_complex(model, "t", "w") == pytest.approx(complex(0, 1))
    assert _values.get_int(model, "t", "status") == 1
    assert _values.get_int(model, "t", "phases") == 5
    assert _values.get_int(model, "t", "count") == 7
    assert _values.get_int(model, "t", "ok") == 1
    assert _values.get_text(model, "t", "label") == "hello"

def test_get_units(model):
    """Values with units are converted to the property's unit"""
    model.set_property("t", "power", "2 MW")
    assert _values.get_double(model, "t", "power") == pytest.approx(2000)
    model.set_property("t", "z", "1+1j kVA")
    assert _values.get_complex(model, "t", "z") == pytest.approx(complex(1000, 1000))

def test_get_int_text(model):
    """Integers given as hexadecimal, false booleans, and unreadable text"""
    model.objects["t"]["count"] = "0x10"
    assert _values.get_int(model, "t", "count") == 16
    model.objects["t"]["count"] = "2.5"
    assert _values.get_int(model, "t", "count") == 2
    model.objects["t"]["count"] = "junk"
    assert _values.get_int(model, "t", "count") == 0
    model.objects["t"]["count"] = ""
    assert _values.get_int(model, "t", "count") == 0
    model.objects["t"]["ok"] = "FALSE"
    assert _values.get_int(model, "t", "ok") == 0
    model.objects["t"]["phases"] = "B|C"
    assert _values.get_int(model, "t", "phases") == 6

def test_get_text_missing(model):
    model.objects["t"]["label"] = None
    assert _values.get_text(model, "t", "label") == ""
    model.objects["t"]["label"] = "'x'"
    assert _values.get_text(model, "t", "label") == "x"

def test_set(model):
    _values.set_double(model, "t", "power", 2.25)
    assert model.objects["t"]["power"] == "2.25"
    _values.set_complex(model, "t", "z", complex(1, -2))
    assert model.objects["t"]["z"] == "1.0-2.0j"
    _values.set_complex(model, "t", "z", complex(0, 1), "d")
    assert model.objects["t"]["z"] == "1.0+90.0d"
    _values.set_int(model, "t", "status", 2)
    assert model.objects["t"]["status"] == "STANDBY"
    _values.set_int(model, "t", "status", 9)
    assert model.objects["t"]["status"] == "9"
    _values.set_int(model, "t", "ok", 0)
    assert model.objects["t"]["ok"] == "FALSE"
    _values.set_int(model, "t", "count", 3.0)
    assert model.objects["t"]["count"] == "3"
    _values.set_text(model, "t", "label", "bye")
    assert _values.get_text(model, "t", "label") == "bye"

def test_round_trip(model):
    """Values written read back exactly"""
    for value in (1/3, 1e-17, 123456789.123456789):
        _values.set_double(model, "t", "plain", value)
        assert _values.get_double(model, "t", "plain") == value
    _values.set_complex(model, "t", "w", complex(1/3, -2/3))
    assert _values.get_complex(model, "t", "w") == complex(1/3, -2/3)

def test_notation(model):
    assert _values.notation(model, "t", "z") == "j"
    assert _values.notation(model, "t", "w") == "d"
    model.objects["t"]["z"] = "5"
    assert _values.notation(model, "t", "z") == "i"
    model.objects["t"]["z"] = None
    assert _values.notation(model, "t", "z") == "i"

def test_unit_cache(model):
    """The unit of a property is cached by class, and a class of the same
    name read again is looked up again"""
    assert _values.get_double(model, "t", "power") == 1.5
    Class.reset()
    m = Model()
    m.read_glm("class thing { double power[MW]; } object thing { name t; power 3 kW; }")
    assert _values.get_double(m, "t", "power") == pytest.approx(0.003)
