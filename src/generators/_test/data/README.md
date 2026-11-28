Test data
---------

gridlabd autotests of the `generators` module, from
`module/generators/autotest/` in arras-energy/gridlabd at master 076e78a
(2026-08-16), and their reference players.

| File | Source | Checks |
| ---- | ------ | ------ |
| `test_Vout_PV.glm` | autotest | a PWM inverter on a triplex meter with a solar array (Yakima, January morning): array `V_Out` against `solar_Vout.player` within 0.1 V |
| `test_Vout_PV_solar_no_Parent.glm` | autotest | the same array without a parent (static voltages) |
| `test_multipoint_inverter.glm` | autotest | a PWM inverter with the Xantrex multipoint efficiency curve and a fixed array at latitude tilt (Yakima, four June days): inverter `VA_Out` against `MPINV_OUT1.player` within 0.03 |
| `test_4quad_inv_modes_PF_PQ_default_efficiency.glm` | autotest | four-quadrant `CONSTANT_PQ` and `CONSTANT_PF` inverters (single-point efficiency): meter `measured_power` against `constantPQmeterPower_static_efficiency.player` and `constantPFmeterPower_static_efficiency.player` within 0.1, hourly for 25 hours |
| `test_4quad_inv_modes_PF_PQ_multipoint_efficiency.glm` | autotest | the same with the Xantrex multipoint curve and a solar array on the `CONSTANT_PF` inverter (`..._multi_efficiency.player`) |
| `test_solar_climate_default_playerval.glm` | autotest | a year of a flat plate array driven by players of Yakima insolation, temperature, and wind (`Yakima_*.player`): `VA_Out` against `solar_playerval_VA_Out.player` within 0.05; and an array with the static weather: `Insolation` and `VA_Out` against constants |
| `test_solar_parent_err.glm` | autotest | an array whose parent is a transformer fails at init |
| `test_diesel_dg.glm` | autotest | a `CONSTANTPQ` diesel generator on IEEE 13 node 671: `brake_hp` against `diesel_brake_hp.player` within 0.1 |
| `test_windturbine_NR.glm` | autotest | two wind turbines on IEEE 13 with the NR solver and `Standard_Weather.csv`: `power_out_real` against `windpower_assert.player` within 5000 W |
| `test_windturbine_FBS.glm` | autotest | the same with the FBS solver (solved with NR in `arras`, DESIGN.md 12.4) |
| `Standard_Weather.csv` | autotest folder, wind column divided by 0.44704 | the CSV weather of the windturbine tests |
| `*.player` (the ten reference and input players) | autotest folder, unchanged | the values the asserts compare |
| `test_4quad_*_pf_sched.player`, `*_output_power.player`, `*_output_var.player` | written by `port_autotests.py` | the hourly values of the autotests' schedules `pf_sched`, `output_power`, and `output_var` |
| `port_autotests.py` | written for these tests | ports the autotests: `python3 port_autotests.py <gridlabd>/module/generators/autotest` |

Changes made by `port_autotests.py`:

- `timezone EST+5EDT` becomes `timezone "America/New_York"`;
- the `wind_speed` column of `Standard_Weather.csv` is divided by 0.44704,
  because `arras` climate converts CSV wind speeds from mph to m/s while
  gridlabd copies the number (so the turbines see gridlabd's wind);
- object names with spaces or `/` get `_` instead; `object CLASS:N`
  becomes `object CLASS { name CLASS_N; ... }`, with references renamed;
  `neutral_strands N.000` becomes `N`;
- `timezone PST+8PDT` becomes `timezone "America/Los_Angeles"` and
  `timezone PST8` becomes `timezone "Etc/GMT+8"` (`arras` reads IANA zone
  names, decision 3.9);
- the clock's `timestamp` becomes `starttime` (see DESIGN.md, Known
  issues);
- `#set relax_naming_rules=1` is added where missing, since the models
  name nodes `645`;
- `#weather get` lines, `module residential;` (unused), and the unused
  "Misc objects" at the end of `test_multipoint_inverter.glm` (whose names
  contain spaces) are removed;
- player paths lose their `../` prefix;
- the schedule blocks are removed and each property set from a schedule
  (`power_factor pf_sched*1;`, `P_Out output_power*1;`, `Q_Out
  output_var*1;`) is set by a player of the schedule's hourly values
  instead, since `arras` does not read GLM schedules yet;
- in the four-quadrant tests, `const_pq_meter` is connected to node `645`
  by a link (`const_pq_link`) instead of being its child, because `arras`
  meters measure the current through the links of their top node (a child
  meter would measure the whole node, including the triplex branch).

The tests run with `GLPATH` set to this folder, which holds
`WA-Yakima_Air_Terminal.tmy3`.

Files copied from `arras-climate`
---------------------------------

The `climate` module moved to its own distribution,
[arras-energy/arras-climate](https://github.com/arras-energy/arras-climate)
(#93), with its tests and their data. The files that the tests of
`generators`, `residential`, and `commercial` read were copied here
unchanged from `src/climate/_test/data/` (`arras` commit b14ce00,
2026-11-28):

| File | Source | Size | Used by |
| ---- | ------ | ---- | ------- |
| `WA-Yakima_Air_Terminal.tmy3` | `arras-energy/gridlabd-weather`, `US/WA-Yakima_Air_Terminal.tmy3` (the file that `#weather get` downloads) | 1.7 MB | the autotests here (through `GLPATH`), `test_generators_solar.py`, `test_generators_windturb.py`, `test_generators_reference.py`; formerly `src/residential/_test/conftest.py` and `src/commercial/_test/commercial_helpers.py` (`arras-residential` and `arras-commercial` have their own copies since #97 and #99) |
| `reference/solar_position.csv`, `reference/solar_solpos.csv`, `reference/solar_ideal.csv` | written by gridlabd master 076e78a (`make_reference.py` in `arras-climate`, `src/climate/_test/data/reference/`): the `Insolation` of three `solar` objects every 15 minutes for two days with the Yakima weather | 6 kB each | `test_generators_reference.py` |

The originals stay in `arras-climate`, whose tests also use them, and
`arras-residential` and `arras-commercial` have copies of the TMY3 file
(#97, #99); update the copies together.

Not ported: the autotests that need the CA-Chino weather file
(`test_solar_tilt`, `test_solar_orientation`, `test_solar_shading`,
`test_solar_output_efficiency`) or
classes and modes not ported yet (`central_dg_control`, load following,
volt-VAr, voltage source); and `test_fqm_constant_pq`, whose feeder does
not converge in `arras` NR (#72) and whose meter is a child of a node (#65).
