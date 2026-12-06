# EDD DEW/ISM models

| Item | Value |
| ---- | ----- |
| Source | `arras-energy/converters` `src/converters/arras/_test/data/` (commit `11ca6a7`, arras-energy/converters#21): `ieee13.dew`, written 2026-12-05 for the tests of `converters.arras.dew` by `make_ieee13_dew.py`; `ieee13.xlsx`, the DEW equipment database of NREL DiTTo (`ditto/readers/dew/DataBase/DataBase.xlsx`, https://github.com/NREL/ditto, commit `9a5cb71`) |
| Copied | 2026-12-05, unchanged |
| License | BSD 3-clause, [`LICENSE`](LICENSE) (NREL DiTTo's license, for `ieee13.xlsx`; Copyright (c) 2018, Alliance for Sustainable Energy LLC); the feeder data are the IEEE PES test feeders (https://cmte.ieee.org/pes-testfeeders/resources/) |

EDD's DEW (Distributed Engineering Workstation) keeps a network as an
Integrated System Model (ISM). A DEW model file (`.dew`) lists its
components as `$CMP` records that refer to the rows of a DEW equipment
database, here exported as an Excel workbook with one sheet per table.
`arras.Model` reads the model with `converters.arras.dew`
(arras-energy/converters#21) as `module powerflow` objects, which need the
`arras-powerflow` distribution. The database is the workbook with the name
of the model file (`ieee13.xlsx`). Nodes are `node_NAME`; lines,
transformers, regulators, switches, loads, and capacitors are named by
their class and DEW name (`overhead_line_650632`, `load_671`, ...).
`Model.read()` returns notes on what was not converted.

| File | Content | `module powerflow` objects |
| ---- | ------- | -------------------------: |
| `ieee13.dew` | IEEE 13-node test feeder (4.16 kV): substation at node 650, regulator with taps 10, 8, 11, 11 overhead and underground lines, a 500 kVA transformer, a switch, 2 capacitors, wye and delta constant power loads, and the distributed load as Kersting's exact lumped load (node 670) | 60 |
| `ieee13.xlsx` | Equipment database of `ieee13.dew` (DEW tables as Excel sheets: `PTXFRM`, `PTLINECOND`, `PTCABCOND`, `PTLINESPC`, `PTCAP`, `PTSWT`, `PTSUB`, ...); not a model by itself | — |

## Use

```bash
arras --run examples/dew/ieee13.dew -o ieee13.glm   # convert to GLM
```

```python
>>> from arras import Model
>>> m = Model("examples/dew/ieee13.dew")    # doctest: +SKIP
```

To read a model with another database, use the converter:
`converters.arras.dew.read(m, "feeder.dew", "equipment.xlsx")`.

## Status

`ieee13.dew` is read by `arras.Model` with `converters` at
arras-energy/converters#21 and `arras-powerflow` installed (checked
2026-12-05), and solved by `arras-powerflow`: the power flow gives the
node voltages the IEEE publishes within 0.001 pu and 0.04 degrees, though
the feeder's constant current and constant impedance loads are constant
power loads in the model.

EDD does not publish the DEW file or database layouts, and no model
written by DEW is publicly available. `ieee13.dew` was written in the
layout that NREL DiTTo's DEW reader reads, which `converters.arras.dew`
follows; neither has been checked against a model written by DEW.
