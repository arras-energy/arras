# pylint: disable=line-too-long
"""Arras Energy page server

`create_app` returns the Flask application behind `arras --edit`: the
projects page (`arras/editor/static/`), a JSON API over the projects of one
`arras.editor.project.Workspace`, the module editor launcher
(`arras.editor.servers.EditorServers`), the text editor, and the planned
tools' pages mounted at `/data/`, `/run/`, and `/output/`.

API
---

All `POST` requests must carry the header `X-Arras: 1` and a JSON body
(except `upload`, which is `multipart/form-data`); errors return
`{"error": message}` with status 400 (or 403/404).

  - `GET /api/meta`: `application` (`arras`), `version`, `root`, `tools`
    (`arras.editor.servers.TOOLS`), `folders` (`arras.editor.project.FOLDERS`),
    `model_formats`, `text_formats`, `editors` (`Editor.to_dict()` of each
    installed module editor), `installs` (whether module installs are on)
  - `GET /api/projects`: `{"projects": [record, ...]}`
  - `POST /api/projects/new`: `{"name", "description"?}` -> project
  - `GET /api/projects/<name>`: project (`Project.to_dict()`; each file of
    `models` also has `modules`, the modules it uses, `editors`, the modules
    whose editors open it, and `missing`, the modules no installed
    distribution provides)
  - `POST /api/projects/<name>/update`: `{"description"}` -> project
  - `POST /api/projects/<name>/delete`: `{"confirm": name}` -> `{"deleted": name}`
  - `POST /api/projects/<name>/upload`: form fields `folder`, `overwrite`?,
    files `file` (one or more) -> project
  - `POST /api/projects/<name>/rename`: `{"folder", "file", "new"}` -> project
  - `POST /api/projects/<name>/remove`: `{"folder", "file"}` -> project
  - `GET /api/projects/<name>/file/<folder>/<file>`: the file (download)
  - `POST /api/projects/<name>/models/new`: `{"file", "editor"?, "template"?}`
    (`editor` a module whose editor creates the file, from `template`, or
    `""` for an empty GLM model) -> project
  - `GET /api/projects/<name>/text/<folder>/<file>`: `{"text", "modules"}`
  - `POST /api/projects/<name>/text/save`: `{"folder", "file", "text"}` -> project
  - `POST /api/projects/<name>/text/check`: `{"folder", "file"}` -> `{"ok",
    "objects", "modules", "problems", "error"}` (`arras.editor._check`)
  - `POST /api/modules/install`: `{"module"}` -> `{"installed": bool, "editors"}`
  - `POST /api/editor/open`: `{"project", "file", "module"}` -> `{"url", "port"}`
  - `GET /api/editor`: `{"running": [{"project", "file", "module", "title", "url", "port"}, ...]}`
  - `POST /api/editor/stop`: `{"project", "file", "module"?}` -> `{"stopped": bool}`
  - `POST /api/exit`: stop the editor servers and the page server

Pages: `/` (projects), `/text/?project=P&folder=F&file=NAME` (text editor),
and the planned tools at `/data/`, `/run/`, `/output/`.

Security
--------

Requests whose `Host` is not a loopback name are refused unless
`allow_remote=True`, and `POST` requests need the `X-Arras` header, which a
cross-origin page cannot send without a CORS preflight (never granted).
There is no authentication. File names are confined to the standard
project folders (`Project.resolve`). Module editor servers listen on
loopback ports and require their token.
"""

import os
import sys
import json
import signal
import atexit
import logging
import threading
import subprocess
import importlib.metadata

from flask import Flask, jsonify, request, send_from_directory, abort

from arras.editor import Editor, EditorError, editors, editors_for, model_modules
from arras.editor.project import Workspace, ProjectError, FOLDERS
from arras.editor.servers import TOOLS, EditorServers

_logger = logging.getLogger(__file__)

STATIC = os.path.join(os.path.dirname(__file__), "static")
"""Folder of the page files"""

TEXT_FORMATS = ["glm", "json", "csv", "player", "txt", "py", "md"]
"""File extensions the text editor opens"""

TEXT_LIMIT = 8 * 1024 * 1024
"""Largest file the text editor opens, in bytes"""

CHECK_TIMEOUT = 120
"""Seconds a text editor check may take"""

MAX_UPLOAD = 512 * 1024 * 1024
"""Largest accepted upload request, in bytes"""

_LOOPBACK = {"localhost", "127.0.0.1", "[::1]", "::1"}

def _shutdown():
    if signal.getsignal(signal.SIGINT) is signal.SIG_IGN:
        os._exit(0) # pylint: disable=protected-access
    os.kill(os.getpid(), signal.SIGINT)

def _version() -> str:
    try:
        return importlib.metadata.version("arras")
    except importlib.metadata.PackageNotFoundError:
        return "dev"

def _module_installed(module:str) -> bool:
    return any(True for _ in importlib.metadata.entry_points(group="arras.modules", name=module))

def model_formats(available:dict[str, Editor]) -> list[str]:
    """Model file extensions: `glm`, `json`, and those of the module editors"""
    result = ["glm", "json"]
    for editor in available.values():
        result.extend(x for x in editor.formats if x not in result)
    return result

def create_app(root:str, allow_remote:bool=False, shutdown=None, servers:EditorServers|None=None) -> Flask:
    """Create the page application

    Arguments
    ---------
    - `root`: projects folder (created if missing)
    - `allow_remote`: accept requests whose `Host` is not a loopback name
    - `shutdown`: function called by `POST /api/exit` after the editor
      servers are stopped (default: raise `SIGINT` in the server process)
    - `servers`: editor server manager (default: a new `EditorServers`)

    Returns
    -------
    - `Flask`: the application; `app.config["WORKSPACE"]` is the
      `Workspace` and `app.config["SERVERS"]` the `EditorServers`;
      `app.config["EDITORS"]` is a function returning the module editors
      (default `arras.editor.editors()`; tests replace it)
    """
    # pylint: disable=too-many-locals,too-many-statements
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD
    app.json.sort_keys = False # keep FOLDERS and TOOLS in workflow order
    workspace = Workspace(root)
    servers = servers or EditorServers()
    atexit.register(servers.stop_all)
    app.config["WORKSPACE"] = workspace
    app.config["SERVERS"] = servers
    app.config["SHUTDOWN"] = shutdown or _shutdown
    app.config["EDITORS"] = editors

    from arras.editor._stub import blueprints # pylint: disable=import-outside-toplevel
    for bp in blueprints():
        app.register_blueprint(bp, url_prefix=f"/{bp.name[5:]}")

    def available() -> dict[str, Editor]:
        return app.config["EDITORS"]()

    @app.before_request
    def _guard():
        host = request.host or ""
        host = host.split("]")[0]+"]" if host.startswith("[") else host.rsplit(":", 1)[0]
        if not allow_remote and host not in _LOOPBACK:
            return jsonify(error="remote access is disabled"), 403
        if request.method == "POST":
            if request.headers.get("X-Arras") != "1":
                return jsonify(error="missing X-Arras header"), 403
            if not request.is_json and not request.path.endswith("/upload"):
                return jsonify(error="request body must be JSON"), 403
        return None

    @app.errorhandler(ProjectError)
    def _project_error(err):
        return jsonify(error=str(err)), 400

    @app.errorhandler(EditorError)
    def _editor_error(err):
        return jsonify(error=str(err)), 400

    @app.errorhandler(KeyError)
    def _key_error(err):
        return jsonify(error=f"missing field {err}"), 400

    def body() -> dict:
        return request.get_json(silent=True) or {}

    def browser_host() -> str:
        host = request.host
        return host.split("]")[0]+"]" if host.startswith("[") else host.rsplit(":", 1)[0]

    def locate(path:str) -> tuple[str, str]|None:
        """(project, file) of a model path in the workspace, or None"""
        rel = os.path.relpath(path, workspace.root).split(os.sep)
        if len(rel) == 3 and rel[1] == "models":
            return rel[0], rel[2]
        return None

    def project_dict(project) -> dict:
        data = project.to_dict()
        editors_now = available()
        for item in data["folders"]["models"]:
            path = project.resolve("models", item["name"])
            try:
                modules = model_modules(path)
            except EditorError:
                modules = []
            item["modules"] = modules
            item["editors"] = [x.module for x in editors_for(path, modules, editors_now)]
            item["missing"] = [x for x in modules if not _module_installed(x)]
        return data

    @app.get("/")
    def index():
        return send_from_directory(STATIC, "index.html")

    @app.get("/text/")
    def text_page():
        return send_from_directory(STATIC, "text.html")

    @app.get("/static/<path:name>")
    def static_file(name):
        return send_from_directory(STATIC, name)

    @app.get("/api/meta")
    def meta():
        from arras.model import Model # pylint: disable=import-outside-toplevel
        editors_now = available()
        return jsonify(application="arras", version=_version(), root=workspace.root, tools=TOOLS,
            folders=FOLDERS, model_formats=model_formats(editors_now), text_formats=TEXT_FORMATS,
            editors=[x.to_dict() for x in editors_now.values()],
            installs=Model.module_installer is not None)

    @app.get("/api/projects")
    def projects():
        result = []
        for project in workspace.projects():
            try:
                result.append({**project.record, "name": project.name})
            except ProjectError as err:
                result.append({"name": project.name, "error": str(err)})
        return jsonify(projects=result)

    @app.post("/api/projects/new")
    def new_project():
        data = body()
        project = workspace.create(data["name"], str(data.get("description", "")))
        return jsonify(project_dict(project))

    @app.get("/api/projects/<name>")
    def get_project(name):
        return jsonify(project_dict(workspace.get(name)))

    @app.post("/api/projects/<name>/update")
    def update_project(name):
        project = workspace.get(name)
        project.update(description=str(body().get("description", "")))
        return jsonify(project_dict(project))

    @app.post("/api/projects/<name>/delete")
    def delete_project(name):
        if body().get("confirm") != name:
            raise ProjectError("deleting a project needs {\"confirm\": NAME}")
        for item in servers.running():
            if (locate(item["path"]) or ("",))[0] == name:
                servers.stop(item["path"])
        workspace.delete(name)
        return jsonify(deleted=name)

    @app.post("/api/projects/<name>/upload")
    def upload(name):
        project = workspace.get(name)
        folder = request.form.get("folder", "")
        overwrite = request.form.get("overwrite") in ("1", "true", "yes")
        files = request.files.getlist("file")
        if not files:
            raise ProjectError("no files uploaded")
        for item in files:
            project.write(folder, os.path.basename(item.filename or ""), item.read(), overwrite=overwrite)
        return jsonify(project_dict(project))

    @app.post("/api/projects/<name>/rename")
    def rename(name):
        data = body()
        project = workspace.get(name)
        if data["folder"] == "models":
            servers.stop(project.resolve("models", data["file"]))
        project.rename(data["folder"], data["file"], data["new"])
        return jsonify(project_dict(project))

    @app.post("/api/projects/<name>/remove")
    def remove(name):
        data = body()
        project = workspace.get(name)
        if data["folder"] == "models":
            servers.stop(project.resolve("models", data["file"]))
        project.delete(data["folder"], data["file"])
        return jsonify(project_dict(project))

    @app.get("/api/projects/<name>/file/<folder>/<file>")
    def download(name, folder, file):
        path = workspace.get(name).resolve(folder, file)
        if not os.path.isfile(path):
            abort(404)
        return send_from_directory(os.path.dirname(path), os.path.basename(path),
            as_attachment=request.args.get("download") == "1")

    @app.post("/api/projects/<name>/models/new")
    def new_model(name):
        data = body()
        project = workspace.get(name)
        path = project.resolve("models", data["file"])
        ext = os.path.splitext(path)[1][1:].lower()
        if os.path.exists(path):
            raise ProjectError(f"'models/{data['file']}' already exists")
        module = data.get("editor") or ""
        if module:
            editor = available().get(module)
            if editor is None:
                raise ProjectError(f"no editor is installed for module '{module}'")
            if ext not in editor.new_formats:
                raise ProjectError(f"{editor.title} creates {', '.join('.'+x for x in editor.new_formats) or 'no'} files")
            editor.new_model(path, data.get("template") or None)
        else:
            if ext != "glm":
                raise ProjectError("an empty model file must end in .glm")
            base = os.path.splitext(os.path.basename(path))[0]
            project.write("models", data["file"], f"// {base}: Arras Energy model\n\n".encode())
        project.update()
        return jsonify(project_dict(project))

    def text_path(project, folder:str, file:str) -> str:
        path = project.resolve(folder, file)
        if os.path.splitext(path)[1][1:].lower() not in TEXT_FORMATS:
            raise ProjectError(f"the text editor opens {', '.join('.'+x for x in TEXT_FORMATS)} files")
        return path

    @app.get("/api/projects/<name>/text/<folder>/<file>")
    def text_get(name, folder, file):
        path = text_path(workspace.get(name), folder, file)
        if not os.path.isfile(path):
            raise ProjectError(f"'{folder}/{file}' not found")
        if os.path.getsize(path) > TEXT_LIMIT:
            raise ProjectError(f"'{folder}/{file}' is larger than {TEXT_LIMIT//1024//1024} MB")
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        return jsonify(text=text, modules=model_modules(path, text))

    @app.post("/api/projects/<name>/text/save")
    def text_save(name):
        data = body()
        project = workspace.get(name)
        text_path(project, data["folder"], data["file"])
        text = data["text"]
        if not isinstance(text, str):
            raise ProjectError("text must be a string")
        project.write(data["folder"], data["file"], text.encode("utf-8"), overwrite=True)
        return jsonify(project_dict(project))

    @app.post("/api/projects/<name>/text/check")
    def text_check(name):
        data = body()
        path = text_path(workspace.get(name), data["folder"], data["file"])
        if os.path.splitext(path)[1][1:].lower() not in ("glm", "json"):
            raise ProjectError("only .glm and .json models are checked")
        if not os.path.isfile(path):
            raise ProjectError(f"'{data['folder']}/{data['file']}' not found")
        from arras.model import Model # pylint: disable=import-outside-toplevel
        env = dict(os.environ)
        if Model.module_installer is None: # installs turned off here: also in the check
            env["ARRAS_MODULE_INSTALL"] = "0"
        try:
            result = subprocess.run([sys.executable, "-m", "arras.editor._check", path],
                cwd=os.path.dirname(path), env=env, capture_output=True, text=True,
                timeout=CHECK_TIMEOUT, check=False)
        except subprocess.TimeoutExpired as err:
            raise ProjectError(f"the check did not finish in {CHECK_TIMEOUT} s") from err
        try:
            return jsonify(json.loads(result.stdout.strip().splitlines()[-1]))
        except (ValueError, IndexError) as err:
            lines = result.stderr.strip().splitlines()
            raise ProjectError(f"the check failed: {lines[-1] if lines else result.returncode}") from err

    @app.post("/api/modules/install")
    def module_install():
        from arras.model import Model, ModelError # pylint: disable=import-outside-toplevel
        module = str(body()["module"])
        installer = Model.module_installer
        if installer is None:
            raise ProjectError("module installs are turned off")
        try:
            installed = bool(installer(module))
        except ModelError as err:
            raise ProjectError(str(err)) from err
        return jsonify(installed=installed, editors=[x.to_dict() for x in available().values()])

    @app.post("/api/editor/open")
    def editor_open():
        data = body()
        path = workspace.get(data["project"]).resolve("models", data["file"])
        if not os.path.isfile(path):
            raise ProjectError(f"'models/{data['file']}' not found")
        choices = {x.module: x for x in editors_for(path, available=available())}
        editor = choices.get(data["module"])
        if editor is None:
            raise ProjectError(f"no editor of module '{data['module']}' opens 'models/{data['file']}'"
                + (f" (editors: {', '.join(choices)})" if choices else ""))
        started = servers.open(path, editor)
        return jsonify(url=editor.url(browser_host(), started["port"], started["token"]), port=started["port"])

    @app.get("/api/editor")
    def editor_running():
        result = []
        for item in servers.running():
            where = locate(item["path"])
            if where:
                result.append({"project": where[0], "file": where[1], "module": item["module"],
                    "title": item["title"], "port": item["port"],
                    "url": item["editor"].url(browser_host(), item["port"], item["token"])})
        return jsonify(running=result)

    @app.post("/api/editor/stop")
    def editor_stop():
        data = body()
        path = workspace.get(data["project"]).resolve("models", data["file"])
        return jsonify(stopped=servers.stop(path, data.get("module") or None))

    @app.post("/api/exit")
    def exit_server():
        servers.stop_all()
        threading.Timer(0.2, app.config["SHUTDOWN"]).start()
        return jsonify(exit=True)

    return app
