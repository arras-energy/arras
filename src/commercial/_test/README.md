Testing
-------

From the repository root:

	python3 -m venv .venv
	. .venv/bin/activate
	pip install -e . pytest
	pytest src/commercial/_test

The package must be installed (editable or not), because `Model` finds the
module through the `arras.modules` entry point in `pyproject.toml`. The
tests use no network and no credentials, and finish in about a minute and
a half (most of it the year-long parking autotest).

`conftest.py` runs each test in an empty temporary folder with empty
`arras.oclass.Class.registry` and `arras.module.Module.registry`, and
ignores the `data` folder when collecting tests. `commercial_helpers.py`
provides `model()` and `run()` (GLM text after a clock and `module
commercial`), `copy_data()` (the data folder and the Yakima TMY3 file of
the `climate` tests), `errors()`, `warnings()`, and `player_values()`; it
is a module of its own because pytest loads every test folder's
`conftest.py` under the same name, and the `generators` tests import from
theirs. `commercial_msgs.py` is an event handler module for the message
tests.

test_commercial_module.py
-------------------------

The entry point registers the four classes in gridlabd's order, with
gridlabd's pass configurations, readiness levels, properties (in order),
units, keywords, and create() defaults; the globals are created in
gridlabd's order with its defaults; handlers need a running simulation;
messages follow the object and module flags.

test_commercial_solvers.py
--------------------------

`e2solve()` in each branch (dominant terms, signs, extremum and inflexion
before and after 0, Newton's method) gives a time that satisfies the
equation or `nan`; gridlabd's convergence counter is reproduced; C
arithmetic.

test_commercial_office.py
-------------------------

The schedule (the documented example, `*`, out of range, syntax errors),
`SetPowerFactor()`, defaults and autosizing (with the formulas), every
initialization check with gridlabd's message, `glazing` order, climate
linkage and the static climate, the mass temperature against the
gridlabd values of the autotest each second, end uses and `Qi`, each
thermostat mode, the economizer and cooling loads and COP, heating
cycles and energies, iterations at the same time, warnings, the
occupancy lag, and a sync error.

test_commercial_multizone.py
----------------------------

Ranks, the heat transfer amounts of one synchronization, and gridlabd's
errors for missing or wrong zones and UA.

test_commercial_ceus.py
-----------------------

CEUS files (a real file, sharing, every error), compositions (terms,
`Oh`, every error), sensitivities and domains, the row of a local time,
the loads given to the parent meter and the totals (computed in the
test), compositions on their own end use, a temperature sensitivity,
the parent warnings, floor area, hourly events, presync clearing, and
`filename`.

test_commercial_parking.py
--------------------------

A month of the parking autotest against gridlabd's reference output:
every value equal with the threshold that gridlabd's comparison amounts
to, and with the documented threshold only lighting hours that have some
sun differ; the parent load's base powers; the night hours without
weather; initialization errors.

test_commercial_autotest.py
---------------------------

Each ported gridlabd autotest (`data/`, see `data/README.md`): `_err`
tests fail with gridlabd's message, the others succeed without errors
(`_opt` tests are not checked, except the economizer test). The parking
autotest's ventilation and charger powers equal gridlabd's for every hour
of 2020; the CEUS autotest writes a month of positive, balanced loads.
