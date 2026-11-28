"""Class `windturb_dg`: presets, weather, power curve, outputs, and errors"""

import math

import pytest

from arras import exitcodes
from pypower._common import get_double, get_complex

from conftest import run, errors, warnings

MODULES = "module powerflow;\nmodule generators;"

FEEDER = """object node {{ name n1; phases ABCN; nominal_voltage {vnom}; bustype SWING; }}
object link {{ name l1; from n1; to m1; phases ABCN; }}
object meter {{ name m1; phases ABCN; nominal_voltage {vnom}; }}
{extra}
object windturb_dg {{ name wt; parent m1; {turbine} }}
"""

def turbine(settings, vnom=346.41, extra="", **kwargs):
    """Run a turbine on a meter fed from a swing node"""
    kwargs.setdefault("modules", MODULES)
    return run(FEEDER.format(vnom=vnom, extra=extra, turbine=settings), **kwargs)

def cp_curve(ws, cut_in, maxcp, rated, cp_max, cp_rated):
    """The coefficient of performance curve of Malinga et al."""
    m00, m01 = (maxcp/cut_in - 1)**2, (maxcp/cut_in - 1)**3
    m10, m11, m12 = (maxcp/rated - 1)**2, (maxcp/rated - 1)**3, 1 - cp_rated/cp_max
    det = m00*m11 - m01*m10
    f, g = (m11 - m01*m12)/det, (m00*m12 - m10)/det
    return cp_max*(1 - f*(maxcp/ws - 1)**2 - g*(maxcp/ws - 1)**3)

def test_preset_and_static_weather():
    """A preset sets the turbine; without climate the static values (with
    gridlabd's units) give the air density"""
    m, r = turbine("Turbine_Model GE_25MW;", vnom=398.37)
    assert r.returncode == exitcodes.SUCCESS, r.stderr
    assert warnings(r) == ["wt: windturb_dg (id:3)::init_climate(): no climate data found, using static data"]
    assert get_double(m, "wt", "blade_diam") == 100 and get_double(m, "wt", "blade_diameter") == 100
    assert get_double(m, "wt", "Rated_VA") == 2727000
    assert get_double(m, "wt", "pf") == 0.95 and get_double(m, "wt", "power_factor") == 0.95
    air = 100000*100*0.0289644/(8.31447*((0 - 32)*5/9 + 273.15))
    assert get_double(m, "wt", "air_density") == pytest.approx(air)
    wsadj = 8*math.log(100/0.055)/math.log(10/0.055)
    assert get_double(m, "wt", "WSadj") == pytest.approx(wsadj)
    assert get_double(m, "wt", "Cp") == pytest.approx(cp_curve(wsadj, 3.5, 8.2, 12.5, 0.28, 0.275))
    assert get_double(m, "wt", "P_converted") == get_double(m, "wt", "Pconv")

def test_climate_and_power_curve():
    """With a climate object: hub wind speed, the general Cp curve, the
    gearbox efficiency, and the output posted to the meter"""
    m, r = turbine("Turbine_Model GENERIC_SYNCH_MID;", vnom=277.13,
        extra='object climate { name w; tmyfile "WA-Yakima_Air_Terminal.tmy3"; }',
        modules="module climate;\nmodule powerflow;\nmodule generators;", timezone="America/Los_Angeles",
        start="2010-03-15 15:00:00")
    assert r.returncode == exitcodes.SUCCESS, r.stderr
    ws, press, temp = (get_double(m, "w", x) for x in ("wind_speed", "pressure", "temperature"))
    air = press*100*0.0289644/(8.31447*((temp - 32)*5/9 + 273.15))
    wsadj = ws*math.log(30/0.055)/math.log(10/0.055)
    assert 3.5 < wsadj < 14.5
    cp = cp_curve(wsadj, 3.5, 7, 14.5, 0.302, 0.302 - 0.05)
    pwind = 0.5*air*math.pi*(23.2/2)**2*wsadj**3
    pconv = pwind*cp  # no gearbox (q = 0)
    assert get_double(m, "wt", "Cp") == pytest.approx(cp, rel=1e-9)
    assert get_double(m, "wt", "Pconv") == pytest.approx(pconv, rel=1e-6)
    total = complex(get_double(m, "wt", "TotalRealPow"), get_double(m, "wt", "TotalReacPow"))
    assert 0 < total.real < pconv
    assert get_complex(m, "m1", "measured_power") == pytest.approx(-total, rel=1e-6)
    for x in "ABC":
        assert abs(get_complex(m, "m1", f"prerotated_current_{x}")) < 1e-9

def test_induction():
    """An induction generator in CONSTANTE solves its two-port equivalent"""
    m, r = turbine("Turbine_Model GENERIC_IND_LARGE; Gen_mode CONSTANTE;", vnom=346.41)
    assert r.returncode == exitcodes.SUCCESS, r.stderr
    assert m.get_property("wt", "Gen_type") == "INDUCTION"
    assert abs(get_complex(m, "wt", "current_A")) > 0
    assert "wt: init_windturb_dg (id:3,name:wt): Synchronous and induction generators in constant voltage mode has not been fully tested and my not work properly." in warnings(r)

def test_offline():
    """An offline turbine outputs nothing"""
    m, r = turbine("Gen_status OFFLINE;")
    assert r.returncode == exitcodes.SUCCESS, r.stderr
    assert get_complex(m, "wt", "power_A") == 0
    assert "wt: init_windturb_dg (id:3,name:wt): Generator is out of service!" in warnings(r)

@pytest.mark.parametrize("glm,message", [
    ("object windturb_dg { name wt; }", "init_windturb_dg(obj=0;wt): Unable to map phases property - ensure the parent is a powerflow:meter"),
    ("object meter { name m1; phases AN; nominal_voltage 346.41; bustype SWING; }\nobject windturb_dg { name wt; parent m1; }",
        "init_windturb_dg(obj=1;wt): The wind turbine model currently only supports a 3-phase connection, please check meter connection"),
    ("object node { name n1; phases ABCN; nominal_voltage 346.41; bustype SWING; }\nobject windturb_dg { name wt; parent n1; }",
        "init_windturb_dg(obj=1;wt): windturb_dg (id:1): Invalid parent object"),
    ("object meter { name m1; phases ABCN; nominal_voltage 346.41; bustype SWING; }\nobject windturb_dg { name wt; parent m1; Turbine_Model USER_DEFINED; }",
        "init_windturb_dg(obj=1;wt): turbine height cannot have a negative or zero value."),
])
def test_errors(glm, message):
    """Parent and model errors"""
    _, r = run(glm, modules=MODULES)
    assert r.returncode == exitcodes.INIERR
    assert errors(r)[0] == message
