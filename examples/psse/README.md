# PSS/E RAW cases

| Item | Value |
| ---- | ----- |
| Source | `arras-energy/converters` (commit `58516f0`): `IEEE_14_bus.raw` and `psse_v35.raw` from `src/converters/arras/_test/data/`, `wecc240.raw` from `autotest/` |
| Copied | 2026-12-05, unchanged |
| License | `IEEE_14_bus.raw`: the public IEEE 14-bus test case (University of Washington archive), downloaded from https://www.3phaseee.com/raw_files. `psse_v35.raw`: BSD 3-clause, as `arras` ([`../../LICENSE`](../../LICENSE)). `wecc240.raw`: published by NREL; its header states it contains no CEII |

| File | Content | `module pypower` objects |
| ---- | ------- | ----------------------: |
| `IEEE_14_bus.raw` | IEEE 14-bus case as a PSS/E revision 33 case with solved voltages (written 2013-10-01): 14 buses, 5 generators, 20 branches | 39 |
| `psse_v35.raw` | Hand-written 3-bus PSS/E revision 35 case: `@!` field header lines, system-wide data, generator `NREG`, a branch name and 12 ratings, a closed and an open switching device, a switched shunt with `ID` | 7 |
| `wecc240.raw` | Reduced WECC 240-bus case (V0.2), the 2018 WECC generation mix at summer peak load, PSS/E revision 34 | 840 |

Reference for `wecc240.raw`: H. Yuan, R. S. Biswas, J. Tan, and Y. Zhang,
"Developing a Reduced 240-Bus WECC Dynamic Model for Frequency Response
Study of High Renewable Integration," IEEE/PES Transmission and
Distribution Conference and Exposition (T&D), Chicago, IL, USA, 2020.
