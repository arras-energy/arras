# SynerGEE model databases

| Item | Value |
| ---- | ----- |
| Source | NREL DiTTo (https://github.com/NREL/ditto), branch `fuse_wenbo` (head `38da6fd`, 2024-08-23), `tests/data/big_cases/synergi/`; the same files are the SynerGEE test data of `arras-energy/converters` (`src/converters/arras/_test/data/synergee/`, arras-energy/converters#19, commit `275a6b9`) |
| Copied | 2026-12-05, unchanged |
| License | BSD 3-clause, [`LICENSE`](LICENSE) (NREL DiTTo; Copyright (c) 2018, Alliance for Sustainable Energy LLC) |

SynerGEE Electric (now DNV Synergi Electric) keeps a network in a model
database and its equipment (conductors, pole configurations, transformer,
regulator, and switch types) in a warehouse database, both Microsoft
Access files (`.mdb`). `arras.Model` reads the model database with
`converters.arras.synergee` (arras-energy/converters#19) as
`module powerflow` objects, which need the `arras-powerflow`
distribution. It finds the warehouse when it is named `Warehouse.mdb` and
is in the same folder. Nodes are `node_ID`, and lines, transformers,
regulators, switches, fuses, and loads are named by their class and
SynerGEE section or device id (`overhead_line_1000068_OH`,
`transformer_92257`, `load_1000049_BB`, ...). `Model.read()` returns notes
on what was not converted.

| File | Content | `module powerflow` objects |
| ---- | ------- | -------------------------: |
| `m4.mdb` | Model database (Synergi Electric 6.4.0): a real Hawaiian Electric feeder (`MIKILUA 4`, Oahu), 12.47 kV with an 11.5 kV part past a 3 MVA autotransformer; 827 nodes, 843 sections, 211 section loads (5.4 MW), 33 switches, 47 fuses, a breaker, 3 single-phase regulators (bypassed), 83 photovoltaic large customers (not converted), 212 distribution transformers (not converted) | 2270 |
| `Warehouse.mdb` | Equipment warehouse of `m4.mdb`: 82 conductors, 23 pole configurations, 748 transformer types, 49 regulator types, 50 switch types; it lacks 3 copper conductors that 35 sections name (they become closed switches) | — |

## Use

```bash
arras --run examples/synergee/m4.mdb -o m4.glm   # convert to GLM
```

```python
>>> from arras import Model
>>> m = Model("examples/synergee/m4.mdb")    # doctest: +SKIP
```

To read a model database whose warehouse has another name or is
elsewhere, call the converter:
`converters.arras.synergee.read(m, "model.mdb", warehouse="equipment.mdb")`.

## Status

`m4.mdb` is read by `arras.Model` with `converters` at
arras-energy/converters#19 and `arras-powerflow` installed (checked
2026-12-05), and solved by `arras-powerflow`: voltages are 0.80 to 1.00 pu
and the feeder head takes 4.76 MW and 3.51 MVAr. No SynerGEE power flow
result is available to compare with. The converter leaves out the
216 node phases that the switch states of the database leave without
supply (behind open switches, fuses, and section ends, and the bypassed
regulator bank).
