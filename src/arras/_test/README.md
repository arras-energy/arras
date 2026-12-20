Testing
-------

From the repository root:

	python3 -m venv .venv
	. .venv/bin/activate
	python3 -m pip install --upgrade pip
	pip install -e . pytest
	pytest

Coverage (settings in `pyproject.toml` under `[tool.coverage.*]`):

	pip install pytest-cov
	pytest --cov --cov-report=term --cov-report=html   # report in htmlcov/

CI (`.github/workflows/validate.yaml`) installs the package non-editable and
runs the tests with coverage. Coverage is informational. Each run shows a
summary on its page and uploads `coverage.xml` and `htmlcov/` as the
`coverage-report` artifact. After Validation passes on `main`,
`.github/workflows/deploy-pages.yml` publishes that report at
https://arras-energy.github.io/arras/coverage/, where `badge.json` feeds the
README badge. The tests use no
network and no credentials, and finish in a few seconds (the editor tests start a few short-lived processes). The repository's
`conftest.py` sets `arras.model.Model.module_installer` to `None` in every
test, so loading a module that no installed package provides installs
nothing (`test_module_install.py` tests the installer with stand-ins for
`git` and `pip`). No test loads a gridlabd module package: the tests
that name a module `powerflow` register stand-in classes for it
(`test_model.py`, `test_module.py`, `test_oclass.py`), so no module
distribution is installed for them. The module packages, including
`powerflow` (`arras-energy/arras-powerflow` since #103), have their own
tests in their repositories. Tests that use
the user folder point `ARRAS_USERDIR` at a temporary folder, so nothing is
written to `~/.arras`. The URL tests (`test_urls.py`,
`test_project_urls.py`) download from the `web` fixture of `conftest.py`, a
local HTTP server on `127.0.0.1` with `NO_PROXY` set for it, so they use no
network either.

test_editor_container.py
------------------------

Fast tests of `arras --docker` (`arras.editor.container`, decision 16.31),
with no Docker and no network (`docker` and the server are stand-ins):

- the `docker run` command: token passed by name only, editor port range,
  projects folder mount, ports on `127.0.0.1` (every interface with
  `--remote`), host user, server options;
- the errors of `run()` and of `arras --docker` (a `--remote` mask,
  `--host`, ports out of range, no `docker`, a busy port, a failed pull,
  `--image` or `--no-pull` without `--docker`);
- `run()` passes the token in the environment, prints the URL, and opens
  the browser once the server answers;
- `ARRAS_TOKEN` (`session_token()`) and `ARRAS_EDITOR_PORTS`
  (`editor_ports()`, `free_port()`, `EditorServers.open()`), and the
  doctests of `arras.editor.container` and `arras.editor.servers`.

The image itself is built and smoke tested by `.github/workflows/docker.yaml`.

Run it alone with:

	pytest src/arras/_test/test_editor_container.py

test_editor_console.py
----------------------

Fast tests of the terminal commands of the page server
(`arras.editor.console`, decision 16.34), with stand-in pages (threads
that poll `Commands`) and no browser:

- `Commands`: polls, replies, waiting, pages that stop polling or leave;
- the routes `GET /api/commands`, `POST /api/commands/reply`, and
  `POST /api/commands/leave`, and `console` in `/api/meta`;
- `help`, `open`, unknown commands, `save` and `save NAME` (one page only),
  `close` and `quit` asking when a module editor has unsaved changes,
  `quit --save` not stopping when a save fails, `quit --force`;
- Ctrl-C twice, a command between two Ctrl-C, the end of standard input;
- `serve()` with terminal commands, and `arras --no-input`.

Run it alone with:

	pytest src/arras/_test/test_editor_console.py

test_examples.py
----------------

Fast tests of the example models in `examples/`:

- each example folder has a `README.md` with Source, Copied, and License
  rows that lists every file of the folder;
- with `arras-pypower` installed (not in CI, which installs no module
  distribution), each PYPOWER, PowerWorld, PSLF, and PSS/E example is read
  by `arras.Model` as `module pypower` objects, with the object count its
  folder's `README.md` lists;
- with `arras-powerflow` installed and a `converters` that reads CYME
  databases (arras-energy/converters#17), each CYME example is read as
  `module powerflow` objects, with the object count its `README.md`
  lists, and so is the SynerGEE model database when the `converters`
  has the `synergee` format (arras-energy/converters#19; the warehouse
  row has no count), and the DEW model when it has the `dew` format
  (arras-energy/converters#21; the database row has no count); the taxonomy feeders are not read here (they need
  `arras-powerflow`; `examples/taxonomy/README.md`).

Run it alone with:

	pytest src/arras/_test/test_examples.py

test_folders.py
---------------

Fast, self-contained tests of `arras.folders`:

- the package folder holds the files installed with `arras`;
- the user folder from `ARRAS_USERDIR` and `~/.arras`, its subfolders, and
  folder creation only with `create=True`;
- the working folder, the `GLPATH` list, and the search order (working
  folder, user `share` folder, `GLPATH` folders, package folder);
- the module docstring examples (doctest).

Run it alone with:

	pytest src/arras/_test/test_folders.py

test_globals.py
---------------

Fast, self-contained tests of `arras.globals`:

- defaults: the 160 globals of gridlabd's `source/globals.cpp` `map[]` table,
  their order, aliases, types, access, keyword tables, default strings, and
  folder defaults taken from `arras.folders` (not `GLD_*` or `GLTEMP`) and
  `PYTHONPATH`;
- `set`/`get` conversion for each property type, the `NAME=VALUE` form,
  `strictnames`, units, date formats, time zones, and relative timestamps;
- `create`, `push`, the container protocol, `dump`, and `saveall`;
- every pseudo-global (`GUID`, `SEQ_*`, `SHELL`, `PYTHON`, `RANGE`,
  `FINDFILE`, `FILENAME`/`FILEPATH`/`FILETYPE`, `FIND`, `GEOCODE`,
  `TMPFILE`, `RANDOM`, ...) and every expansion form, including C integer
  semantics (truncating division, int32 wrap-around);
- the module docstring examples (doctest).

Run it alone with:

	pytest src/arras/_test/test_globals.py

`SHELL` tests run `echo`; `TMPFILE` and `FINDFILE` tests write only to
pytest's temporary folder.

test_oclass.py
--------------

Fast, self-contained tests of `arras.oclass`:

- the `PROPERTY_TYPES` and `PASSCONFIG` tables from gridlabd's
  `source/property.cpp` and `source/class.h`;
- class registration (ids, duplicate names per module, name limits),
  `find` (including `module.class`), `reset`, and GLM `declare` with
  inheritance qualifiers;
- `set_parent` for GLM and module classes, inheritance loops, the
  `UNSAFE_OVERRIDE_OMIT` warnings, and `isa`;
- `publish` (units, keywords, access, flags, defaults, reserved header
  names) and `add_property` (type checks against existing and inherited
  properties, unit and keyword rules, no additions after instantiation);
- unit checks with `arras.units`: the shared `Class.units` manager,
  `unit_spec` on properties, unknown units refused by `add_property` and
  `publish`, `name[unit]` limited to `double`/`complex`, a custom unit
  file, and a unit file that fails to load;
- `find_property` through parents, deprecated notices, keyword order and
  the `set` `CHARSET` flag, functions, and event handlers;
- `modhelp`, `to_glm`/`saveall` with `glm_save_options`, `to_xml`/`saveall_xml`,
  and `to_dict`;
- the module docstring examples (doctest).

Each test starts and ends with an empty class registry (`Class.reset()`).
Run it alone with:

	pytest src/arras/_test/test_oclass.py

test_model.py
-------------

Fast, self-contained tests of `arras.model`:

- objects: names (`CLASS:ID` for unnamed objects, naming rules,
  `relax_naming_rules`), ids, `Class.numobjs`, and the container protocol;
- `add_object`/`add_objects` (all or nothing, references within a batch,
  parent loops), `delete_object`/`delete_objects` with `children` set to
  `error`, `orphan`, and `delete`, and `rename`;
- `find` by name, property value, class default, and class (with
  inheritance);
- `get_property`/`get_properties` and `set_property`/`set_properties`
  (several objects at once, all or nothing, read-only header properties);
- the value check of every property type, accepted and refused values, unit
  conversion, transforms and filters, `strict=False`, and `check()`;
- GLM reading: a sample model with nested objects, `:..COUNT` and
  `:FIRST..LAST`, `inherit`, `@NAME`, multi-line and structured values,
  every supported directive and macro (`#if` and its operators,
  `literal_if`, and `relax_undefined_if`, `#ifexist`/`#ifmissing`,
  environment variables in `#ifdef`, `#for` loops, `#insert`,
  `#include using(...)` and `(COMMAND)`, `#setenv`, `#exec`, `#system`,
  `#start`/`#wait`, `#sleep`, `#version`, `#output`, `#on_exit`, and the
  refused macros), `#include` and its search of the
  working folder, the user `include` and `share` folders, and `GLPATH`,
  `Model.module_loader`, and the error message and line number for each
  kind of bad input;
- GLM and JSON writing, and reading the output back into the same objects;
- `load_classes` from `--modhelp=json` style data, JSON globals, filters,
  and errors;
- JSON objects list class defaults for unset `PUBLIC` properties (type
  defaults for GLM-declared properties), in gridlabd's order, unless
  `filesave_options` has `MINIMAL`;
- the macros that run shell commands (`touch`, `true`, `exit`, `echo`)
  run them in pytest's temporary folder; no test downloads a URL;
- `data/case14.json`, written by gridlabd 4.3.11 (see `data/README.md`):
  read, checked, compared with the original objects, and written back as
  JSON and GLM;
- the module docstring examples (doctest).

Each test starts and ends with an empty class registry (`Class.reset()`).
Run it alone with:

	pytest src/arras/_test/test_model.py

Tests that write files write only to pytest's temporary folder.

test_module.py
--------------

Fast, self-contained tests of `arras.module`:

- the `TS_*`, `DT_*`, `SM_*`, and `SOLVERS` tables from gridlabd's
  `source/timestamp.h`, `source/module.h`, and `source/deltamode.h`;
- module registration (ids, duplicate names, name and version checks),
  `load`, `find`, and `reset`;
- `register_class` and `classes`, including classes registered directly in
  `Class.registry`;
- `set_solver`/`get_solver` by hook name and gridlabd symbol, replacing and
  removing solvers, constructor solvers, the `postinit` and
  `on_postinit` names of `init`, and two names for one hook;
- the event-mode dispatchers: call order, `preinitall` and `postinitall`
  (with `initall` as `postinitall`), the earliest-time rule with soft
  times and `TS_INVALID`, the stop-at-first-failure and call-all rules,
  and the repeat-until-stable `clockupdateall` loop;
- the deltamode dispatchers: module selection by `deltamode_desired`,
  `deltamode_allowed`, `DT_INFINITY`/`DT_INVALID`, the step minimum, mode
  precedence, the next times passed to `deltaclockupdate` when staying in
  and leaving deltamode, and the errors for missing solvers;
- heartbeat solvers: attaching to the module's own classes, the soft
  earliest-time rule, and objects without a solver;
- internal items: `add_internal` argument checks, the random variable
  soft-time rule, the schedule cache (including interpolated schedules and
  the `TS_NEVER` stop), the loadshape cache, enduses, transform source
  matching and `XS_UNKNOWN`, and `internalsyncall` call order, soft-event
  combination with link and instance times, the zero-terminated
  `earliest_timestamp()` list, `TS_INVALID`, and `minimum_timestep`
  rounding;
- the module docstring examples (doctest).

Each test starts and ends with empty module and class registries
and no internal items (`Module.reset()`, `Class.reset()`). Run it alone with:

	pytest src/arras/_test/test_module.py

test_units.py
-------------

Fast, self-contained tests of `arras.units`:

- loading the bundled copy of gridlabd's `runtime/unitfile.txt`: constants,
  scalar prefixes, primary and derived units, and the `unitfile.txt` search
  in the working folder, the user `share` folder, and `GLPATH`;
- the unit parameters that gridlabd's `unit.cpp` computes, including the
  parsing behaviors that `arras.units` reproduces (see its Caveats);
- prefixed and compound units derived on request, and lookup errors;
- every conversion of gridlabd's `unit_test()` (`gridlabd --unitstest`),
  forward and back, plus other conversions, complex values, and mismatched
  units;
- unit file syntax and error reporting with file and line number;
- the module docstring examples (doctest).

Run it alone with:

	pytest src/arras/_test/test_units.py

Tests that write unit files write only to pytest's temporary folder.

test_runner.py
--------------

Fast, self-contained tests of `arras.runner` and `arras.main`:

- the timestamp and pass constants, and argument checks;
- the time series: hourly events, the order of the `init`, `precommit`,
  presync (top-down), sync (bottom-up), `postsync`, `commit`, and
  `finalize` handlers by rank, the `rank` header, iteration while a handler
  returns the clock, the iteration limit, hard and soft events, `stoptime`
  `NEVER` and 0, `minimum_timestep`, `in_svc`/`out_svc`, commit results,
  and init deferral;
- failures and their exit codes: handlers that stop the clock, return the
  wrong type, raise, or cannot be found, failed precommit, commit, init,
  and finalize, and unexpected exceptions;
- class and object handlers, `Runner.current()`, the message lines and the
  `quiet`, `verbose`, `warn`, and `debug` toggles, shell handlers and their
  environment, and handler modules imported from the working folder;
- the command line: files, `-D`, `-o`, `-c`, `-C`, `-I`, option values and
  errors, output files, and the GLM `#output` and `#on_exit` macros; `main()` printing the output as it arrives;
- the progress callback (argument selection, the `init`, `step`, and `done`
  stages (#116), stop by returning `False`,
  callbacks that raise) and background runs with `wait()` and `stop()`;
- realtime mode (#157): `run_realtime` starting now, a past `stoptime`
  becoming `NEVER`, 1 s steps on the wall clock, seconds skipped when the
  run falls behind, `enter_realtime`, iterations at the clock, `stop()`
  during the wait, and `realtime_metric`, with a stand-in wall clock;
- module solvers in the loop: call order relative to the object handlers,
  `preinit` before the objects initialize (none initialize when it fails)
  and `postinit` (or `init`) after them, including deferred objects,
  module events that set the next time, solver failures and their exit
  codes, the reproduced precommit and commit rules, `clockupdate`, the
  deltamode warning, internal items and transforms, and heartbeats;
- Python module event handlers loaded by `module NAME;` from the working
  folder, `pythonpath`, or the user `lib` folder, modules that already have solvers, the
  order of `on_preinit`, `on_init`, and `on_postinit`, and handler
  failures;
- the module docstring examples (doctest).

Each test starts and ends with empty class and module registries
(`Class.reset()`, `Module.reset()`). Handlers are functions of the test
module, named `python:test_runner.NAME`.
Run it alone with:

	pytest src/arras/_test/test_runner.py

Shell handler tests run `echo` and `exit`; tests that write files write only
to pytest's temporary folder.

test_module_install.py
----------------------

Fast, self-contained tests of the module installs of `arras.model`
(decisions 1.14, 6.17), with a stand-in for `subprocess.run`, so `git` and
`pip` are not run:

- `install_module()`: the `git ls-remote` and `pip install` commands, their
  timeouts and `GIT_TERMINAL_PROMPT=0`, the warning line, the
  `ARRAS_MODULE_REPOSITORY` and `ARRAS_MODULE_INSTALL` settings, names
  that are not looked for, a repository not found, `git` missing or
  timing out, `pip` failing, and one search per name per process;
- `Model.load_module()`: the installer called only when no entry point
  provides the module and no classes are registered for it, the entry
  point of the installed distribution called, an installed distribution
  without the entry point, `Model.module_loader` after an install that
  found nothing, and `Model.module_installer = None`.

Run it alone with:

	pytest src/arras/_test/test_module_install.py

test_urls.py
------------

Fast tests of URL access (decisions 1.20, 2.16, 6.19, 6.20), with files
served by the `web` fixture on `127.0.0.1` and a stand-in for
`subprocess.run` in place of `pip`:

- `arras.urls`: `is_url()`, `raw()`, `basename()`, `extension()`,
  `github_archive()`, `fetch()` and its errors (HTTP errors, no server,
  not a URL, the size limits, not UTF-8, `ARRAS_URL_ACCESS=off`), the
  `ARRAS_URL_TIMEOUT` and `ARRAS_URL_MAXSIZE` settings, `download()` (no
  overwrite, no partial file), `localfile()` (one download per process,
  `refresh`, names), `clear()`, and the module docstring examples;
- `arras.folders.findfile()` with a URL, and the warning when it cannot
  be downloaded;
- models read from URLs (`Model(URL)`, `read()`, `read_glm()`,
  `read_json()`), `#include` of a URL, relative includes from a URL (and
  the fallback to local files), `#wget` and `#curl` of binary files, and
  the comments of macro lines;
- `module NAME @ "URL";`: a `.py` URL run by the runner, the installer
  called with the URL, the URL in `write_glm()` and `write_json()` and read
  back from JSON, syntax errors, `module_requirement()`, and
  `install_module()` with a URL;
- `arras --run URL` and `run_arguments()`.

Run it alone with:

	pytest src/arras/_test/test_urls.py

test_project_urls.py
--------------------

Fast tests of projects and project files from URLs (decisions 16.27,
16.28), with archives built in the tests and served by the `web` fixture:
`Workspace.download()` from zip and tar archives (with and without a
project record), from one model, and from a GitHub folder (the archive URL
replaced by a local one), the archive rules (unsafe paths, links, too many
files, too many bytes, not an archive), `reuse`, `Project.import_url()`,
the page server API (`/api/projects/download`, `/api/projects/<name>/import`,
modules added from a URL), and `arras -P URL`
(`arras.editor.cli.download_project()`).

Run it alone with:

	pytest src/arras/_test/test_project_urls.py

test_find.py
------------

Fast, self-contained tests of `arras._find`, the find-language subset of
group expressions (decision 1.15): every term and operator, joins, quoted
values, and the errors (`FindError`).

Run it alone with:

	pytest src/arras/_test/test_find.py

test_core.py
------------

Fast, self-contained tests of `arras._core`, the gridlabd core behavior
that the module packages share (decision 1.16): runner access and
messages, including `gl_debug()` (with a stand-in for the running
`Runner`), C `printf` formats
including `%a`, `sscanf()`-style numbers, unit conversion, `to_double()`
and `to_complex()`, `mktime()`, `to_timestamp()`, `localtime()`, the
`dateformat` styles of `strtime()`, and `Prop` reading, formatting, and
setting every property type, with the error line of a value that cannot
be set. The `tape` module's tests (`arras-energy/arras-tape`) exercise the
same code through its classes.

Run it alone with:

	pytest src/arras/_test/test_core.py

test_values.py
--------------

Fast, self-contained tests of `arras._values`, the property value helpers
that the module packages share (decision 1.18): C division and square
root, `text_to_double()` and `text_to_complex()` (units and the `j`, `i`,
`d`, and `r` notations), `fmt()` and `fmt_complex()`, reading every
property type of a test class with `get_*()` (units converted to the
property's, hexadecimal integers, sets, booleans, quoted text),
writing them with `set_*()` (enumeration keywords, booleans, notations),
exact round trips, `notation()`, and the unit cache across classes of the
same name. The `commercial`, `generators`, `powerflow`, `pypower`, and
`residential` modules' tests (`arras-energy/arras-commercial`,
`arras-energy/arras-generators`, `arras-energy/arras-powerflow`,
`arras-energy/arras-pypower`, `arras-energy/arras-residential`) exercise
the same code through their classes.

Run it alone with:

	pytest src/arras/_test/test_values.py

test_editor.py
--------------

Fast tests of `arras.editor` (`arras --edit`, decision group 16): the
docstring examples of `arras.editor`, `arras.editor.project`, and
`arras.editor.servers`; `model_modules()` on GLM (comments, quoted text,
statements on one line, `object MODULE.CLASS`), gridlabd JSON, and other
files; the `Editor` base class; loading `arras.editors` entry points
(stand-ins replace `importlib.metadata.entry_points`: an instance, a
class, a function, one that fails to load, one that is not an `Editor`,
one named for another module); `editors_for()`; project folders and
names; `EditorServers` starting, reusing, and stopping editor processes
(Python's `http.server` stands in for an editor) and reporting an editor
that exits; `arras --edit` reaching `arras.editor.cli.main()`; and the
errors and the `FILE` run of `arras --edit`; `arras PROJECT` opening a
project as `-P` does, and refusing model files and a different `-P`
(16.29); and `save_model()` (16.13)
replacing the owned objects of a model, keeping the others, restoring and
reporting references to replaced objects, writing JSON, writing the text
when there is no source model, and its errors.

test_editor_server.py
---------------------

Fast tests of the page server `arras.editor.server` with Flask's test
client and a stand-in module editor: `/api/meta`, the pages and the
planned tools' pages, the `X-Arras` and loopback guards, projects, uploads,
renames, deletes and downloads, the `modules`, `editors`, and `missing`
lists of model files, new models (empty GLM and from an editor template),
the text editor's read, save, and check (`arras.editor._check` in a
separate process), module installs through `Model.module_installer`,
opening, listing, and stopping editor servers, and `/api/exit`.

Run them alone with:

	pytest src/arras/_test/test_editor.py src/arras/_test/test_editor_server.py

test_editor_qsts.py
-------------------

Tests of the QSTS runs of the page (`arras.editor._qsts`, decision 16.35;
#157): a timeseries run of a project's model through `POST` and `GET
/api/projects/<name>/qsts` (its steps, progress, output lines, and output
file), a realtime run locked to the wall clock and stopped with
`/qsts/stop`, a second run refused while one runs, a failed run, the
errors (no model, unknown mode, unknown project), a deleted project
stopping its run, the run process's protocol lines, the conversion of a
model in another format to `runs/STEM.glm` (written when missing or
older than the model, kept otherwise; an unreadable model fails with
`LDERR`), the recorded globals applied by every conversion, and a PYPOWER
`.py` case project: its run, and its *Settings* globals read from and
written to `runs/STEM.glm` and the record, kept after the model changes
and used by the run; and the time series of a PYPOWER case played into
runs (`arras.editor._players`): series combined by time and by step, the
player files (base load `S` of buses, generator limits), the clock set
from the series unless set on *Settings*, realtime runs played from now,
and series that do not fit the model (the case tests are skipped when
`arras-pypower` is not installed). Each run is a
separate Python process; the tests take a few seconds.

	pytest src/arras/_test/test_editor_qsts.py

test_editor_default.py
----------------------

Tests of the default module editor (`arras.editor.DefaultEditor` and
`arras.editor.default`, decision 16.37; #163), with a stand-in module
`demo` whose classes are registered in the test: `DefaultEditor` (command,
`opens()` of GLM and gridlabd JSON files, `to_dict()`), the default editors
that `editors()` and `get_editor()` add for installed modules without an
editor (and keep a module's own editor), `editors_for()`; the `Session`
classes (header properties first, class properties by name, input,
output, read-only, and hidden properties, required flags, defaults), the
statuses of accepted values (valid, invalid, and unverifiable values of
every edit box type, all stored), object references and parent loops,
renames and names that cannot be used, *Check* and the issues, *Delete*
with references, *Undo* and *Redo*, *Import* of CSV, JSON, and gridlabd
JSON and *Export* to CSV, saving and reading back a model with an invalid
value, and the confirmation that saving over comments or macros needs; the
HTTP routes and the token; the editor process started by
`EditorServers` for the `fakemod` distribution of `conftest.py`; and an
active model of another format: `/api/editor/open` answering 409 with
`convert`, the conversion route's errors, and the conversion of the
`examples/pypower/case14.py` case (skipped when `arras-pypower` is not
installed).

	pytest src/arras/_test/test_editor_default.py
