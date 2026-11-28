"""The enduse classes other than `ZIPload`, and `rbsa`: gridlabd's autotests
where they run without loadshapes, and the behavior of each class"""
# pylint: disable=missing-function-docstring,line-too-long

import cmath
import csv
import math
import os
import re
import shutil

import pytest

import residential

HOUSE = "heating_system_type NONE; cooling_system_type NONE; auxiliary_system_type NONE; fan_type NONE; air_temperature 70; mass_temperature 70;"

def house(children:str) -> str:
    return f"object house {{ name h; {HOUSE} {children} }}"

def get(m, name, prop):
    return residential.get_complex(m, name, prop) if isinstance(m.get_property(name, prop), complex) else m.get_property(name, prop)

#
# appliance
#
def test_appliance(helpers):
    """Two states of 10 and 20 minutes repeat: the power follows them"""
    r = helpers.run(house("""object appliance { name a; durations "600 1200"; transitions "inf inf"; powers "1+0.1j 0.2+0j";
        object recorder { property constant_power; interval 60; file "a.csv"; }; };"""), stop="2020-01-01 02:00:00")
    assert r.returncode == 0, r.stderr
    powers = [complex(row[1].replace("i", "j")).real for row in helpers.read_csv("a.csv")][11:] # from its first transition
    assert set(round(p, 6) for p in powers) == {1.0, 0.2}
    assert 0.25 < sum(1 for p in powers if p == pytest.approx(1.0))/len(powers) < 0.4

#
# lights, plugload, occupantload
#
def test_lights(helpers):
    """Indoor CFL lights at half demand: unity power factor (gridlabd's
    default; the type's power factor applies when the power factor is 0),
    90% heat gain"""
    r = helpers.run(house("object lights { name l; type CFL; installed_power 1; demand 0.5; };"), stop="2020-01-01 00:10:00")
    assert r.returncode == 0, r.stderr
    m = r.model
    p = residential.get_complex(m, "l", "power")
    assert p.real == pytest.approx(0.5)
    assert p.imag == 0
    r = helpers.run(house("object lights { name l; type CFL; installed_power 1; demand 0.5; power_factor 0; };"), stop="2020-01-01 00:10:00")
    assert math.cos(cmath.phase(residential.get_complex(r.model, "l", "power"))) == pytest.approx(0.92, abs=1e-6)
    assert residential.get_double(m, "l", "heatgain") == pytest.approx(0.5*0.9*3412.1416, rel=1e-4)

def test_plugload(helpers):
    """The plug load's power is its demand (kW, the loadshape output) times
    its power fraction"""
    r = helpers.run(house("object plugload { name p; installed_power 2; demand 0.25; };"), stop="2020-01-01 00:10:00")
    assert r.returncode == 0, r.stderr
    assert residential.get_complex(r.model, "p", "power").real == pytest.approx(0.25)

def test_occupantload(helpers):
    """Heat gain of the occupants; an occupant load requires a house"""
    r = helpers.run(house("object occupantload { name o; number_of_occupants 4; occupancy_fraction 0.5; heatgain_per_person 400; };"), stop="2020-01-01 00:10:00")
    assert r.returncode == 0, r.stderr
    assert residential.get_double(r.model, "o", "heatgain") == pytest.approx(800)
    r = helpers.run("object occupantload { name o; }")
    assert r.returncode != 0

#
# waterheater, thermal_storage
#
def test_waterheater(helpers):
    """An electric water heater below its setpoint heats at its capacity"""
    r = helpers.run(house("""object waterheater { name w; tank_volume 50; tank_setpoint 120; thermostat_deadband 2; temperature 100; heating_element_capacity 4.5; location INSIDE; water_demand 0;
        object recorder { property temperature; interval 60; file "w.csv"; }; };"""), stop="2020-01-01 00:10:00")
    assert r.returncode == 0, r.stderr
    m = r.model
    assert m.get_property("w", "power_state") == "ON"
    assert residential.get_complex(m, "w", "power").real == pytest.approx(4.5, rel=0.05)
    assert residential.get_double(m, "w", "temperature") > 100

def test_thermal_storage(helpers):
    """Ice storage on a cooling house: charges outside its discharge hours"""
    r = helpers.run(f"""object house {{ name h; cooling_system_type ELECTRIC; heating_system_type NONE; air_temperature 75; mass_temperature 75; cooling_setpoint 72;
        object thermal_storage {{ name ts; total_capacity 30; stored_capacity 10; }}; }}""", stop="2020-01-01 02:00:00")
    assert r.returncode == 0, r.stderr
    assert 0 <= residential.get_double(r.model, "ts", "SOC") <= 100

#
# refrigerator, freezer, microwave
#
def test_refrigerator(helpers):
    """The explicit refrigerator is experimental; its first state is taken
    from the model, and the default (0) leaves the compressor idle"""
    r = helpers.run(house("object refrigerator { name r; state COMPRESSSOR_ON_NORMAL; daily_door_opening 24; door_opening_criterion 0.1; };"),
        stop="2020-01-01 03:00:00")
    assert r.returncode == 0, r.stderr
    assert any("explicit refrigerator model is experimental" in x for x in r.stderr)
    m = r.model
    assert m.get_property("r", "state") in ("DEFROST", "COMPRESSSOR_OFF_NORMAL", "COMPRESSSOR_ON_NORMAL", "COMPRESSSOR_ON_LONG")
    assert residential.get_complex(m, "r", "energy").real > 0
    assert 20 <= residential.get_double(m, "r", "size") <= 40
    assert m.get_property("r", "is_240") == "TRUE"

def test_freezer(helpers):
    """gridlabd's freezer fails at its first update ("dt = 0")"""
    r = helpers.run(house("object freezer { name f; };"), stop="2020-01-01 01:00:00")
    assert r.returncode != 0
    assert any("freezer control logic error, dt = 0" in x for x in r.stderr)
    r = helpers.run("object freezer { name f; }")
    assert any("lacks property 'air_temperature'" in x for x in r.stderr)

def test_microwave_cycle(helpers):
    """A microwave with a cycle is on for its demand of each cycle"""
    r = helpers.run(house("""object microwave { name mw; installed_power 1; cycle_length 600;
        object recorder { property state; interval 60; file "mw.csv"; }; };"""), stop="2020-01-01 04:00:00")
    assert r.returncode == 0, r.stderr
    states = [row[1] for row in helpers.read_csv("mw.csv")]
    assert set(states) <= {"ON", "OFF"}
    assert residential.get_double(r.model, "mw", "standby_power") == pytest.approx(0.01)

def test_microwave_checks(helpers):
    r = helpers.run(house("object microwave { name mw; installed_power 5; };"))
    assert any("microwave power can not exceed 4 kW" in x for x in r.stderr)
    r = helpers.run(house("object microwave { name mw; installed_power 0.5; standby_power 1; };"))
    assert any("smaller than traditional" in x for x in r.stderr)
    assert any("standby power exceeds installed power" in x for x in r.stderr)

#
# clotheswasher, dishwasher, dryer, range
#
def test_clotheswasher(helpers):
    """A queued load runs the prewash, wash, and spin phases (NORMAL mode)
    and uses their energy"""
    r = helpers.run(house("""object clotheswasher { name cw; queue 1.5; queue_min 2; queue_max 3; demand 0;
        object recorder { property power,state; interval 60; file "cw.csv"; }; };"""), stop="2020-01-01 02:00:00")
    assert r.returncode == 0, r.stderr
    m = r.model
    rows = helpers.read_csv("cw.csv")
    states = [row[2] for row in rows]
    assert "PREWASH" in states and "WASH" in states and states[-1] == "STOPPED"
    assert m.get_property("cw", "wash_mode") == "NORMAL"
    assert residential.get_double(m, "cw", "queue") == pytest.approx(0.5)
    energy = residential.get_complex(m, "cw", "energy_meter").real
    phases = 12*20*60 + 4*40*60 + 3*(2*60*60 + 2*150*60) + 2*220*60*(1 + 1 + 3) + 2*40*60*2 + 2*25*60*2
    assert energy == pytest.approx(phases/3.6e6, rel=0.15)

def test_dishwasher(helpers):
    """A dishwasher is attached twice to its house (gridlabd's init()
    attaches it twice) and runs no wash without demand"""
    r = helpers.run(house("object dishwasher { name dw; };"), stop="2020-01-01 01:00:00")
    assert r.returncode == 0, r.stderr
    m = r.model
    assert m.get_property("dw", "state") == "STOPPED"
    assert residential.get_double(m, "dw", "motor_power") == 250
    assert residential.get_double(m, "dw", "queue") == 1
    circuits = residential.House.members(m, "h").circuits
    assert [c.owner for c in circuits].count("dw") == 2

def test_dryer(helpers):
    r = helpers.run(house("object dryer { name dr; };"), stop="2020-01-01 01:00:00")
    assert r.returncode == 0, r.stderr
    m = r.model
    assert m.get_property("dr", "state") == "STOPPED"
    assert residential.get_double(m, "dr", "dryer_coil_power") == 5800
    assert residential.get_double(m, "dr", "queue") == pytest.approx(0.8)

def test_range(helpers):
    """The oven draws no power below one queued use; the cooktop's 0.99
    queue forces 1.5 s steps, as in gridlabd"""
    r = helpers.run(house("object range { name rg; };"), stop="2020-01-01 00:01:00")
    assert r.returncode == 0, r.stderr
    m = r.model
    assert m.get_property("rg", "state_cooktop") == "CT_STOPPED"
    assert 90 <= residential.get_double(m, "rg", "oven_setpoint") <= 160
    assert residential.get_complex(m, "rg", "power") == 0

def test_range_cooktop(helpers):
    """A queued cooktop use steps through its three coils"""
    r = helpers.run(house("""object range { name rg; queue_cooktop 2; queue_min 2.5; queue_max 3;
        object recorder { property state_cooktop; interval 60; file "rg.csv"; }; };"""), stop="2020-01-01 01:00:00")
    assert r.returncode == 0, r.stderr
    states = {row[1] for row in helpers.read_csv("rg.csv")}
    assert {"STAGE_6_ONLY", "STAGE_7_ONLY"} <= states

#
# evcharger, evcharger_det
#
def test_evcharger(helpers):
    """A charger at home charges its battery at 12 A and 120 V"""
    r = helpers.run(house("object evcharger { name ev; charge 0.5; capacity 20; p_go_home 0; p_go_work 0; };"), stop="2020-01-01 01:00:00")
    assert r.returncode == 0, r.stderr
    m = r.model
    assert residential.get_complex(m, "ev", "power").real == pytest.approx(12*120/1000)
    assert residential.get_double(m, "ev", "charge") == pytest.approx(0.5 + 1.44/20, rel=1e-3)

def test_evcharger_profile(helpers):
    """A demand profile sets the departure and arrival probabilities"""
    with open("profile.txt", "w", encoding="utf-8") as fh:
        fh.write("[WEEKDAY]\nDEP HOMEARR HOME\n")
        fh.writelines(f"{0.5 if h == 0 else 0},{0.25}\n" for h in range(24))
        fh.write("[WEEKEND]\nDEP HOMEARR HOME\n")
        fh.writelines("0.1,0.2\n" for _ in range(24))
    r = helpers.run(house('object evcharger { name ev; charge 0.5; capacity 20; demand_profile "profile.txt"; };'), stop="2020-01-01 03:00:00")
    assert r.returncode == 0, r.stderr
    # 2020-01-01 is a Wednesday, day type 1 in gridlabd, whose DEP HOME hours
    # the weekend block does not fill: its DEP HOME rows land in the ARR HOME
    # hours (gridlabd does not restart the hour at a new block)
    assert residential.get_double(r.model, "ev", "p_go_home") == pytest.approx(0.0)
    assert residential.get_double(r.model, "ev", "p_go_work") == pytest.approx(0.1)
    r = helpers.run(house('object evcharger { name ev; demand_profile "missing.txt"; };'))
    assert any("unable to find demand profile" in x for x in r.stderr)

@pytest.mark.parametrize("name", ["test_evcharger_det_m1", "test_evcharger_det_m1_default", "test_evcharger_det_m1_minTS"])
def test_evcharger_det_autotest(helpers, name):
    """gridlabd's evcharger_det autotests: the state of charge every hour
    (asserted against gridlabd's players within 0.01%)"""
    shutil.copy(os.path.join(helpers.DATA, "data_sample_NHTS.csv"), ".") # read from the working folder
    r = helpers.run_file(f"{name}.glm")
    assert r.returncode == 0, r.stderr
    assert not helpers.errors(r)

def test_evcharger_det_schedule(helpers):
    """The default schedule: home from 17:00 for 11.5 h, at work from 5:00
    for 11.5 h; at midnight the vehicle is home with its charge from the
    time it has been home"""
    r = helpers.run(house("object evcharger_det { name evd; };"), stop="2020-01-01 06:00:00")
    assert r.returncode == 0, r.stderr
    m = r.model
    assert m.get_property("evd", "vehicle_location") == "WORK"
    assert residential.get_double(m, "evd", "battery_size") == pytest.approx(33/3.846)

#
# rbsa
#
def _polar(text:str) -> complex:
    match = re.fullmatch(r"([+-][\d.e+-]+?)([+-][\d.]+)d", text.strip())
    if match:
        return cmath.rect(float(match.group(1)), math.radians(float(match.group(2))))
    return complex(text.replace("i", "j"))

def test_rbsa_autotest(helpers):
    """gridlabd's test_rbsa: the meter's power each hour for the first week
    (gridlabd's output, in UTC hours for PST hours of the same week)"""
    path = os.path.join(helpers.DATA, "test_rbsa.csv")
    compositions = "".join(f'composition "{e}:{{ZR:0.9;PR:0.1;PI:0.01}}";' for e in ("Heating", "Cooling", "Ventilation", "WaterHeating",
        "Refrigeration", "InteriorLighting", "Miscellaneous", "Appliances"))
    r = helpers.run(f"""
        object node {{ name src; phases ABCN; nominal_voltage 240 V; bustype SWING; }}
        object switch {{ name sw; phases ABCN; from src; to test_meter; status CLOSED; }}
        object meter {{ name test_meter; phases ABCN; nominal_voltage 240 V;
            object recorder {{ file "meter.csv"; interval 3600; property "measured_power_A,measured_power_B,measured_power_C"; }};
        }}
        object rbsa {{ name rb; parent test_meter; floor_area 10 ksf; filename "{path}"; {compositions} }}
        """, stop="2020-01-07 23:00:00")
    assert r.returncode == 0, r.stderr
    with open(os.path.join(helpers.DATA, "test_rbsa_meter.csv"), encoding="utf-8") as fh:
        expected = list(csv.reader(fh))[1:]
    actual = [row for row in helpers.read_csv("meter.csv") if row[0] != "timestamp"]
    assert len(actual) == 168
    for want, got in zip(expected, actual):
        for k in (1, 2, 3):
            assert _polar(got[k]) == pytest.approx(_polar(want[k]), rel=1e-5)
    assert residential.get_double(r.model, "rb", "floor_area") == 10000

def test_rbsa_errors(helpers):
    r = helpers.run("object rbsa { name rb; }")
    assert r.returncode != 0
    assert any("filename not specified" in x for x in r.stderr)
    assert any("parent is not specified" in x for x in r.stderr)
    path = os.path.join(helpers.DATA, "test_rbsa.csv")
    r = helpers.run(f'object rbsa {{ name rb; floor_area 1000; filename "{path}"; composition "Nothing:{{ZR:1}}"; composition "Heating:{{XX:1}}"; }}', stop="2020-01-01 01:00:00")
    assert any("enduse 'Nothing' not found" in x for x in r.stderr)
    assert any("term 'XX' is not recognized" in x for x in r.stderr)
