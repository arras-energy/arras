"""The gridlabd `commercial` module autotests, ported to `arras`

Each GLM file in `data/` is a gridlabd autotest from
`module/commercial/autotest/` with the changes listed in
`data/README.md`. Files whose name ends in `_err` must fail their
initialization with gridlabd's message; files whose name ends in `_opt`
are run without checking the result, as gridlabd's validation does; the
others must succeed without errors. Each runs in its own empty folder.
"""

import os
import csv
import glob

import pytest

from arras import exitcodes
from arras.runner import Runner

from commercial_helpers import DATA, copy_data, errors

TESTS = sorted(os.path.basename(x) for x in glob.glob(os.path.join(DATA, "test_*.glm")))

ERRORS = {
    "test_commercial_cooling_cop_sanity_err.glm": "cooling cop is not negative",
    "test_commercial_exterior_ua_sanity_err.glm": "exterior UA is not valid",
    "test_commercial_floor_area_sanity_err.glm": "floor area is not valid",
    "test_commercial_floor_height_sanity_err.glm": "floor height is not valid",
    "test_commercial_heating_cop_sanity_err.glm": "heating cop is not positive",
    "test_commercial_hvac_heat_cap_sanity_err.glm": "heating capacity is not positive",
    "test_commercial_interior_mass_sanity_err.glm": "interior mass is not valid",
    "test_commercial_interior_ua_sanity_err.glm": "interior UA is not valid",
    "test_commercial_temp_deadband_sanity_err.glm": "control setpoint deadpoint is invalid",
    "test_commercial_temp_setpoints_sanity_err.glm": "thermostat deadband causes heating/cooling turn-off points to overlap",
}
"""First error of each `_err` autotest (after `init_office(obj=0;unnamed): `)"""

WARNINGS = {"test_parking.glm": ["WARNING [INIT]: load:2: Node:load:2 is parented to a swing node and will get folded into it."]}
"""Warnings that autotests give (from `powerflow`)"""

def autotest(file:str) -> Runner:
    """Run an autotest in the working folder, with the data copied there"""
    copy_data(os.getcwd())
    return Runner(file)

def _csv(file:str) -> list[list[str]]:
    with open(file, encoding="utf-8") as fh:
        return list(csv.reader(fh))

def check_ceus() -> None:
    """The CEUS autotest writes every hour of a month for each building,
    with the three phases equal and positive real power"""
    data = _csv("test_ceus_small_office.csv")
    assert len(data) == 31*24 + 1
    assert all(float(x[4]) > 0 and x[1] == x[2] == x[3] for x in data)

def check_parking() -> None:
    """The parking autotest's ventilation and charger powers of the year
    are gridlabd's for every hour (the lighting is checked in
    `test_commercial_parking`)"""
    from test_commercial_parking import real # pylint: disable=import-outside-toplevel
    out, ref = _csv("test_parking.csv")[1:], _csv("test_parking_reference.csv")[1:]
    assert len(ref) == 366*24
    assert len(out) == len(ref) + 1     # arras also records at the stop time
    for a, b in zip(out, ref):
        assert [real(x) for x in a[2:4]] == pytest.approx([float(x) for x in b[2:4]], abs=0.5), a[0]

CHECKS = {
    "test_ceus.glm": check_ceus,
    "test_parking.glm": check_parking,
    "test_commercial_hvac_ECON_load_opt.glm": None,
}
"""Further checks of autotests (`None`: an `_opt` autotest that must
succeed, as it does in `arras`)"""

def test_files():
    """Every gridlabd autotest of the commercial module is ported"""
    assert len(TESTS) == 38
    assert set(ERRORS) == {x for x in TESTS if x.endswith("_err.glm")}

@pytest.mark.parametrize("file", TESTS)
def test_autotest(file):
    """Each autotest succeeds, or fails with the expected first error"""
    runner = autotest(file)
    if file.endswith("_err.glm"):
        assert runner.returncode == exitcodes.INIERR, runner.stderr
        assert errors(runner)[0] == f"ERROR [INIT]: init_office(obj=0;unnamed): {ERRORS[file]}"
    elif not file.endswith("_opt.glm") or file in CHECKS:
        assert runner.returncode == exitcodes.SUCCESS, runner.stderr
        assert runner.stderr == WARNINGS.get(file, [])
    if CHECKS.get(file):
        CHECKS[file]()
