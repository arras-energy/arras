# pylint: disable=line-too-long
# (the markdown tables in the docstring are kept one row per line)
"""Arras Energy model editor

Syntax
------

    arras --edit [FILE] [-P|--project PROJECT] [-r|--root ROOT] [-p|--port PORT]
                 [--host HOST] [--editor MODULE] [--no-browser] [--debug]

`arras --edit` opens the Arras Energy page in a browser: a local server
that manages *projects* (folders that collect the models, data, runs, and
outputs of one study) and opens a model editor on each model file. The
editor of a model comes from the gridlabd modules the model uses: a model
that loads `module pypower;` opens in the editor that the `arras-pypower`
distribution provides (Arras PyPower). Models whose modules provide no
editor open in a text editor that checks the model with `arras.model`.

`arras --edit FILE` runs the module editor of one file directly, without
the projects page.

Options
-------

  - `FILE`: model file to open in its module editor (a missing file is
    created by the editor when it saves; its folder must exist). When no
    editor opens it because the distributions of its modules have none,
    the error names them and gives the command that upgrades them

  - `-P|--project PROJECT`: project to open on the projects page (must exist)

  - `-r|--root ROOT`: projects folder (default `~/arras-projects`, or the
    `ARRAS_PROJECTS` environment variable); ignored when a running server
    is reused

  - `-p|--port PORT`: server port (default 8070; for `FILE`, the module
    editor's port, default 8050)

  - `--host HOST`: interface to listen on (default `127.0.0.1`); any other
    value allows remote access, which has no authentication

  - `--editor MODULE`: with `FILE`, the module whose editor opens the file
    when more than one could

  - `--no-browser`: do not open a browser

  - `--debug`: show debug messages and raise exceptions with a traceback

Description
-----------

The page (`arras --edit`) is expected to satisfy, given a projects folder:

  1. Every folder holding an `arras-project.json` record is listed as a
     project; other folders are ignored and never changed
     (`arras.editor.project`).

  2. Files are read and written only inside the standard project
     subfolders (`models`, `data`, `runs`, `outputs`); names that would
     leave them are refused.

  3. The editors offered for a model file are those of the modules it
     uses (`model_modules()`, `editors_for()`), followed by the text
     editor. A module that no installed distribution provides is listed
     as missing, and the page offers to install its distribution
     (`arras.model.Model.module_installer`, `arras` decision 6.17).

  4. Opening a model in a module editor starts one editor server for that
     file and module (or reuses the one running) on a free loopback port
     and opens it in a new browser tab (`arras.editor.servers`); the
     module editor saves its edits to the model file.

  5. Stopping the server stops every editor server it started.

  6. `arras --edit` starts a server only if no Arras Energy server answers
     on the port; otherwise it opens the page on the running server,
     whatever its projects folder.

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
| `ENTRY_POINTS` | the entry point group, `arras.editors` |
| `editors()` | the editors of the installed distributions, by module |
| `get_editor(module)` | the editor of one module, or `None` |
| `model_modules(path)` | the modules a model file uses |
| `editors_for(path)` | the editors that can open a model file |
| `save_model(path, text, owns)` | write a model, keeping the objects of other modules (16.13) |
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
    ...             "--port", str(port), "--token", token]
    >>> TapeEditor().url("localhost", 8050, "abc")
    'http://localhost:8050/?token=abc'
    >>> TapeEditor().to_dict()
    {'module': 'tape', 'title': 'Tape editor', 'formats': ['glm'], 'templates': []}

What is not promised
--------------------

  - One user on the local machine: there is no authentication beyond the
    loopback check and the editor tokens, and no locking; two browser tabs
    editing the same project see each other's changes only on refresh.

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
    it is asked to; the projects page passes it only files of a project.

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
import json
import logging
import importlib.metadata
from typing import Any, Iterable

from arras.exceptions import ArrasException

_logger = logging.getLogger(__file__)

ENTRY_POINTS = "arras.editors"
"""Entry point group of module editors; each entry point is named for its module"""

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

    def command(self, path:str, host:str, port:int, token:str) -> list[str]:
        """Command line that starts the editor server for one file

        Arguments
        ---------
        - `path`: absolute path of the model file (may not exist yet)
        - `host`: interface to listen on
        - `port`: port to listen on
        - `token`: token that every request must carry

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
        """The editor as the page lists it: `module`, `title`, `formats`, `templates`
        (and `new_formats` when the editor creates models)"""
        result = {"module": self.module, "title": self.title or self.module,
            "formats": list(self.formats), "templates": self.templates()}
        if self.new_formats:
            result["new_formats"] = list(self.new_formats)
        return result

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

def get_editor(module:str) -> Editor|None:
    """The editor that an installed distribution provides for `module`, or `None`

    Exceptions
    ----------
    - `EditorError`: the entry point cannot be loaded, is not an `Editor`,
      or edits another module
    """
    for entry in importlib.metadata.entry_points(group=ENTRY_POINTS, name=module):
        return _load(entry)
    return None

def editors() -> dict[str, Editor]:
    """The editors of the installed distributions, by module name

    Entry points that cannot be loaded are left out with a warning.
    """
    result = {}
    for entry in importlib.metadata.entry_points(group=ENTRY_POINTS):
        try:
            result.setdefault(entry.name, _load(entry))
        except EditorError as err:
            _logger.warning("%s", err)
    return dict(sorted(result.items()))

_MODULE = re.compile(r"(?:^|(?<=[;{}]))\s*module\s+([A-Za-z_]\w*)\s*[;{]", re.MULTILINE)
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
    # pylint: disable=import-outside-toplevel
    import sys
    import subprocess
    if source is None and os.path.exists(path):
        source = path
    if source is None or os.path.splitext(source)[1].lower() not in (".glm", ".json"):
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        except OSError as err:
            raise EditorError(f"cannot write '{path}': {err}") from err
        return []
    from arras.model import Model
    env = dict(os.environ)
    if Model.module_installer is None: # installs turned off here: also in the save
        env["ARRAS_MODULE_INSTALL"] = "0"
    request = json.dumps({"path": os.path.abspath(path), "text": text, "owns": list(owns),
        "source": os.path.abspath(source)})
    try:
        result = subprocess.run([sys.executable, "-m", "arras.editor._save"], input=request,
            cwd=os.path.dirname(os.path.abspath(source)), env=env, capture_output=True, text=True,
            timeout=SAVE_TIMEOUT, check=False)
    except subprocess.TimeoutExpired as err:
        raise EditorError(f"saving '{path}' did not finish in {SAVE_TIMEOUT} s") from err
    try:
        answer = json.loads(result.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError) as err:
        lines = result.stderr.strip().splitlines()
        raise EditorError(f"saving '{path}' failed: {lines[-1] if lines else result.returncode}") from err
    if answer.get("error"):
        raise EditorError(answer["error"])
    return answer["notes"]

__all__ = ["Editor", "EditorError", "ENTRY_POINTS", "editors", "get_editor",
    "model_modules", "editors_for", "save_model", "cli", "project", "servers", "server"]
