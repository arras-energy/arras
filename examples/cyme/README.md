# CYME network databases

| Item | Value |
| ---- | ----- |
| Source | `arras-energy/converters` `autotest/` (commit `58516f0`; the files were added in `e3b272b`, 2026-08-13), the CYME test databases of the gridlabd converter `mdb-cyme2glm.py` |
| Copied | 2026-12-05, unchanged |
| License | BSD 3-clause, [`LICENSE`](LICENSE) (copied from `arras-energy/converters`; Copyright (c) 2018, Regents of the Leland Stanford Junior University); the feeder data are the IEEE PES test feeders (https://cmte.ieee.org/pes-testfeeders/resources/) |

CYME (CYMDIST) keeps a network in a Microsoft Access database (`.mdb`).
`arras.Model` reads it with `converters.arras.cyme`
(arras-energy/converters#17) as `module powerflow` objects, which need the
`arras-powerflow` distribution: nodes are `node_ID`, and lines,
transformers, regulators, switches, loads, and capacitors are named by
their class and CYME device number (`overhead_line_L632_633`,
`load_LOAD671`, ...). `Model.read()` returns notes on what was not
converted.

| File | Content | `module powerflow` objects |
| ---- | ------- | -------------------------: |
| `IEEE-13-cyme.mdb` | IEEE 13-node test feeder (4.16 kV): source, regulator with taps 10, 8, 11, 10 overhead and underground lines, a 500 kVA transformer, a switch, 2 capacitors, wye and delta constant power, current, and impedance loads, and a distributed load | 60 |
| `IEEE-123-cyme.mdb` | IEEE 123-node test feeder (4.16 kV): 4 regulators, 118 overhead and underground lines, a 150 kVA delta-delta transformer, a breaker, a recloser, 12 switches (6 open), 4 capacitors, and 85 loads; no source, so the nominal voltage is taken from regulator RG1's rating (2.4 kV line to neutral) | 391 |

## Use

```bash
arras --run examples/cyme/IEEE-13-cyme.mdb -o ieee13.glm   # convert to GLM
```

```python
>>> from arras import Model
>>> m = Model("examples/cyme/IEEE-13-cyme.mdb")    # doctest: +SKIP
```

To give the 123-node feeder its 4.16 kV nominal voltage, read it with the
converter: `converters.arras.cyme.read(m, "examples/cyme/IEEE-123-cyme.mdb", voltage=4.16)`.

## Status

Both files are read by `arras.Model` with `converters` at
arras-energy/converters#17 and `arras-powerflow` installed (checked
2026-12-05), and solved by `arras-powerflow`. The power flow of the 13-node
feeder gives the node voltages the IEEE publishes within 0.0002 pu and
0.05 degrees; the 123-node results have not been compared with the
published ones.
