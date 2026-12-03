"""Arras folders

The `arras.folders` module gives the three places where `arras` reads and
writes files, so that no part of `arras` depends on a `gridlabd` install
(`/usr/local/opt/gridlabd`, `GLD_*`, `~/.gridlabd`). `GLPATH` is kept as
an optional list of extra folders to search.

Syntax
------

    import arras.folders
    arras.folders.PACKAGEDIR
    arras.folders.userdir([*parts], [create=False])
    arras.folders.workdir()
    arras.folders.glpath()
    arras.folders.search_path([workdir])
    arras.folders.findfile(name, [workdir])

Arguments
---------
- `parts`: subfolder and file names under the user folder
- `create`: create the folder `userdir(*parts)` names if it does not exist
- `workdir`: working folder (default is the current working folder)
- `name`: file name to find, relative to the folders searched, or a URL

Description
-----------

| Folder | Path | Holds |
|---|---|---|
| package | `PACKAGEDIR` | files installed with `arras` (`unitfile.txt`) |
| user | `userdir()` | files installed at runtime, shared by all models |
| working | `workdir()` | files of one project (models, modules, output) |

`PACKAGEDIR` is the folder of the `arras` package that Python imports, so
it moves with the Python environment where `arras` is installed. The user
folder is `ARRAS_USERDIR` when it is set, else `~/.arras`. The working
folder is the current working folder.

The user folder has these subfolders, which are the defaults of the folder
globals of `arras.globals`:

| Subfolder | Global | Holds |
|---|---|---|
| `share` | `datadir` | shared data files (unit files, includes, weather, ...) |
| `lib` | `libdir` | shared Python modules for GLM `module NAME;` |
| `include` | `incdir` | shared include files |
| `var` | `vardir` | logs, process ids, configuration |
| `tmp` | `tmp` | temporary files |

The functions are expected to satisfy:

1. `userdir(*parts)` returns the absolute path of `parts` under the user
   folder. It creates no folder unless `create=True`, in which case it
   creates the folder that the path names and its parents.
2. `glpath()` returns the folders listed in `GLPATH`, separated by `;` or
   `os.pathsep`, with empty entries dropped, or `[]` when `GLPATH` is not
   set.
3. `search_path(workdir)` returns the working folder, the `share` folder
   of the user folder, the `GLPATH` folders, and the package folder, in
   that order, so a project file hides a shared file and a shared file
   hides an installed file.
4. `findfile(name, workdir)` returns the absolute path of the first file
   `name` in `search_path(workdir)`, or `None`. An absolute `name` is
   returned when the file exists. A `name` that is an `http` or `https`
   URL returns the path of a local copy of the file
   (`arras.urls.localfile()`), or `None` when it cannot be downloaded
   (the reason is logged as a warning), so that the module packages that
   find their data files with `findfile()` read URLs too.

Examples
--------

    >>> import os, arras.folders
    >>> os.path.isfile(os.path.join(arras.folders.PACKAGEDIR, "unitfile.txt"))
    True
    >>> os.environ["ARRAS_USERDIR"] = "/home/user/.arras"
    >>> arras.folders.userdir("share")
    '/home/user/.arras/share'
    >>> os.environ["GLPATH"] = "/data/weather;/data/library"
    >>> arras.folders.search_path("/project")[:4]
    ['/project', '/home/user/.arras/share', '/data/weather', '/data/library']
    >>> del os.environ["GLPATH"]
    >>> installed = os.path.join(arras.folders.PACKAGEDIR, "unitfile.txt")
    >>> arras.folders.findfile("unitfile.txt", "/nowhere") == installed
    True
    >>> del os.environ["ARRAS_USERDIR"]

Caveats
-------

- The folders are read when the functions are called, so a change of
  `ARRAS_USERDIR`, `HOME`, or the current working folder takes effect at
  the next call. Globals keep the values they were given when a `Globals`
  object was created.
- Nothing is written to the user folder unless code asks for it with
  `create=True`.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. `GLD_ETC`, `GLD_BIN`, `GLD_LIB`, `GLD_VAR`, `GLD_INC`, and `GLTEMP`
   are not read. Shared files are found in the user folder and the package
   folder instead of the gridlabd install.
2. `GLPATH` folders are searched after the working folder and the user
   `share` folder, and before the package folder.
3. `findfile()` downloads a URL (`arras.urls`); gridlabd's `find_file()`
   looks only in folders.

References
----------

- `arras-energy/gridlabd`: `source/globals.cpp` (folder globals),
  `source/find.cpp` (`find_file()`), `source/tmpfile.cpp` (`buildtmp()`)
"""

import os
import re
import logging
import importlib

_logger = logging.getLogger(__file__)

PACKAGEDIR = os.path.dirname(os.path.abspath(__file__))
"""Folder of the installed `arras` package"""

USERDIR = "~/.arras"
"""Default user folder, used when `ARRAS_USERDIR` is not set"""

SUBFOLDERS = ("share", "lib", "include", "var", "tmp")
"""Subfolders of the user folder"""

def userdir(*parts:str, create:bool=False) -> str:
    """Path in the user folder

    Arguments
    ---------
    - `*parts`: subfolder and file names under the user folder
    - `create`: create the folder that the path names, and its parents

    Returns
    -------
    - `str`: absolute path
    """
    root = os.getenv("ARRAS_USERDIR") or USERDIR
    path = os.path.abspath(os.path.expanduser(os.path.join(root, *parts)))
    if create:
        os.makedirs(path, exist_ok=True)
    return path

def workdir() -> str:
    """Working folder, where project files are read and written

    Returns
    -------
    - `str`: absolute path of the current working folder
    """
    return os.getcwd()

def glpath() -> list[str]:
    """Extra folders to search, from `GLPATH`

    Returns
    -------
    - `list[str]`: the folders listed in `GLPATH`, separated by `;` or
      `os.pathsep`, or `[]` when `GLPATH` is not set
    """
    return [x for x in re.split(f"[;{re.escape(os.pathsep)}]", os.getenv("GLPATH", "")) if x]

def search_path(workdir:str|None=None) -> list[str]: # pylint: disable=redefined-outer-name
    """Folders searched for files

    Arguments
    ---------
    - `workdir`: working folder (default is the current working folder)

    Returns
    -------
    - `list[str]`: the working folder, the user `share` folder, the
      `GLPATH` folders, and the package folder
    """
    return [workdir or os.getcwd(), userdir("share")] + glpath() + [PACKAGEDIR]

def findfile(name:str, workdir:str|None=None) -> str|None: # pylint: disable=redefined-outer-name
    """Find a file in the search path

    Arguments
    ---------
    - `name`: file name, relative to the folders searched, or absolute, or
      an `http` or `https` URL
    - `workdir`: working folder (default is the current working folder)

    Returns
    -------
    - `str`: absolute path of the first file found, or of the local copy
      of a URL (`arras.urls.localfile()`)
    - `None`: the file is not found, or the URL cannot be downloaded
    """
    urls = importlib.import_module("arras.urls") # imported here: arras.urls uses userdir()
    if urls.is_url(name):
        try:
            return urls.localfile(name)
        except urls.UrlError as err:
            _logger.warning("%s", err)
            return None
    if os.path.isabs(name):
        return name if os.path.isfile(name) else None
    for folder in search_path(workdir):
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            return os.path.abspath(path)
    return None
