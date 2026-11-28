"""Tests of arras._core, the gridlabd core behavior that the module
packages share (decision 1.16): C formats, number and unit conversions,
local time, and `Prop`, property values as `gl_get_value()` and
`gl_set_value()` handle them"""
# pylint: disable=missing-function-docstring,redefined-outer-name

import datetime

import pytest

from arras import _core, exitcodes
from arras._core import CoreError, Prop
from arras.oclass import Class
from arras.model import Model
from arras.exceptions import ArrasException

@pytest.fixture
def model():
    Class.reset()
    m = Model()
    m.globals.set("timezone_locale", "America/Los_Angeles")
    m.read_glm("""
class thing {
    double power[kW];
    complex z[VA];
    enumeration {OFF=0, ON=1} status;
    set {A=1, B=2, C=4} phases;
    timestamp when;
    int32 count;
    bool ok;
    char32 label;
}
object thing { name t; power 1.5; z 3+4j; status ON; phases A|C; when '2020-07-01 00:00:00 PDT'; count 7; ok TRUE; label hello; }
""")
    yield m
    Class.reset()

class FakeRunner: # pylint: disable=too-few-public-methods
    """Stand-in for the running `arras.runner.Runner`"""
    clock = None
    def __init__(self):
        self.lines = []
        self.code = None
    def error(self, message):
        self.lines.append(("error", message))
    def warning(self, message):
        self.lines.append(("warning", message))
    def verbose(self, message):
        self.lines.append(("verbose", message))
    def output(self, message):
        self.lines.append(("output", message))
    def _debug(self, message):
        self.lines.append(("debug", message))
    def setexitcode(self, code):
        self.code = code

@pytest.fixture
def running(monkeypatch):
    from arras.runner import Runner # pylint: disable=import-outside-toplevel
    fake = FakeRunner()
    monkeypatch.setattr(Runner, "current", staticmethod(lambda: fake))
    return fake

def test_error_class():
    assert issubclass(CoreError, ArrasException)

def test_runner_outside_simulation():
    with pytest.raises(CoreError, match="handlers run only during an arras.runner.Runner simulation"):
        _core.runner()

def test_messages(running):
    _core.gl_warning("w")
    _core.gl_verbose("v")
    _core.gl_output("o")
    _core.gl_debug("d")
    assert running.code is None
    _core.gl_error("e")
    assert running.lines == [("warning", "w"), ("verbose", "v"), ("output", "o"), ("debug", "d"), ("error", "e")]
    assert running.code == exitcodes.RUNERR

def test_hexfloat():
    assert _core.hexfloat(1.0, 4) == "0x1.0000p+0"
    assert _core.hexfloat(-2.5) == "-0x1.4p+1"
    assert _core.hexfloat(1500.0, 1) == "0x1.7p+10"
    assert _core.hexfloat(1.99999, 0) == "0x2p+0"
    assert _core.hexfloat(0.0, None, True) == "0X0P+0"
    assert _core.hexfloat(float("inf")) == "inf"
    assert _core.cprintf("%+.2a|%d%%", 2.0, 5) == "+0x1.00p+1|5%"

def test_cprintf():
    assert _core.cprintf("%+lg", 1.5) == "+1.5"
    assert _core.cprintf("%lld %i", 3, 4) == "3 4"
    with pytest.raises(CoreError, match="format '%d' is not valid"):
        _core.cprintf("%d", "x")

def test_numbers():
    assert _core.scan_double("  -1.5e3 kW") == (-1500.0, " kW")
    assert _core.scan_double("x") is None
    assert _core.atof("2.5x") == 2.5 and _core.atof("x") == 0.0
    assert _core.atoi("12abc") == 12 and _core.atoi("x") == 0
    assert _core.strtok(",a,,b,", ",") == ["a", "b"]
    assert _core.fmt(0.1 + 0.2) == "0.3"
    assert _core.fmt(float("nan")) == "nan"
    assert _core.angle(1j) == pytest.approx(1.5707963267948966)

def test_units():
    assert _core.find_unit("kW") is not None
    assert _core.find_unit("nosuchunit") is None
    assert _core.convert(1.0, "MW", "kW") == pytest.approx(1000.0)
    assert _core.convert(1.0, "kW", "kW") == 1.0
    assert _core.convert(1.0, "kW", "s") is None
    assert _core.unit_scale("kVA", "VA") == pytest.approx(1000.0)
    assert _core.unit_scale("kW", "s") is None

def test_values():
    assert _core.to_double("") == 0.0
    assert _core.to_double("1.5 MW", "kW") == pytest.approx(1500.0)
    with pytest.raises(CoreError, match="is not a number"):
        _core.to_double("x")
    with pytest.raises(CoreError, match="unit given to unitless property"):
        _core.to_double("1 kW")
    with pytest.raises(CoreError, match="unit conversion failed"):
        _core.to_double("1 kW", "s")
    assert _core.to_complex("") == (complex(0, 0), "i")
    assert _core.to_complex("1+2j") == (complex(1, 2), "j")
    assert _core.to_complex("2+90d")[1] == "d"
    assert abs(_core.to_complex("1+1.5707963267948966r")[0] - 1j) < 1e-12
    assert _core.to_complex("1 kVA", "VA") == (complex(1000, 0), "i")
    with pytest.raises(CoreError):
        _core.to_complex("1+2x")
    with pytest.raises(CoreError):
        _core.to_complex("x")

def test_time():
    m = Model()
    m.globals.set("timezone_locale", "America/Los_Angeles")
    assert _core.mktime(m, (2020, 1, 1, 0, 0, 0)) == 1577865600
    assert _core.mktime(m, (2020, 1, 1, 0, 0, 0), "PST") == 1577865600
    assert _core.mktime(m, (2020, 1, 1, 0, 0, 0), "PDT") == 1577862000
    assert _core.mktime(m, (2020, 1, 1, 0, 0, 0), "UTC") == 1577836800
    assert _core.mktime(m, (2020, 13, 1, 0, 0, 0)) == _core.TS_INVALID
    assert _core.to_timestamp(m, "2020-07-01 00:00:00 PDT") == 1593586800
    assert _core.to_timestamp(m, "'2020-07-01T00:00:00'") == 1593586800
    with pytest.raises(CoreError, match="'never more' is not a valid timestamp"):
        _core.to_timestamp(m, "never more")
    local = _core.localtime(m, 1593586800)
    assert (local.year, local.month, local.day, local.hour) == (2020, 7, 1, 0)
    assert local.utcoffset() == datetime.timedelta(hours=-7)

def test_strtime():
    m = Model()
    for style, text in (("ISO", "2020-01-01 00:00:00 UTC"), ("US", "01-01-2020 00:00:00 UTC"),
            ("EURO", "01-01-2020 00:00:00 UTC"), ("ISO8601", "2020-01-01T00:00:00+00:00")):
        m.globals.set("dateformat", style)
        assert _core.strtime(m, 1577836800) == text
    m.globals.set("dateformat", "ISO")
    assert _core.strtime(m, 1577836800, 5) == "2020-01-01 00:00:00.000000005 UTC"

def test_prop_read(model):
    assert Prop(model, "t", "power").to_string() == "+1.5 kW"
    assert Prop(model, "t", "power", unit="W").to_string() == "+1500 W"
    assert Prop(model, "t", "power").double() == 1.5
    assert Prop(model, "t", "z").to_string() == "+3+4j VA"
    assert Prop(model, "t", "z", part="imag").double() == 4.0
    assert Prop(model, "t", "z").double() == 5.0
    assert Prop(model, "t", "status").to_string() == "ON"
    assert Prop(model, "t", "phases").integer() == 5
    assert Prop(model, "t", "phases").charset # single-character keywords
    assert Prop(model, "t", "phases").to_string() == "AC"
    assert Prop(model, "t", "when").integer() == 1593586800
    assert Prop(model, "t", "count").to_string() == "7"
    assert Prop(model, "t", "ok").to_string() == "TRUE"
    assert Prop(model, "t", "label").to_string() == "hello"
    assert Prop(model, "t", "id").to_string() == "0"
    assert Prop(model, "t", "name").text() == "t"
    assert Prop(model, "t", "z", part="real").label == "z.real"

def test_prop_formats(model):
    model.globals.set("double_format", "%.3f")
    assert Prop(model, "t", "power").to_string() == "1.500 kW"
    model.globals.set("complex_output_format", "POLAR_DEG")
    assert Prop(model, "t", "z").to_string().endswith("d VA")

def test_prop_globals(model):
    prop = Prop(model, None, "dateformat")
    assert prop.is_valid and prop.ptype == "enumeration"
    assert not Prop(model, None, "nosuchglobal").is_valid
    assert not Prop(model, "t", "nosuchproperty").is_valid

def test_prop_set(model):
    assert Prop(model, "t", "power").set("2 MW")
    assert Prop(model, "t", "power").double() == pytest.approx(2000.0)
    assert Prop(model, "t", "power", unit="W").set("500")
    assert Prop(model, "t", "power").double() == pytest.approx(0.5)
    assert Prop(model, "t", "z", part="real").set("10")
    assert Prop(model, "t", "z").complex_value()[0] == complex(10, 4)

def test_prop_set_error(model, running):
    assert not Prop(model, "t", "power").set("lots")
    assert running.lines and running.lines[0][0] == "error"
    assert running.lines[0][1].startswith("unable to set t.power to 'lots'")
    assert running.code == exitcodes.RUNERR
