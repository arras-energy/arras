"""Class `parking`"""

import os
import csv

import pytest

from arras.runner import Runner

from commercial._common import get_complex, get_double

from commercial_helpers import DATA, copy_data, run, errors

def real(text:str) -> float:
    """Real part of a recorded complex value (`10000+100j`) or a number"""
    text = text.strip()
    for k in range(1, len(text)):
        if text[k] in "+-" and text[k-1] not in "eE":
            return float(text[:k])
    return float(text.rstrip("ij"))

def rows(file:str) -> list[list[str]]:
    """Data rows of a CSV file (the header left out)"""
    with open(file, encoding="utf-8") as fh:
        return list(csv.reader(fh))[1:]

def parking_run(tmp_path, threshold:str|None=None, stop:str="2020-02-01 00:00:00") -> Runner:
    """Run `test_parking.glm` until `stop`, with a nightlight threshold"""
    copy_data(str(tmp_path))
    with open(os.path.join(DATA, "test_parking.glm"), encoding="utf-8") as fh:
        glm = fh.read().replace('stoptime "2021-01-01 00:00:00"', f'stoptime "{stop}"')
    if threshold:
        glm = glm.replace('nightlight_threshold "5 W/m^2"', f'nightlight_threshold "{threshold}"')
    with open("parking.glm", "w", encoding="utf-8") as fh:
        fh.write(glm)
    return Runner("parking.glm")

def test_reference_with_gridlabd_threshold(tmp_path):
    """With the threshold that gridlabd's comparison of numbers amounts to
    (5 W/sf, 53.8 W/m^2), every power of a month is gridlabd's"""
    r = parking_run(tmp_path, "53.8196 W/m^2")
    assert r.returncode == 0, r.stderr
    out = rows("test_parking.csv")
    ref = rows("test_parking_reference.csv")[:len(out)]
    assert len(out) == 31*24 + 1
    for a, b in zip(out, ref):
        assert [real(x) for x in a[1:]] == pytest.approx([float(x) for x in b[1:]], abs=0.5), a[0]

def test_reference_lighting_difference(tmp_path):
    """With the documented comparison of insolations, only the lighting of
    the hours that gridlabd lit and that have some sun differ"""
    r = parking_run(tmp_path)
    assert r.returncode == 0, r.stderr
    out = rows("test_parking.csv")
    ref = rows("test_parking_reference.csv")[:len(out)]
    differ = 0
    for a, b in zip(out, ref):
        assert [real(x) for x in a[2:4]] == pytest.approx([float(x) for x in b[2:4]], abs=0.5), a[0]
        if real(a[1]) != float(b[1]):
            differ += 1
            assert (real(a[1]), float(b[1])) == (0, 10000), a[0]
    assert 0 < differ < len(out)//4

def test_parent_load():
    """The parent load's base powers are a third of the total's real part"""
    r = run("""
        module powerflow;
        object meter { name m; bustype SWING; phases ABC; nominal_voltage 480;
            object load { name ld; phases ABC; nominal_voltage 480;
                object parking { name p; lighting_nightonly FALSE; lighting_capacity 10+1j kVA;
                    ventilation_power 5 kVA; charger_unit_power 6+0.6j kVA; charger_active 2; };
            };
        }
        """)
    assert r.returncode == 0, r.stderr
    m = r.model
    assert get_complex(m, "p", "charger_power") == pytest.approx(complex(12000, 1200))
    assert get_complex(m, "p", "total_power") == pytest.approx(complex(27000, 2200))
    for x in "ABC":
        assert get_double(m, "ld", f"base_power_{x}") == pytest.approx(9000)

@pytest.mark.parametrize("hour,lit", [(17, False), (18, True), (23, True), (0, True), (5, True), (6, False), (12, False)])
def test_night_hours_without_weather(hour, lit):
    """Without weather, lights are on from 6pm to 6am local time"""
    m = run(f"object parking {{ name p; lighting_capacity 10 kVA; }}",
        start=f"2020-01-01 {hour:02d}:00:00", timezone="America/Los_Angeles").model
    assert get_complex(m, "p", "lighting_power") == (10000 if lit else 0)

@pytest.mark.parametrize("glm,message", [
    ("object office { name hq; object parking { }; }", "parking:1: 'parent' is not a load object"),
    ("object office { name hq; } object parking { weather hq; }", "parking:1: 'weather' is not a climate object"),
])
def test_init_errors(glm, message):
    """A parent that is not a load or a weather object that is not a
    climate fails with gridlabd's message"""
    r = run(glm)
    assert r.returncode == 6
    assert errors(r)[0] == f"ERROR [INIT]: init_parking(obj=1;unnamed): {message}"
