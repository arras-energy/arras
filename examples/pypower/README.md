# PYPOWER cases

| Item | Value |
| ---- | ----- |
| Source | `arras-energy/arras-pypower` `src/pypower/editor/cases/` (commit `d84c330`), copied there unchanged from `PYPOWER-5.1.16.tar.gz` on PyPI (https://github.com/rwl/PYPOWER), the version gridlabd pins |
| Copied | 2026-12-05, unchanged |
| License | BSD 3-clause, [`LICENSE`](LICENSE) (Copyright (c) 1996-2015, Power System Engineering Research Center (PSERC) and individual contributors) |

| File | Content | `module pypower` objects |
| ---- | ------- | ----------------------: |
| `case4gs.py` | 4-bus case (Grainger and Stevenson) | 10 |
| `case6ww.py` | 6-bus case (Wood and Wollenberg) | 23 |
| `case9.py` | 9-bus case | 24 |
| `case9Q.py` | `case9` with reactive power costs | 27 |
| `case9target.py` | `case9` with target voltages | 24 |
| `case14.py` | IEEE 14-bus case | 44 |
| `case24_ieee_rts.py` | IEEE RTS 24-bus case | 128 |
| `case30.py` | 30-bus case | 83 |
| `case30Q.py` | `case30` with reactive power costs | 89 |
| `case30pwl.py` | `case30` with piecewise-linear costs | 83 |
| `case39.py` | IEEE 39-bus (New England) case | 105 |
| `case57.py` | IEEE 57-bus case | 151 |
| `case118.py` | IEEE 118-bus case | 412 |
| `case300.py` | IEEE 300-bus case | 849 |

The cases are read with `ast`, never imported. Cases with an `areas`
table read with the note `'areas' data not added: module pypower has no
class for it`.
