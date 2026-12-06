# GE PSLF EPC cases

| Item | Value |
| ---- | ----- |
| Source | `arras-energy/converters` `src/converters/arras/_test/data/` (commit `58516f0`), the test data of `converters.arras.pslf` |
| Copied | 2026-12-05, unchanged |
| License | BSD 3-clause, as `arras` ([`../../LICENSE`](../../LICENSE)); `ieee14.epc` holds the values of PYPOWER `case14.py` (BSD 3-clause, [`../pypower/LICENSE`](../pypower/LICENSE)) |

| File | Content | `module pypower` objects |
| ---- | ------- | ----------------------: |
| `ieee14.epc` | IEEE 14-bus case written from PYPOWER `case14.py` in the record layout of EPC files written by PSLF and PowerWorld Simulator: 14 buses at 138 kV, 17 lines, 3 transformers, 5 generators, 11 loads, 1 shunt, area and zone records | 39 |
| `pslf_features.epc` | Hand-written 6-bus case: bus types 0, 1, 2, -2, -4, a 2-section line, an out-of-service line, a phase-shifting transformer with `tbase` 50 MVA, fixed taps, a 3-winding transformer, remote-regulating and out-of-service generators, current and impedance loads, bus and line shunts, an SVD, and area and DC bus records | 18 |

The transformer and SVD conversions of `converters.arras.pslf` follow the
PSLF field names and are not yet checked against PSLF results (see the
`converters.arras.pslf` documentation).
