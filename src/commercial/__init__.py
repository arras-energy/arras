# pylint: disable=line-too-long
# (the markdown tables in the docstring are kept one row per line)
"""Arras Energy `commercial` module

The `commercial` package implements the gridlabd `commercial` module in
Python: commercial building loads for `arras.runner.Runner` simulations.

Syntax
------

    module commercial {
        message_flags "[QUIET|WARNING|DEBUG|VERBOSE]";
        warn_control {TRUE,FALSE};
        warn_low_temp <real>;           // degF
        warn_high_temp <real>;          // degF
        nightlight_threshold <real> W/m^2;
        // and the ceus globals (see commercial.ceus)
    }

Classes
-------

| Class | Python class | Models |
| ----- | ------------ | ------ |
| `office` | `commercial.office.Office` | a single-zone office building: ETP thermal model, HVAC thermostat, lights, plugs |
| `multizone` | `commercial.multizone.Multizone` | heat transfer between two offices |
| `ceus` | `commercial.ceus.Ceus` | a building load from CEUS end-use loadshapes, on a parent meter |
| `parking` | `commercial.parking.Parking` | a parking structure's lighting, ventilation, and EV chargers, on a parent load |

Globals
-------

- `commercial::message_flags`: a `set {QUIET, WARNING, DEBUG, VERBOSE}`
  added to the flags of each object of the module.
- `commercial::warn_control` (default `TRUE`), `warn_low_temp` (50) and
  `warn_high_temp` (90 degF): the office warnings (`commercial.office`).
- `commercial::default_nominal_voltage`, `default_nominal_voltage_A` ...
  `_C`, `default_*_code`, `default_*_heading`, `*_variable_name`, and the
  `default_temperature_*`, `default_solargain_base`, `default_price_base`,
  and `default_occupancy_base` values (`commercial.ceus`; the last ones
  are created but not used, as in gridlabd).
- `commercial::nightlight_threshold` (W/m^2, default 0): the parking
  lighting threshold (`commercial.parking`).

Description
-----------

Users load the module from GLM (`module commercial;`) or with
`arras.model.Model.load_module("commercial")`. The package is an
`arras.modules` entry point (see `arras.model.MODULE_ENTRY_POINTS`), so
when a model loads the module, `load()` is expected to:

1. load the module in `arras.module.Module.registry`;
2. register the classes `office`, `multizone`, `ceus`, and `parking` for
   module `commercial` in `arras.oclass.Class.registry` (unless they are
   registered already), with the properties, types, units, keywords,
   defaults, flags, descriptions, pass configurations, and technology
   readiness levels that gridlabd publishes, and their event handlers;
3. create the module globals in gridlabd's order (`init.cpp`, then the
   `ceus` and `parking` class constructors).

The event handlers (`on_init "python:commercial.init"` and the
`precommit`, `presync`, and `sync` handlers each class has) call the
behavior that each class's module documents.

Examples
--------

    >>> from arras import Model, Class
    >>> import commercial
    >>> Class.reset()
    >>> m = Model()
    >>> m.read_glm("module commercial;\\n")
    >>> [oclass.name for oclass in commercial.classes()]
    ['office', 'multizone', 'ceus', 'parking']
    >>> m.globals.get("commercial::warn_high_temp")
    '+90'
    >>> Class.reset()

Caveats
-------

- The objects get their behavior from class event handlers, so they work
  only in `arras.runner.Runner` simulations; calling the handlers outside
  a run raises `CommercialError`.
- gridlabd's `hvac` class of this module is not registered by gridlabd
  either (its source has no registration), so it is not ported.
- See each class's module for its caveats and differences from gridlabd.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. The `commercial::default_nominal_voltage_A`, `_B`, and `_C` globals are
   `char256` text, because `arras.globals` has no `complex` type.

See each class's module for the differences that remain.

References
----------

- `arras-energy/gridlabd`: `module/commercial/` (`init.cpp`,
  `office.cpp`, `multizone.cpp`, `ceus.cpp`, `parking.cpp`,
  `solvers.cpp`, `hvac.cpp`, and the autotests in
  `module/commercial/autotest/`), `source/gridlabd.h` (`INIT_MMF()`,
  `gld_object`, the catchall macros)
- [Commercial module](https://docs.gridlabd.us/index.html?owner=arras-energy&project=gridlabd&doc=/Module/Commercial.md)
  (`docs/Module/Commercial.md`, `docs/Module/Commercial/`)
"""

from typing import Any

from arras.module import Module
from arras.oclass import Class

from ._common import CommercialError, Throw, MODULE, MESSAGE_FLAGS, TS_INVALID, runner, catchall
from .office import Office
from .multizone import Multizone
from .ceus import Ceus, GLOBALS as CEUS_GLOBALS
from .parking import Parking
from .solvers import e2solve

CLASSES = (Office, Multizone, Ceus, Parking)
"""Behavior of each class of the module, in gridlabd's registration order"""

BEHAVIORS = {cls.NAME: cls for cls in CLASSES}
"""Behavior class of each class name"""

GLOBALS: tuple[tuple[str,Any,str,dict[str,Any]],...] = (
    ("message_flags", None, "set", {"keywords": MESSAGE_FLAGS, "description": "module message control flags"}),
    ("warn_control", True, "bool", {}),
    ("warn_low_temp", 50.0, "double", {}),
    ("warn_high_temp", 90.0, "double", {}),
    *((name, value, ptype, {}) for name, value, ptype in CEUS_GLOBALS),
    ("nightlight_threshold", 0.0, "double", {"unit": "W/m^2"}),
)
"""Module globals `commercial::NAME` in gridlabd's creation order: name,
default, type, and `Globals.create()` options"""

__all__ = ["CommercialError", "Office", "Multizone", "Ceus", "Parking", "e2solve", "load", "classes",
    "init", "precommit", "presync", "sync", "GLOBALS", "office", "multizone", "ceus", "parking", "solvers"]

def load(model:Any) -> None:
    """Load the module into a model (the `arras.modules` entry point that
    `arras.model.Model.load_module()` calls)

    Arguments
    ---------
    - `model`: `arras.model.Model` that loads the module

    Exceptions
    ----------
    - `arras.oclass.ClassError`: a class of the module cannot be registered
    """
    module = Module.load(MODULE)
    for cls in CLASSES:
        if Class.find(cls.NAME, module=MODULE) is None:
            cls.register(module)
    globs = model.globals
    for name, value, ptype, options in GLOBALS:
        gname = f"{MODULE}::{name}"
        if not globs.isdefined(gname):
            globs.create(gname, value, ptype=ptype, **options)

def classes() -> list[Class]:
    """Classes registered for the module, in registration order"""
    return [oclass for oclass in Class.registry if oclass.module == MODULE]

def _behavior(model:Any, name:str) -> Any:
    oclass = model.objects[name].oclass
    if oclass.module != MODULE or oclass.name not in BEHAVIORS:
        raise CommercialError(f"object '{name}' is not a commercial object")
    return BEHAVIORS[oclass.name]

def init(name:str, t:int) -> bool:
    """`on_init` event handler: the class's `init()`; a thrown error is
    written as gridlabd's `INIT_CATCHALL()` writes it and fails the
    initialization

    Exceptions
    ----------
    - `CommercialError`: no simulation is running, or the object is not a
      commercial object
    """
    model = runner().model
    cls = _behavior(model, name)
    try:
        return cls.init(model, name, t)
    except Throw as err:
        catchall(model, name, "init", err)
        return False

def precommit(name:str, t:int) -> int:
    """`on_precommit` event handler (`parking`)

    Exceptions
    ----------
    - `CommercialError`: see `init()`
    """
    model = runner().model
    return _behavior(model, name).precommit(model, name, t)

def presync(name:str, t:int) -> int:
    """`on_presync` event handler (`office`, `ceus`); a thrown error is
    written as gridlabd's `SYNC_CATCHALL()` writes it and stops the run

    Exceptions
    ----------
    - `CommercialError`: see `init()`
    """
    model = runner().model
    cls = _behavior(model, name)
    try:
        return cls.presync(model, name, t)
    except Throw as err:
        catchall(model, name, "sync", err)
        return TS_INVALID

def sync(name:str, t:int) -> int:
    """`on_sync` event handler (`office`, `multizone`, `ceus`); a thrown
    error is written as gridlabd's `SYNC_CATCHALL()` writes it and stops
    the run (the office's thermostat writes `T_CATCHALL()`'s `plc_office`
    message itself)

    Exceptions
    ----------
    - `CommercialError`: see `init()`
    """
    model = runner().model
    cls = _behavior(model, name)
    try:
        return cls.sync(model, name, t)
    except Throw as err:
        catchall(model, name, "sync", err)
        return TS_INVALID
