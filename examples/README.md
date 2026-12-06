# Examples

Network models in the file formats that `arras` reads, for trying the
`arras` command, the model editor, and the `arras.Model` API. Each folder
has a `README.md` that records where its files came from, when they were
copied, what they contain, and their license.

| Folder | Format | Read by | Files |
| ------ | ------ | ------- | ----- |
| [`pypower/`](pypower/) | PYPOWER case (`.py`) | `converters.arras.ppcase` | the 14 built-in cases of PYPOWER 5.1.16, 4 to 300 buses |
| [`powerworld/`](powerworld/) | PowerWorld auxiliary file (`.aux`) | `converters.arras.powerworld` | IEEE 14-bus case and a 4-bus feature case |
| [`pslf/`](pslf/) | GE PSLF EPC case (`.epc`) | `converters.arras.pslf` | IEEE 14-bus case and a 6-bus feature case |
| [`psse/`](psse/) | PSS/E RAW case (`.raw`) | `converters.arras.psse` | IEEE 14-bus case (rev 33), a 3-bus rev 35 case, and the NREL reduced WECC 240-bus case |
| [`cyme/`](cyme/) | CYME network database (`.mdb`) | `converters.arras.cyme` | the IEEE 13- and 123-node test feeders (`module powerflow`) |
| [`synergee/`](synergee/) | SynerGEE (Synergi Electric) model database and warehouse (`.mdb`) | `converters.arras.synergee` | NREL DiTTo's Synergi sample, a 12.47/11.5 kV Hawaiian Electric feeder (`module powerflow`) |
| [`dew/`](dew/) | EDD DEW/ISM model (`.dew`) with its equipment database (`.xlsx`) | `converters.arras.dew` | the IEEE 13-node test feeder (`module powerflow`) |
| [`taxonomy/`](taxonomy/) | GridLAB-D model (`.glm`) | `converters.arras.glm` | the 23 PNNL prototypical (taxonomy) distribution feeders (`module powerflow`) |

## Use

The PYPOWER, PowerWorld, PSLF, and PSS/E files are read as `module pypower`
objects (`pp_bus_N`, `pp_gen_N`, ...), so they need the `arras-pypower`
distribution, which `arras` installs the first time a model loads
`module pypower` (see the main [README](../README.md)).

The CYME databases are read as `module powerflow` objects, which need the
`arras-powerflow` distribution (installed the same way), and a
`converters` that includes `converters.arras.cyme`
(arras-energy/converters#17, merged 2026-12-05). The SynerGEE model
database is read the same way with a `converters` that includes
`converters.arras.synergee` (arras-energy/converters#19), which finds
its warehouse, `Warehouse.mdb`, in the same folder.
The DEW model is read the same way with a `converters` that
includes `converters.arras.dew` (arras-energy/converters#21), which
finds its equipment database, `ieee13.xlsx`, in the same folder.

```bash
arras --run examples/pypower/case14.py          # solve a case
arras --run examples/cyme/IEEE-13-cyme.mdb -o ieee13.glm   # convert a CYME feeder to GLM
arras --run examples/synergee/m4.mdb -o m4.glm   # convert a SynerGEE feeder to GLM
arras --run examples/dew/ieee13.dew -o ieee13.glm   # convert a DEW feeder to GLM
arras --run examples/psse/wecc240.raw -o wecc240.glm   # convert a case to GLM
```

```python
>>> from arras import Model
>>> m = Model("examples/pslf/ieee14.epc")    # doctest: +SKIP
```

## Status

Every file in `pypower/`, `powerworld/`, `pslf/`, and `psse/` is read by
`arras.Model` (checked 2026-12-05 with `arras` 26.0.0, `converters` at
`58516f0`, and `arras-pypower` at `d84c330`;
`src/arras/_test/test_examples.py` repeats the check when `arras-pypower`
is installed).

The CYME databases load and solve with `arras-powerflow` installed (reader
`converters.arras.cyme`, arras-energy/converters#17); see [`cyme/README.md`](cyme/README.md#status).
The SynerGEE feeder loads and solves once arras-energy/converters#19 is
merged; see [`synergee/README.md`](synergee/README.md#status).
The DEW model loads and solves once arras-energy/converters#21 is merged;
it was written for the converter tests, not by DEW (see
[`dew/README.md`](dew/README.md#status)).

The taxonomy feeders are copied unchanged. They load with `arras-powerflow`
installed once arras-energy/converters#15 is merged; see
[`taxonomy/README.md`](taxonomy/README.md#status).
