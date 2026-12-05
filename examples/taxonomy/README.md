# Taxonomy feeders

| Item | Value |
| ---- | ----- |
| Source | `arras-energy/gridlabd-models` `gridlabd-4/taxonomy/` (commit `e21b6f5`, 2025-03-05), the static HiPAS GridLAB-D versions of the PNNL taxonomy feeders, also published at https://github.com/gridlab-d/Taxonomy_Feeders |
| Copied | 2026-12-05, unchanged |
| License | BSD 3-clause, [`LICENSE`](LICENSE) (copied from `arras-energy/gridlabd-models`; Copyright (c) 2018, Regents of the Leland Stanford Junior University) |

The taxonomy feeders are the prototypical North American distribution
feeders of the DOE Modern Grid Initiative. The file name gives the climate
region (`R1` to `R5`), the nominal voltage in volts, and the feeder number.
These versions are static: all device controls are `MANUAL`, there are no
recorders, players, schedules, or climate objects, and there is no clock
directive. Each file loads `module powerflow`. The models produce
warnings in `gridlabd`.

| File | Region | kV | KiB | Objects |
| ---- | ------ | -: | --: | ------: |
| `R1-12470-1.glm` | R1 | 12.47 | 700 | 4386 |
| `R1-12470-2.glm` | R1 | 12.47 | 328 | 2081 |
| `R1-12470-3.glm` | R1 | 12.47 | 40 | 225 |
| `R1-12470-4.glm` | R1 | 12.47 | 144 | 879 |
| `R1-25000-5.glm` | R1 | 25.00 | 188 | 1170 |
| `R2-12470-1.glm` | R2 | 12.47 | 304 | 1829 |
| `R2-12470-2.glm` | R2 | 12.47 | 260 | 1618 |
| `R2-12470-3.glm` | R2 | 12.47 | 672 | 4243 |
| `R2-25000-4.glm` | R2 | 25.00 | 416 | 2051 |
| `R2-35000-5.glm` | R2 | 35.00 | 756 | 4494 |
| `R3-12470-1.glm` | R3 | 12.47 | 608 | 3656 |
| `R3-12470-2.glm` | R3 | 12.47 | 156 | 788 |
| `R3-12470-3.glm` | R3 | 12.47 | 2056 | 12605 |
| `R4-12470-1.glm` | R4 | 12.47 | 628 | 3889 |
| `R4-12470-2.glm` | R4 | 12.47 | 256 | 1598 |
| `R4-25000-3.glm` | R4 | 25.00 | 192 | 1214 |
| `R5-12470-1.glm` | R5 | 12.47 | 288 | 1731 |
| `R5-12470-2.glm` | R5 | 12.47 | 312 | 1565 |
| `R5-12470-3.glm` | R5 | 12.47 | 1760 | 9660 |
| `R5-12470-4.glm` | R5 | 12.47 | 456 | 2424 |
| `R5-12470-5.glm` | R5 | 12.47 | 776 | 4180 |
| `R5-25000-6.glm` | R5 | 25.00 | 740 | 3923 |
| `R5-35000-7.glm` | R5 | 35.00 | 360 | 1864 |

## Status

`arras` does not read these files yet (checked 2026-12-05 with `arras`
26.0.0 and `converters` at `58516f0`). They use three GLM constructs that
the `gridlabd` loader accepts (`source/load.cpp`) and the `arras` GLM
reader (`converters.arras.glm`) refuses:

1. An object header with a colon and no id, `object triplex_line_conductor:`,
   which `GldLoader::object_name_id()` reads as an anonymous object. All 23
   files have one. `arras` raises `'triplex_line_conductor:' is not a valid
   object class and id`.
2. Object names with spaces and slashes, such as `name TLC 1/0 AA triplex;`
   (21 files) and `name triplex_1/0 AA;` (`R1-12470-1.glm`,
   `R1-25000-5.glm`), quoted or not. `arras` raises `object name ... is not
   valid` (a known difference, listed in `DESIGN.md`).
3. Two objects with the same id, `object overhead_line:10716` at lines
   24104 and 38134 of `R3-12470-3.glm`; `GldLoader::load_set_index()`
   keeps the later one. `arras` raises `object id 10716 is already used`.

The files are kept as `gridlabd` reads them so that they test the reader
when it accepts these constructs.

Reference: K. P. Schneider et al., "Modern Grid Initiative Distribution
Taxonomy Final Report," PNNL-18035, November 2008,
https://www.pnnl.gov/main/publications/external/technical_reports/PNNL-18035.pdf
