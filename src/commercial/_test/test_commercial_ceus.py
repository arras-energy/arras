"""Class `ceus`"""

import os
import cmath
import shutil

import pytest

from commercial.ceus import apply_sensitivity, get_index, new_component, DATASIZE
from commercial._common import get_double, get_complex, object_state

from commercial_helpers import DATA, model, run, errors, warnings

DAYTYPES = ("WEEKDAY", "SATURDAY", "SUNDAY", "HOLIDAY")

def write_ceus(file:str="test.csv", rows:int=DATASIZE, enduses:tuple=("Heating", "Lighting"), value=None, extra:str="") -> str:
    """Write a CEUS file whose values are `value(row, column)` (default:
    the row number plus the column number divided by 10)"""
    value = value or (lambda row, col: row + col/10)
    with open(file, "w", encoding="utf-8") as fh:
        fh.write(",".join(("Month", "Daytype", "Hour") + enduses) + "\n")
        for row in range(rows):
            month, daytype, hour = row//96 + 1, DAYTYPES[(row//24) % 4], row % 24
            fh.write(",".join([str(month), daytype, str(hour)] + [f"{value(row, k)}" for k in range(len(enduses))]) + extra + "\n")
    return file

METER = """
    module powerflow;
    object meter { name main; bustype SWING; phases ABCN; nominal_voltage 120; }
"""

def ceus(body:str, parent:str="main") -> str:
    """GLM of a ceus object"""
    return f"object ceus {{ name bldg; {'parent ' + parent + ';' if parent else ''} {body} }}"

#
# Files
#
def test_real_file():
    """A CEUS file of the autotests has its end uses and 1152 rows"""
    shutil.copy(os.path.join(DATA, "FCZ01_SOFF.csv"), ".")
    m = run(METER + ceus('filename "FCZ01_SOFF.csv"; floor_area 10 ksf; composition "Heating:{ZR:0.9;PR:0.1}";')).model
    data = object_state(m, "bldg")["data"]
    assert "Heating" in data.enduses and "Month" not in data.enduses
    assert all(len(x) == DATASIZE for x in data.enduses.values())
    with open("FCZ01_SOFF.csv", encoding="utf-8") as fh:
        header = fh.readline().strip().split(",")
        first = fh.readline().strip().split(",")
    assert data.enduses[header[3]][0] == float(first[3])

def test_file_shared(capsys):
    """Objects naming the same file share one copy (gridlabd's verbose
    message for the second)"""
    write_ceus()
    r = run(METER + ceus('filename "test.csv"; floor_area 1000; composition "Heating:{PR:1}";')
        + 'object ceus { name other; parent main; filename "test.csv"; floor_area 1000; composition "Lighting:{PR:1}"; flags VERBOSE; }',
        "--verbose")
    assert r.returncode == 0, r.stderr
    st1, st2 = object_state(r.model, "bldg"), object_state(r.model, "other")
    assert st1["data"] is st2["data"]
    assert any("other: file 'test.csv' already loaded" in x for x in r.stdout + r.stderr + [capsys.readouterr().out])

@pytest.mark.parametrize("make,message", [
    (lambda: None, "bldg: file 'test.csv' not found"),
    (lambda: write_ceus(enduses=tuple(f"E{k}" for k in range(30))), "bldg: too many columns of data in file 'test.csv' (maximum is 32)"),
    (lambda: write_ceus(value=lambda r, c: "x" if r == 5 else 1), "bldg: error parsing data in 'test.csv' line 6 column 4"),
    (lambda: write_ceus(extra=",1"), "bldg: too many columns of data in 'test.csv' at line 1"),
    (lambda: write_ceus(rows=DATASIZE + 1), "bldg: ignore extra data in 'test.csv' after '13,WEEKDAY,0,1152.0,1152.1'"),
])
def test_file_errors(make, message):
    """A file that is missing or not valid fails the initialization with
    gridlabd's message"""
    make()
    r = run(METER + ceus('filename "test.csv"; floor_area 1000; composition "Heating:{PR:1}";'))
    assert r.returncode == 6
    assert any(x.endswith(message) for x in errors(r)), r.stderr

def test_file_bad_daytype():
    """A day type that is not one of the codes fails"""
    write_ceus()
    with open("test.csv", encoding="utf-8") as fh:
        text = fh.read().replace("SATURDAY", "SAT", 1)
    with open("test.csv", "w", encoding="utf-8") as fh:
        fh.write(text)
    r = run(METER + ceus('filename "test.csv"; floor_area 1000; composition "Heating:{PR:1}";'))
    assert r.returncode == 6
    assert any("'SAT' is not a valid daytype code" in x for x in errors(r))

def test_file_short():
    """A file with fewer rows writes gridlabd's error; the run goes on and
    ends with RUNERR"""
    write_ceus(rows=100)
    r = run(METER + ceus('filename "test.csv"; floor_area 1000; composition "Heating:{PR:1}";'))
    assert r.returncode == 5
    assert any(x.endswith("bldg: missing data in CEUS file 'test.csv' (only 100 records found, expected 1152") for x in errors(r))

def test_no_filename():
    """An object without a file fails with gridlabd's message"""
    r = run(METER + ceus("floor_area 1000;"))
    assert r.returncode == 6
    assert errors(r)[0] == "ERROR [INIT]: init_ceus(obj=1;bldg): bldg: filename not specified"

#
# Compositions
#
def test_composition_terms():
    """Terms are case-insensitive and set the component's fields and
    sensitivities; `Oh` is the documentation's `O`"""
    write_ceus()
    m = run(METER + ceus('filename "test.csv"; floor_area 1000; composition "Heating:{zr:0.5;PR:0.4;Pi:0.1;Th:-100;Th0:50;Th1:20;Oh:2;Area:0.5;Electric:0.8}";'
        'composition "Lighting:{Ir:1}";')).model
    heating, lighting = object_state(m, "bldg")["components"]
    assert (heating["enduse"], heating["Zr"], heating["Pr"], heating["Pi"]) == ("Heating", 0.5, 0.4, 0.1)
    assert heating["heating"] == {"slope": -100, "base": 0, "intercept": 0, "min": 50, "max": 20}
    assert heating["occupancy"]["slope"] == 2
    assert (heating["fraction"], heating["electric"]) == (0.5, 0.8)
    assert (lighting["enduse"], lighting["Ir"], lighting["fraction"], lighting["electric"]) == ("Lighting", 1, 1, 1)

@pytest.mark.parametrize("composition,message", [
    ("Heating:ZR:1", "bldg: composition 'Heating:ZR:1' is not formatted correctly (expected 'enduse:{component:factor;...}')"),
    ("Heating:{ZR:1},Heating:{PR:1}", "bldg: composition 'Heating' has already been specified"),
    ("Cooling:{ZR:1}", "bldg: composition 'Cooling' was not added"),
    ("Heating:{ZR}", "bldg: unable to parse term 'ZR' of enduse 'Heating' "),
    ("Heating:{XX:1}", "bldg: unable to set term 'XX:1' of enduse 'Heating' "),
])
def test_composition_errors(composition, message):
    """A composition that is not valid fails with gridlabd's message"""
    write_ceus()
    r = run(METER + ceus(f'filename "test.csv"; floor_area 1000; composition "{composition}";'))
    assert r.returncode == 6
    assert any(x.endswith(message) for x in errors(r)), r.stderr
    if "XX" in composition:
        assert any(x.endswith("bldg: term 'XX' is not recognized") for x in errors(r))
    if "Cooling" in composition:
        assert any("unable to add composition 'ZR:1' -- enduse 'Cooling' not found" in x for x in warnings(r))

#
# Sensitivities and time
#
def test_apply_sensitivity():
    """`(x - base) slope + intercept`, with `x` held in a valid domain"""
    s = new_component("x")["cooling"]
    assert apply_sensitivity(s, 80.0) == 0
    s.update(slope=100.0, min=70.0, max=100.0)
    assert apply_sensitivity(s, None) == 0
    assert apply_sensitivity(s, 80.0) == 8000
    assert apply_sensitivity(s, 50.0) == 7000
    assert apply_sensitivity(s, 120.0) == 10000
    s.update(slope=-100.0, base=55.0, intercept=10.0, min=20.0, max=50.0)
    assert apply_sensitivity(s, 30.0) == pytest.approx((30 - 55)*-100 + 10)
    assert apply_sensitivity(s, 60.0) == pytest.approx((50 - 55)*-100 + 10)
    s.update(min=50.0, max=20.0)
    assert apply_sensitivity(s, 60.0) == pytest.approx((60 - 55)*-100 + 10)

def test_get_index():
    """The row of a local time: month, day type, hour"""
    m = model("", timezone="America/Los_Angeles")
    ts = m.globals.timestamp_from_string
    assert get_index(m, ts("2018-01-01 00:00:00")) == 0             # Monday
    assert get_index(m, ts("2018-01-06 13:00:00")) == 24 + 13       # Saturday
    assert get_index(m, ts("2018-01-07 23:00:00")) == 48 + 23       # Sunday
    assert get_index(m, ts("2018-12-25 05:00:00")) == 11*96 + 5     # Tuesday (holidays are not used)

#
# Loads
#
def test_loads_and_totals():
    """The per-phase ZIP powers go to the parent meter in its units and the
    totals use the voltage ratio's magnitude"""
    write_ceus(value=lambda r, c: 3.0 if c == 0 else 0.0)
    r = run(METER + ceus('filename "test.csv"; floor_area 1000; composition "Heating:{ZR:0.5;ZI:0.1;IR:0.2;PR:0.3;PI:0.05}";'),
        start="2018-01-01 00:00:00", timezone="America/Los_Angeles")
    assert r.returncode == 0, r.stderr
    m = r.model
    scalar = 3.0*1000/3
    z, i, p = complex(0.5, 0.1)*scalar, complex(0.2, 0)*scalar, complex(0.3, 0.05)*scalar
    for k, x in enumerate("ABC"):
        vnom = cmath.rect(120, (0, -2*cmath.pi/3, 2*cmath.pi/3)[k])
        assert get_complex(m, "main", f"power_{x}") == pytest.approx(p)
        assert get_complex(m, "main", f"current_{x}") == pytest.approx((i/vnom).conjugate())
        assert get_complex(m, "main", f"shunt_{x}") == pytest.approx(z.conjugate()/120**2)
        ratio = abs(get_complex(m, "main", f"voltage_{x}"))/120
        assert get_complex(m, "bldg", f"total_power_{x}") == pytest.approx(z*ratio**2 + i*ratio + p)
    total = sum(get_complex(m, "bldg", f"total_power_{x}") for x in "ABC")
    assert get_double(m, "bldg", "total_real_power") == pytest.approx(total.real)
    assert get_double(m, "bldg", "total_real_power") == pytest.approx(3000, rel=1e-3)

def test_composition_own_enduse():
    """A composition applies to its own end use only"""
    write_ceus(value=lambda r, c: (1.0, 5.0)[c])
    m = run(METER + ceus('filename "test.csv"; floor_area 300; composition "Lighting:{PR:1}";')).model
    assert get_complex(m, "bldg", "total_power_A") == pytest.approx(500)

def test_sensitivity_temperature():
    """A temperature sensitivity adds power per phase from the weather
    object's property, not scaled by `Area` or `Electric`"""
    write_ceus(value=lambda r, c: 0.0)
    m = run(METER + "class weather { double temperature[degF]; } object weather { name wx; temperature 80; }"
        + ceus('filename "test.csv"; floor_area 300; weather wx; composition "Heating:{PR:1;Tc:10;Tcb:70;Electric:0}";')).model
    assert get_complex(m, "bldg", "total_power_A") == pytest.approx(100)

def test_no_parent():
    """Without a parent: gridlabd's warning and the default voltages"""
    write_ceus(value=lambda r, c: 3.0)
    r = run(ceus('filename "test.csv"; floor_area 300; composition "Heating:{ZR:1}";', parent=""))
    assert r.returncode == 0, r.stderr
    assert "WARNING [INIT]: bldg: parent is not specified -- using default voltages" in r.stderr
    assert get_complex(r.model, "bldg", "total_power_A") == pytest.approx(300)

def test_parent_not_meter():
    """A parent that is not a meter: gridlabd's warnings for the links
    that are missing"""
    write_ceus(value=lambda r, c: 3.0)
    r = run("object office { name hq; }" + ceus('filename "test.csv"; floor_area 300; composition "Heating:{PR:1}";', parent="hq"))
    assert "WARNING [INIT]: bldg: parent is not a meter -- using default voltages if necessary" in r.stderr
    assert "WARNING [INIT]: bldg: unable to link property 'voltage_A' in object 'hq'" in r.stderr

def test_floor_area_warning():
    """A floor area that is not positive is 0, with gridlabd's warning"""
    write_ceus()
    r = run(METER + ceus('filename "test.csv"; floor_area -5; composition "Heating:{PR:1}";'))
    assert "WARNING [INIT]: bldg: zero or negative floor area disables the load composition model" in r.stderr
    assert get_double(r.model, "bldg", "floor_area") == 0

def test_hourly_events():
    """The object synchronizes at the top of each hour"""
    write_ceus()
    r = run(METER + ceus('filename "test.csv"; floor_area 300; composition "Heating:{PR:1}";'), stop="2020-01-01 05:30:00")
    assert r.returncode == 0, r.stderr
    assert r.steps == 6

def test_presync_clears_parent():
    """The parent's loads are cleared before each sync adds them again"""
    write_ceus(value=lambda r, c: 3.0)
    m = run(METER + ceus('filename "test.csv"; floor_area 300; composition "Heating:{PR:1}";'), stop="2020-01-01 02:00:00").model
    assert get_complex(m, "main", "power_A") == pytest.approx(300)

def test_filename_value():
    """`filename` reads the object's own file"""
    write_ceus()
    write_ceus("other.csv")
    m = run(METER + ceus('filename "test.csv"; floor_area 300; composition "Heating:{PR:1}";')
        + 'object ceus { name b2; parent main; filename "other.csv"; floor_area 300; composition "Heating:{PR:1}"; }').model
    assert m.get_property("bldg", "filename").strip('"') == "test.csv"
    assert m.get_property("b2", "filename").strip('"') == "other.csv"
