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
    >>> import os
    >>> archive = os.path.join(ws.root, "..", "ieee13b.zip")
    >>> sorted(x for x in copy.archive(archive) if x.endswith(".txt"))
    ['ieee13b/models/notes.txt']
    >>> ws.unarchive(archive, "ieee13c").record["modules"]
    ['pypower']

Project archives
----------------

`Project.archive(file)` writes a zip archive of a project (decision
16.33): one top folder named for the project, holding the record and every
file of the project folder and its subfolders, without hidden files and
folders or symbolic links. `Workspace.unarchive(archive, name)` creates a
project from a zip archive by the rules of `download()` below (rules 2, 3,
and 5); the name defaults to the archive's file name without `.zip`. The
page's *Archive* button and *Open ▾ → Archive…* item use them, and
`arras FILE.zip` calls `unarchive()` (decision 16.38).

Projects and files from URLs
----------------------------

`Workspace.download(url)` creates a project from an `http` or `https` URL
(see `arras.urls`), and `Project.import_url(folder, url)` downloads a file
into a project folder:

    ws.download("https://github.com/OWNER/REPO/tree/main/ieee13")  # a folder of a GitHub repository
    ws.download("https://example.com/studies/ieee13.zip")          # a project archive
    ws.download("https://example.com/models/ieee13.glm")           # one model
    project.import_url("data", "https://example.com/weather/CA-San_Francisco.tmy3")

`download()` is expected to satisfy:

1. A URL whose file ends in `.glm` or `.json` makes a new project with
   that file in `models/` as the active model.
2. A GitHub repository URL (`https://github.com/OWNER/REPO`, or
   `.../tree/REF/PATH` for one folder of it) is downloaded as the zip
   archive of the repository at `REF` (`arras.urls.github_archive()`).
   Any other URL must be a zip or tar archive (`.zip`, `.tar.gz`, `.tgz`,
   `.tar.bz2`, `.tar`; the archive type is read from its contents). When
   all of an archive is in one folder, that folder is the project.
3. A project folder that holds `arras-project.json` is copied whole, and
   its record gets the new name. Otherwise a new project is created: the
   files of its `models/`, `data/`, `runs/`, and `outputs/` folders go to
   the same folders, the other `.glm` and `.json` files at its top go to
   `models/`, and its other top files go to `data/`; deeper folders,
   hidden files, and names that are not valid file names are skipped (and
   logged).
4. The project is named `name`, else for the URL (the repository, the
   folder, or the file without its extension, with characters that names
   cannot have replaced by `-`). The record's `source` is the URL, and its
   `model` is set when the project has a model and the record names none.
5. An archive with a member whose path is absolute or leaves the archive
   folder (`..`), or a link that points outside it, is refused, as is one
   with more than `MAX_FILES` files or more than `arras.urls.maxsize()`
   bytes. Symbolic links in zip archives are skipped. Nothing is left in
   the projects folder when a download fails.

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
import tarfile
import zipfile
import datetime
import tempfile
import importlib.metadata
from typing import BinaryIO, Iterable

import arras.urls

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
    "source": "URL the project was downloaded from (`Workspace.download()`, 16.27)",
    "module_urls": "URLs that modules added on the page were installed from, by module (16.28)",
    "globals": "globals set on the Settings tab for models that are not .glm or .json files, by model file and module, applied to their generated runs/STEM.glm (16.35)",
    }
"""Fields of the project record; `modules`, `model`, and `module` are set
by the page and may be missing"""

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
"""Allowed project and file names: letters, digits, `_`, `.`, `-`; no leading `.`"""

MODEL_FORMATS = ("glm","json")
"""Extensions of the model files that `Workspace.download()` puts in `models/`"""

MAX_FILES = 10000
"""Largest number of files in an archive that `Workspace.download()` accepts"""

class ProjectError(Exception):
    """Invalid project name, path, or operation"""

def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def _version() -> str:
    try:
        return importlib.metadata.version("arras")
    except importlib.metadata.PackageNotFoundError:
        return "dev"

def safe_name(text:str,default:str="project") -> str:
    """`text` made into a valid project or file name: characters that names
    cannot have become `-`, leading and trailing `-`, `.`, `_` are removed,
    and the name is cut to 64 characters; `default` when nothing is left"""
    name = re.sub(r"[^A-Za-z0-9_.-]+","-",text).strip("-._")[:64].rstrip("-._")
    return name if NAME_PATTERN.match(name) else default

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

    def import_url(self,folder:str,url:str,name:str|None=None,overwrite:bool=False) -> str:
        """Download the file at `url` into `folder` as `name` (default: the
        last segment of the URL path); returns its path (16.28)

        Exceptions
        ----------

          - `ProjectError`: `url` is not an `http` or `https` URL, the name
            is not valid, the file exists and `overwrite` is false, or the
            download fails (`arras.urls.fetch()`)
        """
        url = str(url).strip()
        if not arras.urls.is_url(url):
            raise ProjectError(f"'{url}' is not an http or https URL")
        name = name or arras.urls.basename(url)
        if not name:
            raise ProjectError(f"'{url}' does not name a file: give the file name")
        path = self.resolve(folder,name)
        if os.path.exists(path) and not overwrite:
            raise ProjectError(f"'{folder}/{name}' already exists")
        try:
            data = arras.urls.fetch(url)
        except arras.urls.UrlError as err:
            raise ProjectError(str(err)) from err
        _logger.info("downloaded %s to %s",url,path)
        return self.write(folder,name,data,overwrite=overwrite)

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

    def archive(self,file:str|BinaryIO) -> list[str]:
        """Write a zip archive of the project to `file` (a path or a binary
        file object); returns the archive member names (16.33)

        The archive has one top folder named for the project, holding the
        record and every file of the project folder and its subfolders.
        Hidden files and folders (names starting with `.`) and symbolic
        links are left out. `Workspace.unarchive()` makes a project from it.
        """
        names = []
        with zipfile.ZipFile(file,"w",zipfile.ZIP_DEFLATED) as zf:
            for top,dirs,files in os.walk(self.path):
                dirs[:] = sorted(x for x in dirs
                    if not x.startswith(".") and not os.path.islink(os.path.join(top,x)))
                rel = os.path.relpath(top,self.path)
                prefix = self.name if rel == "." else "/".join([self.name,*rel.split(os.sep)])
                zf.writestr(zipfile.ZipInfo(prefix+"/"),b"")
                names.append(prefix+"/")
                for name in sorted(files):
                    path = os.path.join(top,name)
                    if name.startswith(".") or os.path.islink(path) or not os.path.isfile(path):
                        continue
                    zf.write(path,f"{prefix}/{name}")
                    names.append(f"{prefix}/{name}")
        _logger.info("archived project %s (%d entries)",self.path,len(names))
        return names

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

    def download(self,url:str,name:str|None=None,description:str|None=None,
            reuse:bool=False) -> Project:
        """Create a project from the archive, repository, or model at `url`
        (16.27; see the module documentation for the rules)

        Arguments
        ---------

          - `url`: `http` or `https` URL of a zip or tar archive, a GitHub
            repository or folder, or a `.glm` or `.json` model
          - `name`: project name (default: a name made from the URL)
          - `description`: description of a new project (default
            "Downloaded from URL"); a copied project keeps its own unless
            this is given
          - `reuse`: when the project exists and was downloaded from the
            same URL, return it instead of raising `ProjectError`

        Exceptions
        ----------

          - `ProjectError`: `url` is not a URL, the name is not valid, the
            project exists, the download fails, the file is not an archive,
            the archive is not safe or too large, or the folder of a GitHub
            folder URL is not in the archive
        """
        # pylint: disable=too-many-locals,too-many-branches,too-many-statements
        url = str(url).strip()
        if not arras.urls.is_url(url):
            raise ProjectError(f"'{url}' is not an http or https URL")
        github = arras.urls.github_archive(url)
        ext = arras.urls.extension(url)
        if github is not None:
            source,folder,default = github
        else:
            source,folder = url,""
            default = arras.urls.basename(url)
            default = default[:-len(ext)] if ext and default.lower().endswith(ext) else default
        name = check_name(name or safe_name(default),"project name")
        path = os.path.join(self.root,name)
        if os.path.exists(path):
            if reuse and os.path.isfile(os.path.join(path,RECORD)) \
                    and Project(path).record.get("source") == url:
                return Project(path)
            raise ProjectError(f"'{name}' already exists in {self.root}")
        given = description is not None
        description = description if given else f"Downloaded from {url}"
        if github is None and ext[1:] in MODEL_FORMATS:
            try:
                data = arras.urls.fetch(url)
            except arras.urls.UrlError as err:
                raise ProjectError(str(err)) from err
            project = self.create(name,description)
            model = safe_name(arras.urls.basename(url),f"model{ext}")
            project.write("models",model,data)
            project.update(source=url,model=model)
            _logger.info("downloaded project %s from %s",project.path,url)
            return project
        temp = tempfile.mkdtemp(prefix=".download-",dir=self.root) # hidden: not listed as a project
        try:
            archive = os.path.join(temp,"archive")
            try:
                arras.urls.download(source,archive)
            except arras.urls.UrlError as err:
                raise ProjectError(str(err)) from err
            project = self._from_archive(archive,temp,path,name,url,folder,
                description,given,{"source":url})
        finally:
            shutil.rmtree(temp,ignore_errors=True)
        _logger.info("downloaded project %s from %s",project.path,url)
        return project

    def unarchive(self,archive:str|BinaryIO,name:str|None=None,description:str|None=None,
            filename:str|None=None) -> Project:
        """Create a project from a zip archive, such as one that
        `Project.archive()` wrote (16.33)

        The archive is extracted by the rules of `download()` (see the
        module documentation, rules 2, 3 and 5): a folder holding
        `arras-project.json` is copied whole and its record gets the new
        name; otherwise the files are sorted into the project folders.

        Arguments
        ---------

          - `archive`: path or binary file object of the zip archive
          - `name`: project name (default: `filename` without its
            extension, made into a valid name)
          - `description`: description of the project (default: a copied
            project keeps its own; a new one gets "Created from FILENAME")
          - `filename`: name of the archive shown in messages (default:
            the base name of `archive` when it is a path)

        Exceptions
        ----------

          - `ProjectError`: the name is not valid, the project exists, or
            the file is not a zip archive, is not safe, or is too large;
            nothing is left in the projects folder
        """
        if filename is None:
            filename = os.path.basename(archive) if isinstance(archive,str) else "archive.zip"
        stem = os.path.splitext(os.path.basename(str(filename)))[0]
        name = check_name(name or safe_name(stem),"project name")
        path = os.path.join(self.root,name)
        if os.path.exists(path):
            raise ProjectError(f"'{name}' already exists in {self.root}")
        given = description is not None
        description = description if given else f"Created from {filename}"
        temp = tempfile.mkdtemp(prefix=".unarchive-",dir=self.root) # hidden: not a project
        try:
            if not isinstance(archive,str):
                with open(os.path.join(temp,"archive"),"wb") as out:
                    shutil.copyfileobj(archive,out)
                archive = os.path.join(temp,"archive")
            if not zipfile.is_zipfile(archive):
                raise ProjectError(f"'{filename}' is not a zip archive")
            project = self._from_archive(archive,temp,path,name,filename,"",description,given,{})
        finally:
            shutil.rmtree(temp,ignore_errors=True)
        _logger.info("created project %s from archive %s",project.path,filename)
        return project

    def _from_archive(self,archive:str,temp:str,path:str,name:str,label:str,folder:str, # pylint: disable=too-many-arguments,too-many-positional-arguments
            description:str,given:bool,fields:dict) -> Project:
        """Make project `name` at `path` from the archive file `archive`,
        extracted in the scratch folder `temp` (rules 2, 3 and 5); `label`
        names the archive in messages; `folder` is the archive folder that
        holds the project ("" for its top); `fields` are set in the record"""
        try:
            tree = os.path.join(temp,"tree")
            _extract(archive,tree,label)
            top = _top(tree)
            if folder:
                top = os.path.join(top,*folder.split("/"))
                if ".." in folder.split("/") or not os.path.isdir(top):
                    raise ProjectError(f"the archive of '{label}' has no folder '{folder}'")
            if os.path.isfile(os.path.join(top,RECORD)):
                project = self._copy_project(top,path,label,name)
                if given or not project.record.get("description"):
                    project.update(description=description)
            else:
                project = self.create(name,description)
                _fill(project,top)
            fields = dict(fields)
            model = project.active_model()
            if model is not None and not project.record.get("model"):
                fields["model"] = model
            project.update(**fields)
        except BaseException:
            shutil.rmtree(path,ignore_errors=True) # created here: it did not exist before
            raise
        return project

    @staticmethod
    def _copy_project(top:str,path:str,url:str,name:str) -> Project:
        """Copy a downloaded project folder `top` to `path` as project `name`"""
        shutil.copytree(top,path,symlinks=True)
        project = Project(path)
        try:
            data = project.record
        except ProjectError as err:
            raise ProjectError(f"the project of '{url}' has an unreadable {RECORD}: {err}") from err
        now = _now()
        data.update(application="arras",name=name,modified=now)
        data.setdefault("created",now)
        project._write_record(data) # pylint: disable=protected-access
        project.folders()
        return project

def _member_path(name:str,url:str) -> str|None:
    """Safe relative path of an archive member, `None` for the archive folder itself"""
    parts = [x for x in name.replace("\\","/").split("/") if x not in ("",".")]
    if name.startswith(("/","\\")) or re.match(r"[A-Za-z]:",name) or ".." in parts:
        raise ProjectError(f"the archive of '{url}' is not safe: "
            f"member '{name}' is outside the archive folder")
    return "/".join(parts) or None

def _extract(archive:str,dest:str,url:str):
    """Extract a zip or tar archive into `dest`, refusing unsafe or too large archives"""
    limit = arras.urls.maxsize()
    os.makedirs(dest)
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as zf:
            members = zf.infolist()
            if len(members) > MAX_FILES:
                raise ProjectError(f"the archive of '{url}' has more than {MAX_FILES} files")
            if sum(x.file_size for x in members) > limit:
                raise ProjectError(f"the archive of '{url}' holds more than {limit} bytes")
            for info in members:
                rel = _member_path(info.filename,url)
                if rel is None:
                    continue
                target = os.path.join(dest,*rel.split("/"))
                if info.is_dir():
                    os.makedirs(target,exist_ok=True)
                    continue
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    _logger.info("%s: symbolic link '%s' skipped",url,info.filename)
                    continue
                os.makedirs(os.path.dirname(target),exist_ok=True)
                with zf.open(info) as src,open(target,"wb") as out:
                    shutil.copyfileobj(src,out)
        return
    if not tarfile.is_tarfile(archive):
        raise ProjectError(f"'{url}' is not a zip or tar archive, a GitHub repository, "
            "or a .glm or .json model")
    try:
        with tarfile.open(archive) as tf:
            members = tf.getmembers()
            if len(members) > MAX_FILES:
                raise ProjectError(f"the archive of '{url}' has more than {MAX_FILES} files")
            if sum(x.size for x in members if x.isfile()) > limit:
                raise ProjectError(f"the archive of '{url}' holds more than {limit} bytes")
            for member in members:
                _member_path(member.name,url)
            tf.extractall(dest,filter="data")
    except (tarfile.TarError,OSError) as err:
        raise ProjectError(f"the archive of '{url}' cannot be extracted: {err}") from err

def _top(tree:str) -> str:
    """The folder of an extracted archive that holds the project: its only
    folder when it holds nothing else"""
    entries = [x for x in os.listdir(tree) if not x.startswith(".")]
    if len(entries) == 1 and os.path.isdir(os.path.join(tree,entries[0])):
        return os.path.join(tree,entries[0])
    return tree

def _fill(project:Project,top:str):
    """Copy the files of folder `top` into the folders of `project` (rule 3)"""
    def copy(src:str,folder:str,name:str):
        if not NAME_PATTERN.match(name):
            _logger.info("%s skipped: not a valid file name",src)
            return
        shutil.copyfile(src,project.resolve(folder,name))
    for entry in sorted(os.listdir(top)):
        src = os.path.join(top,entry)
        if entry.startswith(".") or os.path.islink(src):
            continue
        if os.path.isdir(src):
            if entry not in FOLDERS:
                _logger.info("%s skipped: not a project folder",src)
                continue
            for name in sorted(os.listdir(src)):
                item = os.path.join(src,name)
                if name.startswith(".") or os.path.islink(item):
                    continue
                if os.path.isdir(item):
                    _logger.info("%s skipped: folders in %s/ are not used",item,entry)
                    continue
                copy(item,entry,name)
        elif os.path.isfile(src):
            model = os.path.splitext(entry)[1][1:].lower() in MODEL_FORMATS
            copy(src,"models" if model else "data",entry)
