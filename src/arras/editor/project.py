"""Arras Energy project folders

A project is a folder that collects everything for one study: network
models, time-series data panels, simulation setups, and simulation outputs.
`Workspace` manages the projects under one root folder; `Project` manages
the files of one project.

Layout of a project folder `ROOT/NAME/`:

    arras-project.json  project record (see `Project.record`, `RECORD_FIELDS`)
    models/             models (.glm, .json, and the formats module editors open)
    data/               data the models read (players, weather, CSV files)
    runs/               simulation setups (planned run tool)
    outputs/            simulation outputs (planned output tool)

Examples
--------

    >>> import tempfile
    >>> from arras.editor.project import Workspace
    >>> ws = Workspace(tempfile.mkdtemp())
    >>> project = ws.create("ieee13", description="IEEE 13-bus feeder study")
    >>> sorted(project.folders())
    ['data', 'models', 'outputs', 'runs']
    >>> _ = project.write("models", "notes.txt", b"hello")
    >>> [f["name"] for f in project.files("models")]
    ['notes.txt']
    >>> [p.name for p in ws.projects()]
    ['ieee13']
    >>> _ = project.update(modules=["pypower"], model="ieee13.glm", module="pypower")
    >>> ws.rename("ieee13", "ieee13a").record["modules"]
    ['pypower']
    >>> copy = ws.copy("ieee13a", "ieee13b")
    >>> [p.name for p in ws.projects()], copy.record["name"]
    (['ieee13a', 'ieee13b'], 'ieee13b')

Caveats
-------

  - Paths given to `Project` methods are relative to a project folder and
    must stay inside it: absolute paths, `..` segments, and hidden names
    (starting with `.`) raise `ProjectError`.

  - Deleting a file is permanent; `Project.delete` does not use a trash
    folder.
"""

import os
import re
import json
import shutil
import logging
import datetime
import importlib.metadata
from typing import Iterable

_logger = logging.getLogger(__file__)

RECORD = "arras-project.json"
"""Name of the project record file in each project folder"""

FOLDERS = {
    "models": "Models (.glm, .json, and the formats the module editors open)",
    "data": "Data the models read (players, weather, CSV files)",
    "runs": "Simulation setups (planned)",
    "outputs": "Simulation outputs (planned)",
    }
"""Standard project subfolders and what each holds"""

RECORD_FIELDS = {
    "application": "`arras`",
    "version": "version of `arras` that created the project",
    "name": "project name (the folder name)",
    "description": "text shown on the page",
    "created": "UTC ISO 8601 time of creation",
    "modified": "UTC ISO 8601 time of the last change",
    "modules": "modules added to the project on the page (16.15)",
    "model": "file name in `models/` of the active model (16.15)",
    "module": "the active module, whose editor edits the active model (16.15)",
    }
"""Fields of the project record; `modules`, `model`, and `module` are set
by the page and may be missing"""

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
"""Allowed project and file names: letters, digits, `_`, `.`, `-`; no leading `.`"""

class ProjectError(Exception):
    """Invalid project name, path, or operation"""

def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def _version() -> str:
    try:
        return importlib.metadata.version("arras")
    except importlib.metadata.PackageNotFoundError:
        return "dev"

def check_name(name:str,what:str="name") -> str:
    """Return `name` if it is a valid project or file name, else raise `ProjectError`"""
    if not isinstance(name,str) or not NAME_PATTERN.match(name):
        raise ProjectError(f"invalid {what} '{name}': use letters, digits, '_', '.', '-' "
            "(at most 64 characters, not starting with '.')")
    return name

class Project:
    """One project folder"""

    def __init__(self,path:str):
        """Open the project in folder `path`

        Arguments
        ---------

          - `path`: project folder; it must hold a `arras-project.json` record

        Exceptions
        ----------

          - `ProjectError`: `path` is not a project folder
        """
        self.path = os.path.abspath(path)
        """Absolute path of the project folder"""
        self.name = os.path.basename(self.path)
        """Project name (the folder name)"""
        if not os.path.isfile(os.path.join(self.path,RECORD)):
            raise ProjectError(f"'{path}' is not an Arras Energy project (no {RECORD})")

    @property
    def record(self) -> dict:
        """Project record from `arras-project.json` (`RECORD_FIELDS`)"""
        try:
            with open(os.path.join(self.path,RECORD),encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError,ValueError) as err:
            raise ProjectError(f"cannot read {RECORD} in '{self.path}': {err}") from err
        return data if isinstance(data,dict) else {}

    def update(self,**fields) -> dict:
        """Change record fields (e.g. `description`) and set `modified`; returns the record"""
        data = self.record
        for key,value in fields.items():
            if key in ("application","created","name"):
                raise ProjectError(f"record field '{key}' cannot be changed")
            data[key] = value
        data["modified"] = _now()
        self._write_record(data)
        return data

    def _write_record(self,data:dict):
        with open(os.path.join(self.path,RECORD),"w",encoding="utf-8") as fh:
            json.dump(data,fh,indent=2)
            fh.write("\n")

    def folders(self) -> list[str]:
        """Names of the standard subfolders, creating any that are missing"""
        for folder in FOLDERS:
            os.makedirs(os.path.join(self.path,folder),exist_ok=True)
        return list(FOLDERS)

    def resolve(self,folder:str,name:str|None=None) -> str:
        """Absolute path of `folder` (a standard subfolder), or of file `name` in it

        Exceptions
        ----------

          - `ProjectError`: unknown folder or invalid file name
        """
        if folder not in FOLDERS:
            raise ProjectError(f"unknown project folder '{folder}' (use one of {', '.join(FOLDERS)})")
        base = os.path.join(self.path,folder)
        if name is None:
            return base
        path = os.path.abspath(os.path.join(base,check_name(name,"file name")))
        if os.path.dirname(path) != base:
            raise ProjectError(f"'{name}' is outside the project folder")
        return path

    def files(self,folder:str) -> list[dict]:
        """Files in `folder`, sorted by name: `name`, `size` (bytes),
        `modified` (UTC ISO 8601), `ext` (lower-case extension without the dot)"""
        base = self.resolve(folder)
        if not os.path.isdir(base):
            return []
        result = []
        for name in sorted(os.listdir(base),key=str.lower):
            path = os.path.join(base,name)
            if name.startswith(".") or not os.path.isfile(path):
                continue
            stat = os.stat(path)
            result.append({
                "name": name,
                "size": stat.st_size,
                "modified": datetime.datetime.fromtimestamp(stat.st_mtime,datetime.timezone.utc)
                    .strftime("%Y-%m-%dT%H:%M:%SZ"),
                "ext": os.path.splitext(name)[1][1:].lower(),
                })
        return result

    def active_model(self,formats:Iterable[str]=("glm","json")) -> str|None:
        """File name of the active model (16.15): the record's `model` if it
        is in `models/`, else the first file of `models/` whose extension is
        in `formats`, in the order of `formats`; `None` when there is none"""
        files = [x["name"] for x in self.files("models")]
        chosen = self.record.get("model")
        if chosen in files:
            return chosen
        for ext in formats:
            for name in files:
                if os.path.splitext(name)[1][1:].lower() == ext:
                    return name
        return None

    def write(self,folder:str,name:str,data:bytes,overwrite:bool=False) -> str:
        """Write file `name` in `folder`; returns its path

        Exceptions
        ----------

          - `ProjectError`: the file exists and `overwrite` is false
        """
        path = self.resolve(folder,name)
        if os.path.exists(path) and not overwrite:
            raise ProjectError(f"'{folder}/{name}' already exists")
        os.makedirs(os.path.dirname(path),exist_ok=True)
        with open(path,"wb") as fh:
            fh.write(data)
        self.update()
        return path

    def rename(self,folder:str,name:str,new:str) -> str:
        """Rename file `name` in `folder` to `new`; returns the new path"""
        src,dst = self.resolve(folder,name),self.resolve(folder,new)
        if not os.path.isfile(src):
            raise ProjectError(f"'{folder}/{name}' not found")
        if os.path.exists(dst):
            raise ProjectError(f"'{folder}/{new}' already exists")
        os.rename(src,dst)
        self.update()
        return dst

    def delete(self,folder:str,name:str):
        """Delete file `name` in `folder` (permanent)"""
        path = self.resolve(folder,name)
        if not os.path.isfile(path):
            raise ProjectError(f"'{folder}/{name}' not found")
        os.remove(path)
        self.update()

    def to_dict(self) -> dict:
        """Project summary for the API: `name`, `path`, the record fields,
        and `folders` (name -> list of `files()`)"""
        return {
            **self.record,
            "name": self.name,
            "path": self.path,
            "folders": {folder:self.files(folder) for folder in self.folders()},
            }

class Workspace:
    """The projects under one root folder"""

    def __init__(self,root:str):
        """Use `root` as the projects folder, creating it if needed

        Arguments
        ---------

          - `root`: folder holding one subfolder per project
        """
        self.root = os.path.abspath(os.path.expanduser(root))
        """Absolute path of the projects folder"""
        os.makedirs(self.root,exist_ok=True)

    def projects(self) -> list[Project]:
        """Projects in the root folder, sorted by name (folders without
        `arras-project.json` are ignored)"""
        result = []
        for name in sorted(os.listdir(self.root),key=str.lower):
            if not name.startswith(".") and os.path.isfile(os.path.join(self.root,name,RECORD)):
                result.append(Project(os.path.join(self.root,name)))
        return result

    def get(self,name:str) -> Project:
        """Open project `name`

        Exceptions
        ----------

          - `ProjectError`: invalid name or no such project
        """
        path = os.path.join(self.root,check_name(name,"project name"))
        if not os.path.isfile(os.path.join(path,RECORD)):
            raise ProjectError(f"project '{name}' not found")
        return Project(path)

    def create(self,name:str,description:str="") -> Project:
        """Create project `name` with the standard subfolders

        Exceptions
        ----------

          - `ProjectError`: invalid name or the folder already exists
        """
        path = os.path.join(self.root,check_name(name,"project name"))
        if os.path.exists(path):
            raise ProjectError(f"'{name}' already exists in {self.root}")
        os.makedirs(path)
        now = _now()
        project_record = {"application":"arras","version":_version(),
            "name":name,"description":description,"created":now,"modified":now}
        with open(os.path.join(path,RECORD),"w",encoding="utf-8") as fh:
            json.dump(project_record,fh,indent=2)
            fh.write("\n")
        project = Project(path)
        project.folders()
        _logger.info("created project %s",path)
        return project

    def rename(self,name:str,new:str) -> Project:
        """Rename project `name` to `new` (its folder and its record's `name`)

        Exceptions
        ----------

          - `ProjectError`: invalid name, no such project, or `new` exists
        """
        project = self.get(name)
        path = os.path.join(self.root,check_name(new,"project name"))
        if os.path.exists(path):
            raise ProjectError(f"'{new}' already exists in {self.root}")
        os.rename(project.path,path)
        renamed = Project(path)
        data = renamed.record
        data.update(name=new,modified=_now())
        renamed._write_record(data) # pylint: disable=protected-access
        _logger.info("renamed project %s to %s",project.path,path)
        return renamed

    def copy(self,name:str,new:str) -> Project:
        """Copy project `name` and all its files to a new project `new`

        Exceptions
        ----------

          - `ProjectError`: invalid name, no such project, or `new` exists
        """
        project = self.get(name)
        path = os.path.join(self.root,check_name(new,"project name"))
        if os.path.exists(path):
            raise ProjectError(f"'{new}' already exists in {self.root}")
        shutil.copytree(project.path,path)
        copied = Project(path)
        now = _now()
        data = copied.record
        data.update(name=new,created=now,modified=now)
        copied._write_record(data) # pylint: disable=protected-access
        _logger.info("copied project %s to %s",project.path,path)
        return copied

    def delete(self,name:str):
        """Delete project `name` and everything in it (permanent)"""
        project = self.get(name)
        shutil.rmtree(project.path)
        _logger.info("deleted project %s",project.path)
