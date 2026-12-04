"""Arras Energy

Syntax:

    arras [--edit] [PROJECT] [EDITOR OPTIONS ...]
    arras --run [OPTIONS ...] FILE1|URL1 [FILE2|URL2 [...]] [OPTIONS ...]
    arras --run [OPTIONS ...] PROJECT [--root ROOT] [OPTIONS ...]

Without `--run`, the `arras` command opens the Arras Energy page in a
browser (see `arras.editor`; `--edit` is optional), with project
`PROJECT` open when one is named. With `--run`, it reads
the model files named on the command line and solves the quasi-steady time
series in Python with `arras.runner.Runner`; it does not run `gridlabd`.
Arguments are processed in order.

A `--run` argument that is an `http` or `https` URL of a `.glm` or
`.json` file reads the model at the URL (see `arras.urls`). Any other
`--run` argument that is neither an existing file nor a `.glm` or
`.json` file name names a project in the projects folder (`--root ROOT`,
default `~/arras-projects` or the `ARRAS_PROJECTS` environment variable):
the project's active model is checked and run from its `models/` folder.
The project must be ready to run: it exists, and its active model is a
`.glm` or `.json` file that loads and passes the check (see
`arras.main.project_model()`).

Command-line options (with `--run`)
-----------------------------------
-  `FILE.glm`, `FILE.json`: Reads a model file
-  `URL`: Reads the `.glm` or `.json` model file at an `http` or `https` URL
-  `--define|-D NAME=VALUE`: Defines or sets a global variable
-  `--output|-o FILE`: Saves the model to FILE (`.glm` or `.json`) when the run ends
-  `--check|-c`: Checks the model before the simulation starts
-  `--compile|-C`: Loads the model only
-  `--initialize|-I`: Loads and initializes the model only
-  `--quiet|-q`: Toggles suppression of all but error messages
-  `--verbose|-v`: Toggles output of verbose messages
-  `--warn|-w`: Toggles display of warning messages
-  `--debug`: Toggles display of debug messages

-  `--root ROOT`: Projects folder of a `PROJECT` argument

Other gridlabd options are not supported (exit code `arras.exitcodes.ARGERR`).
See `arras.runner` for the simulation, the event handlers that give objects
behavior, background runs, and the progress callback.

Python API
----------
-  `arras.globals.Globals`: global variables with gridlabd defaults, get/set/create,
   and `${...}` pseudo-global and expansion evaluation (see `arras.globals`)
-  `arras.oclass.Class`: object classes with gridlabd's class registry,
   property declaration and inheritance, keywords, functions, event handlers,
   and modhelp/GLM/XML output (see `arras.oclass`)
-  `arras.units.Units`: unit manager that reads gridlabd's `unitfile.txt`,
   derives compound units, and converts values between units (see `arras.units`)
-  `arras.model.Model`: gridlabd model (globals, modules, classes, schedules,
   filters, and objects keyed on name) with GLM and gridlabd JSON read/write,
   regex search, add/delete, and validated get/set of properties (see `arras.model`)
-  `arras.module.Module`: modules with gridlabd's module list, the classes each
   module registers, the solvers that keep the clock synchronized, class
   heartbeat solvers, and the core's internal items (random variables,
   schedules, loadshapes, transforms, enduses), with dispatchers that combine
   their results as the gridlabd core does (see `arras.module`)
-  `arras.folders`: the package folder (files installed with `arras`), the
   user folder (`ARRAS_USERDIR`, else `~/.arras`: files installed at runtime
   and shared by all models), and the working folder (project files), and
   the file search across them (see `arras.folders`)
-  `arras.urls`: downloads of the models, included files, modules, data
   files, and projects that are named by `http` or `https` URLs, with a
   timeout, a size limit, and the `ARRAS_URL_ACCESS` switch (see
   `arras.urls`)
-  `arras.runner.Runner`: quasi-steady time-series simulation of a model,
   in the foreground or in a background thread with a progress callback
   (see `arras.runner`)
-  `arras.editor`: the model editor that `arras --edit` opens in a browser
   (projects of model and data files, the editors that module
   distributions provide for the modules a model uses, and a text editor),
   and `arras.editor.Editor`, the API a module distribution implements to
   provide its editor (see `arras.editor`)

gridlabd modules in Python
--------------------------
Python packages implement some gridlabd modules. A model loads one with
GLM `module NAME;` (`arras.model.Model.load_module()` finds it as an
`arras.modules` entry point). None is installed with `arras`: the
modules are in their own distributions,
named `arras-NAME`, in the repositories `arras-energy/arras-NAME`; when a
model loads a module that no installed package provides,
`arras.model.install_module()` installs its distribution with `pip` if the
repository exists (set `ARRAS_MODULE_INSTALL=0` to turn this off).
`module NAME @ "URL";` installs it from another place instead: a git
repository, an archive, or a wheel, or a Python file `NAME.py` that the
runner loads (see `arras.model.install_module()`):

-  `assert` (distribution [`arras-assert`](https://github.com/arras-energy/arras-assert),
   [documentation](https://arras-energy.github.io/arras-assert)): the
   `assert`, `double_assert`, `complex_assert`, `enum_assert`, and
   `int_assert` classes, whose objects stop a simulation when a property
   check fails
-  `climate` (distribution [`arras-climate`](https://github.com/arras-energy/arras-climate),
   [documentation](https://arras-energy.github.io/arras-climate)): the
   `climate`, `weather`, and `csv_reader` classes, whose objects give the
   weather of a site from TMY2, TMY3, or CSV weather files, with the solar
   position, the solar flux, and an optional cloud model
-  `commercial` (distribution [`arras-commercial`](https://github.com/arras-energy/arras-commercial),
   [documentation](https://arras-energy.github.io/arras-commercial)): the
   `office`, `multizone`, `ceus`, and `parking` classes, whose objects
   model commercial buildings and their loads on `powerflow` meters and
   loads
-  `generators` (distribution [`arras-generators`](https://github.com/arras-energy/arras-generators),
   [documentation](https://arras-energy.github.io/arras-generators)): the
   `diesel_dg`, `windturb_dg`, `inverter`, `battery`, and `solar`
   classes, whose objects model distributed generation (photovoltaic
   arrays, inverters, batteries, wind turbines, and diesel generators) on
   `powerflow` meters
-  `powerflow` (distribution [`arras-powerflow`](https://github.com/arras-energy/arras-powerflow),
   [documentation](https://arras-energy.github.io/arras-powerflow)): the
   56 classes of gridlabd's powerflow module (`node`, `link`, `line`,
   `transformer`, `regulator`, `switch`, `capacitor`, `load`, `meter`,
   the triplex classes, ...), whose objects form a distribution network
   whose unbalanced three-phase power flow is solved by the vendored
   PYPOWER
-  `pypower` (distribution [`arras-pypower`](https://github.com/arras-energy/arras-pypower),
   [documentation](https://arras-energy.github.io/arras-pypower)): the
   `bus`, `branch`, `dcline`, `gen`, `gencost`, `geodata`, `load`,
   `powerplant`, `powerline`, `relay`, `scada`, `shunt`, `transformer`,
   and `weather` classes, whose objects form a transmission network
   solved by the vendored PYPOWER power flow or optimal power flow
-  `reliability` (distribution [`arras-reliability`](https://github.com/arras-energy/arras-reliability),
   [documentation](https://arras-energy.github.io/arras-reliability)): the
   `metrics`, `eventgen`, and `cost` classes, whose objects generate fault
   events, count the customers each event interrupts and compute the
   IEEE 1366 reliability indices with a powerflow `power_metrics` object,
   and add up the end-user costs of the outages a triplex meter's
   customer sees
-  `residential` (distribution [`arras-residential`](https://github.com/arras-energy/arras-residential),
   [documentation](https://arras-energy.github.io/arras-residential)): the
   `house` class and its enduse loads (`ZIPload`, `waterheater`, `lights`,
   `evcharger`, ...), and `rbsa`, whose objects model homes and their
   loads on `powerflow` triplex meters
-  `tape` (distribution [`arras-tape`](https://github.com/arras-energy/arras-tape),
   [documentation](https://arras-energy.github.io/arras-tape)): players,
   shapers, recorders, collectors, histograms, and metrics collectors,
   whose objects read values from files into a model and write property
   values to files
"""

import arras.exceptions as exception
import arras.exitcodes as exitcodes
import arras.folders
import arras.urls
import arras.globals
import arras.oclass
import arras.main as main
import arras.runner as runner
import arras.units
import arras.model
import arras.module
import arras.editor

from arras.globals import Globals, GlobalsError
from arras.oclass import Class, ClassError
from arras.units import Units, Unit, UnitsError
from arras.model import Model, ModelError, Object
from arras.module import Module, ModuleError
from arras.runner import Runner, RunnerError
