# arras-energy/arras — package design (draft 39)

Status: decisions recorded from the code as merged through #16, 2026-11-23;
modules and solver dispatch (`arras.module`, #22) added 2026-11-23;
internal item and heartbeat dispatch added 2026-11-23;
runner decisions revised for #45, 2026-11-24;
folders without a gridlabd install (`arras.folders`, decision 1.12, #47), 2026-11-24;
gridlabd modules as Python packages and the `assert` module (decisions 1.13, 6.15, group 8, #49), 2026-11-24;
the `climate` module (group 9, #51), 2026-11-24;
the `tape` module, `Runner.setexitcode()`, and `method` properties in GLM (decisions 2.14, 6.16, group 10, #53), 2026-11-24;
the `pypower` module and the vendored PYPOWER solver (group 11, #55), 2026-11-24;
the `powerflow` module, first step: `powerflow_object`, `node`, `link`, `fuse`, `line`, the library classes, and the three-phase PYPOWER solver (group 12, #58), 2026-11-25/26;
the `generators` module, first step: `inverter` and `solar` (group 13, #62), 2026-11-27;
second step: `battery`, `windturb_dg`, and `diesel_dg` (13.9, #66), 2026-11-28;
the `commercial` module (group 14, #63), 2026-11-27/28;
the `residential` module, first step: `residential_enduse`, `house`, and `ZIPload` (group 15, #68), 2026-11-27;
the other residential classes and `rbsa` (decisions 15.10 to 15.14, #68), 2026-11-28;
modules in their own distributions installed on demand, the `assert` module moved to `arras-energy/arras-assert`, and the find subset moved to `arras._find` (decisions 1.13 to 1.15, 6.15, 6.17, group 8, #89), 2026-11-28;
the `tape` module moved to `arras-energy/arras-tape`, and the gridlabd core helpers that other module packages used from it moved to `arras._core` (decisions 1.14, 1.16, group 10, #91), 2026-11-28;
the `climate` module moved to `arras-energy/arras-climate`, and the module packages that use it import it only for models that have climate objects (decisions 1.14, 1.17, group 9, #93), 2026-11-28;
the `pypower` module moved to `arras-energy/arras-pypower`, and the property value helpers and the vendored PYPOWER that other module packages used from it moved to `arras._values` and `arras._pypower` (decisions 1.14, 1.18, 1.19, group 11, #95), 2026-11-28;
the `residential` module moved to `arras-energy/arras-residential` (decisions 1.14, 1.17, 1.18, group 15, #97), 2026-11-28 (draft 8);
the `commercial` module moved to `arras-energy/arras-commercial` (decisions 1.14, 1.16, 1.17, 1.18, group 14, #99), 2026-11-28 (draft 9);
the `generators` module moved to `arras-energy/arras-generators` (decisions 1.14, 1.17, 1.18, group 13, #101), 2026-11-28 (draft 10);
the `powerflow` module moved to `arras-energy/arras-powerflow`, so no module package is installed with `arras` (decisions 1.14, 1.16 to 1.19, group 12, #103), 2026-11-28 (draft 11);
the GLM macros of gridlabd's loader (decisions 2.15, 6.11, 6.18, #107), 2026-11-28 (draft 12);
the model editor, `arras --edit`, and the module editor API (`arras.editor`, decision 2.1 and group 16, #112), 2026-11-30 (draft 13);
the page redesign of `UIDESIGN.md`: the top bar, the Project tab, module tabs and solvers exported through the page protocol, and `arras --edit FILE` removed (decisions 16.1, 16.14 to 16.22, #120), 2026-12-01 (draft 14);
the modules of the active model imported when a project loads, and the progress of loads and solvers in the top bar (decision 16.24, #121), 2026-12-02 (draft 15);
the start screen with the copyright, the license, and the initialization progress, shown again by the brand as the About box with the loaded modules (decisions 16.22 edited, 16.25, 16.26, #123), 2026-12-03 (draft 16);
models, included files, modules, data files, and projects from URLs (`arras.urls`, decisions 1.20, 2.16, 6.19, 6.20, 16.27, 16.28, 6.17 edited, #125), 2026-12-03 (draft 17);
the module `preinit` and `postinit` events that set the module initialization order (decision 7.11, 2.5, 2.6, 7.3, 7.4 edited, #57), 2026-12-03 (draft 18);
the vendored PYPOWER moved to `arras-energy/arras-pypower` as `pypower._pypower`, and numpy and scipy are no longer dependencies (decision 1.19, #108), 2026-12-03 (draft 19);
decision 1.17 rescinded: module distributions list the module distributions they import, and module installs install a module's dependencies without replacing the running `arras` (decisions 1.17, 6.17, #132), 2026-12-03 (draft 20);
model files read and written by `converters.arras` (arras-energy/converters), PSS/E RAW and PYPOWER files read as `module pypower` objects, and the `Model` builder API (decision 6.21, #136), 2026-12-04 (draft 22);
example models in `examples/` (PYPOWER, PowerWorld, PSLF, PSS/E, and the taxonomy feeders), 2026-12-05 (draft 23);
CYME network database examples in `examples/cyme/`, read by `converters.arras.cyme` (arras-energy/converters#17, #140), 2026-12-05 (draft 24);
SynerGEE model database examples in `examples/synergee/`, read by `converters.arras.synergee` (arras-energy/converters#19, #142), 2026-12-05 (draft 25);
an EDD DEW/ISM model example in `examples/dew/`, read by `converters.arras.dew` (arras-energy/converters#21, #143), 2026-12-05 (draft 26);
`arras --remote [MASK]`: page connections from other machines, limited to client address masks (decision 16.30, 16.1 edited, #146), 2026-12-09 (draft 27);
the Docker image of the page server and `arras --docker` (decision 16.31, #148), 2026-12-09 (draft 28);
project archives: the Project tab's *Archive* and *Open ▾ → Archive…* (decision 16.33, 16.21 edited, #152), 2026-12-14 (draft 30);
the Amazon EC2 machine image (AMI) of the page server, built from `main` (decision 16.32, #150), 2026-12-14 (draft 31);
terminal commands of the page server (`open`, `close`, `save [NAME]`, `quit [--force|--save]`) and `--no-input` (decision 16.34, 16.22 edited, #154), 2026-12-17 (draft 32);
the terminal command `shell [ARGS ...]` (decision 16.36, 16.34 edited, #159), 2026-12-20 (draft 34);
the Settings globals sort by name (16.18 edited, #161), 2026-12-20 (draft 36);
the *Run ▾* dropdown of the page, with the module's solvers and the QSTS *Timeseries* and *Realtime* runs, and the runner's realtime mode (decisions 2.17, 16.35, 16.12 and 16.14 edited, #157), 2026-12-20 (draft 37);
the default editor of modules that have no editor (`arras.editor.DefaultEditor`, `arras.editor.default`; decision 16.37, 16.6 edited, #163), 2026-12-20 (draft 38);
project archives on the command line, `arras FILE.zip` (decision 16.38, 16.29 edited, #166), 2026-12-31 (draft 39)

## Purpose

`arras` is the Python package of the Arras Energy release of HiPAS
GridLAB-D. It provides:

- the `arras` command and `arras.runner.Runner`, which solve the
  quasi-steady time series of a model in Python, and
- an independent Python model of the gridlabd core's data structures:
  global variables (`arras.globals`), object classes (`arras.oclass`),
  units (`arras.units`), models with GLM and JSON input and output
  (`arras.model`), and modules with the solvers that keep the clock
  synchronized (`arras.module`); and
- the installation of the gridlabd modules implemented in Python, which
  are in their own distributions, `arras-NAME` (1.14): `assert` in
  [arras-energy/arras-assert](https://github.com/arras-energy/arras-assert)
  (group 8), `climate` in
  [arras-energy/arras-climate](https://github.com/arras-energy/arras-climate)
  (group 9), `tape` in
  [arras-energy/arras-tape](https://github.com/arras-energy/arras-tape)
  (group 10), `pypower` in
  [arras-energy/arras-pypower](https://github.com/arras-energy/arras-pypower)
  (group 11), `powerflow` in
  [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow)
  (group 12), `generators` in
  [arras-energy/arras-generators](https://github.com/arras-energy/arras-generators)
  (group 13), `commercial` in
  [arras-energy/arras-commercial](https://github.com/arras-energy/arras-commercial)
  (group 14), and `residential` in
  [arras-energy/arras-residential](https://github.com/arras-energy/arras-residential)
  (group 15); and
- the model editor (`arras --edit`, `arras.editor`, group 16): a local
  browser page that manages projects of model files and opens each model
  in the editor that the distributions of its modules provide, through a
  standard API (`arras.editor.Editor`, the `arras.editors` entry points).

The Python model reads, checks, edits, and writes what gridlabd reads and
writes, without running `gridlabd`. Users get the same values, text, and
errors that gridlabd gives, or a documented difference.

`arras.runner` models the main loop of the gridlabd core (clock advance,
object synchronization passes, iteration, commit) and calls the objects'
event handlers and the module solvers, heartbeats, and internal items of
`arras.module` as the core does; it does not run `gridlabd` (since
2026-11-24, #45, answering #25). `arras.module` models how the core combines
the results of the solvers that modules export, the class heartbeat
functions, and the internal items (random variables, schedules, loadshapes,
transforms, enduses), with all of them written as Python callables
(decisions 7.3, 7.8, 7.9). Excluded: the gridlabd modules (`powerflow`,
`residential`, ...) themselves, deltamode, and multithreaded
passes (realtime mode is in, decision 2.17). These stay in the C++ code of
[arras-energy/gridlabd](https://github.com/arras-energy/gridlabd), except
the modules ported to Python packages (1.13); `powerflow` (group 12, now
in `arras-powerflow`) and `residential` (group 15, now in
`arras-residential`) were ported class by class, starting at the base of
their class hierarchies.
The classes that modules publish come into `arras` from JSON that gridlabd
writes.

Reference version: gridlabd `master` at 076e78a (2026-08-16). Every
"Differences from gridlabd" section in the module docstrings is stated
against that commit; the `assert` package's (now in `arras-assert`) are
stated against that commit with the gridlabd `assert-fixes` branch (8.4); the `climate`, `tape`, `pypower`, `powerflow`, `generators`, `commercial`, and `residential` packages' (now in `arras-climate`, `arras-tape`, `arras-pypower`, `arras-powerflow`, `arras-generators`, `arras-commercial`, and `arras-residential`) against that commit.

## Decisions settled

Decisions are numbered `MAJOR.MINOR`. The major number groups decisions by
module (1 is the whole package); the minor number is the decision. Numbers
are permanent: a new decision takes the next minor number in its group, a
new module takes the next major number, and a reversed decision is edited in
place with the date noted rather than deleted. Code comments, issues, and
PRs can cite "decision 4.3".

### 1. Package

| # | Decision |
|---|---|
| 1.1 | `arras` is an independent Python model of the gridlabd core. No module reads from or writes to a running `gridlabd` process or loads module libraries. (Edited 2026-11-24, #45: `arras.runner` no longer runs `gridlabd`.) |
| 1.2 | Where gridlabd's code and its documentation agree, `arras` reproduces the code's behavior: the same output strings, the same accepted inputs, and the same numbers. This includes parsing quirks that change results (see 5.4). |
| 1.3 | Where gridlabd's code and its documentation disagree, `arras` follows the documentation. |
| 1.4 | Every behavior that differs from gridlabd is listed in a numbered "Differences from gridlabd" section of the module docstring, with the gridlabd commit it was checked against, and called out for review in the PR that introduces it. |
| 1.5 | Each part of the gridlabd core is one module with one public class (`Globals`, `Class`, `Units`, `Model`, `Module`). The public classes and their exceptions are re-exported from `arras/__init__.py`. (`Module` added 2026-11-23, #22.) |
| 1.6 | Each module raises its own exception (`GlobalsError`, `ClassError`, `UnitsError`, `ModelError`, `ModuleError`), all derived from `arras.exceptions.ArrasException`. Arguments are checked early, and the exceptions are documented. (`ModuleError` added 2026-11-23, #22.) |
| 1.7 | Docstrings are the user documentation (pdoc, published to https://arras-energy.github.io/arras). Each module docstring has Syntax, Arguments, a spec-style Description ("expected to satisfy: 1. ..."), Examples with real output, Caveats, Differences from gridlabd, and References to the gridlabd source files. |
| 1.8 | Module docstring examples and the README examples run as doctests in the test suite. |
| 1.9 | Tests are fast and self-contained: no network, no credentials, no gridlabd install; the suite finishes in seconds. Coverage is reported but has no threshold. |
| 1.10 | Python 3.12 only (`requires-python = "== 3.12.*"`). CI pins `ubuntu-24.04` and Python 3.12 and installs the package non-editable to catch packaging mistakes. |
| 1.11 | Source layout is `src/arras/`; tests are in `src/arras/_test/` with their data in `src/arras/_test/data/` and a README for each. A gridlabd module package (1.13) follows the same layout in `src/NAME/` (`src/NAME/_test/`, `src/NAME/_test/data/`); its test file names do not repeat those of other packages, because the test folders are not packages. (Edited 2026-11-24, #49.) |
| 1.12 | `arras` does not depend on gridlabd folders or files (`/usr/local/opt/gridlabd`, `GLD_*`, `GLTEMP`, `~/.gridlabd`, `/tmp/gridlabd-*`). `arras.folders` gives three folders: the package folder (`PACKAGEDIR`, where Python imports `arras` from) for files installed with `arras`; the user folder (`ARRAS_USERDIR`, else `~/.arras`, with `share`, `lib`, `include`, `var`, and `tmp` subfolders) for files installed at runtime and shared by all models; and the working folder for project files. Files are searched in the working folder, the user `share` folder, the folders listed in `GLPATH` (optional, separated by `;` or `os.pathsep`), then the package folder. No folder is created unless code asks for it. (2026-11-24, #47) |
| 1.13 | A gridlabd module implemented in Python is a top-level package named for the module, in `src/NAME/`, installed with the `arras` distribution, or in a distribution of its own (1.14). It registers itself in the `arras.modules` entry point group (`[project.entry-points."arras.modules"]` in `pyproject.toml`) with a function `load(model)`, which `Model.load_module()` calls (6.15). The package registers the module in `Module.registry`, its classes in `Class.registry` with the properties gridlabd publishes, and its globals in the model. Object behavior comes from class event handlers `python:NAME.FUNCTION` (2.6), since the runner gives objects behavior only through handlers. A module name that is a Python keyword (`assert`) is imported with `importlib.import_module()`. Other distributions can provide modules the same way. (2026-11-24, #49; edited 2026-11-28 for 1.14) |
| 1.14 | A gridlabd module can be a distribution of its own, named `arras-NAME`, in the repository `arras-energy/arras-NAME`, with the top-level package `NAME` and the `arras.modules` entry point `NAME`, and with the same layout, design document, documentation, tests, CI, and coverage as `arras` (in `src/NAME/`, published at `https://arras-energy.github.io/arras-NAME`). It depends on `arras` (`arras @ git+https://github.com/arras-energy/arras`). When a model loads a module that no installed distribution provides, `arras` installs `arras-NAME` if the repository exists (6.17). `assert` is the first module moved to its own distribution, `arras-assert` (2026-11-28); its decisions moved with it (group 8). `tape` followed, as `arras-tape` (2026-11-28, #91; group 10); what other module packages used from it moved to `arras._core` (1.16). `climate` followed, as `arras-climate` (2026-11-28, #93; group 9); the module packages that use it import it only for models that have climate objects (1.17, rescinded since; they list `arras-climate` as a dependency, #132). `pypower` followed, as `arras-pypower` (2026-11-28, #95; group 11); what other module packages used from it moved to `arras._values` (1.18) and `arras._pypower` (1.19). `residential` followed, as `arras-residential` (2026-11-28, #97; group 15); no other module package imports it, so nothing moved into `arras`, and `powerflow` keeps its side of the coupling with houses (15.5 there). `commercial` followed, as `arras-commercial` (2026-11-28, #99; group 14); no other module package imports it, so nothing moved into `arras`; it asks `powerflow._common.isa()` about its powerflow parents, so `powerflow` keeps that function for it. `generators` followed, as `arras-generators` (2026-11-28, #101; group 13); no other module package imports it, so nothing moved into `arras`; it asks `powerflow._common.isa()` about its powerflow parents and posts its outputs to their accumulators, so `powerflow` keeps both for it. With it, `powerflow` was the only module package installed with `arras`. `powerflow` followed, as `arras-powerflow` (2026-11-28, #103; group 12); no other `arras` package imports it, and it already used `arras._core` (1.16), `arras._values` (1.18), and `arras._pypower` (1.19), so nothing moved into `arras`; `generators` and `commercial` (in their own distributions) ask its `_common.isa()` about their powerflow parents, and `generators` and `residential` write its properties, now from one distribution to another. With it, no module package is installed with `arras`, and the `arras` distribution has no `arras.modules` entry point. (2026-11-28, #89; edited 2026-11-28, #91, #93, #95, #97, #99, #101, #103) |
| 1.15 | The find-language subset that names objects by header values (formerly `assert._find`, 8.6) is `arras._find` (`find(model, spec)`, `FindError`), used by `arras-tape` (10.8) and by `arras-assert`. It stays private (not in the documentation) until open question 6 decides whether it becomes public as part of `arras.model` and serves the `FIND` pseudo-global. (2026-11-28, #89) |
| 1.16 | The gridlabd core behavior that the module packages share, formerly in `tape._common`, is `arras._core`: runner access and messages (`gl_error()` with `Runner.setexitcode()`, 2.14), C `printf` formats including `%a`, `sscanf()`-style numbers, unit conversion, local time and timestamps as `gl_strtime()` and `gl_mktime()` write and read them, the `convert_to_*()` conversions, and `Prop`, a property or global read and written as `gl_get_value()` and `gl_set_value()` do it; errors raise `CoreError`. `pypower` (`_weather`, `scada`; in `arras-pypower` since #95), `powerflow` (`zipload`, `scheduled_load`; in `arras-powerflow` since #103), and `commercial` (`_common`; in `arras-commercial` since #99) import it, so they do not depend on `arras-tape`; `tape._common` imports it, and `tape.TapeError` is `CoreError`, so the tape classes catch the errors of `Prop` as before. The code moved unchanged except the error class and the message of `runner()`, which no longer names `tape`. It stays private (not in the documentation), as `arras._find` (1.15). (2026-11-28, #91; edited 2026-11-28, #103) |
| 1.17 | **Rescinded** (2026-12-03, #132). A module distribution lists each module distribution whose package it imports in its `requirements.txt`, as `arras-NAME @ git+https://github.com/arras-energy/arras-NAME`, and `install_module()` installs those with it, and their dependencies, keeping the running `arras` (6.17); `pip install` of a module distribution installs them the same way. So `arras-powerflow` lists `arras-pypower` (1.19), and `arras-generators`, `arras-commercial`, and `arras-residential` list `arras-climate` and `arras-powerflow`, whose packages they import; imports inside the functions that handle a module's objects may stay. A module that a distribution's tests only load in GLM (`module assert;`, `module tape;`) and never imports stays a test dependency, which CI installs with `--no-deps`. The rescinded rule was: ~~A module package installed with `arras` may use a module that is in its own distribution (1.14) only for models that load that module: it imports the other package inside the functions that handle that module's objects, never at the top of a file, and the `arras` distribution does not list it as a dependency. A model that has objects of a module has loaded it, and loading it installed its distribution (6.17), so the import succeeds whenever it runs. `generators` (`solar.initialized()`, for a parent or weather object of class `climate`; in `arras-generators` since #101), `residential` (`house.init_climate()`, `house.weather()`; in `arras-residential` since #97), and `commercial` (`office.solar()`; in `arras-commercial` since #99) import `climate` this way. The tests of those packages load `module climate;`, so `arras-climate` is a test dependency (installed by CI with `--no-deps`, as `arras-tape`); the weather and reference files they read were copied to `src/generators/_test/data/` (its README records them), since a distribution's test data is not installed with it (`arras-residential` and `arras-commercial` have their own copies of the Yakima TMY3 file since #97 and #99, and the folder moved to `arras-generators` with the package in #101). The `powerflow` test that loads `module climate;` (`test_powerflow_building.py`, in `arras-powerflow` since #103) reads no weather file. Since #103 no module package is installed with `arras`, so the rule binds none here; the module distributions follow it among themselves (none lists another module distribution in its `requirements.txt`).~~ (2026-11-28, #93; edited 2026-11-28, #97, #99, #101, #103; rescinded 2026-12-03, #132) |
| 1.18 | The property value helpers that the module packages share, formerly in `pypower._common`, are `arras._values`: `get_double()`, `get_complex()`, `get_int()`, `get_text()` (a property's value as a number in its own unit, or as text), `set_double()`, `set_complex()`, `set_int()`, `set_text()` (written as text that reads back exactly, with gridlabd's complex notations), `text_to_double()`, `text_to_complex()`, `fmt()`, `fmt_complex()`, `notation()`, and the C arithmetic `fdiv()` and `csqrt()`. `powerflow` (in `arras-powerflow` since #103), `generators` (in `arras-generators` since #101), `commercial` (in `arras-commercial` since #99), and `residential` (in `arras-residential` since #97) import them at the top of their `_common` modules, so they cannot depend on `arras-pypower` (1.17); `pypower._common` imports them, so the `pypower` classes use them as before. The code moved unchanged. `gl_debug()`, which `residential` used from `pypower._common`, is added to `arras._core` (1.16). It stays private (not in the documentation), as `arras._core`; its tests are `src/arras/_test/test_values.py`. (2026-11-28, #95; edited 2026-11-28, #103) |
| 1.19 | The vendored PYPOWER 5.1.16 (formerly `pypower._pypower`, 11.2) is `arras._pypower`, because `powerflow.solver` (12.3; in `arras-powerflow` since #103) and `pypower.solver` (in `arras-pypower`) both call it. Its files changed only in their package path (`src/arras/_pypower/README.md`). The top-level package `pypower` is still PYPOWER's import name, so PYPOWER still cannot be a dependency of either distribution. numpy and scipy stay dependencies of `arras`; `arras-pypower` gets them through `arras`, and `arras-powerflow` lists them too, since it also uses them directly. It is private (not in the documentation) and not covered by the coverage report, as before. The four modules of PYPOWER's DC line model (`add_userfcn`, `remove_userfcn`, `toggle_dcline`, `idx_dcline`) were added from the same version for the model editor of `arras-pypower` (2026-11-30, #113). (2026-11-28, #95; edited 2026-11-28, #103; 2026-11-30, #113) Moved to `arras-pypower` (2026-12-03, #108): the vendored PYPOWER is `pypower._pypower` there (`arras-pypower` decision 1.10), with the DC line test `test_pypower_dcline.py`, and `arras-powerflow` lists `arras-pypower` as a dependency to import it (`arras-powerflow` decision 1.11; arras-energy/arras-pypower#15, arras-energy/arras-powerflow#22). `arras` no longer has `arras._pypower`, and numpy and scipy are no longer dependencies of `arras`, since no other `arras` code uses them. (edited 2026-12-03, #108) |
| 1.20 | `arras.urls` is the one place where `arras` downloads: `is_url()` (only `http` and `https`, with a host), `raw()` (a GitHub file page `github.com/OWNER/REPO/blob/REF/PATH` becomes its `raw.githubusercontent.com` file), `basename()`, `extension()`, `github_archive()` (a repository or `tree/REF/PATH` URL becomes the zip archive of the repository at `REF` and the folder inside it), `fetch()`, `fetch_text()`, `download()` (no partial file), and `localfile()` (a copy in `~/.arras/tmp/url/HASH/NAME`, downloaded once per process). Downloads use `urllib.request` with the environment's proxies and no credentials, a timeout (`ARRAS_URL_TIMEOUT`, 60 s), and a size limit (`ARRAS_URL_MAXSIZE`, 256 MiB); `ARRAS_URL_ACCESS=0` (or `no`, `false`, `off`) turns all URL access off, as `ARRAS_MODULE_INSTALL=0` does installs; errors raise `UrlError`. `arras.folders.findfile(URL)` returns the `localfile()` copy (or `None` with a warning), so module packages that find their data files with it (`climate` weather files) read URLs unchanged; those that open files directly (`tape` players, shapers) need a change in their own repositories. The tests serve files from a local HTTP server on `127.0.0.1` (the `web` fixture of `conftest.py`), so they use no network (1.9). (2026-12-03, #125) |

### 2. Command line and runner (`main`, `runner`, `exitcodes`, `exceptions`)

| # | Decision |
|---|---|
| 2.1 | The `arras` command (`arras.main:main`) opens the Arras Energy page unless its arguments include `--run` (`arras.editor.cli.main()` with the arguments other than `--edit`, which is accepted and ignored, 16.1); `--run` with `--edit` fails with `ARGERR`. With `--run`, it passes the other arguments to `arras.runner.Runner`, prints the runner's output and error lines through the progress callback as they arrive, and returns the runner's exit code. `Runner` processes the arguments in order: model files, `-D`, `-o`, `-c`, `-C`, `-I`, `-q`, `-v`, `-w`, `--debug`; any other option fails with `ARGERR`. The package docstring lists only these options. A `--run` argument that is neither an existing file nor a `.glm` or `.json` file name names a project of the projects folder (`--root ROOT`, taken out before `Runner`; default as 16.2): `arras.main.run_arguments()` replaces it with `--check` and the project's active model (`Project.active_model()`, 16.15), makes the other paths absolute, and runs from the project's `models/` folder, as editor servers do (16.8). The project must be ready to run: the projects folder and the project exist, its record can be read, and its active model is a `.glm` or `.json` file; otherwise the command prints why and returns `ARGERR`, and a model that does not load or fails the check returns `LDERR`. One project per run. (Edited 2026-11-24, #45: the command no longer runs `gridlabd.bin`; 2026-11-30, #112: `--edit`; 2026-12-02, #120: the editor is the default, a simulation needs `--run`, which also runs a project, at the maintainer's request.) |
| 2.2 | `Runner` does not set environment variables or run an executable; the `exe` and `subprocess.run` keyword arguments are removed (#45). `Runner.GRIDLABD_PATH` is removed: folder globals come from `arras.folders` (1.12, 3.6). (Edited 2026-11-24.) |
| 2.3 | Exit codes in `arras.exitcodes` use gridlabd's values. An exception caught by `main()` returns `EXCEPTION` (255). |
| 2.4 | An exception caught by `main()` prints one line, `EXCEPTION [arras/FILE@LINE]: MESSAGE`, to stderr. `arras.exceptions.DEBUG` re-raises instead, and `TRACE` adds a traceback. |
| 2.5 | `Runner` reproduces the event-mode main loop of `GldExec::exec_start()` (`source/exec.cpp`): `Module.preinitall()`, then objects initialized in creation order with `init_max_defer` deferral rounds, then `Module.postinitall()` (7.11); at each iteration `Module.internalsyncall()` with the objects whose `heartbeat` header is greater than 0; on the first iteration of a time step object precommit then `Module.precommitall()`, whose result is posted as an event (the clock itself means no event); `Module.presyncall()` and presync top-down, sync bottom-up and `Module.syncall()`, `Module.postsyncall()` and postsync top-down, by rank (parents rank above children, `set_rank()`), equal ranks in creation order, with `Module.transformsyncall()` for non-schedule sources after each pass; hard and soft events merged as `sync_set()` does, with `stoptime+1` as a hard event when `stoptime` is set; `minimum_timestep` rounding of object hard events; iteration while the earliest event is the clock, up to `iteration_limit`; object commit then `Module.commitall()`, every object's `clock` set, then `Module.clockupdateall()`, posted as a hard event only when it lowers the next time; `in_svc`/`out_svc`; finalize then `Module.termall()` after the time series, also after a failure or stop. Object commit times other than `TS_INVALID` and 0 are ignored, as in `commit_all()`. Two core behaviors are fixed rather than reproduced (2.12, 2.13). (Edited 2026-11-24, #45: module solvers, internal items, and heartbeats added after #23 merged; 2026-12-03, #57: `preinit` before the objects, `postinit` after them.) |
| 2.6 | Object behavior comes only from event handlers (`docs/GLM/Object/Events.md`): an object's `on_<event>` property, else its class's. `python:MODULE.FUNCTION` calls `FUNCTION(name, t)`; other text runs as a shell command with `CLOCK`, `HOSTNAME`, `PORT`, and `OBJECT` set and its output lines captured. Class `PASSCONFIG` bits do not add objects to passes. For each module that the model loads and that has no solvers in `Module.registry`, a Python file `NAME.py` in a `pythonpath` folder, the working folder, or the user `lib` folder (1.12) is imported and its `on_init(t)` ... `on_term(t)` functions become the module's solvers, wrapped as `python/python.cpp` does (exceptions and non-integer sync results give `TS_INVALID` or false with an error line). `on_preinit(t)` and `on_postinit(t)` are accepted too (7.11); `on_init(t)` is the `init` (`postinit`) solver, and `on_postinit(t)` replaces it, with a warning, when a file has both. The module stays registered after the run. (Edited 2026-12-03, #57: `on_preinit`, `on_postinit`.) |
| 2.7 | Errors during a run do not raise: `Runner` records `returncode` (`ARGERR`, `LDERR`, `INIERR`, `RUNERR`, `IOERR`, or `EXCEPTION` for an unexpected exception) and adds `ERROR [TIME]: text` to `stderr`. Only bad constructor arguments raise `RunnerError`. |
| 2.8 | `stdout` and `stderr` are lists of lines. Handlers add lines with `Runner.current().output()`, `.error()`, `.warning()`, and `.verbose()`; verbose, warning, and debug lines follow the `verbose`, `warn`, `debug`, and `quiet` globals of the model. (`verbose()` added 2026-11-24 for module packages, 1.13.) |
| 2.9 | `background=True` runs the simulation in a daemon thread of the calling process; `running`, `wait()`, and `stop()` control it. A thread rather than a process keeps the model, its classes, and Python handlers shared with the caller without serialization. |
| 2.10 | The progress callback is called once when initialization finishes (before the first time step), after each committed time step, and once at the end, with only those of the optional arguments `timestamp`, `percent`, `stdout`, `stderr`, `stage` that its signature names (all with `**kwargs`); `stdout` and `stderr` hold the lines added since the previous call, and `stage` is `init`, `step`, or `done`. Returning `False` stops the run; raising stops it with `RUNERR`. (Edited 2026-11-30, #116: the `init` call and `stage`, for the run tool of the model editor.) |
| 2.11 | The model given with `-o` is written whenever the model was loaded, also after a failed run. |
| 2.12 | Soft events alone end a run when `stoptime` is `NEVER`, as the comment in `exec_start()` intends. gridlabd's `clock_update_modules()` posts the next time as a hard event after every committed step, so its loop never stops on soft events; `Runner` posts the `clockupdate` result only when a solver lowers the next time. Listed as runner difference 8. (2026-11-24, #45.) |
| 2.13 | A module `precommit` result is checked and used like a `presync` result: `TS_INVALID`, 0, or a time before the clock fails the run, and a later time is an event. gridlabd's `precommit_all()` tests `module_precommitall()` as a truth value, so only 0 fails and times are discarded. A Python module's `on_precommit` may return `True` (no event) or `False` (failure). Listed as runner difference 9. (2026-11-24, #45.) |
| 2.14 | `Runner.setexitcode(code)` sets the exit code that a run ends with when it does not fail otherwise, as gridlabd's `exec_setexitcode()` does; the run goes on. gridlabd's `output_error()` calls it with `RUNERR`, so every error message fails a gridlabd run once it ends; `Runner.error()` does not, so that handlers keep deciding, and module packages call `setexitcode()` where gridlabd writes an error and goes on (`tape`, 10.6). (2026-11-24, #53) |
| 2.15 | When a run ends, also after a failure, `Runner` writes the GLM `#output` files (`Model.outputs`) before the `-o` file, then runs the GLM `#on_exit` commands (`Model.on_exit`) whose code is the exit code, or -1 when the exit code is not 0, in order, as `GldMain::run_on_exit()` does; a failing command ends the run with its exit code. `#output` options (converter arguments) are refused when the GLM is read. (2026-11-28, #107) |
| 2.16 | `arras --run URL` reads the `.glm` or `.json` model at an `http` or `https` URL (`Model.read()`, 6.19); a URL of any other file is refused with `ARGERR`, pointing to `arras -P URL` for projects (16.27), and a URL is never taken for a project name or made into a path. (2026-12-03, #125) |
| 2.17 | `Runner` has gridlabd's realtime mode (`exec_start()` with `run_realtime` 1): with the `run_realtime` global true, the run starts now (`starttime` is set to the current second, and a `stoptime` before it becomes `NEVER`); with it, or from the time step whose clock reaches `enter_realtime`, each time step lasts 1 s: the next time is the second after the later of the clock and the wall clock, the run waits for the wall clock to reach it (a `stop()` ends the wait at once), and a run that falls behind skips the seconds it missed. Event times returned by handlers and solvers do not change the step. Two differences, listed as runner difference 11: an iteration at the clock still runs before the clock advances (gridlabd replaces the clock at every iteration), and `realtime_metric` is the fraction of each second spent waiting, averaged with weight 0.9 on the previous value (gridlabd sets it to 0 or 1 only when it skips or sleeps whole seconds). The page's QSTS *Realtime* run uses it (16.35). (2026-12-20, #157) |

### 3. Global variables (`arras.globals`)

| # | Decision |
|---|---|
| 3.1 | `Globals()` defines every entry of the `map[]` table in gridlabd's `source/globals.cpp` (160 names, including the aliases that share storage), in the same order, with the same type, access, description, and keywords, and with the defaults of `source/globals.h`. |
| 3.2 | `get(name)` returns the string that `gridlabd --globals` prints for that global, using gridlabd's conversion rules. `set(name,value)` converts strings as `global_setvar()` does and also accepts typed Python values. |
| 3.3 | `strictnames` is true by default, as in gridlabd: setting an undefined name raises `GlobalsError`. When it is false, the name is created as a `char1024` global. |
| 3.4 | `get(spec)` evaluates pseudo-globals and `${...}` expansions in the order that `global_getvar()` tests them, and returns `None` where gridlabd returns `NULL`. |
| 3.5 | Pseudo-globals that need a model (`FIND`, `object.last`, `GEOCODE OBJECT`) call the assignable hooks `object_finder`, `object_last`, and `object_locator`, so `arras.globals` does not depend on `arras.model`. Without a hook, `FIND` returns an empty string and the others return `None`. |
| 3.6 | Values that gridlabd fixes at build or run time (`version*`, `command_line`, `origin`, `gitbranch`, ...) come from the installed `arras` version or start empty. Folder globals come from `arras.folders` (1.12): `datadir`, `libdir`, `incdir`, `vardir`, and `tmp` are subfolders of the user folder, `configpath`, `logfile`, and `pidfile_dir` are in it, `bindir` is the Python scripts folder, and `pythonexec` is the running Python. `GLD_*` and `GLTEMP` are not read; `${FINDFILE}` searches the folders of 1.12, including `GLPATH`. All can be overridden in the constructor. (Edited 2026-11-24.) |
| 3.7 | `set()` does not check `access`, matching `global_setvar()`; the access value is recorded only. |
| 3.8 | Random numbers come from Python's `random` module seeded by `randomseed`. Sequences differ from gridlabd's generator even with the same seed. |
| 3.9 | `timezone_locale` supports `UTC` and IANA zone names (Python `zoneinfo`) only; gridlabd's `tzinfo.txt` is not read. |
| 3.10 | `${PYTHON ...}` and `${SHELL ...}` run code, as in gridlabd. They are not sandboxed; the docstring warns against expanding untrusted text. |
| 3.11 | Expansion forms follow `docs/GLM/Global/` where the core disagrees: `//` replaces every match; `/`, `&`, `|`, `^` are integer operators on int32 globals (`&`, `|~` compare only before `?`); `RANGE` accepts `:`; `:=` and `=string` create the global even under `strictnames`; `RANDOM sampled(...)` and `gamma(alpha[,beta])` work; `RANGE` with a step of zero or less raises. `profile_output_format` keeps the core's empty keyword table. (Module docstring, differences 1–7.) |

### 4. Object classes (`arras.oclass`)

| # | Decision |
|---|---|
| 4.1 | The module is named `oclass` because `class` is a Python keyword; the class is `Class`. |
| 4.2 | `Class.registry` is shared by the whole Python process, as gridlabd's class list is shared by a run. `Class.reset()` clears it. A name may be registered once per module (GLM classes count as module `None`); the same name in another module is allowed. |
| 4.3 | `arras.oclass` does not load module libraries. Module classes are registered by the user or from gridlabd JSON by `arras.model` (6.3). |
| 4.4 | There are two ways to add a property, matching gridlabd's two paths: `add_property()` follows the GLM loader's `class` block rules (an existing property of the same type is returned; a new one is an extended property), and `publish()` follows `class_define_map()` for module classes (`name[unit]` form, reserved header names refused). |
| 4.5 | Units are checked with one `arras.units.Units` manager shared by all classes, `Class.units`, loaded on first use. Users assign another `Units` object to use another unit file; `Class.reset()` keeps it. `Property.unit` stays the unit name and `Property.unit_spec` holds the resolved `Unit`. (#14) |
| 4.6 | Objects are not modeled in `arras.oclass`. `numobjs` is incremented by the object model (`arras.model`), and no property can be added to a class once `numobjs > 0`, as in gridlabd. |
| 4.7 | Class functions are Python callables. Event handlers are stored as script text and are not run. Intrinsic functions, C++ code blocks, `notify` hooks, property delegation, and memory sizes and offsets are not modeled. |
| 4.8 | `modhelp()`, `to_glm()`, and `to_xml()` return the text that `print_class_d()`, `class_saveall()`, and `class_saveall_xml()` write, including the empty `class X {}` block that `class_saveall()` writes without `GSO_NOMACROS`. |
| 4.9 | Stricter than the core, checked when the call is made: `set_parent()` refuses an inheritance loop; `define_keyword()` refuses properties that are not `enumeration` or `set`; `publish()` raises for a `name[unit]` on a type other than `double`/`complex` and for an unknown `unit=`. A deprecated property is logged once. (Module docstring, differences 1–5.) |

### 5. Units (`arras.units`)

| # | Decision |
|---|---|
| 5.1 | `Units` is a port of the gridlabd core unit manager (`source/unit.cpp`) and reads the same `unitfile.txt` format. A copy of gridlabd's `runtime/unitfile.txt` ships in the package (`package-data`). |
| 5.2 | `Units()` loads the first `unitfile.txt` found in the working folder, then the user `share` folder, then each `GLPATH` folder, then the bundled copy in the package folder (1.12). (Edited 2026-11-24.) |
| 5.3 | Each `Units` object has its own unit list. Prefixed and compound units are derived when `find()` asks for them and added to that list, as `unit_find()` does. |
| 5.4 | The parsing behaviors of `unit.cpp` that change results are reproduced so conversions give the same numbers (leading number read twice, `$` ending a derivation, reverse prefix order, second `^` ignored, offset applied to the imaginary part). Each is documented so it can be fixed in both code bases together. |
| 5.5 | `find()` and `convert()` raise `UnitsError` where gridlabd returns `NULL` or `0`. `convert()` returns the value unchanged when both unit names are the same string, as `unit_convert()` does. |
| 5.6 | `test()` runs the conversion table of gridlabd's `unit_test()` (`gridlabd --unitstest`) and returns the number of failures. |

### 6. Models (`arras.model`)

| # | Decision |
|---|---|
| 6.1 | `Model.objects` is a `dict` keyed on object name. An unnamed object is keyed `CLASS:ID`, the name gridlabd's JSON writer uses. |
| 6.2 | An `Object` is a `dict` of property name to value text, with its class in `Object.oclass`. Only properties that were set are stored; `get_property()` returns the class default for the others, or the type default for GLM-declared properties. |
| 6.3 | Classes are registered in the shared `Class.registry` (4.2). Module classes come from gridlabd JSON (`load_classes()`, `read_json()`), from the `Model.module_loader` hook when a GLM file loads a module, or from the user. Runtime classes come from GLM `class` blocks and the JSON `classes` section. |
| 6.4 | Property names and values are checked when they are set: the name must be a header property, an `on_<event>` handler, or a property of the class or a parent; the value is checked against the property type (units converted with `arras.units`, keywords, integer ranges, `charN` sizes, timestamps, references). `strict=False` logs a warning and stores the value as given. |
| 6.5 | `parent` and `object` references are checked when a read finishes, so files may refer to objects that appear later. No object may be its own ancestor. |
| 6.6 | A method that adds, deletes, or sets more than one item checks all of them before changing the model: either every change is made or none is. |
| 6.7 | A GLM or JSON read that fails keeps what was read before the error; reads are not all-or-nothing. |
| 6.8 | `delete_object()` takes `children="error"`, `"orphan"`, or `"delete"`, and `rename()` updates references. Neither has a gridlabd equivalent. |
| 6.9 | JSON follows gridlabd's `GldJsonWriter` format. `write_json()` writes set values, then the class defaults of the other `PUBLIC` properties (left out when `filesave_options` has the `MINIMAL` bit). It leaves out `types`, `object_size`, and `profiler.*`, which need a running gridlabd. |
| 6.10 | `write_glm()` writes only `PUBLIC` globals that differ from their defaults, without `savefile` and `randomstate` (`NOSAVE_GLOBALS`), and writes timestamps in UTC. Its output reads back into the same objects, ids, and values. |
| 6.11 | GLM support is a listed subset of directives and macros (see the module Caveats). Anything else raises `ModelError` with the file and line rather than being skipped. (Macros widened 2026-11-28, #107, see 6.18.) |
| 6.12 | A value that ends at a newline without `;` is refused. |
| 6.13 | Time zone abbreviations (e.g. `PST`) in JSON globals that `Globals` cannot convert (3.9) leave the global at its default and log a warning. Object timestamps in that form are stored as given. |
| 6.14 | Numbers written after unit conversion are rounded to 15 significant digits, so conversion errors such as `1500.0000000000002` do not appear. |
| 6.15 | `Model.load_module(name)` first calls the `arras.modules` entry point named `name`, if an installed distribution provides one (1.13), on every load, so each model gets the module's globals; then it adds the module's registered classes, and calls `Model.module_loader` only when none are registered. An entry point that cannot be loaded, is not callable, or raises an `ArrasException` raises `ModelError`. When no distribution provides the entry point and no classes are registered for the module, `Model.module_installer` is called before the entry point is looked for again (6.17). (2026-11-24, #49; edited 2026-11-28) |
| 6.16 | A `method` property given more than once in a GLM object block keeps every value, joined with `,`, as the `property` methods of the `tape` recorders, collectors, and multiplayers add each value to their list. `set_property()` replaces the value. (2026-11-24, #53) |
| 6.17 | `Model.module_installer` is a hook like `Model.module_loader`, called as `module_installer(name)` and returning whether it installed a distribution; the default, `arras.model.install_module()`, looks for the repository `https://github.com/arras-energy/arras-NAME` (`MODULE_REPOSITORY`, replaced by the environment variable `ARRAS_MODULE_REPOSITORY`, a URL with `{name}`) with `git ls-remote` (no credential prompt, 60 s), and when it exists runs `python -m pip install "arras-NAME @ git+URL"` with the running Python (600 s), then invalidates the import caches. Names that are not identifiers are not looked for. Each name is looked for once per process. A repository not found, `git` missing, or no network gives `False` (the module then comes from `Model.module_loader` or a runner `NAME.py` file, 2.6); `pip` failing raises `ModelError`, and so does an installed distribution without the entry point. An install logs a warning, because it changes the Python environment. `ARRAS_MODULE_INSTALL=0` (or `no`, `false`, `off`) or `Model.module_installer = None` turns installs off; the tests turn them off (1.9). Repositories are looked for only under `arras-energy` by default, so `module NAME;` installs only code that project publishes; `module NAME @ "URL";` installs from the URL the model gives instead (6.20), with the installer called as `module_installer(name, url)`. The distribution is installed with `pip install --no-deps`, then its requirements from its installed metadata: those with a URL (`NAME @ URL`, such as the module distributions it imports, 1.17) that are not installed are installed the same way, and the others (numpy, scipy, ...) together with their own dependencies, in one `pip install`; `arras` is never installed this way, so the running `arras`, an editable one included, is kept (`pip` replaced an editable `arras` with `main` when it resolved the `arras @ git+...` requirement), and requirements of extras are skipped. A failure in any of these `pip` runs raises `ModelError`. (2026-11-28, #89; edited 2026-12-03, #125, #132) |
| 6.18 | GLM macros follow `GldLoader::process_macro()` (`source/load.cpp`): `#if` (text comparisons `==`, `!=`, `<`, `<=`, `>`, `>=`, `in`, `not_in`, with `literal_if` and `relax_undefined_if`), `#ifexist`, `#ifmissing`, `#ifdef`/`#ifndef` (globals or environment variables), `#for VAR in LIST` ... `#done` (not nested), `#insert`, `#include using(...)`, `#include (COMMAND)`, `#include [URL]`, `#setenv`, `#exec`, `#system`, `#start`, `#wait`, `#sleep`, `#version` (`version_check()`), `#wget`, `#curl`, `#verbose`, `#debug`, and `#meta`. Because `arras` runs every macro before reading any directive, the macros that act on the objects loaded so far (`#save`, `#write`, `#resolve`) are not supported, nor those that need the gridlabd executable, its converters, or its languages (`#begin`, `#input`, `#option`, `#command`, `#gridlabd`, gridlabd subcommands); they raise `ModelError`. `#binpath`, `#libpath`, and `#incpath` raise gridlabd's "no longer supported" messages. `#output` and `#on_exit` are recorded in `Model.outputs` and `Model.on_exit` for the runner (2.15). Differences are listed as model differences 6 to 10. (2026-11-28, #107) |
| 6.19 | `Model(file)`, `read()`, `read_glm()`, and `read_json()` read a URL of a `.glm` or `.json` file (the type from the URL path, without its query). `#include "URL"` reads a URL, as `#include [URL]` does. A relative `#include "NAME"` in GLM read from a URL reads `NAME` relative to that URL first (the folder of the including file comes first, as for files), then from the include folders; `#include <NAME>` is not looked for at the URL. `#wget` and `#curl` save binary files. In a macro line, `//` starts a comment only after whitespace, as in gridlabd's `buffer_read_alt()` (`source/load.cpp`), so that macro URLs are no longer cut at `//`; outside macros, a `//` outside double quotes starts a comment as before, so URLs in directives are written in double quotes. Model differences 11 and 13. (2026-12-03, #125) |
| 6.20 | `module NAME @ "URL";` (`Model.load_module(name, url=URL)`) says where a module comes from when no installed distribution provides it and no classes are registered for it; otherwise the URL is only kept. A URL of a `.py` file is downloaded with `localfile()` as `NAME.py`, whose path is `modules[NAME]["file"]`, and the runner imports it before searching folders for `NAME.py` (2.6). Any other URL is passed to `Model.module_installer(name, url)`; `install_module()` then runs `pip install` with `module_requirement()`, without looking for the repository first: a `git+` URL as given, a GitHub repository or `tree/REF[/PATH]` URL as `git+https://github.com/OWNER/REPO[@REF][#subdirectory=PATH]`, an archive or wheel as given, any other URL as `git+URL`. The URL must be in double quotes (6.19). `modules[NAME]["url"]` keeps it, `write_glm()` writes `module NAME @ "URL"`, `write_json()` writes it as the module's `url`, and `load_classes()` reads it back. gridlabd has no such syntax (model difference 12). (2026-12-03, #125) |
| 6.21 | Model files are read and written by the `converters.arras` package of [arras-energy/converters](https://github.com/arras-energy/converters) (arras-energy/converters#5): `converters.arras.glm` (GLM), `converters.arras.gldjson` (gridlabd JSON), `converters.arras.psse` (PSS/E RAW, read only), and `converters.arras.ppcase` (PYPOWER case; arras-energy/converters#9). `Model.read()` and `Model.write()` call `converters.arras.read()` and `write()`, which choose the format from the extension, so `Model(file)`, the runner's file arguments, `-o`, `#output`, and `savefile` also take `.raw` and `.py` files, read as `module pypower` objects (`pp_bus_N`, `pp_gen_N`, ...), which need `arras-pypower`; `Model.read()` returns the converter's notes on data not converted (RAW and PY), and `Model.write()` returns the text written. A `.py` file written holds only the `module pypower` objects. `read_glm()`, `write_glm()`, `read_json()`, `to_json()`, and `write_json()` stay as the public API, as thin wrappers of the converters, and are not deprecated. `converters` is a dependency of `arras` (`requirements.txt`); `converters` needs `arras` only through its `arras` extra, so there is no install cycle, and `arras.model` imports `converters.arras` when a file method is first called, because `converters.arras` imports `arras.model`. The objects the readers build go through the builder API: `new_object()`, `validate()`, `check_references()`, `insert_object()`, `object_ids()`, `use_class()`, `get_object()`, `get_value()`, `property_type()`, and the `processes` list (`#start`, `#wait`); these are public and documented, and skip the all-or-nothing checks of `add_objects()` (6.6). Their former private names stay as aliases until `converters.arras` calls the public ones. The GLM and JSON tests of `test_model.py` stay in `arras` as integration tests of the `Model` file methods; `converters` has its own format tests. `HEADER`, `READONLY`, `JSON_ALIASES`, `NOSAVE_GLOBALS`, `FSO_MINIMAL`, and `MAXINCLUDE` stay in `arras.model`, where the converters import them. (2026-12-04, #136) |

### 7. Modules (`arras.module`)

| # | Decision |
|---|---|
| 7.1 | `Module.registry` is shared by the whole Python process, in load order, as gridlabd's module list is shared by a run; load order is the order in which solvers are called. `Module(name)` refuses a loaded name; `Module.load(name)` returns the loaded module, as `module_load()` does. `Module.reset()` does not touch `Class.registry`. |
| 7.2 | A module's classes are not stored in the module: `Module.classes` lists the classes in `Class.registry` whose `module` is the module's name, so classes registered by `arras.model` or by the user appear without being added twice. `register_class()` creates a `Class` for the module. |
| 7.3 | Solvers are Python callables attached to the hooks of gridlabd's `struct s_module_list` (`SOLVERS`): `preinit` and `init` (also named `postinit`, 7.11), `precommit`, `presync`, `sync`, `postsync`, `commit`, `term`, `clockupdate`, and the deltamode hooks `deltamode_desired`, `preupdate`, `interupdate`, `deltaclockupdate`, `postupdate`. A hook is named by its `arras` name or by the symbol a module library exports (`on_sync`, `clock_update`, `deltaClockUpdate`). `on_term` and `term` share one hook, as `init`, `on_init`, `postinit`, and `on_postinit` share `init`. Solvers do not receive the `MODULE*` argument. (Edited 2026-12-03, #57.) |
| 7.4 | The dispatchers (`preinitall()`, `postinitall()`, `initall()` (the same as `postinitall()`, 7.11), `precommitall()`, `presyncall()`, `syncall()`, `postsyncall()`, `commitall()`, `termall()`, `clockupdateall()`, `deltadesiredall()`, `preupdateall()`, `interupdateall()`, `deltaclockupdateall()`, `postupdateall()`) reproduce how `source/module.cpp`, `GldExec::clock_update_modules()`, and `source/deltamode.cpp` combine module results, including the earliest-by-absolute-time rule for soft (negative) times and `TS_INVALID`, which functions stop at the first failure, and which call every module. (Edited 2026-12-03, #57.) |
| 7.5 | The dispatchers do not advance a clock or run object passes. Values that the core reads from globals inside these functions (`deltamode_allowed`, `deltamode_timestep`, `global_clock`, `global_deltaclock`, `global_delta_curr_clock`) are arguments; the defaults are gridlabd's (`allowed=False`, 10 ms). `arras.runner.Runner` calls the event-mode dispatchers from its main loop (2.5); deltamode is not run. (Edited 2026-11-24, #45.) |
| 7.6 | Timestamps are `int` seconds and deltamode steps `int` nanoseconds, with gridlabd's constants (`TS_NEVER`, `TS_INVALID`, `TS_MAX`, `DT_INFINITY`, `DT_INVALID`, `DT_SECOND`, `SM_*`). |
| 7.7 | Stricter than the core: a deltamode module (one with a `deltamode_desired` solver) without a `preupdate`, `interupdate`, or `postupdate` solver makes the dispatcher that needs it raise `ModuleError` (the core calls a null pointer); module names with whitespace, `.`, or `:` and versions outside 0 to 65535 are refused; a solver, heartbeat solver, or internal item that returns a non-`int` (or a `bool`) where a time is expected raises `ModuleError`; a transform needs an explicit source (`"UNKNOWN"` for the core's untyped transform). (Module docstring, differences 1–4.) |
| 7.8 | Heartbeat solvers are attached per class by the class's module (`set_heartbeat()`), as a module sets `CLASS::heartbeat`. `heartbeatsyncall(objects)` takes the heartbeat objects from the caller (objects with `heartbeat > 0`, as `exec_init()` collects them) and does not read objects itself; an object whose class has no solver counts as `TS_NEVER`; parents' solvers are not used. |
| 7.9 | Random variables, schedules, loadshapes, transforms, and enduses are internal items: Python callables `sync(t1)` added with `Module.add_internal()` and kept in `Module.internals` in creation order (transforms with their `TRANSFORMSOURCE` bits, schedules with an `interpolated` flag). Their values, shapes, and transform arithmetic (including schedule skew) are the callables' job. |
| 7.10 | `randomvarsyncall()`, `schedulesyncall()`, `loadshapesyncall()`, `transformsyncall()`, `endusesyncall()`, `heartbeatsyncall()`, and `internalsyncall()` reproduce the single-thread paths of the core functions: absolute-time minimum returned as a soft time for random variables and heartbeats, signed minimum for the others, the schedule and loadshape next-time caches (shared by the process, cleared by `Module.reset()`), the interpolated-schedule override, and `syncall_internals()`'s soft-event combination, `minimum_timestep` rounding, and the zero-terminated `earliest_timestamp()` list. Link and instance times, which `arras` does not model, are arguments. |
| 7.11 | Each module chooses when it initializes by the hook it uses. `preinit` solvers run before any object initializes, as gridlabd's `init_all()` calls `module_initall()` (`Module.preinitall()`); `init` solvers, also named `postinit`, run after every object, including deferred ones, has initialized (`Module.postinitall()`), as before. `postinit` and `on_postinit` are other names of the `init` hook rather than a new hook, so solvers attached as `init` keep their order, `Module.solvers` keeps the key `init` that module packages read (`arras-pypower` tests it), and `Module.initall()` stays as `postinitall()`; gridlabd's `on_init` runs at the `preinit` point (module difference 5, runner difference 10). A false result of either fails the initialization with `INIERR`; a `preinit` failure leaves the objects uninitialized. Two names for one hook in `Module()` raise `ModuleError` (module difference 6). The runner's order is not changed, because module packages ported later may need either one; a package that needs gridlabd's order attaches `preinit` instead of initializing at its first object (11.3 in `arras-pypower`, arras-energy/arras-pypower#1). (2026-12-03, #57) |

### 8. The `assert` module (moved to `arras-energy/arras-assert`, 2026-11-28; was `src/assert/`, #49)

The `assert` package and its decisions moved to its own distribution (1.14). The decision numbers are kept there, so citations of "decision 8.4" in this document and in the code of both repositories still name the same decision. The find-language subset of 8.6 stays in `arras` as `arras._find` (1.15).

| # | Decision |
|---|---|
| 8.1 | Moved to [arras-energy/arras-assert](https://github.com/arras-energy/arras-assert) `DESIGN.md`, decision 8.1 there (2026-11-28, 1.14). |
| 8.2 | Moved to [arras-energy/arras-assert](https://github.com/arras-energy/arras-assert) `DESIGN.md`, decision 8.2 there (2026-11-28, 1.14). |
| 8.3 | Moved to [arras-energy/arras-assert](https://github.com/arras-energy/arras-assert) `DESIGN.md`, decision 8.3 there (2026-11-28, 1.14). |
| 8.4 | Moved to [arras-energy/arras-assert](https://github.com/arras-energy/arras-assert) `DESIGN.md`, decision 8.4 there (2026-11-28, 1.14). |
| 8.5 | Moved to [arras-energy/arras-assert](https://github.com/arras-energy/arras-assert) `DESIGN.md`, decision 8.5 there (2026-11-28, 1.14). |
| 8.6 | Moved to [arras-energy/arras-assert](https://github.com/arras-energy/arras-assert) `DESIGN.md`, decision 8.6 there (2026-11-28, 1.14). |
| 8.7 | Moved to [arras-energy/arras-assert](https://github.com/arras-energy/arras-assert) `DESIGN.md`, decision 8.7 there (2026-11-28, 1.14). |
| 8.8 | Moved to [arras-energy/arras-assert](https://github.com/arras-energy/arras-assert) `DESIGN.md`, decision 8.8 there (2026-11-28, 1.14). |

## Conventions inherited

From the Eudoxys package guidelines
([eudoxys/claude](https://github.com/eudoxys/claude), `skills/eudoxys-package`):

- pdoc documentation from docstrings, with the docstring section style
  (dashed underlines, `` - `name`: text `` bullets);
- module-level `_logger = logging.getLogger(__file__)`, no `print` in
  library code;
- type-annotated arguments; arguments checked early with documented
  exceptions;
- Validation workflow (pylint informational, pytest with coverage) and
  Documentation workflow (pdoc plus coverage report to GitHub Pages after
  Validation passes on `main`); Validation, Coverage, and Documentation
  badges in the README;
- pinned runner and Python in CI;
- one concern per PR, each PR referencing an approved issue;
- module distributions of their own (`arras-NAME`, 1.14) follow these
  same conventions and the departures below.

Departures: the package uses a `src/` layout, and its documentation is
published at https://arras-energy.github.io/arras rather than under
`eudoxys.com`.

### 9. The `climate` module (moved to `arras-energy/arras-climate`, 2026-11-28; was `src/climate/`, #51)

The `climate` package and its decisions moved to its own distribution (1.14, #93). The decision numbers are kept there, so citations of "decision 9.9" in this document and in the code of both repositories still name the same decision. `generators`, `residential`, and `commercial` import `climate` only for models that have climate objects, and list `arras-climate` as a dependency (1.17).

| # | Decision |
|---|---|
| 9.1 | Moved to [arras-energy/arras-climate](https://github.com/arras-energy/arras-climate) `DESIGN.md`, decision 9.1 there (2026-11-28, 1.14). |
| 9.2 | Moved to [arras-energy/arras-climate](https://github.com/arras-energy/arras-climate) `DESIGN.md`, decision 9.2 there (2026-11-28, 1.14). |
| 9.3 | Moved to [arras-energy/arras-climate](https://github.com/arras-energy/arras-climate) `DESIGN.md`, decision 9.3 there (2026-11-28, 1.14). |
| 9.4 | Moved to [arras-energy/arras-climate](https://github.com/arras-energy/arras-climate) `DESIGN.md`, decision 9.4 there (2026-11-28, 1.14). |
| 9.5 | Moved to [arras-energy/arras-climate](https://github.com/arras-energy/arras-climate) `DESIGN.md`, decision 9.5 there (2026-11-28, 1.14). |
| 9.6 | Moved to [arras-energy/arras-climate](https://github.com/arras-energy/arras-climate) `DESIGN.md`, decision 9.6 there (2026-11-28, 1.14). |
| 9.7 | Moved to [arras-energy/arras-climate](https://github.com/arras-energy/arras-climate) `DESIGN.md`, decision 9.7 there (2026-11-28, 1.14). |
| 9.8 | Moved to [arras-energy/arras-climate](https://github.com/arras-energy/arras-climate) `DESIGN.md`, decision 9.8 there (2026-11-28, 1.14). |
| 9.9 | Moved to [arras-energy/arras-climate](https://github.com/arras-energy/arras-climate) `DESIGN.md`, decision 9.9 there (2026-11-28, 1.14). |

### 10. The `tape` module (moved to `arras-energy/arras-tape`, 2026-11-28; was `src/tape/`, #53)

The `tape` package and its decisions moved to its own distribution (1.14, #91). The decision numbers are kept there, so citations of "decision 10.4" in this document and in the code of both repositories still name the same decision. The gridlabd core helpers of `tape._common` that `pypower`, `powerflow`, and `commercial` use stay in `arras` as `arras._core` (1.16).

| # | Decision |
|---|---|
| 10.1 | Moved to [arras-energy/arras-tape](https://github.com/arras-energy/arras-tape) `DESIGN.md`, decision 10.1 there (2026-11-28, 1.14). |
| 10.2 | Moved to [arras-energy/arras-tape](https://github.com/arras-energy/arras-tape) `DESIGN.md`, decision 10.2 there (2026-11-28, 1.14). |
| 10.3 | Moved to [arras-energy/arras-tape](https://github.com/arras-energy/arras-tape) `DESIGN.md`, decision 10.3 there (2026-11-28, 1.14). |
| 10.4 | Moved to [arras-energy/arras-tape](https://github.com/arras-energy/arras-tape) `DESIGN.md`, decision 10.4 there (2026-11-28, 1.14). |
| 10.5 | Moved to [arras-energy/arras-tape](https://github.com/arras-energy/arras-tape) `DESIGN.md`, decision 10.5 there (2026-11-28, 1.14). |
| 10.6 | Moved to [arras-energy/arras-tape](https://github.com/arras-energy/arras-tape) `DESIGN.md`, decision 10.6 there (2026-11-28, 1.14). |
| 10.7 | Moved to [arras-energy/arras-tape](https://github.com/arras-energy/arras-tape) `DESIGN.md`, decision 10.7 there (2026-11-28, 1.14). |
| 10.8 | Moved to [arras-energy/arras-tape](https://github.com/arras-energy/arras-tape) `DESIGN.md`, decision 10.8 there (2026-11-28, 1.14). |
| 10.9 | Moved to [arras-energy/arras-tape](https://github.com/arras-energy/arras-tape) `DESIGN.md`, decision 10.9 there (2026-11-28, 1.14). |

### 11. The `pypower` module (moved to `arras-energy/arras-pypower`, 2026-11-28; was `src/pypower/`, #55)

The `pypower` package and its decisions moved to its own distribution (1.14, #95). The decision numbers are kept there, so citations of "decision 11.6" in this document and in the code of both repositories still name the same decision. The property value helpers of `pypower._common` that `powerflow`, `generators`, `commercial`, and `residential` use stay in `arras` as `arras._values` (1.18), and the vendored PYPOWER, which `powerflow` also calls, as `arras._pypower` (1.19) until it moved back to `arras-pypower` as `pypower._pypower` (#108); decision 11.2 there records the location.

| # | Decision |
|---|---|
| 11.1 | Moved to [arras-energy/arras-pypower](https://github.com/arras-energy/arras-pypower) `DESIGN.md`, decision 11.1 there (2026-11-28, 1.14). |
| 11.2 | Moved to [arras-energy/arras-pypower](https://github.com/arras-energy/arras-pypower) `DESIGN.md`, decision 11.2 there (2026-11-28, 1.14). |
| 11.3 | Moved to [arras-energy/arras-pypower](https://github.com/arras-energy/arras-pypower) `DESIGN.md`, decision 11.3 there (2026-11-28, 1.14). |
| 11.4 | Moved to [arras-energy/arras-pypower](https://github.com/arras-energy/arras-pypower) `DESIGN.md`, decision 11.4 there (2026-11-28, 1.14). |
| 11.5 | Moved to [arras-energy/arras-pypower](https://github.com/arras-energy/arras-pypower) `DESIGN.md`, decision 11.5 there (2026-11-28, 1.14). |
| 11.6 | Moved to [arras-energy/arras-pypower](https://github.com/arras-energy/arras-pypower) `DESIGN.md`, decision 11.6 there (2026-11-28, 1.14). |
| 11.7 | Moved to [arras-energy/arras-pypower](https://github.com/arras-energy/arras-pypower) `DESIGN.md`, decision 11.7 there (2026-11-28, 1.14). |
| 11.8 | Moved to [arras-energy/arras-pypower](https://github.com/arras-energy/arras-pypower) `DESIGN.md`, decision 11.8 there (2026-11-28, 1.14). |
| 11.9 | Moved to [arras-energy/arras-pypower](https://github.com/arras-energy/arras-pypower) `DESIGN.md`, decision 11.9 there (2026-11-28, 1.14). |
| 11.10 | Moved to [arras-energy/arras-pypower](https://github.com/arras-energy/arras-pypower) `DESIGN.md`, decision 11.10 there (2026-11-28, 1.14). |

### 12. The `powerflow` module (moved to `arras-energy/arras-powerflow`, 2026-11-28; was `src/powerflow/`, #58)

The `powerflow` package and its decisions moved to its own distribution (1.14, #103). The decision numbers are kept there, so citations of "decision 12.3" in this document and in the code of `arras` and the other module repositories still name the same decision. No other `arras` package imports `powerflow`, so nothing of it stays in `arras`; `powerflow` imports `arras._core` (1.16), `arras._values` (1.18), and `arras.globals` (geocodes), a change to which is checked against the `arras-powerflow` tests (Known issues). Its open issues moved with it (#65, #72, #74 are arras-energy/arras-powerflow#1, #2, #3).

| # | Decision |
|---|---|
| 12.1 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.1 there (2026-11-28, 1.14). |
| 12.2 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.2 there (2026-11-28, 1.14). |
| 12.3 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.3 there (2026-11-28, 1.14). |
| 12.4 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.4 there (2026-11-28, 1.14). |
| 12.5 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.5 there (2026-11-28, 1.14). |
| 12.6 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.6 there (2026-11-28, 1.14). |
| 12.7 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.7 there (2026-11-28, 1.14). |
| 12.8 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.8 there (2026-11-28, 1.14). |
| 12.9 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.9 there (2026-11-28, 1.14). |
| 12.10 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.10 there (2026-11-28, 1.14). |
| 12.11 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.11 there (2026-11-28, 1.14). |
| 12.12 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.12 there (2026-11-28, 1.14). |
| 12.13 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.13 there (2026-11-28, 1.14). |
| 12.14 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.14 there (2026-11-28, 1.14). |
| 12.15 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.15 there (2026-11-28, 1.14). |
| 12.16 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.16 there (2026-11-28, 1.14). |
| 12.17 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.17 there (2026-11-28, 1.14). |
| 12.18 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.18 there (2026-11-28, 1.14). |
| 12.19 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.19 there (2026-11-28, 1.14). |
| 12.20 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.20 there (2026-11-28, 1.14). |
| 12.21 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.21 there (2026-11-28, 1.14). |
| 12.22 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.22 there (2026-11-28, 1.14). |
| 12.23 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.23 there (2026-11-28, 1.14). |
| 12.24 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.24 there (2026-11-28, 1.14). |
| 12.25 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.25 there (2026-11-28, 1.14). |
| 12.26 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.26 there (2026-11-28, 1.14). |
| 12.27 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.27 there (2026-11-28, 1.14). |
| 12.28 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.28 there (2026-11-28, 1.14). |
| 12.29 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.29 there (2026-11-28, 1.14). |
| 12.30 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.30 there (2026-11-28, 1.14). |
| 12.31 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.31 there (2026-11-28, 1.14). |
| 12.32 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.32 there (2026-11-28, 1.14). |
| 12.33 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.33 there (2026-11-28, 1.14). |
| 12.34 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.34 there (2026-11-28, 1.14). |
| 12.35 | Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow) `DESIGN.md`, decision 12.35 there (2026-11-28, 1.14). |

### 13. The `generators` module (moved to `arras-energy/arras-generators`, 2026-11-28; was `src/generators/`, #62)

The `generators` package and its decisions moved to its own distribution (1.14, #101). The decision numbers are kept there, so citations of "decision 13.3" in this document and in the code of both repositories still name the same decision. No other `arras` package imports `generators`, so nothing of it stays in `arras`; `generators` asks `powerflow._common.isa()` about its parents of `powerflow` classes, reads their voltages and `service_status`, and adds its outputs to their accumulators (`current_X`, `current_12`, `prerotated_current_X`, `power_X`, `power_12`; 13.3, 13.9 there), so a change to those goes with a change in `arras-generators` (`powerflow` is in `arras-powerflow` since #103).

| # | Decision |
|---|---|
| 13.1 | Moved to [arras-energy/arras-generators](https://github.com/arras-energy/arras-generators) `DESIGN.md`, decision 13.1 there (2026-11-28, 1.14). |
| 13.2 | Moved to [arras-energy/arras-generators](https://github.com/arras-energy/arras-generators) `DESIGN.md`, decision 13.2 there (2026-11-28, 1.14). |
| 13.3 | Moved to [arras-energy/arras-generators](https://github.com/arras-energy/arras-generators) `DESIGN.md`, decision 13.3 there (2026-11-28, 1.14). |
| 13.4 | Moved to [arras-energy/arras-generators](https://github.com/arras-energy/arras-generators) `DESIGN.md`, decision 13.4 there (2026-11-28, 1.14). |
| 13.5 | Moved to [arras-energy/arras-generators](https://github.com/arras-energy/arras-generators) `DESIGN.md`, decision 13.5 there (2026-11-28, 1.14). |
| 13.6 | Moved to [arras-energy/arras-generators](https://github.com/arras-energy/arras-generators) `DESIGN.md`, decision 13.6 there (2026-11-28, 1.14). |
| 13.7 | Moved to [arras-energy/arras-generators](https://github.com/arras-energy/arras-generators) `DESIGN.md`, decision 13.7 there (2026-11-28, 1.14). |
| 13.8 | Moved to [arras-energy/arras-generators](https://github.com/arras-energy/arras-generators) `DESIGN.md`, decision 13.8 there (2026-11-28, 1.14). |
| 13.9 | Moved to [arras-energy/arras-generators](https://github.com/arras-energy/arras-generators) `DESIGN.md`, decision 13.9 there (2026-11-28, 1.14). |

### 14. The `commercial` module (moved to `arras-energy/arras-commercial`, 2026-11-28; was `src/commercial/`, #63)

The `commercial` package and its decisions moved to its own distribution (1.14, #99). The decision numbers are kept there, so citations of "decision 14.7" in this document and in the code of both repositories still name the same decision. No other `arras` package imports `commercial`, so nothing of it stays in `arras`; `commercial` asks `powerflow._common.isa()` whether its parents of `powerflow` classes are meters or loads, and writes the parents' load properties (14.7, 14.8 there), so a change to those goes with a change in `arras-commercial` (`powerflow` is in `arras-powerflow` since #103).

| # | Decision |
|---|---|
| 14.1 | Moved to [arras-energy/arras-commercial](https://github.com/arras-energy/arras-commercial) `DESIGN.md`, decision 14.1 there (2026-11-28, 1.14). |
| 14.2 | Moved to [arras-energy/arras-commercial](https://github.com/arras-energy/arras-commercial) `DESIGN.md`, decision 14.2 there (2026-11-28, 1.14). |
| 14.3 | Moved to [arras-energy/arras-commercial](https://github.com/arras-energy/arras-commercial) `DESIGN.md`, decision 14.3 there (2026-11-28, 1.14). |
| 14.4 | Moved to [arras-energy/arras-commercial](https://github.com/arras-energy/arras-commercial) `DESIGN.md`, decision 14.4 there (2026-11-28, 1.14). |
| 14.5 | Moved to [arras-energy/arras-commercial](https://github.com/arras-energy/arras-commercial) `DESIGN.md`, decision 14.5 there (2026-11-28, 1.14). |
| 14.6 | Moved to [arras-energy/arras-commercial](https://github.com/arras-energy/arras-commercial) `DESIGN.md`, decision 14.6 there (2026-11-28, 1.14). |
| 14.7 | Moved to [arras-energy/arras-commercial](https://github.com/arras-energy/arras-commercial) `DESIGN.md`, decision 14.7 there (2026-11-28, 1.14). |
| 14.8 | Moved to [arras-energy/arras-commercial](https://github.com/arras-energy/arras-commercial) `DESIGN.md`, decision 14.8 there (2026-11-28, 1.14). |
| 14.9 | Moved to [arras-energy/arras-commercial](https://github.com/arras-energy/arras-commercial) `DESIGN.md`, decision 14.9 there (2026-11-28, 1.14). |
| 14.10 | Moved to [arras-energy/arras-commercial](https://github.com/arras-energy/arras-commercial) `DESIGN.md`, decision 14.10 there (2026-11-28, 1.14). |

### 15. The `residential` module (moved to `arras-energy/arras-residential`, 2026-11-28; was `src/residential/`, #68)

The `residential` package and its decisions moved to its own distribution (1.14, #97). The decision numbers are kept there, so citations of "decision 15.5" in this document and in the code of both repositories still name the same decision. No other `arras` package imports `residential`, so nothing of it stays in `arras`; `powerflow` (in `arras-powerflow` since #103) keeps the `residential_nominal_current_X` properties of triplex nodes and the current terms it adds for them (15.5 there), a change to which goes with a change in `arras-residential`.

| # | Decision |
|---|---|
| 15.1 | Moved to [arras-energy/arras-residential](https://github.com/arras-energy/arras-residential) `DESIGN.md`, decision 15.1 there (2026-11-28, 1.14). |
| 15.2 | Moved to [arras-energy/arras-residential](https://github.com/arras-energy/arras-residential) `DESIGN.md`, decision 15.2 there (2026-11-28, 1.14). |
| 15.3 | Moved to [arras-energy/arras-residential](https://github.com/arras-energy/arras-residential) `DESIGN.md`, decision 15.3 there (2026-11-28, 1.14). |
| 15.4 | Moved to [arras-energy/arras-residential](https://github.com/arras-energy/arras-residential) `DESIGN.md`, decision 15.4 there (2026-11-28, 1.14). |
| 15.5 | Moved to [arras-energy/arras-residential](https://github.com/arras-energy/arras-residential) `DESIGN.md`, decision 15.5 there (2026-11-28, 1.14). |
| 15.6 | Moved to [arras-energy/arras-residential](https://github.com/arras-energy/arras-residential) `DESIGN.md`, decision 15.6 there (2026-11-28, 1.14). |
| 15.7 | Moved to [arras-energy/arras-residential](https://github.com/arras-energy/arras-residential) `DESIGN.md`, decision 15.7 there (2026-11-28, 1.14). |
| 15.8 | Moved to [arras-energy/arras-residential](https://github.com/arras-energy/arras-residential) `DESIGN.md`, decision 15.8 there (2026-11-28, 1.14). |
| 15.9 | Moved to [arras-energy/arras-residential](https://github.com/arras-energy/arras-residential) `DESIGN.md`, decision 15.9 there (2026-11-28, 1.14). |
| 15.10 | Moved to [arras-energy/arras-residential](https://github.com/arras-energy/arras-residential) `DESIGN.md`, decision 15.10 there (2026-11-28, 1.14). |
| 15.11 | Moved to [arras-energy/arras-residential](https://github.com/arras-energy/arras-residential) `DESIGN.md`, decision 15.11 there (2026-11-28, 1.14). |
| 15.12 | Moved to [arras-energy/arras-residential](https://github.com/arras-energy/arras-residential) `DESIGN.md`, decision 15.12 there (2026-11-28, 1.14). |
| 15.13 | Moved to [arras-energy/arras-residential](https://github.com/arras-energy/arras-residential) `DESIGN.md`, decision 15.13 there (2026-11-28, 1.14). |
| 15.14 | Moved to [arras-energy/arras-residential](https://github.com/arras-energy/arras-residential) `DESIGN.md`, decision 15.14 there (2026-11-28, 1.14). |

### 16. Model editor (`arras.editor`, `arras --edit`; #112)

The editor is modeled on the front tool of
[eudoxys/pptools](https://github.com/eudoxys/pptools) (`pptools serve`,
its decisions 3 to 10), with `pptools` rebranded as Arras Energy, and its
model tool (`ppmodel`) replaced by the module editors of 16.6.

| # | Decision |
|---|---|
| 16.1 | `arras [OPTIONS]` (without `--run`; `--edit` is optional since 2026-12-02) runs `arras.editor.cli.main()` with the arguments other than `--edit` (2.1). It opens the Arras Energy page on the server at `--host` and `--port` (default `127.0.0.1:8070`, chosen apart from pptools' 8040 and ppedit's 8050), starting the server only if no Arras Energy server answers there (`GET /api/meta` with `application` `arras`), and opens it in a browser unless `--no-browser`. Module editors open only in the page: `arras FILE` is refused with a message that says so and names `arras --run FILE`, and `--editor` is gone. (2026-11-30, #112; edited 2026-11-30, #118: the errors of `FILE`; edited 2026-12-01, #120: `FILE` and `--editor` removed, at the maintainer's request; edited 2026-12-04, #134: a positional `PROJECT` opens a project, 16.29; edited 2026-12-09, #146: `--host` defaults to `0.0.0.0` with `--remote`, 16.30) |
| 16.2 | A project is a folder `ROOT/NAME/` holding `arras-project.json` (`application` `arras`, `version`, `name`, `description`, `created`, `modified`, UTC ISO 8601) and the subfolders `models/`, `data/`, `runs/`, `outputs/`. `ROOT` is `~/arras-projects` unless `--root` or `ARRAS_PROJECTS` says otherwise; it is not `~/arras`, where users keep clones of this repository. Folders without `arras-project.json` are ignored and never changed. Names match `[A-Za-z0-9][A-Za-z0-9_.-]{0,63}`, and the server reads and writes only files directly inside the four subfolders (`Project.resolve()`). (2026-11-30, #112) |
| 16.3 | Files in the project folders are the only state: no database, and every route that changes a project returns the whole project, which the page re-renders from. Deleting files and projects is permanent. (2026-11-30, #112) |
| 16.4 | The page is a local Flask server with plain HTML, CSS, and JavaScript (no build step, no JavaScript dependencies other than the vendored Plotly of the *Results* plots, 16.19), pptools' palette, and pptools' guard: loopback `Host` only unless `--host` is not a loopback interface, and every `POST` carries `X-Arras: 1` and a JSON body (uploads: multipart). Flask is a dependency of `arras` for it, imported only by `arras --edit`. (2026-11-30, #112) |
| 16.5 | `arras.editor.servers.TOOLS` lists the tools in workflow order: `model` (available, `models/`), `data` (`data/`), `run` (`runs/`), and `output` (`outputs/`); the last three are placeholder pages (`arras/editor/_stub.py`) until their design is agreed. (2026-11-30, #112) |
| 16.6 | A module distribution provides its module's editor with an `arras.editors` entry point named for the module, whose value is an `arras.editor.Editor` (instance, subclass, or function returning one) with `module`, `title`, `formats`, and `command(path, host, port, token)`, and optionally `owns` (16.13), `opens(path)`, `url()`, `templates()`, `new_formats`, and `new_model(path, template)`. The editor is a separate process, a local web server for one file that listens where it is told, refuses requests without its token, saves only to its file, opens no browser, and stops on `SIGTERM`. The token comes from `secrets.token_urlsafe()` and may start with `-`, so `command()` passes it as one argument (`--token=TOKEN`), as the `Editor.command()` docs and the `arras.editor` example do; `--token` and the token as two arguments failed at random in Arras PyPower (arras-energy/arras-pypower#13). Importing the entry point must not import the editor's server, because `editors()` loads every editor to list them. Entry points that cannot be loaded are listed as warnings and left out. A module that installed distributions provide (an `arras.modules` entry point) without an editor gets the default editor (16.37). (2026-11-30, #112; edited 2026-12-03: the token as one argument; edited 2026-12-20, #163: the default editor) |
| 16.7 | The editors of a `glm` model, or of a gridlabd `json` model (one with a `modules` section), are those of the modules it uses, in the order the file names them, that list its format, less those whose `opens()` refuses the file (`editors_for()`); `model_modules()` reads `module NAME` statements and `object NAME.CLASS` blocks of the file itself (not of `#include` files) or the `modules` section of gridlabd JSON, without running the model. Other files (e.g. a PYPOWER `.py` or `.json` case, or a PSS/E `.raw` file) open in every editor that lists their format and whose `opens()` accepts them. The text editor is offered after the module editors for text files (`TEXT_FORMATS`). (2026-11-30, #112) |
| 16.8 | The page server starts one editor process per open model file and module (`EditorServers`) on a free loopback port, with a new random token, the model's folder as working folder, and its output in a log file in the system temporary folder; it reuses the running one, stops a model's editors when the file is renamed or deleted or its project is deleted, and stops them all when it exits. (2026-11-30, #112) |
| 16.9 | A model that uses a module whose distribution is not installed lists the module as missing, and the page offers to install it with `Model.module_installer` (6.17), only when the user asks; when installs are off the offer is not shown. (2026-11-30, #112) |
| 16.10 | The text editor's check reads the model with `arras.model.Model` and `Model.check()` in a separate process (`python -m arras.editor._check FILE`, 120 s limit), so the model's classes stay out of the server and a model that hangs can be stopped; it runs the model's macros, as `arras` does, and turns module installs off when the server has them off. (2026-11-30, #112) |
| 16.11 | The first module editor is Arras PyPower, the `pypower` module's, which `arras-pypower` imports from [eudoxys/ppedit](https://github.com/eudoxys/ppedit) (arras-energy/arras-pypower#2); it needs the DC line modules of the vendored PYPOWER (1.19, #113; `pypower._pypower` in `arras-pypower` since #108). (2026-11-30, #112) |
| 16.12 | The run tool (16.5, when it is built), and the QSTS runs of *Run ▾* (16.35), run each simulation in a separate process, never in the page server's process (unlike `Runner(background=True)`, 2.9), so that one model's classes and handlers stay apart from another's (`Class.registry` is shared by a process, 4.2) and a run whose handler hangs can be stopped. The process reports its progress to the page through `Runner`'s progress callback, called at initialization, after each time step, and at completion (the `stage` argument, #116). (2026-11-30, #112; edited 2026-12-20, #157: the QSTS runs) |
| 16.13 | A module editor keeps the other objects of a model it saves by default: the objects of its module's other classes and of other modules. It lists the classes it writes in `Editor.owns` and saves with `save_model()`, which reads the original model with `arras.model.Model`, so that each module reads and writes its own objects through its API (its classes, 6.15). It then replaces the objects of the owned classes with the editor's GLM, keeps the references other objects make to them by name, and writes the file with `Model.write()`. The merge runs in a separate process, as the check does (16.10). The written file is `arras.model`'s GLM or JSON: comments, macros, and `#include` structure are not kept. Dropping the other objects needs the user to ask. (2026-11-30, #112) |
| 16.14 | The page follows `UIDESIGN.md`. The top bar holds, from the left: the brand, the project name (an input; a new name renames the project folder and its record, `Workspace.rename()`, after the open editors save) with a red dot after it while a module editor has unsaved changes, the projects folder dropdown (16.20), *Undo* and *Redo* (sent to the active module editor), the active module dropdown (the project's modules, then *Install module…*), *Run ▾*, which holds the solvers the active module editor exports and the QSTS runs (16.35; until #157, one button or dropdown per solver), and *Exit* at the right edge. The tab bar holds *Project*, the active module editor's tabs, then *Results*, *Issues*, *Agent*, and *Settings*, which stay in the page (16.19). The projects sidebar, the running-editor chips, and the tool cards of the projects page are gone; the planned tools are linked from the Project tab. (2026-12-01, #120) |
| 16.15 | A project's modules are those its record lists (`modules`, added on the page) and those its active model uses. The record also keeps the active model (`model`, a file in `models/`; default the first `.glm`, `.json`, or other model file) and the active module (`module`; default the first module with an editor). Adding a module installs its distribution when no installed one provides it and installs are on (6.17), and creates the active model `models/NAME.glm` with a `module` statement for each of the project's modules when the project has no model. The active module's editor opens the active model even when the model does not use the module yet, provided its editor lists the format. (2026-12-01, #120) |
| 16.16 | A module editor that sets `Editor.embeds` serves a page that runs in a frame of the Arras Energy page (`Editor.embed_url()`, whose `embed` parameter is the page origin) and talks to it with the page protocol (`arras.editor.PROTOCOL`, `window.postMessage()`): the module page exports its tabs, solvers, display units, whether it has a settings section and an agent page, its state (undo, redo, unsaved changes), its results, and its issues; the Arras Energy page sends it `show`, `undo`, `redo`, `save`, `solve`, `settings`, `action`, `step`, and `goto`. Each side accepts messages only from the other's window and origin. Editors that do not set `embeds` are shown in the frame as their own page, with one tab named for the editor. One frame is kept per open editor, so switching modules keeps their unsaved edits. (2026-12-01, #120) |
| 16.17 | Removing a module from a project lists, in every `.glm` and `.json` model of `models/`, the objects that need it: the objects of its classes, their children, and the objects that refer to any of them by an `object` property, until no more are found (`remove_module()`, in a separate process as 16.13). When there are any, the page asks for confirmation with the list; then they are deleted, the module, its classes, and its globals are dropped, the files are written with `Model.write()` (rewritten as in 16.13), the module leaves the record, and the project's editors restart. The open editors save first. (2026-12-01, #120) |
| 16.18 | The *Settings* tab shows the active module editor's own settings section (its frame, sized to the height it reports) above the standard settings: the globals in the active model, one tab per module: `arras` (the globals of no module, such as `starttime` and `stoptime`, in every project) and each installed module of the project, with a filter and a button beside the *Global* heading that sorts the globals by name, ascending, then descending, then in the order defined (#161, edited 2026-12-20); when `arras.model` cannot read the model, the tabs show the defaults, read-only, with the reason (`module_info()`, read in a separate process; changing them uses `set_globals()`, which rewrites the model as in 16.13 and restarts the project's editors after they save; edited 2026-12-02), the display precision of every unit that the module's classes use and of the units the module page reports, what data imports do with missing values, and the agent back end and API key source. The standard settings are kept in the browser's storage (`arras.settings`), not in the project, and sent to every module page. (2026-12-01, #120) |
| 16.19 | *Results* and *Issues* are pages of the Arras Energy page that show what the active module editor sends (`results`, `issues`) after it loads, saves, or solves the model: cards, action buttons, a step chooser, sortable tables, plots, notes, and a solver log; issues with a level, a location, a message, an optional detail, and a `goto` that the module page follows. *Agent* shows the module editor's agent page when it exports one, else a note; the agent settings are on *Settings*. A plot (`plots`) is a list of series over one x axis (numbers or times), with up to three y axes and an optional current point, drawn with Plotly; a plot that names a table is that table's *Plot* view (*Data* and *Plot* tabs on its block), and a click on a point of a plot over the steps of a multistep result chooses that step (the protocol's `step`). Plotly (`plotly-basic`, MIT license) is vendored in `arras/editor/static/vendor/` and loaded on first use, so the page needs no network; it restores the steps plot that Arras PyPower's own *Results* page had (arras-energy/arras-pypower#7). (2026-12-01, #120) |
| 16.20 | The projects folder dropdown lists the current folder, the folders used recently in this browser (`arras.roots`), and a folder chooser that browses the server machine's folders (`POST /api/folders`); choosing one makes it the projects folder of the running server (`POST /api/root`, which stops every editor server), so `--root` is only the starting folder. (2026-12-01, #120) |
| 16.21 | The Project tab's *New* creates a project, *Open ▾* lists the other projects of the folder, *Save* asks every open module editor of the project to save its model (the protocol's `save`, answered with `reply`), and *Save as* saves them and copies the project folder to a new project (`Workspace.copy()`), which opens. *Archive* (16.33) follows *Save as*. Leaving a project with unsaved edits asks to save, discard, or stay; leaving stops its editors. (2026-12-01, #120; edited 2026-12-14, #152: *Archive*, and *Archive…* in *Open ▾*) |
| 16.22 | *Exit* and closing the window do the same: ask first, stop the server and every editor server it started, and close the window. *Exit* asks "Exit Arras Energy?" (or "Exit without saving changes?" when a module editor has unsaved changes; *No*, *Yes*), then stops the servers (`POST /api/exit`) and closes the window. Closing or leaving the window makes the browser ask to leave, in its own words (browsers do not show a page's text, and may skip the question in a tab never clicked); when the user leaves, the page sends `POST /api/exit/beacon` with `navigator.sendBeacon()`, carrying the `exit_token` of `/api/meta` (a beacon cannot send the `X-Arras` header), and the server stops after `EXIT_GRACE` (3 s) unless another request comes first, so a reload keeps it running. The planned tools' links leave without asking (`location.replace()`), and the page they open keeps the server running; downloads do not leave the page. Browsers let a page close only a tab whose history has one entry or that a script opened, so the page never adds history entries (projects with `history.replaceState()`); a tab that still cannot be closed says so. (2026-12-02, #120; edited 2026-12-02: closing the window asks and stops the server like *Exit*) Browsers let a document ask only after the user interacted with it, and some count only the document clicked, which is often a module editor's frame, so module pages ask before they unload too (the page protocol; Arras PyPower does, arras-energy/arras-pypower#7); a window closed with no interaction at all closes without asking, which no page can change. (edited 2026-12-02) The brand no longer closes the open project: it shows the About box (16.26). (edited 2026-12-03, #123) A page that the terminal closed (16.34) neither asks nor stops the server. (edited 2026-12-17, #154) |
| 16.23 | The page server requires a session token, as module editors do (16.8, ppedit's): `arras --edit` makes a random token, prints and opens the page URL with it (`?token=...`), and the server answers a request only when it carries the token, as that query parameter (a page `GET` sets the session cookie, `token_cookie()`: HttpOnly, SameSite=Strict, named for the token because browsers share `localhost` cookies across ports, and is redirected to the URL without it) or as the cookie; other requests get status 403. The running server keeps its token in `~/.arras/var/editor-PORT.json` (readable by the user only; removed when it stops), so that `arras --edit` on the same port opens its page with the token; a server whose token file is missing is reported, not reused. (2026-12-02, #120) |
| 16.24 | When a project loads, and whenever the page restarts its module editors (the active model changes, the project or a model file is renamed or deleted, a module is removed, globals change), the page imports the modules of the project so that they are available at once: for each of the project's modules (16.15) that no installed distribution provides, it installs the distribution when installs are on (`POST /api/projects/<name>/modules/import`, which changes neither the record nor the active module) and reports it otherwise; then it starts the editor of the active module and of every other module whose editor edits the active model, each in its own frame (16.16), the active module's first, so that choosing a module in the dropdown shows its editor without waiting. The top bar shows the progress after the solvers: the step and the number of steps, a bar, and the elapsed time while busy, then *done*, or the problems, for a few seconds. An editor page is loaded when it sends `ui` (or, for an editor with its own page, when its frame loads), within 60 s. Solvers report the same way: busy from the click (or from the module reporting the solver `busy`) until the solver is no longer busy or the module sends its results, then *done*, or *failed* when the results' `status` is `fail`. (2026-12-02, #121) |
| 16.25 | While the page initializes, a start screen covers it: the brand, the version (`/api/meta`), "Copyright © 2026 Arras", "Released under the MIT License" (the `LICENSE` file), and the initialization progress: reading the server information, reading the projects, then the steps of the first project load (16.24), with the step bar when there are several steps. The start screen is in `index.html`, so it shows before `app.js` runs or the server answers. It closes (fading out) when initialization ends and at least `SPLASH_MIN` (3 s) has passed since the page started loading; a failed step stays shown in red until it closes, and the top bar and the toast keep it afterwards. (2026-12-03, #123) |
| 16.26 | Clicking the brand shows the start screen (16.25) again as the About box, over the page and without the progress: the brand, the version, the copyright and license lines, and a table of the loaded modules with, for `arras` and each module, its distribution, version, license, and copyright (`GET /api/about`). The loaded modules are the open project's modules (those its record lists or its active model uses, 16.15), or every installed module when no project is open. The license is the distribution's `License-Expression`, a short `License`, or its license classifier; the copyright is the first line beginning "Copyright" in its license files (`License-File`); a value that is not found shows as a dash. *Close*, Escape, or a click outside the box closes it. (2026-12-03, #123) |
| 16.27 | `Workspace.download(url, name, description, reuse)` creates a project from a URL: a `.glm` or `.json` model becomes the active model of a new project; a GitHub repository or folder URL is downloaded as the repository's zip archive (1.20) and its folder used; any other URL must be a zip or tar archive (the type read from the contents). An archive whose files are all in one folder uses that folder. A folder with `arras-project.json` is copied whole and its record renamed; otherwise a new project gets the files of the folder's `models/`, `data/`, `runs/`, and `outputs/`, its other top `.glm` and `.json` files in `models/`, and its other top files in `data/` (deeper folders, hidden files, and invalid names are skipped and logged). The name defaults to the repository, folder, or file name made valid (`safe_name()`), the record's `source` is the URL, and `model` is set when there is one. An archive member that is absolute or leaves the archive (`..`), a tar link that leaves it (`tarfile` `data` filter), more than `MAX_FILES` (10000) files, or more than `arras.urls.maxsize()` bytes is refused; zip links are skipped; the archive is extracted in a hidden folder of the projects folder and nothing is left when the download fails. The Project tab's *Download…* (`POST /api/projects/download`) and `arras -P URL` (through the running server when there is one; a project downloaded from the same URL is reused) call it. (2026-12-03, #125) |
| 16.28 | `Project.import_url(folder, url, name, overwrite)` downloads a file into a project folder (default name: the URL's file name); the files section's *Import URL…* calls it (`POST /api/projects/<name>/import`). The module manager's *Install module* dialog takes an optional URL (`POST /api/projects/<name>/modules/add` with `url`, and `POST /api/modules/install`), passed to `Model.module_installer(name, url)` (6.20) and kept in the record's `module_urls`, so that importing the project's modules (16.24) installs from it too; removing the module removes its URL. A `.py` URL is refused there, since it is loaded by the model (`module NAME @ "URL";`), not installed. `/api/meta` gives `urls` (`arras.urls.enabled()`), and the page disables its URL controls when URL access is off. (2026-12-03, #125) |
| 16.29 | `arras PROJECT` opens project `PROJECT` as `arras -P PROJECT` does, including a project at an `http` or `https` URL, which is downloaded (16.27). A positional argument that is not a URL and is an existing file or a `.glm` or `.json` file name is taken for a model file and refused as `arras FILE` is (16.1). `PROJECT` and `-P` with different values fail with exit code 1. `-P` is kept. (2026-12-04, #134, at the maintainer's request; edited 2026-12-31, #166: a `.zip` file is a project archive, 16.38) |
| 16.30 | `arras --remote [MASK]` lets browsers on other machines open the page: the server listens on every interface (`--host` defaults to `0.0.0.0`) and accepts a request only when its client address (the TCP peer, `request.remote_addr`; an IPv4-mapped IPv6 address taken as IPv4) is a loopback address or in one of the networks of `MASK`, else answers status 403. `MASK` is a comma-separated list of IPv4 or IPv6 addresses, CIDR networks, or IPv4 networks with a netmask, host bits ignored (`parse_mask()`, `client_allowed()` in `arras.editor.server`); it defaults to `any`, every address. The session token (16.23) is still required. The server prints a second URL, with the machine's host name and the token, and the accepted networks. A non-loopback `--host` without `--remote` accepts any address, as before; `--remote` with a loopback `--host` fails with exit code 1; `--remote` is ignored when a running server is reused. The mask applies to the page server only: module editor servers listen on the same interface and require their own token (16.8) but accept any address. Remote access uses plain HTTP; the documentation says to use it on trusted networks only. (2026-12-09, #146, at the maintainer's request) |
| 16.31 | The page server runs in a Docker container made from the image `ghcr.io/arras-energy/arras`. The repository's `Dockerfile` builds it from `python:3.12-slim` with `git`, this build's `arras`, and the module distributions of the build argument `ARRAS_MODULES` (default `pypower`; other modules are installed when a model loads them, 6.17); it runs as a non-root user whose home folder and `site-packages` are writable by every user, with the projects folder `/home/arras/arras-projects` (a volume), and starts `arras --host 0.0.0.0 --remote --no-browser` (16.30), since only the ports that `docker run -p` publishes reach it and every request needs the token (16.23). The workflow `.github/workflows/docker.yaml` builds and smoke tests the image on pull requests (the server answers `GET /api/meta` with the token and 403 without it), and pushes it for `linux/amd64` and `linux/arm64` on pushes to `main` (tag `latest`) and release tags (the version). `arras --docker [PROJECT]` runs the server in a container instead of in the local Python (`arras.editor.container`): it pulls the image (`--image IMAGE` or `ARRAS_IMAGE` choose it, `--no-pull` skips the pull), mounts the host projects folder (`--root`), runs the container as the host user (Linux and macOS) with `--rm --init`, publishes the page port and the 20 ports after it on `127.0.0.1` (every interface with `--remote`) with the same numbers inside, passes a token made on the host in the environment variable `ARRAS_TOKEN` (not on a command line), waits until the server answers, prints the URL, and opens the browser unless `--no-browser`; Ctrl-C stops the container. `serve()` takes its token from `ARRAS_TOKEN` when set (at least 16 characters), and module editor servers take their ports from `ARRAS_EDITOR_PORTS` (`FIRST-LAST`, `arras.editor.servers.editor_ports()`) when set, so that the container can publish them. `--docker` with `--host` or a `--remote` mask (Docker's port forwarding can replace the client address with the gateway's), and `--image` or `--no-pull` without `--docker`, fail with exit code 1. (2026-12-09, #148, at the maintainer's request) |
| 16.32 | An Amazon EC2 machine image (AMI) runs the page server image (16.31) as the systemd service `arras.service`. `ec2/arras.pkr.hcl` (Packer, `amazon-ebs`) builds it in one region (default `us-west-2`) from the newest Canonical Ubuntu 24.04 LTS x86_64 image, with a 16 GB gp3 volume and IMDSv2 required: `ec2/setup.sh` installs Docker (`docker.io`), pulls the image and pins it by digest in `/etc/arras/image`, so instances start the same image without the registry; makes `/var/lib/arras/projects` (owned by the image's user, uid 1000); and leaves no session token, SSH host keys, or cloud-init logs in the AMI. `ec2/arras-start.sh` (`/usr/local/sbin/arras-start`) makes the session token at first boot (`/etc/arras/token.env`, root only, passed with `docker run --env-file`), writes the page URL with the instance's public host name (IMDSv2) and the token to `/etc/arras/url` (root only), and runs the container with `--rm --init --pull never`, ports 8070 to 8090 published on every interface (the instance's security group decides who reaches them) and the projects folder mounted. The workflow `.github/workflows/ec2.yaml` checks the template and scripts on pull requests that change them (`packer fmt`, `packer validate`, `shellcheck`); after a successful `Docker` run on `main` it builds the AMI from that run's image `sha-<commit>`, and on `workflow_dispatch` from a given tag (default `latest`). It uses GitHub OIDC for AWS: repository variables `AWS_ROLE_ARN` (the build job is skipped when unset), `AWS_REGION`, `EC2_AMI_USERS` (accounts that may launch the AMI), and `EC2_KEEP_AMIS` (default 3: older AMIs tagged `Application=arras` and their snapshots are removed). AMIs are tagged `Application`, `Commit`, `Image`, `Built`. Not provided: instances, security groups, DNS, TLS (plain HTTP as in 16.30), arm64 AMIs. (2026-12-09, #150, at the maintainer's request) |
| 16.33 | Projects are archived as zip files. `Project.archive(file)` writes one top folder named for the project, holding `arras-project.json` and every file of the project folder and its subfolders; hidden files and folders and symbolic links are left out. `Workspace.unarchive(archive, name, description, filename)` creates a project from a zip archive (a path or a file object) through the code of `Workspace.download()` (16.27): a folder with `arras-project.json` is copied whole and its record renamed (its `description`, `created`, `model`, `modules`, and `module` kept), otherwise the files are sorted into the project folders; the same refusals apply (unsafe members, more than `MAX_FILES` files, more than `arras.urls.maxsize()` bytes), a file that is not a zip archive is refused, and nothing is left in the projects folder when extraction fails. The name defaults to the archive's file name without its extension, made valid (`safe_name()`); an existing project of that name is an error. A project made from a plain folder gets the description "Created from FILENAME" and no `source`. The Project tab's *Archive* button, to the right of *Save as…*, has the open module editors with unsaved edits save, then downloads `NAME.zip` from `GET /api/projects/<name>/archive`; *Open ▾ → Archive…* opens a dialog with a `.zip` file chooser and an optional project name, uploads to `POST /api/projects/upload` (multipart `file`, `name`), and opens the new project. (2026-12-14, #152, at the maintainer's request; 16.32 is taken by the open #151) |
| 16.34 | While `arras` runs the page server in a terminal, the terminal takes commands (`arras.editor.console`): `open` opens the page in a browser again (`webbrowser.open()`; the URL is printed when no browser opens); `close` closes the open pages, asking in the terminal first when a module editor has unsaved changes, and the server keeps running; `save` has every open page save its project (*Save*, 16.21), and `save NAME` has the one open page save its project as project `NAME` (*Save as*), which it opens (refused when more than one page is open); `quit` stops the server, asking first when a module editor has unsaved changes, `quit --force` stops it without asking, and `quit --save` saves every open project first and does not stop when a save fails; `shell [ARGS ...]` opens a shell or runs a command in the server's environment (16.36); `help` lists the commands. Ctrl-C once prints a reminder and Ctrl-C again stops the server without saving; a command typed between them starts the count again. The server reaches the pages through `Commands`: a page whose `/api/meta` has `console` true polls `GET /api/commands?client=ID&after=N` (a long poll of up to 20 s; `ID` is made by the page when it loads), runs each command (`state`, `save`, `close`, `exit`), and answers with `POST /api/commands/reply`; a page counts as open until 30 s after its last poll, or until it unloads (`POST /api/commands/leave`, a beacon with the `exit_token`, 16.22). A page closed by the terminal stops its project's module editors, shows that the server still runs, and does not send the exit beacon; a page told that the server stops shows that it stopped. Terminal commands are on when standard input and output are terminals; `arras --no-input` turns them off, as do a service or container without a terminal (the Docker image and the AMI, 16.31, 16.32) and the end of standard input: then a single Ctrl-C stops the server, as before. `arras --docker` takes no terminal commands. (2026-12-17, #154, at the maintainer's request) |
| 16.35 | One nested *Run ▾* dropdown on the top bar replaces the solver buttons and dropdowns (`UIDESIGN.md` item 18). It lists the solvers that the active module editor exports in `ui` (16.16), each as a submenu (a solver with `items`, grouped by `group`) or an item (a solver without), named for the solver's `title` without a leading "Run ", so Arras PyPower's *Run PF* and *Run OPF* show as *PF* and *OPF* without a change to the page protocol or the module; then the *QSTS ▸* submenu, shown like the module's solvers, with two items (a label with two items below it until 2026-12-20): *Timeseries* runs the project's active model from `starttime` to `stoptime` with event-driven (dynamic) time steps, as `arras --run PROJECT` does, and *Realtime* runs it in realtime mode (`-D run_realtime=TRUE`, 2.17): from now, with 1 s time steps locked to the wall clock, until `stoptime` (a `stoptime` before now is `NEVER`) or *Stop*, an item shown after them while a run runs; *QSTS ▸* shows ● while a run runs. The page server runs one QSTS run at a time per project, each in its own process (16.12; `python -m arras.editor._qsts`, with `--check`, in the model's folder, module installs off when the server has them off), reads its progress lines, and keeps the newest 2000 output and message lines (`POST`/`GET /api/projects/<name>/qsts`, `POST .../qsts/stop`, which sends `SIGTERM`, so the run stops at its next time step and finalizes; the process is killed 10 s later if it has not ended). An active model in another format that `arras.model.Model` reads (a PYPOWER `.py` case, as Arras PyPower saves, a PSS/E `.raw` file, ...) is converted by the run process to `runs/STEM.glm`, which it writes when the file is missing or older than the model and keeps otherwise, so the run follows the model's edits without the user making the GLM; a model that cannot be converted fails the run with `LDERR` and the converter's message (edited 2026-12-20: such models were refused). For such a model the *Settings* tab shows and changes the globals of `runs/STEM.glm` (converted first when needed), not of the model, which keeps its format and its editor; applied values are also kept in the project record (`globals`, by model file and module) and set again by every new conversion, so they survive the model's edits (edited 2026-12-20: those globals could not be changed). When a run starts, the time series that Arras PyPower keeps in a PYPOWER `.py` case (`ppc["series"]`, its multistep OPF input, which `arras.model` does not read) become players of the run (`arras.editor._players`): the series are combined as Arras PyPower combines them (common times, shared columns summed), and each bus, generator, or DC line they change gets a `tape` `multiplayer` child reading `runs/STEM_players/OBJECT.csv`, written again at each run start and added to the model the run reads, not to `runs/STEM.glm`. A bus's player writes its base load `S` (the bus resets `Pd` and `Qd` to `S` before each solve), with the case value for the part a series does not give; generators and DC lines get `Pmin` and `Pmax`. Timed series play at their times, and set `starttime` and `stoptime` to the first and last step unless set on *Settings*; untimed series play from `starttime` every `delta` hours; a *Realtime* run plays them from now. Series that do not fit the model fail the run with `LDERR` (2026-12-20). The model is written to `runs/MODEL_MODE.json` when the run ends. The page polls the run every second while it runs and shows it in the top bar (the clock, the percent done for *Timeseries*, the realtime metric for *Realtime*), on *Results* (above the module's results) and on *Issues* (the `ERROR` and `WARNING` lines; the "simulation stopped" line of a stopped run is not an issue). It asks to save unsaved module editor changes before a run, since the run reads the saved file. Renaming or deleting the project, changing the projects folder, and *Exit* stop the run; leaving the project does not, and reopening it shows the run. (2026-12-20, #157) |
| 16.36 | The terminal command `shell` opens an interactive shell, and `shell ARGS ...` runs the rest of the line (unparsed, so the shell's quoting, pipes, and redirections apply) as one shell command line, in the server's environment (the variables of the `arras` process) and in the projects folder (`Console(root=...)`, the workspace root). The shell is `$SHELL`, else `/bin/sh` (`-c` for a command line), or `%COMSPEC%` on Windows (`/c`) (`shell_command()`). The terminal returns to the `arras>` prompt when the shell or command ends and prints a nonzero exit status; the server keeps running meanwhile. While it runs, the terminal commands do not read the standard input: on POSIX systems `stdin_reader()` reads it only while a command line is awaited (`select()` and `os.read()` with its own line buffer, `fd_reader()`), so the shell gets every line typed; Ctrl-C goes to the shell or command only (the console sets a Python SIGINT handler that does nothing while it waits, which the shell's process does not inherit) and does not count toward the Ctrl-C-twice stop. Where the standard input cannot be shared (Windows, where a thread reads it), the interactive `shell` is refused and `shell ARGS ...` runs with no standard input. No HTTP route reaches the command, so pages, `--remote` pages included, cannot use it; it is off wherever the terminal commands are off (`--no-input`, the Docker image, the AMI). (2026-12-20, #159, at the maintainer's request) |
| 16.37 | Every installed module (an `arras.modules` entry point) whose distribution provides no `arras.editors` entry point is edited in the default editor (`UIDESIGN.md` item 19): `editors()` and `get_editor()` add a `DefaultEditor(module)` for it (`editors(default=False)` leaves them out; a module whose editor entry point fails to load gets none). It is a module editor like the others (16.6, 16.8, 16.16): `python -m arras.editor.default MODULE FILE`, one process per model file and module, `glm` files and gridlabd `json` files, embedded with the page protocol, the token in the `X-Arras-Token` header of its API requests. It reads the model with `arras.model.Model` (`strict` off, so values saved invalid read again) and loads the module when the model does not. It exports one tab (id `objects`) named for the module, with the number of the module's objects; a *Class* dropdown at the start of the top row lists the classes the module registers, in that order and with their object counts, and chooses the class whose objects the rows list (that class's only, not those derived from it). (Edited 2026-12-20, maintainer: first one tab per class, then one tab named for the class shown for modules with more than five classes, now one tab named for the module for every module.) The properties offered are the header properties (`name` first, without `id` and `class`) and the class's own and inherited properties with access `PUBLIC`, `REFERENCE`, or `PROTECTED` (the last read-only); the *input* properties, shown by default with `name`, are those with access `PUBLIC` or `REFERENCE` and no `OUTPUT` flag; columns show header properties, then class properties by name; the choice is kept in the browser's storage for each module and class. Edit boxes follow the type: `bool` and `enumeration` a dropdown (with the class default first), `set` a list of check boxes, `double`/`real`/`float` decimal text, integers a number box with spinners (text for a hexadecimal value), `object` and `parent` a search box listing the model's object names, others text. Accepting a row checks every value (`Session.verify()`): *invalid* (light red) when `Model.validate()` refuses it, an object reference names no object or makes a parent loop, or a `REQUIRED` property is empty; *unverifiable* (light yellow) when the value is accepted but is known only at run time: a type `arras.model` does not check (`UNCHECKED`), a `double` or `complex` expression, or an `enumeration` or `set` given as a number. Every value is stored whatever its status (an empty value removes it); a new name is the exception: one that `Model.rename()` refuses leaves the name unchanged and is marked invalid. The statuses stay until the value changes or is checked again, and are sent as `issues` with a `goto` to the value. *Check* checks the checked objects (or every object of the class), *Delete* deletes them with `children="orphan"`, *New* adds `CLASS_N`, *Import* reads CSV (header row) or JSON (a list, an object keyed on name, or gridlabd JSON) into objects of the class (a name of another class's object is refused), and *Export* writes CSV of the checked objects (or all) with the columns shown and the values set. Edits stay in the editor's model until the page's *Save* (the protocol's `save`), which writes the file with `Model.write()` (16.13: the first save of a GLM file with comments or macros asks first, with `reply` `confirm`); *Undo* and *Redo* restore snapshots of the objects and statuses (`UNDO_DEPTH` 100). Opened on its own (no `embed`), the page says that it opens in the Arras Energy page. The default editor edits `.glm` and `.json` models only: when the active model has another format (e.g. a PYPOWER `.py` case, which holds only `pypower` objects), `POST /api/editor/open` answers 409 with `convert`, and the page shows, in place of the editor, a notice with *Convert to STEM.glm*, which (after unsaved module editor changes are saved, and after the user confirms) writes `models/STEM.glm` from the model with `arras.model` and the *Settings* globals recorded for it (`POST /api/projects/<name>/models/convert`, in a separate process; an existing file is replaced only after the user confirms), makes it the active model, and restarts the project's editors; the original file is kept, and what `arras.model` does not read from it (Arras PyPower's time series, costs, geodata) is not in the GLM file. (2026-12-20, #163) |
| 16.38 | `arras FILE.zip` and `arras -P FILE.zip` unpack a project archive into a new project of the projects folder and open it (`arras.editor.cli.open_archive()`), by the rules and refusals of `Workspace.unarchive()` (16.33). The argument is an archive (`is_archive_file()`) when it is not a URL, ends in `.zip`, and is an existing file or has a folder part; otherwise it names a project (16.29), so a project whose name ends in `.zip` still opens. The project is named for the file. An existing project of that name is never replaced or reused, because its files may have changed since the archive was made: the command fails with exit code 1, and the message names `arras NAME`, which opens that project. When an Arras Energy server already runs on the port, the archive is sent to it (`POST /api/projects/upload`), so the project goes to that server's projects folder. With `--docker`, the archive is unpacked on the host after the image is pulled and before the container starts, because the container cannot read the file. (2026-12-31, #166, at the maintainer's request) |

## Module layout

```
src/arras/
  __init__.py      package docs (CLI options, Python API); re-exports
  main.py          main(args): `arras` command entry point
  folders.py       PACKAGEDIR, userdir(), workdir(), search_path(), findfile(): folders
  urls.py          is_url(), raw(), github_archive(), fetch(), download(), localfile(), UrlError: URL access (1.20)
  runner.py        Runner(*args, model, background, progress): runs a simulation
  exitcodes.py     gridlabd exit codes
  exceptions.py    ArrasException, exception(): error output
  globals.py       Globals(values, **kwargs): global variables
  oclass.py        Class(name, module, passconfig), Property: object classes
  units.py         Units(file), Unit: unit manager
  unitfile.txt     copy of gridlabd runtime/unitfile.txt
  model.py         Model(file, globals, strict), Object: models; file I/O through converters.arras (6.21)
  module.py        Module(name, major, minor, **solvers): modules, solver dispatch
  _find.py         find(model, spec), FindError: group (find) expressions (1.15)
  _core.py         CoreError, Prop, cprintf(), mktime(), localtime(), ...: gridlabd core behavior shared by module packages (1.16)
  _values.py       get_double(), set_complex(), text_to_double(), fmt(), fdiv(), ...: property value helpers shared by module packages (1.18)
  editor/          the model editor (group 16)
    __init__.py    package docs (arras --edit, the page protocol); Editor, DefaultEditor(module), EditorError, PROTOCOL, editors(default), get_editor(module, default), installed_modules(), model_modules(), editors_for(), save_model(), module_info(), set_globals(), remove_module()
    cli.py         main(argv), serve(root, host, port, project, browser, remote, console), run_console(server, console), without_editor(modules, available), session_token(), is_archive_file(arg), open_archive(file, root, base, meta): arras --edit
    console.py     Commands, Console(commands, url, root=...), stdin_reader(), shell_command(): terminal commands of the page server (16.34, 16.36)
    container.py   run(root, port, ...), docker_command(...), wait_for_server(port, token), ContainerError, IMAGE: arras --docker (16.31)
    project.py     Workspace(root), Project(path), ProjectError, FOLDERS, RECORD_FIELDS: project folders (16.2, 16.15); Workspace.download(), Project.import_url() (16.27, 16.28); Project.archive(), Workspace.unarchive() (16.33)
    default.py     Session(path, module), create_app(path, module, token), python -m arras.editor.default MODULE FILE: the default editor (16.37)
    servers.py     TOOLS, EditorServers(host), editor_ports(), free_port(host, ports): editor processes (16.8, 16.31)
    server.py      create_app(root, allow_remote, shutdown, servers, token, allow_from, commands): page server and API
    _stub.py       placeholder pages of the planned tools (16.5)
    _check.py      python -m arras.editor._check FILE: the text editor's check (16.10)
    _qsts.py       QstsRuns, convert(), python -m arras.editor._qsts --mode MODE --output FILE [--globals JSON] MODEL: the QSTS runs of Run ▾ (16.35)
    _players.py    case_series(), combine(), attach(): the time series of a PYPOWER case played into a QSTS run (16.35)
    _save.py       python -m arras.editor._save: save_model()'s merge (16.13)
    _modules.py    python -m arras.editor._modules: module_info(), set_globals(), remove_module() (16.17, 16.18)
    static/        index.html, app.js, style.css (the Arras Energy page, UIDESIGN.md); text.html, text.js (text editor); default.html, default.js, default.css (default editor, 16.37); vendor/ (Plotly for Results plots, 16.19)
  _test/           pytest tests, one test_<module>.py per module; test_examples.py checks examples/
    data/          gridlabd-written test inputs (case14.json)

# moved: src/assert/ is in arras-energy/arras-assert (distribution
# arras-assert, decision group 8), installed by install_module() (6.17)
# moved: src/climate/ is in arras-energy/arras-climate (distribution
# arras-climate, decision group 9), installed by install_module() (6.17)
# moved: src/tape/ is in arras-energy/arras-tape (distribution
# arras-tape, decision group 10), installed by install_module() (6.17)
# moved: src/pypower/ is in arras-energy/arras-pypower (distribution
# arras-pypower, decision group 11), installed by install_module() (6.17);
# its src/pypower/_pypower/ was src/arras/_pypower/ from #95 to #108 (1.19)
# moved: src/powerflow/ is in arras-energy/arras-powerflow (distribution
# arras-powerflow, decision group 12), installed by install_module() (6.17)
# moved: src/generators/ is in arras-energy/arras-generators (distribution
# arras-generators, decision group 13), installed by install_module() (6.17)

examples/          example models, each folder with a README.md (source, copy date, license)
  pypower/         PYPOWER 5.1.16 built-in cases (.py)
  powerworld/      PowerWorld auxiliary files (.aux)
  pslf/            GE PSLF EPC cases (.epc)
  psse/            PSS/E RAW cases (.raw)
  cyme/            CYME network databases (.mdb, module powerflow)
  synergee/        SynerGEE model database and warehouse (.mdb, module powerflow)
  dew/             EDD DEW/ISM models (.dew, with their .xlsx equipment databases, module powerflow)
  taxonomy/        PNNL taxonomy feeders (.glm, module powerflow)

Dockerfile         image of the page server, ghcr.io/arras-energy/arras (16.31)
.dockerignore      files left out of the image's build context
ec2/               EC2 machine image of the page server (16.32)
  arras.pkr.hcl    Packer template (amazon-ebs, Ubuntu 24.04)
  setup.sh         provisions Docker, the pinned image, and arras.service
  arras-start.sh   first-boot token and URL; runs the container
  arras.service    systemd unit
.github/workflows/
  docker.yaml      builds and smoke tests the image; pushes it from main and release tags (16.31)
  ec2.yaml         checks ec2/ on pull requests; builds the EC2 AMI after each Docker push from main (16.32)
```

Dependencies between modules (`runner` imports `model` when a `Runner`
is created; since 1.12 `globals` no longer imports `runner`):

```mermaid
flowchart LR
  main --> runner
  main --> editor
  editor --> model
  main --> exceptions
  main --> exitcodes
  main --> urls
  editor --> urls
  model --> urls
  urls --> folders
  folders -.-> urls
  globals --> folders
  units --> folders
  model --> folders
  runner --> folders
  runner --> model
  runner --> exitcodes
  runner --> module
  oclass --> units
  model --> globals
  model --> oclass
  model --> units
  module --> oclass
  core --> model
  core --> oclass
  core --> runner
  values --> oclass
```

`folders` imports `urls` only inside `findfile()`, with
`importlib.import_module()` (dotted arrow), because `urls` uses
`folders.userdir()`.
`core` is `arras._core` (1.16) and `values` is `arras._values` (1.18).
No `arras` module imports them: they are kept for the module packages.
The vendored PYPOWER, `vendored` below, is `pypower._pypower` in
`arras-pypower` (1.19).

`model` reaches the module packages only through the `arras.modules`
entry point (6.15), so `arras` does not import them. `find` is `arras._find` (1.15).
Modules in their own distributions (`assert`, in `arras-assert`;
`climate`, in `arras-climate`; `tape`, in `arras-tape`, which also
imports `core`; `pypower`, in `arras-pypower`, which also imports
`core` and `values`, and has `vendored`; `powerflow`, in `arras-powerflow`,
which also imports `core`, `values`, and `globals`, and `vendored` from
`arras-pypower`, which it depends on;
`residential`, in
`arras-residential`, which also imports `core` and `values`, and
`climate` only for models that have climate objects (a dependency, 1.17); `commercial`,
in `arras-commercial`, which also imports `core` and `values`, `climate`
as `residential` does, and `powerflow._common.isa()` (`arras-powerflow`)
for models with powerflow objects; and `generators`, in `arras-generators`, which also
imports `values`, `climate` as `residential` does, and
`powerflow._common.isa()` (`arras-powerflow`) for models with powerflow
objects) depend on `arras` the same way and are
reached the same way, after `install_module()` installs them (6.17).

## Contracts

| class | constructor | holds |
|---|---|---|
| `Globals` | `Globals(values=None, **kwargs)` | global variables, as strings via `get()` |
| `Class` | `Class(name, module=None, passconfig=0)`, `Class.declare(name, parent)` | class registry entry and its properties |
| `Units` | `Units(file=None)` | unit list; `find()` returns `Unit`, `convert()` returns a number |
| `Model` | `Model(file=None, globals=None, strict=True)` | globals, modules, classes, schedules, filters, objects |
| `Module` | `Module(name, major=0, minor=0, **solvers)`, `Module.load(name)` | module registry entry, its solvers; its classes through `Class.registry` |
| `Runner` | `Runner(*args, model=None, background=False, progress=None)` | the model run, exit code, output and error lines, clock, step count |
| module package | `load(model)` (`arras.modules` entry point) | registers the module, its classes and event handlers, and its globals (1.13) |
| module editor | `Editor` subclass (`arras.editors` entry point) | `module`, `title`, `formats`; `command(path, host, port, token)` starts its server (16.6); `embeds` and the page protocol put its tabs, solvers, results, and issues in the Arras Energy page (16.16) |

A `Model` composes the others: it owns one `Globals`, registers its classes
in the shared `Class.registry`, and checks units with the shared
`Class.units`.

## Sources

Each module is checked against these gridlabd files (`master` 076e78a):

| module | gridlabd source |
|---|---|
| `globals` | `source/globals.cpp`, `globals.h`, `convert.cpp`, `timestamp.cpp`, `random.cpp`, `tmpfile.cpp`; `docs/GLM/Global/` |
| `oclass` | `source/class.cpp`, `class.h`, `property.cpp`, `property.h`, `unit.cpp`, `load.cpp`, `cmdarg.cpp`; `docs/GLM/Directive/Class.md`, `docs/Command/Modhelp.md` |
| `units` | `source/unit.cpp`, `unit.h`, `runtime/unitfile.txt`; `docs/Command/Unitstest.md` |
| `model` | `source/load.cpp`, `json.cpp`, `object.cpp`, `module.cpp`, `save.cpp`; `docs/GLM/Directive/` |
| `module` | `source/module.h`, `module.cpp`, `exec.cpp` (`clock_update_modules()`, `syncall_internals()`, `sync_heartbeats()`, module calls in the sync passes), `deltamode.cpp`, `object.cpp` (`object_heartbeat()`), `random.cpp`, `schedule.cpp`, `loadshape.cpp`, `transform.cpp`, `transform.h`, `enduse.cpp`, `timestamp.h`, `timestamp.cpp`; `docs/GLM/Directive/Module.md` |
| `exitcodes` | gridlabd exit codes |
| `runner` | `source/exec.cpp`, `object.cpp`, `main.cpp`, `module.cpp`; `python/python.cpp` (`python_module_load()`, `python_event()`); `docs/GLM/Object/Events.md`, `docs/Module/Python.md` |
| `pypower` | moved to `arras-pypower` with group 11 (#95) |
| `powerflow` | moved to `arras-powerflow` with group 12 (#103) |
| `generators` | moved to `arras-generators` with group 13 (#101) |
| `commercial` | moved to `arras-commercial` with group 14 (#99) |
| `residential` | moved to `arras-residential` with group 15 (#97) |
| `_find` | `source/find.cpp` (`find_pgm_new()`, `expression()`) |
| `_core` | `source/convert.cpp` (`convert_to_double()`, `convert_to_complex()`, `convert_from_double()`, `convert_from_complex()`, `convert_from_set()`), `timestamp.cpp` (`local_datetime()`, `strdatetime()`, `mkdatetime()`), `unit.cpp` (`unit_convert_ex()`), `class.cpp` (`class_property_to_string()`), `object.cpp` (`object_get_value_by_name()`, `object_set_value_by_name()`), `output.cpp` (`output_error()`), `exec.cpp` (`exec_setexitcode()`); moved from `tape._common` (1.16) |
| `_values` | `source/gridlabd.h` (`gld_property` value access), `complex.h` (notations), `convert.cpp` (`convert_to_double()`, `convert_to_complex()`, `convert_from_complex()`); moved from `pypower._common` (1.18) |

## Files and formats

| format | read | write | reference |
|---|---|---|---|
| GLM | `Model.read_glm()` (files, text, URLs) | `Model.write_glm()` | `source/load.cpp`, `source/save.cpp` |
| project archive | `Workspace.download()` (zip, tar, GitHub archives), `Workspace.unarchive()` (zip) | `Project.archive()` (zip) | decisions 16.27, 16.33 |
| gridlabd JSON | `Model.read_json()`, `Model.load_classes()` | `Model.write_json()` | `source/json.cpp` (`gridlabd -o FILE.json`, `gridlabd --modhelp=json MODULE`) |
| unit file | `Units()` | — | `runtime/unitfile.txt` |
| modhelp text, class GLM, class XML | — | `Class.modhelp()`, `to_glm()`, `to_xml()` | `source/cmdarg.cpp`, `source/class.cpp` |

## Dependencies

| need | status |
|---|---|
| third-party packages | Flask, for the page server of `arras --edit` (16.4), whose page vendors Plotly (`plotly-basic`, JavaScript, MIT) for its *Results* plots (16.19); the rest of `arras` uses the standard library and `converters` (6.21), which brings `simplekml` |
| `converters` | `converters.arras` reads and writes model files (6.21), [arras-energy/converters](https://github.com/arras-energy/converters); in `requirements.txt` as `converters @ git+...`; it needs `arras` only through its `arras` extra; imports `arras.model` |
| `gridlabd` install | not needed (since #45); only gridlabd-written JSON for module classes |
| `arras-assert` | the `assert` module (group 8), [arras-energy/arras-assert](https://github.com/arras-energy/arras-assert); installed on demand (6.17); not a test dependency since `generators` moved (#101): no `arras` test loads it |
| `arras-climate` | the `climate` module (group 9), [arras-energy/arras-climate](https://github.com/arras-energy/arras-climate); installed on demand (6.17); imported by `generators`, `commercial`, and `residential` (in `arras-generators`, `arras-commercial`, and `arras-residential`) only for models with climate objects, and a dependency of those distributions (1.17, #132); a test dependency of `arras-powerflow` (its CI installs it with `--no-deps`), not of `arras` since `powerflow` moved (#103) |
| `arras-tape` | the `tape` module (group 10), [arras-energy/arras-tape](https://github.com/arras-energy/arras-tape); installed on demand (6.17); a test dependency of the module distributions (their CI installs it with `--no-deps`), not of `arras` since `powerflow` moved (#103); imports `arras._core` (1.16) and `arras._find` (1.15) |
| `arras-pypower` | the `pypower` module (group 11), [arras-energy/arras-pypower](https://github.com/arras-energy/arras-pypower); installed on demand (6.17); a dependency of `arras-powerflow` for the vendored PYPOWER `pypower._pypower` (1.19, #108), not of `arras`; imports `arras._core` (1.16) and `arras._values` (1.18) |
| `arras-powerflow` | the `powerflow` module (group 12), [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow); installed on demand (6.17); no `arras` test loads it (the tests that name a module `powerflow` use stand-in classes); imports `arras._core` (1.16), `arras._values` (1.18), and `arras.globals`, and `pypower._pypower` from `arras-pypower`, a dependency (1.19); a test dependency of `arras-generators`, `arras-commercial`, and `arras-residential`, whose tests load `module powerflow;` |
| `arras-generators` | the `generators` module (group 13), [arras-energy/arras-generators](https://github.com/arras-energy/arras-generators); installed on demand (6.17); no `arras` test loads it; imports `arras._values` (1.18) and `powerflow._common.isa()` (`arras-powerflow`), and posts to the accumulators of `powerflow` meters |
| `arras-commercial` | the `commercial` module (group 14), [arras-energy/arras-commercial](https://github.com/arras-energy/arras-commercial); installed on demand (6.17); no `arras` test loads it; imports `arras._core` (1.16), `arras._values` (1.18), and `powerflow._common.isa()` (`arras-powerflow`) |
| `arras-residential` | the `residential` module (group 15), [arras-energy/arras-residential](https://github.com/arras-energy/arras-residential); installed on demand (6.17); no `arras` test loads it; imports `arras._core` (1.16) and `arras._values` (1.18) |
| `git` and `pip` | needed only to install a module's distribution on demand (6.17, 6.20) |
| Docker | needed only for `arras --docker` (16.31); the image `ghcr.io/arras-energy/arras` is built from `Dockerfile` by `.github/workflows/docker.yaml` |
| Packer and AWS | needed only to build the EC2 AMI (16.32): `.github/workflows/ec2.yaml` installs Packer and assumes the IAM role of `AWS_ROLE_ARN` by GitHub OIDC; the AMI pulls the image from `ghcr.io`, so the package must be public |
| network | needed only for URLs (1.20): models, includes, modules, data files, and projects named by URL, and module installs |
| module editors | `arras-pypower` provides the `pypower` editor (Arras PyPower, 16.11, arras-energy/arras-pypower#2), which uses the page protocol (16.16) from the arras-pypower PR that follows #120; `arras-climate` has an editor in arras-energy/arras-climate#1 that does not use it yet |

## Known issues to handle

- `arras-tape` opens its player and shaper files directly, so they cannot
  be URLs until it finds them with `arras.folders.findfile()` (1.20).
- `[project.urls]` in `pyproject.toml` point to `arras-energy/gridlabd` and
  `https://arras.energy/gridlabd`, not to this repository and its
  documentation site (#20).
- The GLM that `write_glm()` produces has not yet been loaded with
  `gridlabd` (#16).
- `arras.model.Model.modules` still holds each module as a `dict` of
  `major` and `minor`; `Model.load_module()` does not yet create or use an
  `arras.module.Module` (see open question 4), though module packages
  (1.13) call `Module.load()` themselves.
- `arras` writes object `clock` values with time zone abbreviations
  (`2001-01-01 00:00:00 PST`) that `Globals.timestamp_from_string()` does
  not read back (#41); `assert` (`arras-assert`) resolves the abbreviation
  against the model's time zone.
- The GLM clock block does not read `timestamp` (gridlabd's other name for
  `starttime`), and object names may not contain spaces, which gridlabd
  accepts; the ported climate and tape autotests are changed for the
  first, the climate autotests for both (`src/climate/_test/data/README.md`
  in `arras-climate`, and `src/tape/_test/data/README.md` in `arras-tape`).
- The GLM reader replaces each run of whitespace in an object name with
  `_`, in the name and in references, because `arras` object names cannot
  contain whitespace (arras-energy/converters#14); the taxonomy feeders in
  `examples/taxonomy/` need it.
- `arras` does not refresh `randomvar` properties, so the tape autotests
  (in `arras-tape`) that record them use a seeded Python handler (10.9); the climate tests
  (in `arras-climate`) still declare GLM stand-ins for the tape classes they use, which they
  could now load with `module tape;`.
- Only `tape` (`arras-tape`) calls `Runner.setexitcode()` for its error messages (2.14);
  the `assert` (`arras-assert`) and `climate` (`arras-climate`) packages fail runs only by
  their handler results.
- No `arras` test loads a module package since `powerflow` moved (#103),
  so `arras` CI installs no module distribution. The module
  distributions' CI installs `arras` from `main`, so it tests a change to
  `arras` only after the merge. `arras-tape` imports the private
  `arras._core` and `arras._find`; `arras-pypower` and `arras-powerflow`
  the private `arras._core` and `arras._values`; so a change to any of
  them is checked against those repositories' tests by hand before it is
  merged (1.15, 1.16, 1.18).
- A Python module file `NAME.py` (2.6) is used only when no repository
  `arras-energy/arras-NAME` exists: otherwise loading module `NAME`
  installs that distribution first (6.17). Users who keep such files can
  set `ARRAS_MODULE_INSTALL=0`.
- Models and scripts that set `GLD_*` or `GLTEMP` for gridlabd
  get no effect from them in `arras` (1.12): move shared files to the user
  `share` folder (or set `ARRAS_USERDIR`), or set the folder globals in the
  model.

- The `powerflow` defects that the generators and commercial autotests
  work around (a child meter measures its parent node's whole load, a
  swing meter measures 0, the IEEE 13 feeder of `test_fqm_constant_pq`
  does not converge) moved with the package (#65, #74, #72, now
  arras-energy/arras-powerflow#1, #3, #2; 13.8, 13.9 in `arras-generators`,
  14.10 in `arras-commercial`). A `#set stoptime` value is read in UTC
  (#73), and `tape` refuses a `complex_format` with fewer conversions than
  parts (#75, moved to `arras-tape`); the ported commercial autotests (in
  `arras-commercial`) work around both (14.10 there).

- The `commercial` quirks kept from gridlabd (14.3, 14.5, 14.6 there),
  each open for a decision, moved with the package (#76 to #84, now in
  [arras-energy/arras-commercial](https://github.com/arras-energy/arras-commercial)).

- `pypower` (`arras-pypower`) still initializes itself at its first
  object's initialization (11.3 there); now that the runner has `preinit`
  and `postinit` module events (7.11, #57), it can move that work to
  `preinit` (arras-energy/arras-pypower#1). A module precommit event is
  kept only for the first iteration of a time step (2.5, 2.13).

## Open questions

1. Should any of the listed differences from gridlabd (3.11, 4.9, 6.4,
   6.12, 7.7, 2.12, 2.13) match the core instead, or be fixed in the core
   too? Each PR asked; none has been reversed.
2. Should `Globals` use `arras.units` for `double` globals with units? It
   accepts only the declared unit now (#12).
3. Should `publish()` log and continue for unit errors, as the core does,
   instead of raising (#14)?
4. Should `Model` hold `Module` objects (so a model's modules carry their
   solvers), with `Model.load_module()` calling `Module.load()`? Options:
   replace the `modules` dicts with `Module` objects, or keep the dicts and
   look modules up in `Module.registry` by name.
5. Should `background=True` also offer a separate process, for
   simulations whose handlers hold the GIL for long periods (2.9)?
6. Should the find-expression subset, now the private `arras._find`
   (1.15, moved from `assert._find` on 2026-11-28), become public as part
   of `arras.model`, where it could also serve the `FIND` pseudo-global
   (#34)? `arras-tape` (10.8) and `arras-assert` (8.6) import it, and
   `arras-tape` also imports `arras._core` (1.16), which the same question
   covers.
7. Moved to [arras-energy/arras-climate](https://github.com/arras-energy/arras-climate)
   `DESIGN.md` with group 9 (2026-11-28, #93).
8. Should the GLM loader read the clock's `timestamp` and accept object
   names with spaces, as gridlabd does, so that the climate autotests run
   unchanged?
9. Moved to [arras-energy/arras-tape](https://github.com/arras-energy/arras-tape)
   `DESIGN.md` with group 10 (2026-11-28, #91).
10. Should `assert` (`arras-assert`) and `climate` (`arras-climate`) also call `Runner.setexitcode()` where
    gridlabd writes an error and goes on (2.14), so that every module
    package ends a run with `RUNERR` after an error message as gridlabd
    does?
11. Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow)
    `DESIGN.md` with group 12 (2026-11-28, #103).
12. Moved to [arras-energy/arras-powerflow](https://github.com/arras-energy/arras-powerflow)
    `DESIGN.md` with group 12 (2026-11-28, #103).
13. Moved to [arras-energy/arras-generators](https://github.com/arras-energy/arras-generators)
    `DESIGN.md` with group 13 (2026-11-28, #101).
14. Moved to [arras-energy/arras-commercial](https://github.com/arras-energy/arras-commercial)
    `DESIGN.md` with group 14 (2026-11-28, #99).
