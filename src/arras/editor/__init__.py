# pylint: disable=line-too-long
# (the markdown tables in the docstring are kept one row per line)
"""Arras Energy model editor

Syntax
------

    arras [--edit] [PROJECT|-P|--project PROJECT] [-r|--root ROOT]
          [-p|--port PORT] [--host HOST] [--remote [MASK]] [--no-browser]
          [--no-input]
          [--docker [--image IMAGE] [--no-pull]] [--debug]

`arras` without `--run` (decision 2.1; `--edit` is optional) opens the
Arras Energy page in a browser: a local server
that manages *projects* (folders that collect the models, data, runs, and
outputs of one study) and edits the active model of a project in the
editors of its modules. A project that uses `module pypower;` edits its
model in the editor that the `arras-pypower` distribution provides (Arras
PyPower), whose tabs and solvers appear in the page. Module
editors open only in the page: `arras` does not open a file on its own
(`UIDESIGN.md`); `arras --run FILE|PROJECT` runs a simulation instead
(`arras.main`). `arras PROJECT` opens a project in the page.

Options
-------

  - `PROJECT`, `-P|--project PROJECT`: project to open (must exist), or
    the `http` or `https` URL of a project to download into the projects
    folder and open (`arras.editor.project.Workspace.download()`), or a
    project archive (a `.zip` file, such as one that *Archive* writes) to
    unpack into a new project of the projects folder and open
    (decision 16.38). That project is named for the file; when a project
    of that name exists, it is not replaced and the command fails. Any
    other existing file or a `.glm` or `.json` file name in place of `PROJECT`
    is refused; give `PROJECT` or `-P`, not both

  - `-r|--root ROOT`: projects folder (default `~/arras-projects`, or the
    `ARRAS_PROJECTS` environment variable); ignored when a running server
    is reused. The page can change it while it runs

  - `-p|--port PORT`: server port (default 8070)

  - `--host HOST`: interface to listen on (default `127.0.0.1`, or
    `0.0.0.0`, every interface, with `--remote`); a non-loopback value
    without `--remote` accepts connections from any address, as `--remote`
    alone does

  - `--remote [MASK]`: accept connections from browsers on other machines
    whose IP address is in `MASK` (decision 16.30), and from this machine
    always; `MASK` is a comma-separated list of IPv4 or IPv6 addresses
    (`10.0.0.5`), CIDR networks (`192.168.1.0/24`, `fd00::/8`), or IPv4
    networks with a netmask (`10.0.0.0/255.0.0.0`), and defaults to `any`
    (every address). Requests from other addresses get status 403. The
    session token is still required, and the server prints a second URL,
    with the machine's host name, for remote browsers. Refused with a
    loopback `--host`; ignored when a running server is reused. Remote
    access uses plain HTTP, so the token is visible on the network: use it
    on trusted networks only. The mask applies to the page server; module
    editor servers listen on the same interface, require their own token,
    and accept any address (`arras.editor.server`)

  - `--docker`: run the page server in a Docker container made from the
    latest Arras Energy image (`ghcr.io/arras-energy/arras:latest`, built
    from `main`), then open the page in a browser when the server answers
    (decision 16.31, `arras.editor.container`). Only Docker is needed on
    this machine. The projects folder (`--root`) is mounted in the
    container, which runs as this user on Linux and macOS; the page port
    and the 20 ports after it (for module editor servers) are published on
    `127.0.0.1`, or on every interface with `--remote`; the session token
    is made here and passed to the container in its environment. Ctrl-C
    stops the server and removes the container. A `--remote` mask and
    `--host` are refused with `--docker`

  - `--image IMAGE`: image to run with `--docker` (default: the
    `ARRAS_IMAGE` environment variable, else
    `ghcr.io/arras-energy/arras:latest`)

  - `--no-pull`: with `--docker`, run the image already on this machine
    instead of pulling the latest one first

  - `--no-browser`: do not open a browser

  - `--no-input`: take no commands in the terminal; a single Ctrl-C
    stops the server (see *Terminal commands*)

  - `--debug`: show debug messages and raise exceptions with a traceback

Terminal commands
-----------------

While the server runs in a terminal, the terminal takes commands
(decisions 16.34, 16.36, `arras.editor.console`):

  - `open`: open the page in a browser again
  - `close`: close the open pages (asks first when a module editor has
    unsaved changes); the server keeps running
  - `save`: every open page saves its project, as *Save* does
  - `save NAME`: the open page saves its project as project `NAME`, as
    *Save as* does, and opens it (one page must be open)
  - `quit`: stop the server (asks first when a module editor has unsaved
    changes); `quit --force` stops it without asking, `quit --save` saves
    every open project first
  - `shell`: open an interactive shell in the server's environment, in
    the projects folder; exiting it returns to the commands, and the
    shell gets every line typed and Ctrl-C meanwhile
  - `shell ARGS ...`: run the rest of the line as a shell command line in
    the server's environment, in the projects folder
  - `help`: list the commands

Ctrl-C must be pressed twice to stop the server without saving. With
`--no-input`, or when standard input or output is not a terminal (a
service or a container), the terminal takes no commands and a single
Ctrl-C stops the server.

Page layout
-----------

The page follows `UIDESIGN.md` (decisions 16.14 to 16.22):

  - The top bar holds, from the left: the Arras Energy brand, the project
    name (typing a new name renames the project) with a red dot after it
    while a module editor has unsaved changes, the projects folder
    dropdown (the folders used recently and a folder chooser), *Undo* and
    *Redo* (sent to the active module editor), the active module dropdown
    (the project's modules, and *Install module…* at its bottom), the
    *Run ▾* dropdown, and *Exit* at the right edge.

  - *Run ▾* (decision 16.35) holds the solvers that the active module
    editor exports, each a submenu named for the solver without a
    leading "Run " (Arras PyPower's *Run PF* and *Run OPF* are *PF ▸* and
    *OPF ▸*), or an item when the solver has no items; then the *QSTS ▸*
    submenu with *Timeseries*, which runs the time series of the project's
    active model from `starttime` to `stoptime` with dynamic time steps,
    and *Realtime*, which runs it from now with 1 s time steps locked to
    the wall clock (`run_realtime`), until `stoptime` or *Stop*. A QSTS
    run is a separate process of the page server (`POST
    /api/projects/<name>/qsts`); an active model that is not a `.glm` or
    `.json` file (e.g. a PYPOWER `.py` case) is converted to
    `runs/STEM.glm`, again whenever the model is newer, and that file is run
    (the *Settings* globals of such a model are those of that file; applied
    values are kept in the project record's `globals` and set again by
    every new conversion); the time series of a PYPOWER `.py` case (Arras
    PyPower's multistep input) are played into the run by players written
    to `runs/STEM_players/` when it starts; the top bar shows its clock and
    progress, *Results* its state and output lines, *Issues* its error
    and warning lines, and the model is written to
    `runs/MODEL_MODE.json` when it ends. The page asks to save unsaved
    module editor changes first, because the run reads the saved model.

  - The tab bar holds *Project*, then the tabs that the active module
    editor exports, then *Results*, *Issues*, *Agent*, and *Settings*.

  - The *Project* tab holds *New*, *Download…* (a project from a URL:
    an archive, a GitHub repository or folder, or a model; 16.27), *Open*
    (another project of the projects folder, or *Archive…*, a project
    extracted from an uploaded zip archive; 16.33),
    *Save* (every open module editor saves its model), *Save as* (the
    project is copied under a new name), and *Archive* (the browser
    downloads a zip archive of the project; 16.33), the project
    description, its
    files by folder with the active model (*Upload…* and *Import URL…*
    add files, 16.28), and the module manager (add and remove the
    project's modules; a module can be installed from a URL, 16.28).

  - *Results* and *Issues* show what the active module editor sends after
    it loads, saves, or solves the model; *Agent* shows the module
    editor's agent page, when it has one; *Settings* shows the module
    editor's own settings above the standard ones: the globals in the
    active model, one tab for `arras` (the globals of no module, e.g.
    `starttime` and `stoptime`) and one for each module of the project,
    the display precision of every unit that the module's classes use,
    data import, and agents.

  - *Exit* and closing the window do the same: *Exit* asks first ("Exit
    without saving changes?" when a module editor has unsaved changes),
    closing the window makes the browser ask to leave; then the server
    stops (`POST /api/exit`, `POST /api/exit/beacon`) and the window
    closes.

  - The page URL that `arras --edit` prints and opens carries the server's
    session token (`?token=...`), which every request must carry
    (`arras.editor.server`).

Description
-----------

The page (`arras --edit`) is expected to satisfy, given a projects folder:

  1. Every folder holding an `arras-project.json` record is listed as a
     project; other folders are ignored and never changed
     (`arras.editor.project`).

  2. Files are read and written only inside the standard project
     subfolders (`models`, `data`, `runs`, `outputs`); names that would
     leave them are refused.

  3. The modules of a project are those its record lists (`modules`) and
     those its active model uses (`model_modules()`). A module that no
     installed distribution provides is listed as missing, and the page
     offers to install its distribution
     (`arras.model.Model.module_installer`, `arras` decision 6.17).

  4. Choosing the active module starts one editor server for the active
     model and that module (or reuses the one running) on a free loopback
     port, and shows its page inside the Arras Energy page
     (`arras.editor.servers`); the module editor saves its edits to the
     model file. A module whose installed distribution provides no editor
     gets the default editor (`DefaultEditor`, decision 16.37). Models
     whose modules provide no editor open in the text editor, in a new
     browser tab.

  5. Removing a module from a project deletes, after the user confirms
     the list, the objects of its classes in every model of the project
     and the objects that depend on them (children and objects that refer
     to them), and drops its `module` statement (`remove_module()`).

  6. Stopping the server stops every editor server it started.

  7. `arras --edit` starts a server only if no Arras Energy server answers
     on the port; otherwise it opens the page on the running server,
     whatever its projects folder.

Default editor
--------------

A module whose installed distribution provides no `arras.editors` entry
point is edited in the default editor (`DefaultEditor`, which runs
`arras.editor.default`; decision 16.37, `UIDESIGN.md` item 19). It
exports one tab, named for the module. Its top row has a *Class*
dropdown, which chooses the class whose objects are listed, a *select
all* check box, *New*, *Delete* (the checked
objects), *Import* (CSV or JSON), *Export* (CSV of the checked objects, or
of all when none is checked), *Check* (the checked objects, or all), and
*Properties ▾*, which chooses the header and class properties shown (by
default `name` and the input properties: those that can be changed and are
not outputs). Each row holds an object's values in edit boxes chosen by
property type, header properties first, then class properties by name. An
edited row shows ✓, which checks and saves every value of the row (invalid
values get a light red background, values that cannot be checked until
the model runs a light yellow one; all are saved), and ×, which cancels
the edits. The model is written to its file when the page saves. The
default editor edits `.glm` and `.json` models; for an active model of
another format (e.g. a PYPOWER `.py` case) the page offers to convert it
to `models/STEM.glm`, which becomes the active model.

Module editor API
-----------------

A module distribution provides an editor for its module with an
`arras.editors` entry point named for the module, whose value is an
`Editor` (an instance, a subclass, or a function that returns one):

    [project.entry-points."arras.editors"]
    pypower = "pypower.editor:EDITOR"

The editor is a separate process: a local web server for one model file,
started with the command `Editor.command()` returns. It must

  1. listen on the host and port it is given, and serve its page at
     `Editor.url()`;

  2. refuse requests that do not carry the token it is given (the page URL
     carries it), so that other local users and web pages cannot use it;

  3. read the file at start (or start a new model when the file is
     missing), and write edits only to that file;

  4. not open a browser, and stop when it receives `SIGTERM`.

An editor that sets `Editor.embeds` serves a page that runs inside the
Arras Energy page, in a frame opened at `Editor.embed_url()`, and talks
to it with the page protocol below. Other editors' pages are shown in the
frame as they are, with one tab named for the editor.

Page protocol
-------------

The Arras Energy page and the module editor's page exchange
`window.postMessage()` messages, each an object with `arras` set to
`PROTOCOL` (1) and a `type`. The frame URL's `embed` parameter is the
origin of the Arras Energy page: the module page sends only to it and
accepts messages only from its parent window at that origin; the Arras
Energy page accepts messages only from the frame of the editor at the
editor's origin.

Module page to Arras Energy page:

| `type` | Fields | Meaning |
| ------ | ------ | ------- |
| `ui` | `tabs`, `solvers`, `units`, `settings`, `agent`, `agents` | what the module exports: `tabs` `[{id, title, tooltip?, count?}]` shown between *Project* and *Results*; `solvers` `[{id, title, tooltip?, disabled?, busy?, items?: [{id, title, group?, tooltip?, disabled?}]}]` shown under *Run ▾* (a solver with `items` is a submenu; a leading "Run " of its `title` is dropped); `units` `[{key, label, default}]` the display precision keys it uses; `settings` (bool) it has its own settings section; `agent` (bool) it has an agent page; `agents` the agent back ends it offers |
| `state` | `name`, `path`, `dirty`, `can_undo`, `can_redo` | the model's state, for the top bar |
| `results` | `results` | the *Results* page (`null`: no results): `{title, status, status_text, cards: [{label, value, status?}], actions: [{id, title, tooltip?}], steps?: {labels, current}, tables: [{title, columns, rows, wide?}], plots?: [{title, table?, x: {title, values, date?}, series: [{name, values, axis?, dash?}], axes, current?, filename?}], notes: [{title, items}], log}`. A plot draws each series over `x.values` (times when `date`) against y axis `axis` (1, the default, to 3; `axes` are their titles; `dash` `dot` or `dash`), marks `current` (an index of `x.values`), and saves as `filename`.png; a plot with `table` is the *Plot* view of the table of that title; a click on a point sends `step` when `x.values` are the steps |
| `issues` | `issues` | the *Issues* page: `[{level, where, message, goto?, detail?: {explain, constraints: [{element, constraint, value, goto?}]}}]` |
| `height` | `page`, `height` | the height in pixels of the module's section of the *Settings* page |
| `tab` | `page` | the module page showed one of its tabs by itself (e.g. after `goto`); the Arras Energy page selects it |
| `reply` | `id`, `ok`, `error?`, `notes?`, `confirm?`, `retry?` | the answer to a command that carried an `id` (`save`); with `confirm`, the save needs the user's confirmation, and `save` is sent again with `retry` when the user confirms |

Arras Energy page to module page:

| `type` | Fields | Meaning |
| ------ | ------ | ------- |
| `show` | `page` | show a tab exported in `ui`, `settings` (the module's settings section only), or `agent` |
| `undo`, `redo` | | undo or redo the last edit |
| `save` | `id`, `retry?` | save the model to its file (`retry`: the fields a `reply` with `confirm` asked to send again); answered with `reply` |
| `solve` | `solver`, `item` | run a solver exported in `ui` (`item`: the dropdown item, or `null`) |
| `settings` | `precision`, `dropna`, `agent` | the standard settings: decimal places by unit key (`null`: full precision), what imports do with missing values, and the agent back end and API key source (`{agent, keySource, key, keyFile}`) |
| `action` | `id` | a *Results* action button was clicked |
| `step` | `step` | a step of a multistep result was chosen on *Results* |
| `goto` | `goto` | an issue or constraint with a `goto` value was clicked |

The module page sends `ui`, `state`, `results`, and `issues` when it has
loaded and again whenever they change, and stays usable on its own
(keyboard shortcuts, its own pop-up messages). It should also ask before
it unloads (`beforeunload`) unless it is exiting: browsers let a document
ask only after the user interacted with it, and some count only the
document clicked, often the module page, so closing the window then asks
through it (decision 16.22).

A module editor edits the objects of some classes of its module, not the
whole model. When it saves a model file that holds other objects (of its
module's other classes or of other modules), it keeps them by default: it
lists the classes it writes in `Editor.owns` and calls `save_model()` with
the GLM text of its own objects. `save_model()` reads the original model
with `arras.model.Model`, so that every module writes its own objects
through its classes, replaces the objects of the owned classes with those
of the text, keeps the references other objects make to them by name, and
writes the file with `Model.write()`.

Importing the entry point's module must be fast and must not import the
editor's server: `editors()` loads every editor entry point to list the
editors. An editor that cannot read every file of a format it lists
implements `opens()`; an editor that can create new models implements
`templates()` and `new_model()`.

| Name | Does |
| ---- | ---- |
| `Editor` | base class of module editors |
| `DefaultEditor` | the editor of a module that has none (`arras.editor.default`, 16.37) |
| `ENTRY_POINTS` | the entry point group, `arras.editors` |
| `editors()` | the editors of the installed distributions (and default editors), by module |
| `get_editor(module)` | the editor of one module (or its default editor), or `None` |
| `installed_modules()` | the modules that installed distributions provide |
| `model_modules(path)` | the modules a model file uses |
| `editors_for(path)` | the editors that can open a model file |
| `save_model(path, text, owns)` | write a model, keeping the objects of other modules (16.13) |
| `module_info(path, module)` | the globals of a module in a model, and the units its classes use (16.18) |
| `set_globals(path, module, values)` | change module globals in a model file (16.18) |
| `remove_module(path, module, confirm)` | list, or delete, the objects that need a module in a model file (16.17) |
| `PROTOCOL` | version of the page protocol |
| `EditorError` | the exception of this package |

Examples
--------

The modules a GLM model uses:

    >>> import os, tempfile
    >>> from arras.editor import model_modules
    >>> path = os.path.join(tempfile.mkdtemp(), "case.glm")
    >>> with open(path, "w") as fh:
    ...     _ = fh.write("module pypower { version 2; }\\n// module tape;\\nobject powerflow.node { }\\n")
    >>> model_modules(path)
    ['pypower', 'powerflow']

A module editor:

    >>> import sys
    >>> from arras.editor import Editor
    >>> class TapeEditor(Editor):
    ...     module = "tape"
    ...     title = "Tape editor"
    ...     def command(self, path, host, port, token):
    ...         return [sys.executable, "-m", "tape.editor", path, "--host", host,
    ...             "--port", str(port), f"--token={token}"]   # one argument (see Editor.command())
    >>> TapeEditor().url("localhost", 8050, "abc")
    'http://localhost:8050/?token=abc'
    >>> TapeEditor().embed_url("localhost", 8050, "abc", "http://localhost:8070")
    'http://localhost:8050/?token=abc&embed=http%3A%2F%2Flocalhost%3A8070'
    >>> TapeEditor().to_dict()
    {'module': 'tape', 'title': 'Tape editor', 'formats': ['glm'], 'templates': [], 'embeds': False}

What is not promised
--------------------

  - One user on the local machine: there is no authentication beyond the
    loopback check and the editor tokens, and no locking; two browser tabs
    editing the same project see each other's changes only on refresh.

  - Changing a module global on the *Settings* page and removing a module
    rewrite the model files with `arras.model`, as `save_model()` does
    (comments, macros, and `#include` structure are not kept), and
    restart the module editors of the project, which then read the files
    again; the page asks to save unsaved edits first.

  - The standard settings (display precision, data import, agents) are
    kept in the browser's storage, not in the project.

  - Deleting files and projects is permanent (no trash folder).

  - The data, run, and output tools are placeholders: their pages list the
    planned features and the files in their project folder.

  - `model_modules()` reads the `module` statements and `object MODULE.CLASS`
    names of the file itself; modules that only `#include` files load are
    not found.

  - `save_model()` rewrites the file as `arras.model` writes it: comments,
    macros, `#include` files, and the layout are not kept (the included
    objects are written into the file), and the modules' globals are
    written with their values. Editors should ask before saving over a
    file with macros.

  - The text editor's check reads the model with `arras.model.Model` in a
    separate process, which runs the model's macros (`#exec`, `#system`,
    `#include (COMMAND)`, ...) as `arras` does; check only models you
    trust.

  - A module editor runs as its own process and may open and save any file
    it is asked to; the page passes it only files of a project.

  - `arras --edit` no longer opens a model file on its own (`arras --edit
    FILE` was removed, 16.1): models are edited in a project.

  - `arras --docker` (16.31) runs the image that the registry holds, which
    may be older or newer than the installed `arras`; the module
    distributions the image does not hold (all but `arras-pypower` by
    default) are installed in the container when a model loads them, which
    needs the network, and are lost when the container stops. The folder
    chooser of the page shows the container's folders, of which only the
    projects folder is on this machine.

Differences from gridlabd
-------------------------

None: gridlabd has no model editor.

References
----------

  - The front tool of eudoxys/pptools (`pptools serve`), on which this
    package is modeled: https://github.com/eudoxys/pptools
"""

import os
import re
import sys
import json
import logging
import subprocess
import urllib.parse
import importlib.metadata
from typing import Any, Iterable

from arras.exceptions import ArrasException

_logger = logging.getLogger(__file__)

ENTRY_POINTS = "arras.editors"
"""Entry point group of module editors; each entry point is named for its module"""

PROTOCOL = 1
"""Version of the page protocol between the Arras Energy page and the
module editors' pages (the `arras` field of every message)"""

class EditorError(ArrasException):
    """Model editor error"""

class Editor:
    """Base class of module editors

    A module distribution subclasses `Editor`, sets `module`, `title`,
    and `formats`, implements `command()`, and registers the class (or an
    instance) as the `arras.editors` entry point named for the module.
    """

    module:str = ""
    """Name of the gridlabd module the editor edits (`module NAME;`)"""

    title:str = ""
    """Name of the editor shown on the page (e.g. `Arras PyPower`)"""

    formats:tuple[str, ...] = ("glm",)
    """File extensions the editor opens, without the dot and in lower case.
    `glm` and `json` models open in the editors of the modules they use;
    other formats (e.g. a PYPOWER `py` case) open in every editor that
    lists them."""

    owns:tuple[str, ...] = ()
    """Classes whose objects the editor writes, as `MODULE.CLASS`, or `CLASS`
    for the runtime classes its GLM declares; `save_model()` replaces the
    objects of these classes and keeps the others"""

    new_formats:tuple[str, ...] = ()
    """File extensions `new_model()` creates (none by default)"""

    embeds:bool = False
    """Whether the editor's page runs inside the Arras Energy page and
    exports its tabs, solvers, results, and issues with the page protocol
    (16.16); other editors' pages are shown as they are"""

    default:bool = False
    """Whether the editor is the default editor of a module that has no
    editor of its own (`DefaultEditor`)"""

    def command(self, path:str, host:str, port:int, token:str) -> list[str]:
        """Command line that starts the editor server for one file

        Arguments
        ---------
        - `path`: absolute path of the model file (may not exist yet)
        - `host`: interface to listen on
        - `port`: port to listen on
        - `token`: token that every request must carry; made by
          `secrets.token_urlsafe()`, so it may start with `-` (about once in
          64): pass it as one argument (`f"--token={token}"`), because a
          parser such as `argparse` reads `"--token", "-abc"` as an option
          that has no value

        Returns
        -------
        - `list[str]`: program and arguments (e.g. `[sys.executable, "-m", ...]`)
        """
        raise NotImplementedError(f"{type(self).__name__}.command()")

    def opens(self, path:str) -> bool: # pylint: disable=unused-argument
        """Whether the editor opens the file at `path`, after the module and
        format rules of `editors_for()` chose it (default `True`); an editor
        overrides it to refuse files of a listed format that it cannot read"""
        return True

    def url(self, host:str, port:int, token:str) -> str:
        """URL of the editor page (default `http://HOST:PORT/?token=TOKEN`)"""
        return f"http://{host}:{port}/?token={token}"

    def embed_url(self, host:str, port:int, token:str, parent:str) -> str:
        """URL of the editor page inside the Arras Energy page: `url()` with
        the `embed` parameter set to `parent`, the origin of the Arras
        Energy page (e.g. `http://localhost:8070`)"""
        url = self.url(host, port, token)
        return url + ("&" if "?" in url else "?") + "embed=" + urllib.parse.quote(parent, safe="")

    def templates(self) -> list[str]:
        """Names of the models `new_model()` can start from (none by default)"""
        return []

    def new_model(self, path:str, template:str|None=None) -> None:
        """Write a new model file at `path`, empty or from `template`

        Exceptions
        ----------
        - `EditorError`: the editor does not create models, the format or
          template is not known, or the file cannot be written
        """
        raise EditorError(f"{self.title or self.module} does not create models")

    def to_dict(self) -> dict[str, Any]:
        """The editor as the page lists it: `module`, `title`, `formats`, `templates`,
        `embeds` (and `new_formats` when the editor creates models)"""
        result = {"module": self.module, "title": self.title or self.module,
            "formats": list(self.formats), "templates": self.templates(), "embeds": bool(self.embeds)}
        if self.new_formats:
            result["new_formats"] = list(self.new_formats)
        if self.default:
            result["default"] = True
        return result

class DefaultEditor(Editor):
    """The editor of a module whose distribution provides none (decision 16.37)

    The page server runs `arras.editor.default` for it: one tab named for
    the module, a *Class* dropdown, and one row of edit boxes for each
    object of the class chosen (`UIDESIGN.md` item 19). `editors()` adds one for every
    installed module (an `arras.modules` entry point) that has no
    `arras.editors` entry point.

    Arguments
    ---------
    - `module`: module name
    """

    formats = ("glm", "json")
    embeds = True
    default = True
    """Whether the editor is the default editor (`False` for module editors)"""

    def __init__(self, module:str):
        self.module = module
        self.title = f"{module} (default editor)"

    def command(self, path:str, host:str, port:int, token:str) -> list[str]:
        return [sys.executable, "-m", "arras.editor.default", self.module, path,
            "--host", host, "--port", str(port), f"--token={token}"]

    def opens(self, path:str) -> bool:
        """A `glm` file, or a gridlabd `json` file (one with a `modules` section)"""
        if os.path.splitext(path)[1].lower() != ".json":
            return True
        try:
            return bool(model_modules(path))
        except EditorError:
            return False

def _load(entry:importlib.metadata.EntryPoint) -> Editor:
    try:
        value = entry.load()
        if isinstance(value, type) and issubclass(value, Editor):
            value = value()
        elif callable(value) and not isinstance(value, Editor):
            value = value()
    except Exception as err: # pylint: disable=broad-exception-caught
        raise EditorError(f"editor '{entry.name}' entry point '{entry.value}' cannot be loaded: {type(err).__name__}: {err}") from err
    if not isinstance(value, Editor):
        raise EditorError(f"editor '{entry.name}' entry point '{entry.value}' is not an arras.editor.Editor")
    if value.module != entry.name:
        raise EditorError(f"editor '{entry.name}' entry point '{entry.value}' edits module '{value.module}'")
    return value

def installed_modules() -> list[str]:
    """The names of the modules that installed distributions provide
    (`arras.modules` entry points), sorted"""
    from arras.model import MODULE_ENTRY_POINTS # pylint: disable=import-outside-toplevel
    return sorted({entry.name for entry in importlib.metadata.entry_points(group=MODULE_ENTRY_POINTS)})

def get_editor(module:str, default:bool=True) -> Editor|None:
    """The editor that an installed distribution provides for `module`, else
    its `DefaultEditor` when an installed distribution provides the module
    and `default` is true, else `None`

    Exceptions
    ----------
    - `EditorError`: the entry point cannot be loaded, is not an `Editor`,
      or edits another module
    """
    for entry in importlib.metadata.entry_points(group=ENTRY_POINTS, name=module):
        return _load(entry)
    return DefaultEditor(module) if default and module in installed_modules() else None

def editors(default:bool=True) -> dict[str, Editor]:
    """The editors of the installed distributions, by module name

    With `default`, every installed module (an `arras.modules` entry point)
    whose distribution provides no editor gets a `DefaultEditor`.
    Entry points that cannot be loaded are left out with a warning (their
    module gets no default editor).
    """
    result = {}
    failed = set()
    for entry in importlib.metadata.entry_points(group=ENTRY_POINTS):
        try:
            result.setdefault(entry.name, _load(entry))
        except EditorError as err:
            failed.add(entry.name)
            _logger.warning("%s", err)
    if default:
        for module in installed_modules():
            if module not in result and module not in failed:
                result[module] = DefaultEditor(module)
    return dict(sorted(result.items()))

_MODULE = re.compile(r'(?:^|(?<=[;{}]))\s*module\s+([A-Za-z_]\w*)\s*(?:@\s*"[^"\n]*"\s*)?[;{]', re.MULTILINE)
_OBJECT = re.compile(r"(?:^|(?<=[;{}]))\s*object\s+([A-Za-z_]\w*)\.[A-Za-z_]\w*", re.MULTILINE)
_COMMENT = re.compile(r'("(?:\\.|[^"\\])*")|//[^\n]*')

def model_modules(path:str, text:str|None=None) -> list[str]:
    """The modules a model file uses, in the order the file names them

    A GLM file uses the modules of its `module NAME` statements and of its
    `object NAME.CLASS` blocks (comments are ignored); a gridlabd JSON file
    those of its `modules` section. Other files use none.

    Arguments
    ---------
    - `path`: model file
    - `text`: file contents (read from `path` if `None`)

    Exceptions
    ----------
    - `EditorError`: the file cannot be read
    """
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".glm", ".json"):
        return []
    if text is None:
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError as err:
            raise EditorError(f"cannot read '{path}': {err}") from err
    if ext == ".json":
        try:
            data = json.loads(text)
        except ValueError:
            return []
        modules = data.get("modules") if isinstance(data, dict) else None
        return [str(x) for x in modules] if isinstance(modules, (dict, list)) else []
    text = _COMMENT.sub(lambda m: m.group(1) or "", text)
    found = sorted([(m.start(), m.group(1)) for m in _MODULE.finditer(text)]
        + [(m.start(), m.group(1)) for m in _OBJECT.finditer(text)])
    return list(dict.fromkeys(name for _, name in found))

def editors_for(path:str, modules:list[str]|None=None, available:dict[str, Editor]|None=None) -> list[Editor]:
    """The module editors that can open a model file

    A `glm` file, or a gridlabd `json` file (one with a `modules` section),
    opens in the editors of the modules it uses (`model_modules()`) that
    list its format; another file, including a `json` file without a
    `modules` section (e.g. a PYPOWER case), opens in every editor that
    lists its format. Editors whose `Editor.opens()` refuses the file are
    left out.

    Arguments
    ---------
    - `path`: model file
    - `modules`: the modules the file uses (default `model_modules(path)`)
    - `available`: the editors to choose from (default `editors()`)
    """
    available = editors() if available is None else available
    ext = os.path.splitext(path)[1][1:].lower()
    if ext in ("glm", "json"):
        modules = model_modules(path) if modules is None else modules
    if ext == "glm" or (ext == "json" and modules):
        chosen = [available[x] for x in modules if x in available and ext in available[x].formats]
    else:
        chosen = [x for x in available.values() if ext in x.formats]
    return [x for x in chosen if x.opens(path)]

SAVE_TIMEOUT = 300
"""Seconds `save_model()` may take"""

def save_model(path:str, text:str, owns:Iterable[str], source:str|None=None) -> list[str]:
    """Write a model file, replacing the objects of some classes and keeping the rest

    The original model (`source`) is read with `arras.model.Model`, which
    loads every module it uses through the module's API (6.15); the
    objects of the classes in `owns` are deleted, `text` (GLM written by a
    module editor) is read into the model, the references that other
    objects made to deleted objects are restored when an object of the same
    name is in `text`, and the model is written to `path` with
    `Model.write()` (`.glm` or `.json`). Without a source model, `text` is
    written as it is. The work runs in a separate process
    (`python -m arras.editor._save`), as the text editor's check does
    (16.10), so the model's classes stay out of the editor's process.

    Arguments
    ---------
    - `path`: file to write (`.glm` or `.json`)
    - `text`: GLM text of the objects the editor writes (with its `module`
      statement and runtime classes)
    - `owns`: the classes whose objects `text` replaces (`Editor.owns`)
    - `source`: model whose other objects are kept (default: `path`, if it
      exists and is a `.glm` or `.json` file)

    Returns
    -------
    - `list[str]`: notes on what could not be kept (e.g. a reference to an
      object that `text` no longer has)

    Exceptions
    ----------
    - `EditorError`: the source model cannot be read, `text` cannot be
      read into it, or the file cannot be written
    """
    if source is None and os.path.exists(path):
        source = path
    if source is None or os.path.splitext(source)[1].lower() not in (".glm", ".json"):
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        except OSError as err:
            raise EditorError(f"cannot write '{path}': {err}") from err
        return []
    request = {"path": os.path.abspath(path), "text": text, "owns": list(owns),
        "source": os.path.abspath(source)}
    answer = _helper("arras.editor._save", request, os.path.dirname(os.path.abspath(source)),
        SAVE_TIMEOUT, f"saving '{path}'")
    return answer["notes"]

def _helper(module:str, request:dict, cwd:str, timeout:float, what:str) -> dict:
    """Run `python -m MODULE` with `request` as JSON on stdin and return the
    JSON object of its last output line; module installs are turned off in
    it when they are off here"""
    from arras.model import Model # pylint: disable=import-outside-toplevel
    env = dict(os.environ)
    if Model.module_installer is None: # installs turned off here: also in the helper
        env["ARRAS_MODULE_INSTALL"] = "0"
    try:
        result = subprocess.run([sys.executable, "-m", module], input=json.dumps(request),
            cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as err:
        raise EditorError(f"{what} did not finish in {timeout} s") from err
    try:
        answer = json.loads(result.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError) as err:
        lines = result.stderr.strip().splitlines()
        raise EditorError(f"{what} failed: {lines[-1] if lines else result.returncode}") from err
    if answer.get("error"):
        raise EditorError(answer["error"])
    return answer

def module_info(path:str|None, module:str) -> dict[str, Any]:
    """The globals of `module` in a model, and the units its classes use

    The model is read with `arras.model.Model` in a separate process
    (`python -m arras.editor._modules`), as `save_model()` does; without a
    model (or a missing file) the module is loaded into an empty model, so
    its globals have their defaults.

    Arguments
    ---------
    - `path`: `.glm` or `.json` model file, or `None`
    - `module`: module name, or `arras` for the globals that belong to no
      module (`clock`, `starttime`, `stoptime`, ...), which every model has

    Returns
    -------
    - `dict`: `globals`, a list of `{name, type, unit, value, keywords,
      description, access}` (`name` without the `MODULE::` prefix), in the
      module's order; `units`, the sorted units of the properties of the
      module's classes; `classes`, the module's class names; `warning`,
      set when `arras.model` cannot read the model: the globals then have
      their defaults (`set_globals()` would fail on the same model)

    Exceptions
    ----------
    - `EditorError`: the model or the module cannot be read
    """
    exists = path is not None and os.path.isfile(path)
    request = {"action": "info", "path": os.path.abspath(path) if exists else None, "module": module}
    return _helper("arras.editor._modules", request, os.path.dirname(os.path.abspath(path)) if exists else os.getcwd(),
        SAVE_TIMEOUT, f"reading module '{module}'")

def set_globals(path:str, module:str, values:dict[str, Any]) -> None:
    """Change globals of `module` in a model file

    The model is read with `arras.model.Model`, the globals `MODULE::NAME`
    are set (each value as GLM text), and the file is written with
    `Model.write()`, in a separate process; the file is rewritten as
    `save_model()` writes it (16.13).

    Arguments
    ---------
    - `path`: `.glm` or `.json` model file
    - `module`: module name, or `arras` for the globals that belong to no module
    - `values`: global names (without the prefix) and values

    Exceptions
    ----------
    - `EditorError`: the model cannot be read or written, or a global is
      not one of the module's or its value is refused
    """
    request = {"action": "globals", "path": os.path.abspath(path), "module": module,
        "values": {str(k): str(v) for k, v in values.items()}}
    _helper("arras.editor._modules", request, os.path.dirname(os.path.abspath(path)),
        SAVE_TIMEOUT, f"setting the globals of '{path}'")

def remove_module(path:str, module:str, confirm:bool=False) -> dict[str, Any]:
    """List, or delete, the objects of a model file that need `module`

    The objects that need the module are those of its classes, their
    children (and theirs), and the objects that refer to any of them by
    an `object` property, repeated until no more are found. With
    `confirm`, they are deleted, the module and its classes and globals
    are dropped, and the file is written with `Model.write()` (rewritten
    as `save_model()` writes it); a file without such objects that loads
    the module is rewritten too, without its `module` statement. The work
    runs in a separate process.

    Arguments
    ---------
    - `path`: `.glm` or `.json` model file
    - `module`: module name
    - `confirm`: delete them (else only list them)

    Returns
    -------
    - `dict`: `objects`, the names of the objects, `uses`, whether the
      model loads the module, and `removed`, whether the file was written

    Exceptions
    ----------
    - `EditorError`: the model cannot be read or written
    """
    request = {"action": "remove", "path": os.path.abspath(path), "module": module, "confirm": bool(confirm)}
    return _helper("arras.editor._modules", request, os.path.dirname(os.path.abspath(path)),
        SAVE_TIMEOUT, f"removing module '{module}' from '{path}'")

__all__ = ["Editor", "DefaultEditor", "EditorError", "ENTRY_POINTS", "PROTOCOL", "editors", "get_editor", "installed_modules",
    "model_modules", "editors_for", "save_model", "module_info", "set_globals", "remove_module",
    "cli", "project", "servers", "server", "default"]
