"""Class `battery`: the internal model with an inverter, and the legacy
model on a meter"""

import math

import pytest

from arras import exitcodes
from pypower._common import get_double, get_complex

from conftest import run, errors, warnings

MODULES = "module tape;\nmodule powerflow;\nmodule generators;"

FEEDER = """object node {{ name n1; phases ABCN; nominal_voltage 2401.7771; bustype SWING; }}
object link {{ name l1; from n1; to m1; phases ABCN; }}
object meter {{ name m1; phases ABCN; nominal_voltage 2401.7771; {meter} }}
{objects}
"""

INVERTER = """object inverter {{ name inv; parent m1; inverter_type FOUR_QUADRANT; four_quadrant_control_mode CONSTANT_PQ;
    generator_status ONLINE; rated_power 10 kVA; inverter_efficiency 0.95; P_Out {p}; soc_reserve {reserve}; }}
object battery {{ name bat; parent inv; use_internal_battery_model TRUE; battery_type LI_ION;
    nominal_voltage 260 V; battery_capacity 50 kWh; round_trip_efficiency 0.9; {battery}
    object recorder {{ file "bat.csv"; interval 600; property state_of_charge; }}; }}
"""

def internal(p="10 kW", battery="state_of_charge 0.8;", reserve=0, stop="2020-06-01 00:10:00"):
    """Run an internal-model battery under a CONSTANT_PQ inverter"""
    return run(FEEDER.format(meter="", objects=INVERTER.format(p=p, battery=battery, reserve=reserve)),
        start="2020-06-01 00:00:00", stop=stop, modules=MODULES)

def li_ion_load(soc, load, vmax=260, pmax=31578.947368421053, eta=0.9):
    """Internal battery load of gridlabd's Li-ion model"""
    n = math.floor(vmax/4.1)
    v_oc = n*((0.5/0.9)*soc + (4.1 - 0.5/0.9)) if soc > 0.1 else n*((0.4/0.1)*soc + 3.2)
    p_br = pmax/eta**0.5 if load < 0 else pmax*eta**0.5
    r_in = v_oc*v_oc*abs(p_br - pmax)/p_br**2
    v_t = (v_oc + (v_oc*v_oc + 4*load*r_in)**0.5)/2
    return v_oc*load/v_t

def test_internal_discharge():
    """The state of charge follows the inverter's DC power"""
    m, r = internal()
    assert r.returncode == exitcodes.SUCCESS, r.stderr
    load = -10000/0.95
    assert get_double(m, "bat", "battery_load") == pytest.approx(load)
    assert get_double(m, "bat", "rated_power") == pytest.approx(3*10000/0.95)
    soc = 0.8 + li_ion_load(0.8, load)*600/3600/50000
    assert get_double(m, "bat", "state_of_charge") == pytest.approx(soc, rel=1e-9)
    assert get_double(m, "inv", "battery_soc") == pytest.approx(soc, rel=1e-9)
    assert m.get_property("bat", "battery_state") == "DISCHARGING"

def test_internal_charge_full():
    """A full battery is not charged by the inverter"""
    m, r = internal(p="-5 kW", battery="state_of_charge 1;")
    assert r.returncode == exitcodes.SUCCESS, r.stderr
    assert get_complex(m, "inv", "VA_Out") == 0
    assert "inv: inverter:inv - battery full - no charging allowed" in warnings(r)

def test_internal_defaults():
    """Missing sizes take gridlabd's defaults; a preset sets them"""
    m, r = run(FEEDER.format(meter="", objects="""object inverter { name inv; parent m1; inverter_type FOUR_QUADRANT;
        four_quadrant_control_mode CONSTANT_PQ; generator_status ONLINE; }
object battery { name bat; parent inv; use_internal_battery_model TRUE; }
object battery { name bat2; parent inv; use_internal_battery_model TRUE; rfb_size HOUSEHOLD; state_of_charge 2; }"""), modules=MODULES)
    assert r.returncode == exitcodes.SUCCESS, r.stderr
    assert get_double(m, "bat", "nominal_voltage") == 115 and get_double(m, "bat", "battery_capacity") == 400000
    assert get_double(m, "bat2", "battery_capacity") == 23400
    assert "bat: (battery: bat) the battery type is unknown. Using static voltage curve" in warnings(r)
    assert "bat2: initial state of charge is greater than 1 setting to 1 (battery: bat2)" in warnings(r)
    assert m.get_property("bat2", "battery_state") == "FULL"

def test_internal_needs_inverter():
    """The internal model's parent is an inverter"""
    _, r = run(FEEDER.format(meter="", objects="object battery { name bat; parent m1; use_internal_battery_model TRUE; }"), modules=MODULES)
    assert r.returncode == exitcodes.INIERR
    assert errors(r)[0] == "init_battery(obj=3;bat): Battery must have an inverter as it's parent"

def test_legacy_constant_pq():
    """A legacy battery follows its schedule and tracks its energy; as in
    gridlabd, the first pass only initializes and the energy counts from
    the first time step after the battery starts discharging"""
    m, r = run(FEEDER.format(meter="", objects="""object battery { name bat; parent m1; generator_mode CONSTANT_PQ;
    V_Max 3000 V; I_Max 100 A; P_Max 50 kW; E_Max 100 kWh; base_efficiency 0.9; Energy 50 kWh; scheduled_power 10 kW;
    object recorder { file "bat.csv"; interval 3600; property Energy; }; }"""),
        start="2020-06-01 00:00:00", stop="2020-06-01 02:00:00", modules=MODULES)
    assert r.returncode == exitcodes.SUCCESS, r.stderr
    assert m.get_property("bat", "battery_state") == "DISCHARGING"
    assert get_complex(m, "bat", "VA_Out").real == pytest.approx(10000)
    assert get_complex(m, "m1", "measured_power").real == pytest.approx(-10000, rel=1e-3)
    assert get_double(m, "bat", "Energy") == pytest.approx(50000 - 10000/0.9, rel=1e-6)
    for x in "ABC":
        assert abs(get_complex(m, "m1", f"current_{x}")) < 1e-9

def test_legacy_power_driven():
    """A legacy battery discharges when the meter's power is above its set point"""
    m, r = run(FEEDER.format(meter="power_A 30000; power_B 30000; power_C 30000;", objects="""object battery { name bat; parent m1;
    generator_mode POWER_DRIVEN; V_Max 3000 V; I_Max 30 A; P_Max 20 kW; E_Max 100 kWh; base_efficiency 0.9; Energy 50 kWh;
    power_set_high 50 kW; power_set_low 10 kW; object recorder { file "bat.csv"; interval 3600; property Energy; }; }"""),
        start="2020-06-01 00:00:00", stop="2020-06-01 01:00:00", modules=MODULES)
    assert r.returncode == exitcodes.SUCCESS, r.stderr
    assert m.get_property("bat", "battery_state") == "DISCHARGING"
    assert get_double(m, "bat", "monitored_power") > 50000

def test_legacy_defaults_and_random_energy():
    """Missing legacy sizes take defaults; a negative energy is randomized"""
    m, r = run(FEEDER.format(meter="", objects="object battery { name bat; parent m1; generator_mode CONSTANT_PQ; }"), modules=MODULES)
    assert r.returncode == exitcodes.SUCCESS, r.stderr
    assert get_double(m, "bat", "V_Max") == 115 and get_double(m, "bat", "E_Max") == 6*115*435
    assert "bat: Initial Energy was not set, or set to a negative number.  Randomizing initial value." in warnings(r)
    assert abs(get_double(m, "bat", "Energy") - 3*115*435) < 6*115*435/20*6

@pytest.mark.parametrize("objects,message", [
    ("object battery { name bat; parent m1; }", "init_battery(obj=3;bat): Generator (id:3) generator_mode is not specified"),
    ("object battery { name bat; parent m1; generator_mode SUPPLY_DRIVEN; }", "init_battery(obj=3;bat): SUPPLY_DRIVEN generator_mode is not yet implemented."),
    ("object battery { name bat; parent l1; generator_mode CONSTANT_PQ; }", "init_battery(obj=3;bat): Battery must have a meter or triplex meter or inverter as it's parent"),
])
def test_legacy_errors(objects, message):
    """Legacy model errors"""
    _, r = run(FEEDER.format(meter="", objects=objects), modules=MODULES)
    assert r.returncode == exitcodes.INIERR
    assert errors(r)[0] == message
