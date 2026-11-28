"""Module loading, class registration, globals, messages, and handlers"""

import pytest

from arras import Class
from arras.oclass import PASSCONFIG
from arras.module import Module

import commercial
from commercial import CommercialError
from commercial._common import msg, object_flags, isa, Throw, OF_QUIET, OF_VERBOSE

from commercial_helpers import model, run

def test_entry_point():
    """A model that loads the module registers the four classes in
    gridlabd's order"""
    m = model("")
    assert [x.name for x in commercial.classes()] == ["office", "multizone", "ceus", "parking"]
    assert Module.find("commercial") is not None
    assert m.globals.isdefined("commercial::warn_control")

def test_globals_order_and_defaults():
    """The globals are created in gridlabd's order with its defaults"""
    m = model("")
    names = [x for x in m.globals if x.startswith("commercial::")]
    assert names == [f"commercial::{x[0]}" for x in commercial.GLOBALS]
    assert names[0] == "commercial::message_flags"
    assert names[-1] == "commercial::nightlight_threshold"
    assert float(m.globals.getvalue("commercial::warn_low_temp")) == 50
    assert float(m.globals.getvalue("commercial::warn_high_temp")) == 90
    assert float(m.globals.getvalue("commercial::default_nominal_voltage")) == 240
    assert m.globals.get("commercial::default_nominal_voltage_B") == "+240-120d"
    assert m.globals.get("commercial::temperature_variable_name") == "temperature"
    assert m.globals.get("commercial::default_month_heading") == "Month"

def test_globals_set_in_module_block():
    """The module block sets globals, with units"""
    m = model("", module="warn_control FALSE; nightlight_threshold 5 W/m^2;")
    assert m.globals.getvalue("commercial::warn_control") is False
    assert float(m.globals.getvalue("commercial::nightlight_threshold")) == 5.0

def test_load_twice():
    """Loading the module again keeps the classes and globals"""
    m = model("")
    commercial.load(m)
    assert len(commercial.classes()) == 4

@pytest.mark.parametrize("cname,passconfig,trl", [
    ("office", "PRETOPDOWN|BOTTOMUP|AUTOLOCK", 6),
    ("multizone", "BOTTOMUP", 5),
    ("ceus", "PRETOPDOWN|BOTTOMUP|AUTOLOCK|OBSERVER", 9),
    ("parking", "AUTOLOCK", 9),
])
def test_class_registration(cname, passconfig, trl):
    """Each class has gridlabd's pass configuration and readiness level"""
    model("")
    oclass = Class.find(cname, module="commercial")
    assert oclass.trl == trl
    assert oclass.passconfig == sum(PASSCONFIG[x] for x in passconfig.split("|"))

@pytest.mark.parametrize("behavior", commercial.CLASSES)
def test_properties(behavior):
    """Each class publishes gridlabd's properties in order"""
    model("")
    oclass = Class.find(behavior.NAME, module="commercial")
    assert [x.name for x in oclass.properties()] == [x[0].split("[")[0] for x in behavior.PROPERTIES]

def test_office_units_keywords_defaults():
    """`office` units, keywords (gridlabd's order), and create() defaults"""
    model("")
    oclass = Class.find("office", module="commercial")
    assert oclass.find_property("hvac.cooling.capacity").unit == "Btu/h"
    assert oclass.find_property("glazing.north").unit == "sf"
    assert list(oclass.find_property("hvac_mode").keywords) == ["OFF", "VENT", "ECON", "COOL", "AUX", "HEAT"]
    m = model("object office { }")
    for prop, value in (("heating_setpoint", 70), ("cooling_setpoint", 75), ("thermostat_deadband", 1),
            ("air_temperature", 59), ("mass_temperature", 59), ("control.lighting_fraction", 0.5),
            ("control.ventilation_fraction", 1), ("lights.power_factor", 1), ("plugs.power_factor", 1),
            ("hvac.power_factor", 1)):
        assert float(m.get_property("office:0", prop).split()[0]) == value, prop

def test_handlers_outside_run():
    """The handlers need a running simulation"""
    model("object office { }")
    for handler in (commercial.init, commercial.presync, commercial.sync, commercial.precommit):
        with pytest.raises(CommercialError):
            handler("office:0", 0)

def test_handler_on_other_class():
    """A handler called for an object of another module fails the run"""
    r = run("""
        class thing { double x; on_init "python:commercial.init"; }
        object thing { }
        """)
    assert r.returncode != 0

def test_message_flags():
    """Object flags and the module's message_flags global make the flags"""
    m = model("object office { flags QUIET; } object office { }", module='message_flags "VERBOSE";')
    assert object_flags(m, "office:0") & OF_QUIET
    assert object_flags(m, "office:0") & OF_VERBOSE
    assert object_flags(m, "office:1") == OF_VERBOSE

def test_message_routing():
    """Errors, warnings, verbose, and debug lines follow gridlabd's object
    message rules"""
    r = run("""
        class thing { double x; on_init "python:commercial_msgs.init"; }
        object thing { name quiet; flags QUIET; }
        object thing { name loud; flags VERBOSE|DEBUG; }
        object thing { name nowarn; flags WARNING; }
        """, "--verbose", "--debug")
    out = r.stdout + r.stderr
    assert r.returncode == 5
    assert any("loud: error" in x for x in out)
    assert any("loud: warning" in x for x in out)
    assert any("loud: verbose" in x for x in out)
    assert any("loud: debug" in x for x in out)
    assert not any("quiet: error" in x for x in out)
    assert any("nowarn: error" in x for x in out)
    assert not any("nowarn: warning" in x for x in out)
    assert not any("nowarn: verbose" in x for x in out)

def test_message_exception():
    """`exception()` raises the object's message"""
    m = model("object office { name hq; }")
    with pytest.raises(Throw, match="hq: failed"):
        msg(m, "hq").exception("failed")

def test_isa():
    """`isa()` follows class inheritance and handles unknown objects"""
    m = model("object office { name hq; }")
    assert isa(m, "hq", "office")
    assert not isa(m, "hq", "meter")
    assert not isa(m, None, "office")
    assert not isa(m, "nothing", "office")
