Ported gridlabd autotests
-------------------------

The GLM files, players, tape files, and CEUS files of this folder are
gridlabd's `module/commercial/autotest/` (master 076e78a), all 38 GLM
files, with these changes, because of what `arras` reads:

- The `PST+8PDT`, `US/CA/Los Angeles`, and `US/CA/San Francisco` time
  zones are replaced by `America/Los_Angeles` (#41), the zone is moved to
  the top of the clock block (`arras` reads clock times in the zone set
  before them), and the `PST` suffixes of clock times are removed.
- The clock's `timestamp` is renamed `starttime` (open question 8).
- `#set stoptime=...` is moved into the clock block, because `arras`
  reads a `#set stoptime` value in UTC.
- Files are named without `../`: the tests copy this folder into the
  working folder.
- `test_ceus.glm` and `test_ceus_gasheat.glm`: the `script on_term` that
  plots the results and `#weather get` are removed; the `tou_prices`
  schedule is played by `tou_prices.player`; the runs are a month (January
  2018) instead of a year.
- `test_parking.glm`: `#weather get` and the `#for`/`#on_exit` comparison
  (which compares each file with itself) are removed; the meter is the
  swing bus (`arras` powerflow needs one); `charger_active parking_load*10`
  is the schedule's first value and `parking_load.player`;
  `complex_format` is `%.0lf%+.0lf%c` (`arras` refuses gridlabd's
  `%.0lf`); gridlabd's outputs are `test_parking_reference.csv` and
  `test_parking_meter_reference.csv`.
- The players replacing schedules are written by `make_players.py`
  (`arras` does not evaluate GLM schedules, #29). The parking player
  changes a second before the schedule, because `parking` reads
  `charger_active` at precommit.

`WA-Yakima_Air_Terminal.tmy3` is the file of the `climate` tests. The
`_opt` tests that read `generic.tmy2` fail: gridlabd's autotest folder does
not have that file. `test_ceus_saveplots.py` (the plotting script) and
`load_heatgain.player` (used only in commented lines) are not copied.
