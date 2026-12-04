# pylint: disable=too-many-lines,line-too-long
# (the markdown tables in the docstring are kept one row per line)
"""Arras models

The `Model` class holds an Arras Energy (HiPAS GridLAB-D) model: the global
variables, the modules it loads, the classes those modules provide and the
runtime classes that GLM `class` blocks declare, schedules, filters, and
objects. It reads and writes the model as GLM, which `arras-energy/gridlabd`
loads in `source/load.cpp`, and as JSON in the format that gridlabd's
`GldJsonWriter` writes in `source/json.cpp` (`gridlabd -o FILE.json`). It
also reads PSS/E RAW files and reads and writes PYPOWER case files, as
`module pypower` objects. The file formats are implemented by the
`converters.arras` package of
[`arras-energy/converters`](https://github.com/arras-energy/converters);
the `Model` file methods call it.

Users can read and write models, search objects by name or property value
with regular expressions, add and delete one object or many, and get and set
one property or many, with each property name and value checked against the
object's class.

Syntax
------

    from arras.model import Model
    m = Model([file], [globals], [strict])   # empty model, or read FILE.glm / FILE.json (or a URL of one) / FILE.raw / FILE.py
    m.read(file)                             # read more GLM, JSON, RAW, or PY into the model
    m.write(file)                            # write FILE.glm, FILE.json, or FILE.py

Arguments
---------
- `file`: name of a `.glm`, `.json`, `.raw` (PSS/E), or `.py` (PYPOWER)
  file to read, or the `http` or `https` URL of a `.glm` or `.json` file
  (`arras.urls`; default `None`)
- `globals`: `arras.globals.Globals` object holding the global variables
  (default is a new `Globals()`)
- `strict`: refuse property values that fail validation; when `False`, a
  warning is logged and the value is stored as given (default `True`)

Description
-----------

Given a GLM or JSON file, `Model(file)` returns a model that is expected to
satisfy:

1. `objects` is a `dict` keyed on object name. Each value is an `Object`
   (a `dict` of property name to value string, with the class in
   `Object.oclass`). An object without a name is keyed `CLASS:ID`, the name
   gridlabd's JSON writer uses.
2. Every object's class is registered in `arras.oclass.Class.registry` and
   listed in `classes`. Classes that modules provide come from a Python
   package that implements the module (an `arras.modules` entry point,
   e.g. the `climate` package, or the `assert` package of the
   `arras-assert` distribution, which `install_module()` installs when a
   model loads a module that no installed package provides), from a
   gridlabd JSON file
   (`load_classes()`), from `Model.module_loader` when a GLM file loads a
   module, or from classes the user registered with
   `arras.oclass.Class`. Runtime classes come from GLM `class` blocks and
   from the `classes` section of a JSON file.
3. Every stored property is a header property (`HEADER`), an event handler
   (`on_init`, ...), or a property that the object's class or one of its
   parents defines, and every value was accepted by the type checks below
   (unless `strict` is `False`).
4. Every `parent` and `object` property names an object of the model, and
   no object is its own ancestor. Values that refer to objects are checked
   when a read finishes, so GLM and JSON files may refer to objects that
   appear later in the file.
5. `write_json()` writes the sections of gridlabd's JSON format
   (`application`, `version`, `modules`, `header`, `classes`, `globals`,
   `schedules`, `filters`, `objects`), which `read_json()` reads back.
   `write_glm()` writes GLM that `read_glm()` reads back into the same
   objects, ids, and values.
6. A method that adds, deletes, or sets more than one item checks all of
   them before it changes the model: either every change is made or none is.

Property value checks
---------------------

| Type | Accepted values | Stored as |
| ---- | --------------- | --------- |
| `double`, `real`, `float` | number with an optional unit, `nan`, `inf`, `random.DIST(...)`, a schedule or `object.property` transform (`NAME[*SCALE][+BIAS]`), a filter `NAME(input)` | number in the property's unit when the unit given differs |
| `complex` | `A`, `A+Bi`, `A+Bj`, `A+Bd`, `A+Br`, with an optional unit; Python `complex`; a JSON list `[A,B]` or dict `{"real":A,"imag":B}` | rectangular or polar text, converted to the property's unit |
| `int16`, `int32`, `int64` | integer (decimal or `0x` hex) in the type's range | as given |
| `bool` | `TRUE`, `FALSE` (any case), integers | `TRUE` or `FALSE` |
| `enumeration` | a keyword or an integer | as given |
| `set` | keywords separated by `|`, single-character keywords run together when the set is `CHARSET`, or an integer | as given |
| `timestamp` | a date and time, `INIT`, `NEVER`, `NOW`, or seconds (see `arras.globals.Globals.timestamp_from_string`) | as given |
| `char8`, `char32`, `char256`, `char1024` | text shorter than 8, 32, 256, 1024 characters | as given |
| `object` | name of an object of the model | as given |
| other types | any text | as given |

Values may also be given as Python values (`int`, `float`, `bool`,
`complex`, a `list` or `set` of keywords for `set` properties). GLM values
`inherit` (copy the parent's value) and `@NAME` (copy object NAME's value)
are resolved when read. A `method` property given more than once in a GLM
object block keeps all the values, joined with `,`, as the methods of the
`tape` module's recorders and players add each value to a list.

Header properties
-----------------

`id` and `class` are read-only. `name` is changed with `rename()`. The others
(`parent`, `groupid`, `rank`, `clock`, `valid_to`, `schedule_skew`,
`latitude`, `longitude`, `in_svc`, `out_svc`, `rng_state`, `heartbeat`,
`guid`, `flags`) are set like class properties. JSON's `in` and `out` are
read as `in_svc` and `out_svc`.

Examples
--------

    >>> from arras.oclass import Class
    >>> from arras.model import Model
    >>> Class.reset()
    >>> m = Model()
    >>> m.read_glm('''
    ... class meter {
    ...     double power[kW];
    ...     enumeration {OFF=0, ON=1} status;
    ...     set {A=1, B=2, C=4} phases;
    ... }
    ... object meter {
    ...     name "m1";
    ...     power 1.5 MW;
    ...     phases AB;
    ...     object meter {
    ...         status ON;
    ...     };
    ... }
    ... ''')
    >>> list(m.objects)
    ['m1', 'meter:1']
    >>> m.get_property("m1", "power")
    '1500.0 kW'
    >>> m.get_property("meter:1", "parent")
    'm1'
    >>> m.add_object("meter", "m2", power="2 kW", parent="m1")
    'm2'
    >>> m.find(r"^m\\d$")
    ['m1', 'm2']
    >>> m.find("ON", prop="status")
    ['meter:1']
    >>> m.set_properties(["m1", "m2"], {"status": "OFF"})
    >>> m.get_properties("m2", ["power", "status"])
    {'power': '2 kW', 'status': 'OFF'}
    >>> m.set_property("m2", "status", "MAYBE")
    Traceback (most recent call last):
    ...
    arras.model.ModelError: meter.status: 'MAYBE' is not a keyword of status
    >>> m.set_property("m2", "voltage", 120)
    Traceback (most recent call last):
    ...
    arras.model.ModelError: class 'meter' has no property 'voltage'
    >>> m.delete_object("m1")
    Traceback (most recent call last):
    ...
    arras.model.ModelError: cannot delete m1: referred to by meter:1, m2
    >>> m.delete_object("m1", children="delete")
    ['m1', 'meter:1', 'm2']
    >>> list(m.objects)
    []

Caveats
-------

- `Model` is an independent Python model of a gridlabd model. It does not
  run `gridlabd` or load module libraries, so it does not know the classes
  that a module publishes until they are registered. Modules implemented
  in Python (`arras.modules` entry points, such as the `climate` package)
  register their classes when the model loads them. Register others by
  reading a JSON file that gridlabd wrote (`gridlabd -o FILE.json`, or
  `gridlabd --modhelp=json MODULE > FILE.json`) with `load_classes()` or
  `read_json()`, by assigning `Model.module_loader`, or with
  `arras.oclass.Class`.
- Loading a module that no installed package provides and that has no
  registered classes runs `git ls-remote` on the repository
  `arras-energy/arras-NAME` (`MODULE_REPOSITORY`), and `pip install` when
  it exists, so the first load of such a module may take a while and
  needs the network; the module is then found in later runs without
  either. This happens before `Model.module_loader` is called and before
  the runner looks for a Python file `NAME.py` (`arras.runner`), so a
  repository `arras-NAME` takes the place of a file `NAME.py`. Set the
  environment variable `ARRAS_MODULE_INSTALL=0`, or `Model.module_installer`
  to `None`, to turn this off.
- Classes are registered in the shared `arras.oclass.Class.registry`.
  Classes stay registered when a model is deleted; call `Class.reset()` to
  start over. While a model holds objects of a class, `Class.numobjs` is
  positive and no property can be added to the class.
- Property values are stored as text. Objects list only the properties
  that were set; `get_property()` returns the class default for the others.
- `write_json()` writes class defaults for the properties that are not set
  (see `Model.to_json()`), so reading its output back stores those defaults
  as set values. It leaves out the class attributes that need a running
  gridlabd (`object_size`, `profiler.*`) and the `types` section. Set
  values of properties that are not `PUBLIC` are written, though gridlabd
  leaves such properties out.
- A GLM or JSON read that fails keeps the items read before the error.
- RAW and PY files are read as `module pypower` objects (`pp_bus_N`,
  `pp_gen_N`, ...), which need the `arras-pypower` distribution;
  `write()` of a `.py` file writes only those objects. RAW files cannot
  be written. See `converters.arras` for what is not converted.
- Code that builds objects outside `add_objects()`, such as the readers
  of `converters.arras`, uses the builder methods `new_object()`,
  `validate()`, `check_references()`, `insert_object()`, `object_ids()`,
  `use_class()`, `get_object()`, `get_value()`, and `property_type()`,
  which skip the all-or-nothing checks of `add_objects()`.
- GLM support covers `clock`, `module`, `class` (properties, keywords,
  `parent`, event handlers), `object` (nested objects, `:ID`, `:..COUNT`,
  `:FIRST..LAST`), `global`, `modify`, `schedule`, `filter`, comments,
  `${...}` expansion (`arras.globals.Globals.expand`), and the macros
  `#set`, `#define`, `#include` (files, `using(...)`, `(COMMAND)`, and
  `[URL]`), `#insert`, `#if`, `#ifdef`, `#ifndef`, `#ifexist`,
  `#ifmissing`, `#else`, `#endif`, `#for` ... `#done`, `#setenv`,
  `#print`, `#verbose`, `#debug`, `#warning`, `#error`, `#exec`,
  `#system`, `#start`, `#wait`, `#sleep`, `#version`, `#wget`, `#curl`,
  `#output`, `#on_exit`, and `#meta` (ignored), as gridlabd's
  `GldLoader::process_macro()` runs them. `#output` and `#on_exit` only
  record their arguments in `Model.outputs` and `Model.on_exit`;
  `arras.runner.Runner` acts on them when a run ends. The macros that
  act on the objects loaded so far (`#save`, `#write`, `#resolve`) or
  that need the gridlabd executable or its converters and languages
  (`#begin`, `#input`, `#option`, `#command`, `#gridlabd`, `#read`,
  `#binpath`, `#libpath`, `#incpath`, and gridlabd subcommands named as
  macros), class functions and code blocks, backtick expressions, and
  the `instance`, `link`, `script`, `dump`, `extern`, and `gui` directives
  raise `ModelError`.
- Macros run before any directive is read, so a macro sees the globals
  that earlier macros and the command line set, not those that earlier
  `global` directives set. `#if` tests compare text, as gridlabd's do;
  its left side is a variable name only when the `literal_if` global is
  false.
- `#for` loops cannot be nested, as in gridlabd. The loop variable keeps
  its last value after the loop.
- `#include using(NAME=VALUE,...)` and `#insert` leave the globals they
  set defined after the include, as gridlabd does.
- `${PYTHON ...}` and `${SHELL ...}` expansions, `#exec`, `#system`,
  `#start`, and `#include (COMMAND)` run code, and `#include [URL]`,
  `#wget`, and `#curl` download files, as they do in gridlabd. Do not
  read untrusted GLM files.
- Models, included files, and modules can be read from `http` and
  `https` URLs (`arras.urls`): `read()`, `read_glm()`, `read_json()`,
  and `Model(file)` read a URL of a `.glm` or `.json` file; `#include
  "URL"` reads a URL; a relative `#include "NAME"` in GLM read from a URL
  reads `NAME` relative to that URL first, then from the include folders;
  and `module NAME @ "URL";` installs a module that is not installed from
  the URL (`load_module()`, `install_module()`). A URL in a directive must
  be in double quotes, since `//` starts a comment outside them. Set
  `ARRAS_URL_ACCESS=0` to turn URL access off.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. Property values are checked when they are set. gridlabd converts values
   to binary when it loads them, so some values it accepts (expressions,
   values with a unit on a unitless property) are refused here.
2. `delete_object()` and `rename()` update or check references from other
   objects; gridlabd has no object deletion or renaming in GLM.
3. Values that end at a newline without `;` are refused. gridlabd ends a
   value at the newline and then expects `;`.
4. `#include` searches the folder of the including file, the working
   folder, the user `include` and `share` folders, the `GLPATH` folders,
   and the `arras` package folder (`arras.folders`).
5. `module NAME;` installs the distribution `arras-NAME` when no
   installed package provides the module and its repository exists
   (`install_module()`); gridlabd looks for module libraries only in its
   own folders.
6. `#include <NAME>` reads the file `NAME` from the include folders;
   gridlabd adds `#include <NAME>` to the C++ code of class functions.
7. `#include [URL]` reads the downloaded text directly; gridlabd saves it
   as `url_HASH.glm` in the working folder first. `#include (COMMAND)`
   output is read as GLM, macros included.
8. `#setenv NAME=VALUE` sets `NAME` to all the text after the first `=`;
   gridlabd stops the value at the next `=`.
9. `#ifexist` and `#ifmissing` look for the file where `#include` does
   (difference 4).
10. An `#if` inside a section that is not processed is not evaluated, and
    a `#done` there is ignored. A malformed `using(...)` item, a nested
    `#for`, or a `#for` without `#done` raises `ModelError`; gridlabd
    reports some of these and goes on.
11. Models are read from URLs (`read()`, `read_glm()`, `read_json()`),
    `#include "URL"` reads a URL, and a relative `#include` in GLM read
    from a URL is read relative to that URL; gridlabd reads URLs only in
    `#include [URL]`, `#wget`, and `#curl`.
12. `module NAME @ "URL";` loads a module from a URL (`load_module()`);
    gridlabd has no such syntax. `write_glm()` writes it, and
    `write_json()` writes the URL as the module's `url`.
13. In a macro line, `//` starts a comment only after whitespace, as in
    gridlabd's `buffer_read_alt()`; outside double quotes in other lines,
    any `//` starts a comment. gridlabd ends other lines at any `//`, also
    inside double quotes.

References
----------

- `arras-energy/gridlabd`: `source/load.cpp` (`object_block()`,
  `object_properties()`, `class_block()`, `module_block()`, `value()`),
  `source/json.cpp` (`GldJsonWriter`), `source/object.cpp`
  (`headerdata[]`, `object_saveall()`, `object_set_name()`),
  `source/module.cpp` (`module_saveall()`), `source/save.cpp`
  (`saveglm()`)
- [Object directive](https://docs.gridlabd.us/index.html?owner=arras-energy&project=gridlabd&doc=/GLM/Directive/Object.md)
  (`docs/GLM/Directive/Object.md`), `docs/GLM/Directive/Class.md`,
  `docs/GLM/Directive/Module.md`, `docs/GLM/Directive/Modify.md`
"""

import os
import re
import sys
import json
import logging
import importlib
import importlib.metadata
import subprocess
from typing import Any, Callable, Iterable

import arras.folders
import arras.urls
from arras.exceptions import ArrasException
from arras.globals import Globals, GlobalsError
from arras.oclass import Class, ClassError, Property, PROPERTY_TYPES, FLAGS, ACCESS, EVENTS
from arras.units import UnitsError

_logger = logging.getLogger(__file__)

HEADER = {
    "id": "int32",
    "class": "string",
    "groupid": "char32",
    "name": "string",
    "parent": "object",
    "rank": "int32",
    "clock": "timestamp",
    "valid_to": "timestamp",
    "schedule_skew": "int64",
    "latitude": "double",
    "longitude": "double",
    "in_svc": "timestamp",
    "out_svc": "timestamp",
    "rng_state": "int32",
    "heartbeat": "int64",
    "guid": "int64",
    "flags": "int64",
}
"""Object header properties and their types (gridlabd `headerdata[]` in
`source/object.cpp`, without the computed entries `next`, `child_count`,
`profiler.*`, and `event.*`)"""

READONLY = ("id", "class", "name")
"""Header properties that `set_property()` refuses (use `rename()` for `name`)"""

JSON_ALIASES = {"in": "in_svc", "out": "out_svc"}
"""Header property names that gridlabd's JSON writer uses for other names"""

INTEGER_BITS = {"int16": 16, "int32": 32, "int64": 64}
"""Size of the integer property types"""

CHAR_SIZES = {"char8": 8, "char32": 32, "char256": 256, "char1024": 1024}
"""Buffer size of the fixed-size string property types (text must be shorter)"""

DOUBLE_TYPES = ("double", "real", "float")
"""Property types that hold one real number"""

NOSAVE_GLOBALS = ("savefile", "randomstate")
"""Public globals that `write_glm()` leaves out: `savefile` comes from the
command line (`-o`) and `randomstate` follows from `randomseed`"""

FSO_MINIMAL = 0x8000
"""`filesave_options` bit that leaves default values out of JSON output
(gridlabd `FSO_MINIMAL`)"""

MAXINCLUDE = 32
"""Maximum depth of nested `#include` macros (`converters.arras.glm`)"""

_UNSIGNED = r"(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
_NUMBER = rf"[-+]?{_UNSIGNED}"
_DOUBLE = re.compile(rf"({_NUMBER}|[-+]?(?:nan|inf(?:inity)?))(?:\s*(\S+))?$", re.IGNORECASE)
_REAL = rf"(?:{_UNSIGNED}|nan|inf(?:inity)?)"
_COMPLEX = re.compile(rf"([-+]?{_REAL})(?:\s*([-+]\s*{_REAL})\s*([ijdr]))?(?:\s+(\S+))?$", re.IGNORECASE)
_INTEGER = re.compile(r"[-+]?(?:0[xX][0-9a-fA-F]+|\d+)$")
_TRANSFORM = re.compile(rf"([A-Za-z_][\w.:]*)(?:\s*\*\s*({_NUMBER}))?(?:\s*([-+])\s*({_UNSIGNED}))?$")
_FILTER = re.compile(r"([A-Za-z_]\w*)\s*\(([^()]*)\)$")
_RANDOM = re.compile(r"random\.\w+\s*\([^()]*\)$")
_DATETIME = re.compile(r"\d{4}-\d{1,2}-\d{1,2}[ T]\d{1,2}:\d{2}(?::\d{2}(?:\.\d*)?)?(?:\s*\S+)?$")
_LATLON = re.compile(r"\d+\s*[NSEW]\s*[\d:.'\" ]*$")
MODULE_ENTRY_POINTS = "arras.modules"
"""Entry point group of the gridlabd modules that Python packages provide:
each entry point is named for the module and refers to a function called
as `function(model)` when a model loads the module (`Model.load_module()`)"""

MODULE_REPOSITORY = "https://github.com/arras-energy/arras-{name}"
"""Git repository of the distribution `arras-NAME`, which provides module
NAME when no installed distribution does (`install_module()`); the
environment variable `ARRAS_MODULE_REPOSITORY` replaces it with another
URL in which `{name}` stands for the module name"""

MODULE_INSTALL = "ARRAS_MODULE_INSTALL"
"""Environment variable that turns off `install_module()` when set to `0`,
`no`, `false`, or `off`"""

MODULE_INSTALL_TIMEOUT = 600
"""Seconds that `install_module()` waits for `pip`; the repository search
waits `MODULE_SEARCH_TIMEOUT` seconds"""

MODULE_SEARCH_TIMEOUT = 60
"""Seconds that `install_module()` waits for `git ls-remote`"""

_MODULE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_installs: dict[str,bool|str] = {}

class ModelError(ArrasException):
    """Model error"""

def module_entry_point(name:str) -> Callable|None:
    """Function that an installed package provides for module `name` in
    the `arras.modules` entry point group, or `None`

    Exceptions
    ----------
    - `ModelError`: the entry point cannot be loaded or is not callable
    """
    for entry in importlib.metadata.entry_points(group=MODULE_ENTRY_POINTS, name=name):
        try:
            loader = entry.load()
        except Exception as err: # pylint: disable=broad-exception-caught
            raise ModelError(f"module '{name}' entry point '{entry.value}' cannot be loaded: {type(err).__name__}: {err}") from err
        if not callable(loader):
            raise ModelError(f"module '{name}' entry point '{entry.value}' is not callable")
        return loader
    return None

def module_requirement(name:str, url:str) -> str:
    """The `pip` requirement that installs the distribution `arras-NAME` of
    module `name` from `url`

    A `git+` URL is used as given. A GitHub repository URL
    (`https://github.com/OWNER/REPO`, `.../tree/REF[/PATH]`) becomes
    `git+https://github.com/OWNER/REPO[@REF][#subdirectory=PATH]`. An
    archive or wheel URL (`.zip`, `.tar.gz`, `.tgz`, `.tar.bz2`, `.whl`) is
    used as given. Any other URL is taken to be a git repository (`git+URL`).

    Examples
    --------

        >>> module_requirement("tape", "https://github.com/arras-energy/arras-tape/tree/develop")
        'arras-tape @ git+https://github.com/arras-energy/arras-tape@develop'
        >>> module_requirement("tape", "https://example.com/arras_tape-1.0-py3-none-any.whl")
        'arras-tape @ https://example.com/arras_tape-1.0-py3-none-any.whl'

    Exceptions
    ----------
    - `ModelError`: `url` is not an `http`, `https`, or `git+` URL
    """
    url = url.strip()
    if url.startswith("git+"):
        if not arras.urls.is_url(url[4:]):
            raise ModelError(f"module '{name}': '{url}' is not a git+http or git+https URL")
        return f"arras-{name} @ {url}"
    if not arras.urls.is_url(url):
        raise ModelError(f"module '{name}': '{url}' is not an http, https, or git+ URL")
    github = arras.urls.github_archive(url)
    if github is not None:
        repo = github[0].rsplit("/archive/", 1)[0]
        ref = github[0].rsplit("/", 1)[-1][:-len(".zip")]
        spec = f"git+{repo}" + ("" if ref == "HEAD" else f"@{ref}")
        return f"arras-{name} @ {spec}" + (f"#subdirectory={github[1]}" if github[1] else "")
    if arras.urls.extension(url) in (".zip", ".tar.gz", ".tgz", ".tar.bz2", ".whl"):
        return f"arras-{name} @ {url}"
    return f"arras-{name} @ git+{url}"

def install_module(name:str, url:str|None=None) -> bool:
    """Install the distribution `arras-NAME` that provides module `name`

    Without `url`, looks for the repository `MODULE_REPOSITORY` (with
    `{name}` replaced by `name`) with `git ls-remote`, and when it is
    found, installs it into the running Python with
    `pip install "arras-NAME @ git+URL"`. With `url` (GLM
    `module NAME @ "URL";`), installs the requirement that
    `module_requirement()` makes of it without looking first. Only
    module names made of letters, digits, and `_`, not starting with a
    digit, are looked for. Each name (and URL) is looked for once per
    process: later calls return the first result (or raise the first error
    again). The distribution's dependencies are installed with it, and so
    are theirs, except `arras`: the running `arras` (editable or not) is
    kept (decision 6.17).

    Arguments
    ---------
    - `name`: module name
    - `url`: where to install the distribution from (default: the
      repository `MODULE_REPOSITORY`)

    Returns
    -------
    - `bool`: `True` when the distribution was installed; `False` when
      installs are turned off (`MODULE_INSTALL`), the name is not valid,
      `git` is not available, or no repository was found (also when the
      network cannot be reached)

    Exceptions
    ----------
    - `ModelError`: the repository was found (or `url` was given) but
      `pip` failed, `url` is not a URL that `module_requirement()`
      accepts, or URL access is turned off (`arras.urls.URL_ACCESS`) and
      `url` was given
    """
    key = name if url is None else f"{name} @ {url}"
    if key in _installs:
        result = _installs[key]
        if isinstance(result, str):
            raise ModelError(result)
        return result
    if os.environ.get(MODULE_INSTALL, "").strip().lower() in ("0", "no", "false", "off") \
            or _MODULE_NAME.fullmatch(name) is None:
        return False
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    if url is not None:
        requirement = module_requirement(name, url)
        if not arras.urls.enabled():
            raise ModelError(f"module '{name}': cannot install arras-{name} from {url}: URL access is turned off ({arras.urls.URL_ACCESS})")
        return _pip_install(name, key, url, requirement, env)
    url = os.environ.get("ARRAS_MODULE_REPOSITORY", MODULE_REPOSITORY).replace("{name}", name)
    try:
        found = subprocess.run(["git", "ls-remote", "--exit-code", url, "HEAD"], env=env,
            capture_output=True, text=True, timeout=MODULE_SEARCH_TIMEOUT, check=False).returncode == 0
    except (OSError, subprocess.TimeoutExpired) as err:
        _logger.debug("module '%s': cannot search %s (%s)", name, url, err)
        found = False
    if not found:
        _logger.debug("module '%s': no repository %s", name, url)
        _installs[name] = False
        return False
    return _pip_install(name, key, url, f"arras-{name} @ git+{url}", env)

def _pip_install(name:str, key:str, url:str, requirement:str, env:dict) -> bool:
    """Install `requirement` and its dependencies with `pip` for `install_module()`"""
    # pylint: disable=too-many-arguments,too-many-positional-arguments
    _logger.warning("module '%s' is not installed; installing arras-%s from %s", name, name, url)
    error = _install_distribution(requirement, env, set())
    if error is not None:
        _installs[key] = f"module '{name}': cannot install arras-{name} from {url}: {error}"
        raise ModelError(_installs[key])
    importlib.invalidate_caches()
    _installs[key] = True
    return True

def _requirement_name(requirement:str) -> str:
    """Normalized distribution name of a requirement (PEP 503), or `""`"""
    match = re.match(r"\s*([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)", requirement)
    return re.sub(r"[-_.]+", "-", match.group(1)).lower() if match else ""

def _is_installed(name:str) -> bool:
    """Whether the distribution `name` is installed"""
    try:
        importlib.metadata.distribution(name)
    except importlib.metadata.PackageNotFoundError:
        return False
    return True

def _pip(args:list[str], env:dict) -> str|None:
    """Run `pip install --quiet ARGS`; the error, or `None` when it succeeded"""
    try:
        result = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", *args],
            env=env, capture_output=True, text=True, timeout=MODULE_INSTALL_TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired) as err:
        return f"{type(err).__name__}: {err}"
    return None if result.returncode == 0 else \
        ((result.stderr.strip().splitlines() or ["pip failed"])[-1])

def _install_distribution(requirement:str, env:dict, done:set[str]) -> str|None:
    """Install `requirement` and its dependencies, except `arras` (decision 6.17)

    The distribution is installed with `--no-deps`, so that `pip` does not
    replace the running `arras` (an editable one included) when it
    resolves the distribution's `arras @ git+...` requirement. Its
    requirements are then read from its installed metadata: a requirement
    with a URL (`NAME @ URL`, such as another module distribution) that is
    not installed yet is installed the same way, and the others (numpy,
    scipy, ...) are installed together with their own dependencies.
    Requirements of extras are skipped; `pip` evaluates the other markers.
    Returns the error, or `None`.
    """
    done.add(_requirement_name(requirement))
    error = _pip(["--no-deps", requirement], env)
    if error is not None:
        return error
    importlib.invalidate_caches()
    try:
        requires = importlib.metadata.requires(_requirement_name(requirement)) or []
    except importlib.metadata.PackageNotFoundError: # a marker excluded it
        requires = []
    named = []
    for item in requires:
        spec, _, marker = item.partition(";")
        dependency = _requirement_name(spec)
        if not dependency or dependency == "arras" or dependency in done or "extra" in marker:
            continue
        if "@" not in spec:
            named.append(item)
            continue
        if _is_installed(dependency):
            done.add(dependency)
            continue
        error = _install_distribution(item, env, done)
        if error is not None:
            return error
    return _pip(named, env) if named else None

def _fmt(value:float) -> str:
    """Text of a float rounded to 15 significant digits (so that unit
    conversion errors such as `1500.0000000000002` do not show), written
    as Python `repr` writes it"""
    return repr(float(f"{float(value):.15g}"))

def _signed(value:float) -> str:
    text = _fmt(value)
    return text if text[0] in "+-" else "+" + text

class Object(dict):
    """Model object: a `dict` of property name to value string

    The `id` and `class` keys are always present. Change values with the
    `Model` methods, which validate them; changing the `dict` directly
    skips validation.

    Attributes
    ----------
    - `oclass`: the object's class (`arras.oclass.Class`)
    """

    def __init__(self, oclass:Class, oid:int, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.oclass = oclass
        """Object class"""
        self["id"] = str(oid)
        self["class"] = oclass.name

    def __repr__(self) -> str:
        return f"<Object {self.oclass.name}:{self['id']}>"

    @property
    def id(self) -> int:
        """Object id"""
        return int(self["id"])

class Model: # pylint: disable=too-many-instance-attributes,too-many-public-methods
    """Arras model

    See the module documentation for the description and examples.

    Attributes
    ----------
    - `globals`: global variables (`arras.globals.Globals`)
    - `modules`: dict of loaded modules, each a dict with `major` and `minor`
    - `classes`: dict of the classes the model uses, keyed on class name
    - `schedules`: dict of schedule definitions (the text inside the GLM
      `schedule NAME { ... }` block), keyed on schedule name
    - `filters`: dict of filters, keyed on filter name: the GLM text after
      `filter`, or the dict that gridlabd's JSON writer gives
    - `objects`: dict of `Object`, keyed on object name
    - `strict`: refuse values that fail validation (else log a warning)
    - `outputs`: files written when a run ends (GLM `#output`)
    - `on_exit`: `(code, command)` pairs run when a run ends (GLM `#on_exit`)
    """

    module_loader: Callable[[str],dict|str|None]|None = None
    """Function called as `module_loader(name)` when a GLM file loads a
    module that has no registered classes; returns gridlabd JSON (a dict or
    a file name) for `load_classes()`, or `None`"""

    module_installer: Callable[...,bool]|None = install_module
    """Function called as `module_installer(name)`, or
    `module_installer(name, url)` for a module loaded from a URL that is
    not a `.py` file (GLM `module NAME @ "URL";`), when a model loads a
    module that no installed distribution provides and that has no
    registered classes; returns `True` when it installed a distribution
    that provides the module (default `install_module()`, which installs
    `arras-NAME`; `None` installs nothing)"""

    def __init__(self, file:str|None=None, globals:Globals|None=None, strict:bool=True): # pylint: disable=redefined-builtin
        """Create a model

        Arguments
        ---------
        - `file`: `.glm` or `.json` file to read
        - `globals`: global variables (default is a new `Globals()`)
        - `strict`: refuse values that fail validation

        Exceptions
        ----------
        - `ModelError`: the file cannot be read (see `read()`)
        """
        self.globals = Globals() if globals is None else globals
        """Global variables"""
        self.modules: dict[str,dict[str,Any]] = {}
        """Loaded modules: `major`, `minor`, and, for a module loaded from
        a URL, `url` and (for a `.py` URL) `file`, its local copy"""
        self.classes: dict[str,Class] = {}
        """Classes used by the model"""
        self.schedules: dict[str,str] = {}
        """Schedule definitions"""
        self.filters: dict[str,str|dict] = {}
        """Filter definitions"""
        self.objects: dict[str,Object] = {}
        """Objects keyed on name"""
        self.strict = strict
        """Refuse values that fail validation"""
        self.outputs: list[str] = []
        """Files that `arras.runner.Runner` writes when the run ends (GLM `#output`)"""
        self.on_exit: list[tuple[int,str]] = []
        """Exit code and shell command pairs that `arras.runner.Runner`
        runs when the run ends (GLM `#on_exit`)"""
        self._next_id = 0
        self.processes: list[subprocess.Popen] = []
        """Processes that GLM `#start` started and `#wait` waits for"""
        if file is not None:
            self.read(file)

    def __repr__(self) -> str:
        return f"<Model ({len(self.objects)} objects)>"

    def __contains__(self, name:str) -> bool:
        return name in self.objects

    def __getitem__(self, name:str) -> Object:
        return self.get_object(name)

    def __iter__(self):
        return iter(list(self.objects))

    def __len__(self) -> int:
        return len(self.objects)

    #
    # Classes and modules
    #
    def find_class(self, name:str) -> Class:
        """Find a class by name or `module.class` among the model's classes,
        then in the class registry

        Exceptions
        ----------
        - `ModelError`: the class is not registered
        """
        if isinstance(name, Class):
            oclass = name
        elif name in self.classes:
            oclass = self.classes[name]
        else:
            oclass = Class.find(name)
            if oclass is None:
                raise ModelError(f"class '{name}' is not known (register it or load its module's classes with load_classes())")
        self.use_class(oclass)
        return oclass

    def use_class(self, oclass:Class) -> None:
        """Add a class, its parents, and their modules to `classes` and
        `modules` (builder API, decision 6.21)"""
        while oclass is not None:
            self.classes.setdefault(oclass.name, oclass)
            if oclass.module is not None and oclass.module not in self.modules:
                self.modules[oclass.module] = {"major": 0, "minor": 0}
            oclass = oclass.parent

    def load_module(self, name:str, major:int|None=None, minor:int|None=None, url:str|None=None) -> None: # pylint: disable=too-many-branches
        """Load a module, as GLM `module NAME;` (or `module NAME @ "URL";`) does

        When an installed package provides the module as an `arras.modules`
        entry point (see `MODULE_ENTRY_POINTS`), the entry point is called
        with the model first; it registers the module's classes and
        globals. When no installed package provides it and no classes are
        registered for it, `Model.module_installer` is called first
        (`install_module()` installs the distribution `arras-NAME` when its
        repository is found), and the entry point is called if the
        installed distribution provides it. Then the classes registered for
        the module are added to `classes`. When none are registered and
        `Model.module_loader` is set, its result is passed to
        `load_classes()`.

        A module loaded with a `url` keeps it in `modules[name]["url"]`,
        and `write_glm()` and `write_json()` write it. The URL is used only
        when no installed distribution provides the module and no classes
        are registered for it, in place of the default search: a URL of a
        `.py` file is downloaded (`arras.urls.localfile()`) as the Python
        module file `NAME.py` that `arras.runner.Runner` loads (its path is
        `modules[name]["file"]`); any other URL is passed to
        `Model.module_installer` (`install_module()` installs it with
        `pip`, see `module_requirement()`).

        Arguments
        ---------
        - `name`: module name
        - `major`, `minor`: module version
        - `url`: where the module comes from when it is not installed: an
          `http` or `https` URL, or a `git+` URL

        Exceptions
        ----------
        - `ModelError`: the module's entry point cannot be loaded or fails,
          the module's distribution cannot be installed, the installed
          distribution does not provide the module, `url` is not a URL,
          or a `.py` URL cannot be downloaded
        """
        info = self.modules.setdefault(name, {"major": 0, "minor": 0})
        if major is not None:
            info["major"] = int(major)
        if minor is not None:
            info["minor"] = int(minor)
        if url is not None:
            url = str(url).strip()
            if not arras.urls.is_url(url[4:] if url.startswith("git+") else url):
                raise ModelError(f"module '{name}': '{url}' is not an http, https, or git+ URL")
            info["url"] = url
        url = info.get("url")
        loader = module_entry_point(name)
        if loader is None and not any(oclass.module == name for oclass in Class.registry):
            if url is not None and not url.startswith("git+") and arras.urls.extension(url) == ".py":
                try:
                    info["file"] = arras.urls.localfile(url, f"{name}.py")
                except arras.urls.UrlError as err:
                    raise ModelError(f"module '{name}': {err}") from err
            elif Model.module_installer is not None \
                    and (Model.module_installer(name) if url is None else Model.module_installer(name, url)): # pylint: disable=not-callable
                loader = module_entry_point(name)
                if loader is None:
                    raise ModelError(f"module '{name}': the distribution installed for it has no '{MODULE_ENTRY_POINTS}' entry point named '{name}'")
        if loader is not None:
            try:
                loader(self)
            except ArrasException as err:
                raise ModelError(f"module '{name}': {err}") from err
        found = [oclass for oclass in Class.registry if oclass.module == name]
        if not found and Model.module_loader is not None:
            data = Model.module_loader(name) # pylint: disable=not-callable
            if data is not None:
                self.load_classes(data)
                found = [oclass for oclass in Class.registry if oclass.module == name]
        for oclass in found:
            self.use_class(oclass)

    def load_classes(self, data:dict|str) -> list[Class]:
        """Register the classes in gridlabd JSON

        Reads the `modules` and `classes` sections that `gridlabd -o
        FILE.json` and `gridlabd --modhelp=json MODULE` write. A class that
        is already registered keeps its properties; properties it lacks are
        added. Classes keyed `module.class` (the `--modhelp=json` form) are
        registered for that module.

        Arguments
        ---------
        - `data`: JSON dict, JSON text, or JSON file name

        Returns
        -------
        - `list[Class]`: the classes read

        Exceptions
        ----------
        - `ModelError`: the data is not gridlabd JSON, or a class or
          property conflicts with a registered one
        """
        data = self._json_data(data)
        for name, info in data.get("modules", {}).items():
            self.load_module(name, info.get("major"), info.get("minor"), info.get("url"))
        specs = []
        for key, info in data.get("classes", {}).items():
            module = info.get("module")
            name = key
            if module is None and "." in key:
                module, name = key.split(".", 1)
            oclass = Class.find(name, module=module) if module else self._find_runtime(name)
            try:
                if oclass is None:
                    oclass = Class(name, module=module)
                    if "trl" in info:
                        oclass.trl = int(info["trl"])
            except ClassError as err:
                raise ModelError(f"class '{key}': {err}") from err
            specs.append((oclass, info))
        for oclass, info in specs:
            parent = info.get("parent")
            if parent is not None and oclass.parent is None:
                try:
                    oclass.set_parent(parent)
                except ClassError as err:
                    raise ModelError(f"class '{oclass.name}': {err}") from err
            for pname, pinfo in info.items():
                if isinstance(pinfo, dict):
                    self._load_property(oclass, pname, pinfo)
            self.use_class(oclass)
        return [oclass for oclass, _ in specs]

    @staticmethod
    def _json_data(data:dict|str) -> dict:
        """gridlabd JSON from a dict, JSON text, a file name, or a URL
        (for `load_classes()`; `converters.arras.gldjson` has its own copy)"""
        if isinstance(data, str):
            try:
                if data.lstrip().startswith("{"):
                    data = json.loads(data)
                elif arras.urls.is_url(data):
                    data = json.loads(arras.urls.fetch_text(data))
                else:
                    with open(data, "r", encoding="utf-8") as fh:
                        data = json.load(fh)
            except (OSError, json.JSONDecodeError, arras.urls.UrlError) as err:
                raise ModelError(f"unable to read JSON ({err})") from err
        if not isinstance(data, dict) or data.get("application") != "gridlabd":
            raise ModelError("JSON data is not from gridlabd (no 'application': 'gridlabd')")
        return data

    @staticmethod
    def _find_runtime(name:str) -> Class|None:
        for oclass in Class.registry:
            if oclass.name == name and oclass.module is None:
                return oclass
        return None

    @staticmethod
    def _load_property(oclass:Class, name:str, info:dict) -> None:
        ptype = info.get("type")
        existing = {prop.name: prop for prop in oclass.properties()}
        if name in existing:
            if existing[name].ptype != ptype:
                raise ModelError(f"property {oclass.name}.{name} is defined as type {existing[name].ptype}, not {ptype}")
            return
        keywords = {key: int(value, 0) if isinstance(value, str) else int(value)
            for key, value in info.get("keywords", {}).items()} or None
        flags = "|".join(x for x in str(info.get("flags", "")).split("|") if x in FLAGS)
        access = info.get("access", "PUBLIC")
        try:
            oclass.publish(name, ptype, unit=info.get("unit"), keywords=keywords,
                access=access if access in ACCESS else "PUBLIC", flags=flags,
                description=info.get("description"), default=info.get("default"))
        except ClassError as err:
            raise ModelError(f"class '{oclass.name}': {err}") from err

    #
    # Objects
    #
    def get_object(self, name:str) -> Object:
        """The object named `name` (as `model[name]`; builder API, decision 6.21)

        Exceptions
        ----------
        - `ModelError`: the object is not found
        """
        if not isinstance(name, str) or name not in self.objects:
            raise ModelError(f"object '{name}' is not found")
        return self.objects[name]

    def _check_name(self, name:str, oclass:Class, oid:int) -> None:
        if not isinstance(name, str) or not name or re.search(r"[\s;{}\"]", name):
            raise ModelError(f"object name {name!r} is not valid")
        if not (name[0].isalpha() or name[0] == "_"):
            if not self.globals.getvalue("relax_naming_rules"):
                raise ModelError(f"object name '{name}' invalid, names must start with a letter or an underscore")
        if name in self.objects:
            raise ModelError(f"an object named '{name}' already exists")
        if ":" in name and name != f"{oclass.name}:{oid}" and re.fullmatch(r"[A-Za-z_]\w*:\d+", name):
            raise ModelError(f"object name '{name}' is reserved for an unnamed object")

    def new_object(self, oclass:str|Class, name:str|None, oid:int|None,
            values:dict[str,Any], used_ids:set[int], pending:dict[str,Object]) -> tuple[str,Object]:
        """Build a validated object without adding it to the model (builder
        API, decision 6.21)

        Object references are not checked: check them with
        `check_references()`, then add the object with `insert_object()`.

        Arguments
        ---------
        - `oclass`: class, class name, or `module.class`
        - `name`: object name; default `CLASS:ID`
        - `oid`: object id; default is one more than the largest id in
          `used_ids` and the model
        - `values`: property values, each checked with `validate()`
        - `used_ids`: ids already taken (`object_ids()` plus those of the
          objects being built)
        - `pending`: objects being built, keyed on name

        Returns
        -------
        - `tuple[str,Object]`: the object name and the object

        Exceptions
        ----------
        - `ModelError`: as for `add_object()`
        """
        # pylint: disable=too-many-arguments,too-many-positional-arguments
        oclass = self.find_class(oclass)
        if oid is None:
            oid = max([self._next_id - 1, *used_ids]) + 1
        elif not isinstance(oid, int) or oid < 0:
            raise ModelError(f"object id {oid!r} is not valid")
        if oid in used_ids:
            raise ModelError(f"object id {oid} is already used")
        if name is None:
            name = f"{oclass.name}:{oid}"
        self._check_name(name, oclass, oid)
        if name in pending:
            raise ModelError(f"an object named '{name}' already exists")
        obj = Object(oclass, oid)
        for key, value in values.items():
            key, text = self.validate(obj, key, value)
            obj[key] = text
        return name, obj

    def insert_object(self, name:str, obj:Object) -> None:
        """Add an object built by `new_object()` to the model, without
        further checks (builder API, decision 6.21)"""
        self.objects[name] = obj
        obj.oclass.numobjs += 1
        self._next_id = max(self._next_id, obj.id + 1)

    def object_ids(self) -> set[int]:
        """The ids of the model's objects (builder API, decision 6.21)"""
        return {obj.id for obj in self.objects.values()}

    def add_object(self, oclass:str|Class, name:str|None=None, properties:dict[str,Any]|None=None, oid:int|None=None, **kwargs) -> str:
        """Add an object

        Arguments
        ---------
        - `oclass`: class, class name, or `module.class`
        - `name`: object name; default `CLASS:ID`
        - `properties`: property values (for names that are not Python
          identifiers)
        - `oid`: object id; default is one more than the largest id used
        - `**kwargs`: property values

        Returns
        -------
        - `str`: the object name

        Exceptions
        ----------
        - `ModelError`: the class is not known, the name or id is not valid
          or already used, or a property or value is not valid
        """
        names = self.add_objects([{"class": oclass, "name": name, "id": oid, **(properties or {}), **kwargs}])
        return names[0]

    def add_objects(self, objects:list[dict[str,Any]]|dict[str,dict[str,Any]]) -> list[str]:
        """Add many objects; either all are added or none is

        Arguments
        ---------
        - `objects`: a list of dicts, or a dict keyed on object name, of
          property values; each dict gives `class`, and may give `name`
          and `id`. Objects may refer to each other.

        Returns
        -------
        - `list[str]`: the object names

        Exceptions
        ----------
        - `ModelError`: as for `add_object()`; no object is added
        """
        if isinstance(objects, dict):
            objects = [{**values, "name": name} for name, values in objects.items()]
        pending: dict[str,Object] = {}
        used = self.object_ids()
        for values in objects:
            values = dict(values)
            if "class" not in values:
                raise ModelError(f"object {values.get('name')!r} has no class")
            oclass, name, oid = values.pop("class"), values.pop("name", None), values.pop("id", None)
            name, obj = self.new_object(oclass, name, None if oid is None else int(oid), values, used, pending)
            pending[name] = obj
            used.add(obj.id)
        known = set(self.objects) | set(pending)
        for name, obj in pending.items():
            self.check_references(name, obj, known, pending)
        for name, obj in pending.items():
            self.insert_object(name, obj)
        return list(pending)

    def _refs(self, obj:Object) -> list[tuple[str,str]]:
        """`(property, object name)` of each object reference in `obj`"""
        result = []
        for key, value in obj.items():
            if value and key not in READONLY and self.property_type(obj.oclass, key) == "object":
                result.append((key, value))
        return result

    def check_references(self, name:str, obj:Object, known:set[str], pending:dict[str,Object]) -> None:
        """Check the object references of an object (builder API, decision 6.21)

        Arguments
        ---------
        - `name`: the object name
        - `obj`: the object
        - `known`: names of the objects that references may name
        - `pending`: objects not yet added, keyed on name, searched before
          the model's objects for parent loops

        Exceptions
        ----------
        - `ModelError`: a reference names an object not in `known`, or the
          object is its own ancestor
        """
        for key, value in self._refs(obj):
            if value not in known:
                raise ModelError(f"{name}.{key}: object '{value}' is not found")
        seen, parent = {name}, obj.get("parent")
        while parent:
            if parent in seen:
                raise ModelError(f"{name}.parent: '{obj['parent']}' makes a parent loop")
            seen.add(parent)
            other = pending.get(parent, self.objects.get(parent))
            parent = None if other is None else other.get("parent")

    def delete_object(self, name:str, children:str="error") -> list[str]:
        """Delete an object

        Arguments
        ---------
        - `name`: object name
        - `children`: what to do with objects that refer to it (as `parent`
          or through an `object` property): `error` raises `ModelError`,
          `orphan` removes the references, `delete` deletes the objects
          whose parent is deleted (recursively) and removes the other
          references

        Returns
        -------
        - `list[str]`: names of the objects deleted

        Exceptions
        ----------
        - `ModelError`: the object is not found, other objects refer to it
          and `children` is `error`, or `children` is not valid
        """
        return self.delete_objects([name], children)

    def delete_objects(self, names:Iterable[str], children:str="error") -> list[str]: # pylint: disable=too-many-branches
        """Delete many objects; either all are deleted or none is

        Arguments
        ---------
        - `names`: object names (e.g. the result of `find()`)
        - `children`: see `delete_object()`; references among the deleted
          objects are not counted

        Returns
        -------
        - `list[str]`: names of the objects deleted

        Exceptions
        ----------
        - `ModelError`: see `delete_object()`; no object is deleted
        """
        if children not in ("error", "orphan", "delete"):
            raise ModelError(f"children={children!r} is not valid (use error, orphan, or delete)")
        names = list(names) if not isinstance(names, str) else [names]
        for name in names:
            self.get_object(name)
        doomed = dict.fromkeys(names)
        if children == "delete":
            grown = True
            while grown:
                grown = False
                for name, obj in self.objects.items():
                    if name not in doomed and obj.get("parent") in doomed:
                        doomed[name] = None
                        grown = True
        referrers = []
        for name, obj in self.objects.items():
            if name not in doomed:
                refs = [key for key, value in self._refs(obj) if value in doomed]
                if refs:
                    referrers.append((name, refs))
        if referrers and children == "error":
            raise ModelError(f"cannot delete {', '.join(names)}: referred to by {', '.join(x for x, _ in referrers)}")
        for name, refs in referrers:
            for key in refs:
                del self.objects[name][key]
        for name in doomed:
            obj = self.objects.pop(name)
            obj.oclass.numobjs -= 1
        return list(doomed)

    def rename(self, name:str, newname:str) -> None:
        """Rename an object and update the references to it

        Exceptions
        ----------
        - `ModelError`: the object is not found, or the new name is not valid
          or already used
        """
        obj = self.get_object(name)
        if newname == name:
            return
        self._check_name(newname, obj.oclass, obj.id)
        items = [((newname if key == name else key), value) for key, value in self.objects.items()]
        self.objects.clear()
        self.objects.update(items)
        for other in self.objects.values():
            for key, value in self._refs(other):
                if value == name:
                    other[key] = newname

    def find(self, pattern:str|re.Pattern, prop:str="name", oclass:str|None=None) -> list[str]:
        """Search objects with a regular expression

        Arguments
        ---------
        - `pattern`: regular expression, matched with `re.search`
        - `prop`: property whose value is searched (default the object name;
          `class` and `id` are allowed); properties that an object does not
          set are matched with the class default
        - `oclass`: only search objects of this class or of classes that
          inherit from it

        Returns
        -------
        - `list[str]`: names of the matching objects, in model order

        Exceptions
        ----------
        - `ModelError`: the pattern is not a valid regular expression
        """
        try:
            regex = re.compile(pattern) if isinstance(pattern, str) else pattern
        except re.error as err:
            raise ModelError(f"pattern {pattern!r} is not valid ({err})") from err
        result = []
        for name, obj in self.objects.items():
            if oclass is not None and not obj.oclass.isa(oclass):
                continue
            value = name if prop == "name" else self.get_value(obj, prop, missing=None)
            if value is not None and regex.search(value):
                result.append(name)
        return result

    #
    # Properties
    #
    @staticmethod
    def property_type(oclass:Class, key:str) -> str|None:
        """The type of a header property or of a property of a class or
        its parents, or `None` when there is no such property (builder
        API, decision 6.21)"""
        if key in HEADER:
            return HEADER[key]
        for check in [oclass] + _parents(oclass):
            for prop in check.properties():
                if prop.name == key:
                    return prop.ptype
        return None

    def get_value(self, obj:Object, key:str, missing:Any=ModelError) -> str|None:
        """The value of a property of an object: the value set, else the
        class default (`None` for header properties and event handlers that
        are not set; builder API, decision 6.21)

        Arguments
        ---------
        - `obj`: the object
        - `key`: the property name (JSON `in` and `out` are read as
          `in_svc` and `out_svc`)
        - `missing`: value returned when the class has no such property
          (default: raise `ModelError`)
        """
        key = JSON_ALIASES.get(key, key)
        if key in obj:
            return obj[key]
        if key in HEADER or _event(key):
            return None
        prop = obj.oclass.find_property(key)
        if prop is None:
            if missing is ModelError:
                raise ModelError(f"class '{obj.oclass.name}' has no property '{key}'")
            return missing
        return _default(prop)

    def get_property(self, name:str, prop:str) -> str|None:
        """Get a property value

        Arguments
        ---------
        - `name`: object name
        - `prop`: property name

        Returns
        -------
        - `str`: the value set, else the class default, else the type default
          (`None` when there is none, and for header properties that are not
          set)

        Exceptions
        ----------
        - `ModelError`: the object is not found or its class has no such
          property
        """
        obj = self.get_object(name)
        if prop == "name":
            return name
        return self.get_value(obj, prop)

    def get_properties(self, name:str|Iterable[str], props:Iterable[str]|None=None) -> dict[str,Any]:
        """Get many property values

        Arguments
        ---------
        - `name`: object name, or a list of object names
        - `props`: property names; default is every property the object sets

        Returns
        -------
        - `dict[str,str]`: values keyed on property name; for a list of
          objects, a dict of these keyed on object name

        Exceptions
        ----------
        - `ModelError`: see `get_property()`
        """
        if not isinstance(name, str):
            return {item: self.get_properties(item, props) for item in name}
        obj = self.get_object(name)
        if props is None:
            return dict(obj)
        return {prop: self.get_property(name, prop) for prop in props}

    def set_property(self, name:str, prop:str, value:Any) -> None:
        """Set a property value

        Arguments
        ---------
        - `name`: object name
        - `prop`: property name
        - `value`: value (text or Python value); `None` removes the value so
          the class default applies

        Exceptions
        ----------
        - `ModelError`: the object is not found, the property is read-only or
          not defined by the object's class, or the value is not valid
        """
        self.set_properties(name, {prop: value})

    def set_properties(self, name:str|Iterable[str], values:dict[str,Any]) -> None:
        """Set many property values; either all are set or none is

        Arguments
        ---------
        - `name`: object name, or a list of object names that all get the
          values
        - `values`: values keyed on property name (see `set_property()`)

        Exceptions
        ----------
        - `ModelError`: see `set_property()`; no value is set
        """
        names = [name] if isinstance(name, str) else list(name)
        changes = []
        for item in names:
            obj = self.get_object(item)
            trial = Object(obj.oclass, obj.id, obj)
            for key, value in values.items():
                key = JSON_ALIASES.get(key, key)
                if key in READONLY:
                    raise ModelError(f"{item}.{key} cannot be set" + (" (use rename())" if key == "name" else ""))
                if value is None:
                    if key not in HEADER and not _event(key) and _lacks(obj.oclass, key):
                        raise ModelError(f"class '{obj.oclass.name}' has no property '{key}'")
                    trial.pop(key, None)
                    continue
                key, text = self.validate(obj, key, value)
                trial[key] = text
            changes.append((item, obj, trial))
        known = set(self.objects)
        pending = {item: trial for item, _, trial in changes}
        for item, _, trial in changes:
            self.check_references(item, trial, known, pending)
        for _, obj, trial in changes:
            obj.clear()
            obj.update(trial)

    def validate(self, obj:Object, key:str, value:Any) -> tuple[str,str]:
        """Check a property name and value for an object (builder API,
        decision 6.21)

        Returns
        -------
        - `tuple[str,str]`: the property name (JSON aliases replaced) and
          the value text to store

        Exceptions
        ----------
        - `ModelError`: the property is read-only or not a property of the
          class, or the value is not valid (when `strict`)
        """
        key = JSON_ALIASES.get(key, key)
        oclass = obj.oclass
        if key in HEADER:
            if key in READONLY:
                raise ModelError(f"{oclass.name}.{key} is read-only")
            ptype = {"guid": "string", "flags": "string", "rng_state": "int64"}.get(key, HEADER[key])
            return key, self._check(oclass, key, ptype, None, value)
        if _event(key):
            return key, str(value)
        prop = oclass.find_property(key)
        if prop is None:
            raise ModelError(f"class '{oclass.name}' has no property '{key}'")
        return key, self._check(oclass, key, prop.ptype, prop, value)

    def _check(self, oclass:Class, key:str, ptype:str, prop:Property|None, value:Any) -> str: # pylint: disable=too-many-arguments,too-many-positional-arguments
        try:
            return self._convert(ptype, prop, value, key)
        except (ValueError, GlobalsError, UnitsError, ClassError) as err:
            message = f"{oclass.name}.{key}: {err}"
            if self.strict:
                raise ModelError(message) from err
            _logger.warning("%s (stored as given)", message)
            return value if isinstance(value, str) else str(value)

    def _convert(self, ptype:str, prop:Property|None, value:Any, key:str) -> str:
        """Convert and check a value for a property type; raises `ValueError`"""
        # pylint: disable=too-many-return-statements,too-many-branches
        if ptype in DOUBLE_TYPES:
            if key in ("latitude", "longitude") and isinstance(value, str) and _LATLON.match(value.strip()):
                return value.strip()
            return self._double(prop, value)
        if ptype == "complex":
            return self._complex(prop, value)
        if isinstance(value, bool):
            value = "TRUE" if value else "FALSE"
        if ptype == "set" and isinstance(value, (list, tuple, set, frozenset)):
            value = "|".join(str(x) for x in value)
        text = str(value).strip() if not isinstance(value, str) else value.strip()
        if ptype in INTEGER_BITS:
            if not _INTEGER.match(text):
                raise ValueError(f"'{text}' is not a valid {ptype}")
            bits = INTEGER_BITS[ptype]
            limit = 1 << (bits if "x" in text.lower() else bits-1)
            if not -(1 << (bits-1)) <= int(text, 0) < limit:
                raise ValueError(f"value {text} is out of range for {ptype}")
            return text
        if ptype == "bool":
            if text.upper() in ("TRUE", "FALSE"):
                return text.upper()
            if _INTEGER.match(text):
                return "TRUE" if int(text, 0) else "FALSE"
            raise ValueError(f"'{text}' is not a valid bool")
        if ptype == "enumeration":
            if prop is not None and prop.keywords and text not in prop.keywords and not _INTEGER.match(text):
                raise ValueError(f"'{text}' is not a keyword of {prop.name}")
            return text
        if ptype == "set":
            return self._set(prop, text)
        if ptype == "timestamp":
            unquoted = text.strip("'\"")
            if not _DATETIME.match(unquoted):
                self.globals.timestamp_from_string(unquoted)
            return unquoted
        if ptype in CHAR_SIZES:
            if len(text) >= CHAR_SIZES[ptype]:
                raise ValueError(f"'{text}' is longer than {CHAR_SIZES[ptype]-1} characters")
            return text
        if ptype == "object":
            if text and re.search(r"\s", text):
                raise ValueError(f"'{text}' is not a valid object name")
            return text
        return value if isinstance(value, str) else text

    def _double(self, prop:Property|None, value:Any) -> str: # pylint: disable=too-many-return-statements
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return _fmt(value)
        text = str(value).strip()
        match = _DOUBLE.match(text)
        if match:
            number, unit = match.groups()
            if unit is None:
                return text
            if prop is None or prop.unit is None:
                raise ValueError(f"unit '{unit}' given to unitless property")
            if unit == prop.unit:
                return text
            return f"{_fmt(Class.get_units().convert(float(number), unit, prop.unit))} {prop.unit}"
        if _RANDOM.match(text):
            return text
        match = _FILTER.match(text)
        if match and match.group(1) in self.filters:
            return text
        match = _TRANSFORM.match(text)
        if match and (match.group(1) in self.schedules or "." in match.group(1)):
            return text
        raise ValueError(f"'{text}' is not a valid double")

    def _complex(self, prop:Property|None, value:Any) -> str:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            value = complex(value)
        if isinstance(value, complex):
            return f"{_fmt(value.real)}{_signed(value.imag)}j"
        if isinstance(value, (list, tuple)) and len(value) in (2, 3):
            unit = f" {value[2]}" if len(value) == 3 else ""
            value = f"{_fmt(value[0])}{_signed(value[1])}j{unit}"
        elif isinstance(value, dict):
            unit = f" {value['unit']}" if "unit" in value else ""
            for xs, ys, nt in (("real","imag","j"), ("mag","ang","d"), ("mag","arg","r")):
                if xs in value and ys in value:
                    value = f"{_fmt(value[xs])}{_signed(value[ys])}{nt}{unit}"
                    break
            else:
                raise ValueError(f"{value!r} is not a valid complex")
        text = str(value).strip()
        match = _COMPLEX.match(text)
        if not match:
            raise ValueError(f"'{text}' is not a valid complex")
        real, imag, notation, unit = match.groups()
        if unit is None or (prop is not None and unit == prop.unit):
            return text
        if prop is None or prop.unit is None:
            raise ValueError(f"unit '{unit}' given to unitless property")
        units = Class.get_units()
        imag = float(imag.replace(" ", "")) if imag else 0.0
        notation = notation or "j"
        if notation in "ij":
            result = units.convert(complex(float(real), imag), unit, prop.unit)
            return f"{_fmt(result.real)}{_signed(result.imag)}{notation} {prop.unit}"
        return f"{_fmt(units.convert(float(real), unit, prop.unit))}{_signed(imag)}{notation} {prop.unit}"

    @staticmethod
    def _set(prop:Property|None, text:str) -> str:
        if prop is None or not prop.keywords or text == "" or _INTEGER.match(text):
            return text
        if "|" in text:
            parts = [x for x in text.split("|") if x]
        elif prop.has_flag("CHARSET") and text not in prop.keywords:
            parts = list(text)
        else:
            parts = [text]
        for part in parts:
            if part not in prop.keywords:
                raise ValueError(f"'{part}' is not a keyword of {prop.name}")
        return text

    def check(self) -> list[str]:
        """Check the model

        Returns
        -------
        - `list[str]`: problems found: object references that are not found,
          parent loops, and `REQUIRED` properties that are not set (empty
          when none are found)
        """
        problems = []
        known = set(self.objects)
        for name, obj in self.objects.items():
            try:
                self.check_references(name, obj, known, {})
            except ModelError as err:
                problems.append(str(err))
            for prop in obj.oclass.properties(inherit=True):
                if prop.has_flag("REQUIRED") and prop.name not in obj:
                    problems.append(f"{name}.{prop.name}: required property is not set")
        return problems

    #
    # Files (read and written by converters.arras, decision 6.21)
    #
    def read(self, file:str) -> list[str]|None:
        """Read a file, or a URL of a GLM or JSON file, into the model

        The format comes from the extension (`converters.arras.read()`):
        `.glm` (`read_glm()`), `.json` (`read_json()`), `.raw` (PSS/E RAW,
        revisions 23 to 35), or `.py` (PYPOWER case). RAW and PY files are
        read as `module pypower` objects, which need the `arras-pypower`
        distribution.

        Returns
        -------
        - `list[str]|None`: notes on data that was not converted (RAW and PY
          files), else `None`

        Exceptions
        ----------
        - `ModelError`: the file type is not supported or the file is not
          valid (see `read_glm()` and `read_json()`)
        """
        return _converters().read(self, file)

    def write(self, file:str) -> str:
        """Write the model to a `.glm`, `.json`, or `.py` file

        The format comes from the extension (`converters.arras.write()`). A
        `.py` (PYPOWER case) file holds only the `module pypower` objects.

        Returns
        -------
        - `str`: the text written

        Exceptions
        ----------
        - `ModelError`: the file type is not supported or cannot be written
          (`.raw`)
        """
        return _converters().write(self, file)

    def read_glm(self, source:str) -> None:
        """Read GLM into the model (`converters.arras.glm.read()`)

        Arguments
        ---------
        - `source`: GLM file name, URL of a GLM file (`arras.urls.is_url()`),
          or GLM text (any other string that contains a newline or `{` is
          read as text)

        Exceptions
        ----------
        - `ModelError`: the file cannot be read, or the GLM is not valid or
          not supported (the message names the file and line)
        """
        _converters().glm.read(self, source)

    def write_glm(self, file:str|None=None) -> str:
        """Write the model as GLM (`converters.arras.glm.write()`)

        The GLM holds the clock, the `PUBLIC` globals that differ from their
        defaults (except `NOSAVE_GLOBALS`), modules and their globals,
        runtime classes and the extended properties of module classes,
        schedules, filters, and objects with their ids, in that order.

        Arguments
        ---------
        - `file`: file name (default: only return the text)

        Returns
        -------
        - `str`: the GLM text
        """
        return _converters().glm.write(self, file)

    def read_json(self, data:dict|str) -> None:
        """Read gridlabd JSON into the model (gridlabd `GldJsonWriter`
        format; `converters.arras.gldjson.read()`)

        Classes are registered with `load_classes()`. Globals that are not
        defined are created with the type given; a global value that cannot
        be converted is logged as a warning and skipped. Objects are added in
        id order and their values validated.

        Arguments
        ---------
        - `data`: JSON dict, JSON text, JSON file name, or URL of a JSON file

        Exceptions
        ----------
        - `ModelError`: the data is not gridlabd JSON, a class is not known,
          or an object, property, or value is not valid
        """
        _converters().gldjson.read(self, data)

    def to_json(self) -> dict:
        """The model as a dict in gridlabd's JSON format
        (`converters.arras.gldjson.to_json()`)

        Each object lists its id, class, the header properties that are set,
        the properties that are set, and then, as gridlabd does, the class
        default (else the type default) of every other `PUBLIC` property of
        its class and parents (own properties first), except properties with
        no default and `enduse` and `method` properties. When the
        `filesave_options` global has the `MINIMAL` bit (`FSO_MINIMAL`), the
        defaults are left out.
        """
        return _converters().gldjson.to_json(self)

    def write_json(self, file:str|None=None, indent:int|None=4) -> str:
        """Write the model as gridlabd JSON (`converters.arras.gldjson.write()`)

        Arguments
        ---------
        - `file`: file name (default: only return the text)
        - `indent`: JSON indentation

        Returns
        -------
        - `str`: the JSON text
        """
        return _converters().gldjson.write(self, file, indent)

    # The names converters.arras 26.0.0 calls; remove when it calls the
    # builder API (decision 6.21)
    _use_class = use_class
    _object = get_object
    _new_object = new_object
    _insert = insert_object
    _ids = object_ids
    _check_refs = check_references
    _ptype = property_type
    _get = get_value
    _validate = validate

    @property
    def _processes(self) -> list[subprocess.Popen]:
        return self.processes

def _converters():
    """@private The `converters.arras` package, imported when first used
    because it imports this module (decision 6.21)"""
    try:
        import converters.arras # pylint: disable=import-outside-toplevel
    except ModuleNotFoundError as err:
        if err.name not in ("converters", "converters.arras"):
            raise
        raise ModelError("reading and writing model files needs converters.arras "
            "(pip install git+https://github.com/arras-energy/converters)") from err
    return converters.arras

def _parents(oclass:Class) -> list[Class]:
    result = []
    while oclass.parent is not None:
        oclass = oclass.parent
        result.append(oclass)
    return result

def _default(prop:Property) -> str|None:
    """Value of a property that is not set: the class default, else the type
    default (gridlabd zeroes the memory of properties added by a GLM `class`
    block, which have no default)"""
    return prop.default if prop.default is not None else PROPERTY_TYPES[prop.ptype][1]

def _lacks(oclass:Class, key:str) -> bool:
    """@private Check whether a class and its parents lack a property"""
    return oclass.find_property(key) is None

def _event(key:str) -> bool:
    return key.startswith("on_") and key[3:] in EVENTS
