"""Class `diesel_dg`: engine values, output, and errors"""

import math

import pytest

from arras import exitcodes
from pypower._common import get_double, get_complex

from conftest import run, errors, warnings

MODULES = "module powerflow;\nmodule generators;"

ENGINE = """cylinders 1; stroke 2; pressure 3; speed 360 1/min; torque 680 N*m; time_operation 20 min; fuel 1.56 kg;
    w_coolingwater 160 kg; inlet_temperature 32 degC; outlet_temperature 57 degC; air_fuel 30 kg; room_temperature 27 degC;
    exhaust_temperature 310 degC; cylinder_length 0.29 m; cylinder_radius 0.21 m; calotific_fuel 44000 kJ/kg;
    steam_exhaust 1.3 kg; specific_heat_steam 2.093 kJ/kg/K; specific_heat_dry 1.01 kJ/kg/K;"""

FEEDER = """object node {{ name n1; phases ABCN; nominal_voltage 277.13; bustype SWING; }}
object link {{ name l1; from n1; to m1; phases ABCN; }}
object meter {{ name m1; phases ABCN; nominal_voltage 277.13; }}
object diesel_dg {{ name dg; parent m1; {settings} }}
"""

def test_engine():
    """The engine values of the gridlabd autotest's inputs"""
    m, r = run(FEEDER.format(settings=f"Gen_mode CONSTANTPQ; Gen_type SYNCHRONOUS; pf 1; {ENGINE}"), modules=MODULES)
    assert r.returncode == exitcodes.SUCCESS, r.stderr
    ihp = (100000/60)*(3*0.29*(3.1416/4)*0.21*0.21*360*1)
    bhp = 2*3.1416*(360/2)*(680/1)/60
    supplied = 1.56*44000
    cooling = 160*4.187*(57 - 32)
    mass = 1.56*30 - 1.3*1.56
    exhaust = mass*1.01*(310 - 27)
    steam = (1.3*1.56)*(4.187*(100 - 27) + 2257.9 + 2.093*(310 - 100))
    for prop, value in (("indicated_hp", ihp), ("brake_hp", bhp), ("thermal_efficiency", bhp/ihp*100),
            ("energy_supplied", supplied), ("heat_equivalent_ip", ihp*20*60/1000), ("energy_coolingwater", cooling),
            ("mass_exhaustgas", mass), ("energy_exhaustgas", exhaust), ("energy_steam", steam),
            ("total_energy_exhaustgas", exhaust + steam),
            ("unaccounted_energyloss", supplied - ihp*20*60/1000 - cooling - exhaust - steam), ("Pconv", bhp)):
        assert get_double(m, "dg", prop) == pytest.approx(value, rel=1e-12), prop
    assert warnings(r) == ["dg: Generator power not specified, defaulting to 12 KVA",
        "dg: Generator voltage not specified, defaulting to 480 V"]

def test_output_replaces_parent_current():
    """The output, limited to Max_P/3 per phase, replaces the parent's currents"""
    m, r = run(FEEDER.format(settings=f"Gen_mode CONSTANTPQ; Gen_type SYNCHRONOUS; pf 1; {ENGINE}"), modules=MODULES)
    assert r.returncode == exitcodes.SUCCESS, r.stderr
    total = get_complex(m, "dg", "TotalOutputPow")
    assert 0.9*11000 < total.real < 11000
    assert get_double(m, "dg", "TotalRealPow") == total.real
    for x in "ABC":
        assert get_complex(m, "m1", f"current_{x}") == get_complex(m, "dg", f"current_{x}")
    assert get_double(m, "dg", "GenElecEff") == pytest.approx(total.real/get_double(m, "dg", "Pconv")*100)

def test_cvr_kd2():
    """CVR_Kd2 becomes 1 when CVR_Kd1 is 0"""
    m, r = run("object diesel_dg { name dg; Gen_mode CONSTANTE; CVR_Kd1 0; CVR_Kd2 0; Rated_V 480; }")
    assert r.returncode == exitcodes.SUCCESS, r.stderr
    assert get_double(m, "dg", "CVR_Kd2") == 1
    assert "dg: diesel_dg:0 dg - cannot set both Kd1 and Kd2 as 0 for the CVR conntrol! Have changed Kd2 to be 1" in warnings(r)

@pytest.mark.parametrize("settings,message", [
    ("", "Generator control mode is not specified"),
    ("Gen_mode CONSTANTP;", "Generator control mode, CONSTANTP is not implemented yet."),
    ("Gen_mode CONSTANTPQ; Gen_type DYN_SYNCHRONOUS;", "diesel_dg:dg - DYN_SYNCHRONOUS generators (deltamode) are not supported yet"),
])
def test_errors(settings, message):
    """Mode errors"""
    _, r = run(f"object diesel_dg {{ name dg; {settings} }}")
    assert r.returncode == exitcodes.INIERR
    assert errors(r)[0] == f"init_diesel_dg(obj=0;dg): {message}"

def test_parent_errors():
    """The parent is a three-phase powerflow node, load, or meter"""
    _, r = run("object meter { name m1; phases AN; nominal_voltage 277; bustype SWING; }\nobject diesel_dg { name dg; parent m1; Gen_mode CONSTANTE; }", modules=MODULES)
    assert errors(r)[0] == "init_diesel_dg(obj=1;dg): The diesel_dg object must be connected to all three phases. Please make sure the parent object has all three phases."
    _, r = run("object diesel_dg { name dg0; Gen_mode CONSTANTE; }\nobject diesel_dg { name dg; parent dg0; Gen_mode CONSTANTE; }", modules=MODULES)
    assert errors(r)[0] == "init_diesel_dg(obj=1;dg): diesel_dg:dg only supports a powerflow node/load/meter or no object as its parent at this time"

def test_no_parent_voltages():
    """Without a parent the default voltages use Rated_V before its default"""
    m, r = run("object diesel_dg { name dg; Gen_mode CONSTANTPQ; Gen_type SYNCHRONOUS; pf 1; cylinders 1; stroke 2; speed 360; torque 680; }")
    assert r.returncode == exitcodes.SUCCESS, r.stderr
    assert get_complex(m, "dg", "voltage_A") == 0
    assert math.isnan(get_double(m, "dg", "TotalRealPow"))
