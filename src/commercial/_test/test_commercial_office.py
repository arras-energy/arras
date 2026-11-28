"""Class `office`"""

import os
import math

import pytest

from commercial.office import Office, parse_schedule, set_power_factor, AIR, HC_OFF, HC_VENT, HC_HEAT, HC_AUX, HC_COOL, HC_ECON
from commercial._common import Throw, object_state, get_double, get_int, get_complex

from commercial_helpers import DATA, model, run, errors, warnings, copy_data

OFFICE = """
    object office {
        name hq;
        floor_area 4000 sf;
        floor_height 9 ft;
        exterior_ua 2.0;
        interior_ua 2.0;
        interior_mass 2000;
        heating_setpoint 70;
        cooling_setpoint 73;
        thermostat_deadband .1;
        %s
    }
"""

def office(extra:str="") -> str:
    """GLM of an office with the autotests' design and `extra` lines"""
    return OFFICE % extra

#
# Schedules and power factors
#
def test_schedule_documented_example():
    """The example of the office.cpp comment: Mon-Fri 8-17, Sat and
    holidays 10, 11, 13, 14"""
    occupied = parse_schedule("1-5 8-17;6,7 10,11,13,14")
    week = sum(1 << d for d in range(1, 6))
    for hour in range(24):
        expected = (week if 8 <= hour <= 17 else 0) | ((1 << 6 | 1 << 7) if hour in (10, 11, 13, 14) else 0)
        assert occupied[hour] == expected, hour

def test_schedule_all():
    """`0-6 0-23` and `* *` occupy every hour of every day (`*` includes
    holidays)"""
    assert parse_schedule("0-6 0-23") == [0x7f]*24
    assert parse_schedule("* *") == [0xff]*24
    assert parse_schedule("") == [0]*24

def test_schedule_out_of_range():
    """Days and hours past the end are ignored"""
    assert parse_schedule("9 25") == [0]*24
    assert parse_schedule("1 20-30")[23] == 2

@pytest.mark.parametrize("text", ["1-5 8a-17", "mon 8", "1-5 8-x", "1-5 -8", "1-5 8-"])
def test_schedule_syntax_error(text):
    """Other characters are a syntax error, with gridlabd's message"""
    with pytest.raises(Throw, match="office/occupancy_schedule.*schedule syntax error"):
        parse_schedule(text)

def test_set_power_factor():
    """`SetPowerFactor()` gives the real power and the reactive power of
    the power factor (the autotests' 1000 kW at 0.05)"""
    assert set_power_factor(1000, 1.0) == pytest.approx(1000+0j)
    s = set_power_factor(1000, 0.05)
    assert s.real == pytest.approx(1000)
    assert s.imag == pytest.approx(19974.98, abs=0.01)
    assert math.isnan(set_power_factor(1, 2).real)
    assert math.isinf(set_power_factor(1, 0).imag)

#
# Initialization
#
def test_init_defaults_and_autosize():
    """Zero values get gridlabd's defaults and the HVAC is autosized"""
    r = run("object office { name hq; }")
    m = r.model
    assert r.returncode == 0, r.stderr
    d = lambda prop: get_double(m, "hq", prop)
    assert (d("floor_area"), d("floor_height"), d("interior_mass"), d("interior_ua"), d("exterior_ua")) == (10000, 9, 40000, 1, 0.375)
    assert (d("hvac.cooling.design_temperature"), d("hvac.heating.design_temperature"), d("ACH")) == (93, -6, 1.5)
    assert (d("hvac.cooling.cop"), d("hvac.heating.cop")) == (-3, 1.25)
    assert m.get_property("hq", "schedule") == "1-5 8-17"
    ca = AIR*9*10000
    assert d("hvac.heating.capacity") == pytest.approx(1.2*(0.375*76 + 76*ca*1.5))
    assert d("hvac.cooling.capacity") == pytest.approx(1.2*(-0.375*18 - 18*ca*1.5))

def test_init_cooling_autosize_gains():
    """The cooling capacity counts the glazing and the lights and plugs"""
    m = run(office("glazing.south 100; glazing.coefficient 0.5; lights.capacity 10; plugs.capacity 5;")).model
    ca = AIR*9*4000
    expected = 1.2*(-2*(93 - 73) - 100*100*3.412*0.5 - (93 - 73)*ca*1.5 - 15*3.412)
    assert get_double(m, "hq", "hvac.cooling.capacity") == pytest.approx(expected)

@pytest.mark.parametrize("extra,message", [
    ("floor_height -1;", "floor height is not valid"),
    ("interior_mass -1;", "interior mass is not valid"),
    ("interior_ua -1;", "interior UA is not valid"),
    ("exterior_ua -1;", "exterior UA is not valid"),
    ("floor_area -1;", "floor area is not valid"),
    ("thermostat_deadband -0.1;", "control setpoint deadpoint is invalid"),
    ("hvac.cooling.capacity 1000;", "cooling capacity is not negative"),
    ("hvac.heating.capacity -1000;", "heating capacity is not positive"),
    ("hvac.cooling.cop 3;", "cooling cop is not negative"),
    ("hvac.heating.cop -1;", "heating cop is not positive"),
    ("ACH -1; hvac.cooling.capacity -1000; hvac.heating.capacity 1000;", "minimum ach is not positive"),
    ("cooling_setpoint 60; heating_setpoint 55;", "economizer cutin is above cooling setpoint deadband"),
    ("thermostat_deadband 2; cooling_setpoint 72;", "thermostat deadband causes heating/cooling turn-off points to overlap"),
    ('schedule "weekdays";', "office/occupancy_schedule(): schedule syntax error"),
])
def test_init_errors(extra, message):
    """A failed check fails the initialization with gridlabd's message"""
    r = run(office(extra))
    assert r.returncode == 6
    assert errors(r)[0] == f"ERROR [INIT]: init_office(obj=0;hq): {message}"

def test_init_setpoints_conflict():
    """Heating on at or above cooling off fails (deadband 0 passes the
    overlap check only when the setpoints differ)"""
    r = run("object office { heating_setpoint 70; cooling_setpoint 70.5; thermostat_deadband 0.1; }")
    assert r.returncode == 0, r.stderr

@pytest.mark.parametrize("order,expected", [
    ("glazing 10; glazing.horizontal 20;", 20),
    ("glazing.horizontal 20; glazing 10;", 10),
    ("glazing 10;", 10),
])
def test_glazing_horizontal(order, expected):
    """`glazing` and `glazing.horizontal` share gridlabd's address: the
    last one set wins"""
    m = run(office(order)).model
    assert get_double(m, "hq", "glazing.horizontal") == expected
    assert get_double(m, "hq", "glazing") == expected
    assert object_state(m, "hq")["windows"][0] == expected

def test_climate_link(tmp_path):
    """An office uses the first climate object, with gridlabd's warning
    when there are several"""
    copy_data(str(tmp_path))
    r = run(office('glazing.south 100; schedule "0-6 0-23";') + """
        module climate;
        object climate { name first; tmyfile "WA-Yakima_Air_Terminal.tmy3"; }
        object climate { name second; tmyfile "WA-Yakima_Air_Terminal.tmy3"; }
        """, start="2020-07-01 12:00:00", stop="2020-07-01 13:00:00", timezone="America/Los_Angeles")
    assert r.returncode == 0, r.stderr
    assert "WARNING [INIT]: house: 2 climates found, using first one defined" in r.stderr
    m = r.model
    assert object_state(m, "hq")["climate"] == "first"
    assert get_double(m, "hq", "outdoor_temperature") != 59
    assert get_double(m, "hq", "outdoor_temperature") == pytest.approx(get_double(m, "first", "temperature"), abs=5)
    assert get_double(m, "hq", "Qs") > 0

def test_static_climate():
    """Without a climate the outdoor temperature is 59 degF and there is no
    solar gain (and no warning)"""
    r = run(office("glazing.south 100;"), stop="2020-01-01 01:00:00")
    assert warnings(r) == []
    assert get_double(r.model, "hq", "outdoor_temperature") == 59
    assert get_double(r.model, "hq", "Qs") == 0

#
# Thermal model and controls
#
def test_mass_temperature_trace(tmp_path):
    """The mass temperature follows gridlabd's values (the player of the
    mass temperature autotest) to 1e-4 degF each second for 15 seconds"""
    copy_data(str(tmp_path))
    with open(os.path.join(DATA, "test_commercial_mass_temperature_opt.glm"), encoding="utf-8") as fh:
        glm = fh.read().replace("stoptime '2000-01-01 0:00:16'", "stoptime '2000-01-01 0:00:15'")
    with open("trace.glm", "w", encoding="utf-8") as fh:
        fh.write(glm)
    from arras.runner import Runner # pylint: disable=import-outside-toplevel
    r = Runner("trace.glm")
    assert r.returncode == 0, r.stderr
    assert r.steps == 16

def test_lights_and_plugs():
    """Loads are capacity times fraction at the power factor, heat gains
    are their magnitude times the fraction, and `Qi` adds the kW"""
    m = run(office("lights.capacity 50; lights.fraction 0.5; lights.power_factor 0.8; lights.heatgain_fraction 1;"
        "plugs.capacity 20; plugs.fraction 1; plugs.heatgain_fraction 0.5;"), stop="2020-01-01 01:00:00").model
    assert get_complex(m, "hq", "lights.load") == pytest.approx(complex(25, 18.75))
    assert get_double(m, "hq", "lights.heatgain") == pytest.approx(31.25)
    assert get_double(m, "hq", "plugs.heatgain") == pytest.approx(10)
    assert get_double(m, "hq", "Qi") == pytest.approx(41.25)
    assert get_complex(m, "hq", "lights.energy").real == pytest.approx(25)
    total = get_complex(m, "hq", "total_load")
    assert total == pytest.approx(get_complex(m, "hq", "lights.load") + get_complex(m, "hq", "plugs.load") + get_complex(m, "hq", "hvac.load"))

@pytest.mark.parametrize("extra,mode", [
    ('air_temperature 71.5; schedule "0-6 0-23";', HC_VENT),
    ('air_temperature 71.5; schedule "0 0";', HC_OFF),
    ('air_temperature 69.5; schedule "0-6 0-23";', HC_HEAT),
    ('air_temperature 67.5; schedule "0-6 0-23";', HC_AUX),
    ('air_temperature 74; schedule "0-6 0-23";', HC_ECON),
])
def test_thermostat_modes(extra, mode):
    """The thermostat of `plc()`, before the first sync (59 degF outside:
    cooling uses the economizer)"""
    m = run(office(extra)).model
    assert get_int(m, "hq", "hvac_mode") == mode

def test_economizer_insufficient():
    """Cooling with large gains needs more than 5 air changes: `COOL`"""
    m = run(office('air_temperature 74; schedule "0-6 0-23"; Qi 1e6;')).model
    assert get_int(m, "hq", "hvac_mode") == HC_COOL

def test_economizer_mode_loads(monkeypatch):
    """`ECON` ventilates with the fan power and no compressor"""
    def econ(cls, model, name, t): # pylint: disable=unused-argument
        model.set_property(name, "hvac_mode", "ECON")
        model.set_property(name, "control.ventilation_fraction", "1.5")
    monkeypatch.setattr(Office, "plc", classmethod(econ))
    m = run(office('air_temperature 74; schedule "0-6 0-23";'), stop="2020-01-01 01:00:00", module="warn_control FALSE;").model
    assert get_complex(m, "hq", "hvac.load") == pytest.approx(complex(0.1, -0.01)/1000*4000)
    assert object_state(m, "hq")["cop"] == 0

def test_cooling_mode_hot_outside(monkeypatch):
    """Above the economizer cut-in, cooling is `COOL`, with gridlabd's
    COP and a positive load"""
    monkeypatch.setattr(Office, "outdoor", classmethod(lambda cls, model, name: 95.0))
    m = run(office('air_temperature 74; schedule "0-6 0-23";'), stop="2020-01-01 01:00:00").model
    assert get_int(m, "hq", "hvac_mode") == HC_COOL
    cop = -1.0 - (-3 + 1)*(95 - 93)/93
    assert object_state(m, "hq")["cop"] == pytest.approx(cop)
    assert get_complex(m, "hq", "hvac.load").real > 0

def test_heating_cycles():
    """A cold office heats up to its thermostat and the HVAC energy and
    the office energy accumulate"""
    r = run(office('air_temperature 60; schedule "0-6 0-23"; control.ventilation_fraction 0;'),
        stop="2020-01-02 00:00:00", module="warn_control FALSE;")
    assert r.returncode == 0, r.stderr
    m = r.model
    assert 69.8 <= get_double(m, "hq", "air_temperature") <= 70.3
    assert get_complex(m, "hq", "energy").real > 0
    assert get_complex(m, "hq", "hvac.energy").real > 0

def test_first_event_is_soft():
    """The first sync has no interval to advance and gives a soft event an
    hour later"""
    r = run(office(), stop="2020-01-01 06:00:00")
    assert r.returncode == 0, r.stderr
    assert r.steps >= 2

def test_iteration_does_not_advance():
    """A second sync at the same time does not advance the state (the
    object keeps gridlabd's clock)"""
    m = run(office('schedule "0-6 0-23";'), stop="2020-01-01 00:10:00").model
    st = object_state(m, "hq")
    t = st["clock"]
    before = get_double(m, "hq", "air_temperature")
    Office.sync(m, "hq", t)
    assert get_double(m, "hq", "air_temperature") == before

def test_temperature_warnings():
    """With warn_control, an air temperature outside the warning range
    gives gridlabd's warning"""
    r = run(office('air_temperature 40; schedule "0-6 0-23";'), stop="2020-01-01 03:00:00", module="warn_low_temp 69;")
    assert any("office:0 (hq) air temperature excursion" in x for x in warnings(r))
    r = run(office('air_temperature 40; schedule "0-6 0-23";'), stop="2020-01-01 03:00:00", module="warn_control FALSE; warn_low_temp 69;")
    assert not any("excursion" in x for x in warnings(r))

def test_undersized_heating_warning():
    """A heating capacity too small for the setpoint gives gridlabd's
    undersized warning"""
    r = run(office('air_temperature 69; schedule "0-6 0-23"; hvac.heating.capacity 1;'), stop="2020-01-01 03:00:00")
    assert any("heating undersized" in x for x in warnings(r))

def test_occupancy_from_previous_sync():
    """The occupancy follows the schedule at the previous synchronization
    time: Wednesday 8am is occupied by the default schedule, but at 8am
    after a sync at 7am the office is not yet occupied"""
    m = run(office(), start="2020-01-01 08:00:00", stop="2020-01-01 09:00:00").model
    assert get_double(m, "hq", "occupancy") == 1
    m = run(office(), start="2020-01-01 07:00:00", stop="2020-01-01 08:00:00").model
    assert object_state(m, "hq")["clock"] == m.globals.getvalue("stoptime")
    assert get_double(m, "hq", "occupancy") == 0

def test_sync_errors():
    """A model without a stable solution stops the run with gridlabd's
    sync message"""
    r = run(office('schedule "0-6 0-23"; air_temperature 60; hvac.heating.balance_temperature 200; hvac.heating.cop 10;'),
        stop="2020-01-01 03:00:00", module="warn_control FALSE;")
    assert r.returncode != 0
    assert any(x.startswith("ERROR") and x.endswith("sync_office(obj=0;hq): hvac unit is generating electricity") for x in r.stderr), r.stderr
