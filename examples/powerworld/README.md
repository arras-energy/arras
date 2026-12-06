# PowerWorld auxiliary files

| Item | Value |
| ---- | ----- |
| Source | `arras-energy/converters` `src/converters/arras/_test/data/` (commit `58516f0`), the test data of `converters.arras.powerworld` |
| Copied | 2026-12-05, unchanged |
| License | BSD 3-clause, as `arras` ([`../../LICENSE`](../../LICENSE)); `IEEE_14_bus.aux` holds the values of PYPOWER `case14.py` (BSD 3-clause, [`../pypower/LICENSE`](../pypower/LICENSE)) |

| File | Content | `module pypower` objects |
| ---- | ------- | ----------------------: |
| `IEEE_14_bus.aux` | IEEE 14-bus case written from PYPOWER `case14.py`, every bus at 138 kV, with legacy `DATA (TYPE, [fields])` headers: `Sim_Solution_Options`, `Area`, `Zone`, `BUS`, `LOAD`, `SHUNT`, `GEN`, `BRANCH` (3 transformers with `LineTap`) | 39 |
| `powerworld_concise.aux` | Hand-written 4-bus case with concise `Type [DataName] (fields)` headers: MVA base 50, `//` comments, a record on two lines, `same` and `""` values, open load and shunt, remote regulation, a `SUBDATA` block, an open zero-impedance breaker, transformers on their own base, and a `3WXFormer` record and a `SCRIPT` section (not converted) | 11 |
