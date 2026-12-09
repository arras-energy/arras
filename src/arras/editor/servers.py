# pylint: disable=line-too-long
"""Tools of the Arras Energy page and the module editor servers

`TOOLS` lists the tools the projects page offers, in workflow order. A
module editor holds one model per server process, so the page starts one
editor process per open model file and module (`EditorServers`), with the
command `arras.editor.Editor.command()` returns, on a free loopback port and
with a new token. The environment variable `ARRAS_EDITOR_PORTS` (`FIRST-LAST`)
limits the ports to a range (`editor_ports()`), so that a container can
publish them (`arras --docker`, decision 16.31). The other tools are Flask blueprints mounted in the page
server at `/<tool>/`.

Examples
--------

    >>> from arras.editor.servers import TOOLS
    >>> [(t["name"], t["status"]) for t in TOOLS]
    [('model', 'available'), ('data', 'planned'), ('run', 'planned'), ('output', 'planned')]

Caveats
-------

  - An editor process writes its messages to a log file in the system
    temporary folder (`EditorServers.log()`); the last line is reported when
    the process exits before it accepts connections.
"""

import os
import sys
import time
import socket
import zlib
import secrets
import logging
import tempfile
import threading
import subprocess

from arras.editor import Editor, EditorError

_logger = logging.getLogger(__file__)

TOOLS = [
    {"name": "model", "folder": "models", "status": "available", "kind": "process",
     "title": "Model editor",
     "summary": "Create and edit models in the editors of the modules they use "
        "(for example Arras PyPower for module pypower), or as text checked by arras."},
    {"name": "data", "folder": "data", "status": "planned", "kind": "blueprint",
     "title": "Data",
     "summary": "Prepare the data models read: players, schedules, weather, and "
        "time-series CSV files for model objects."},
    {"name": "run", "folder": "runs", "status": "planned", "kind": "blueprint",
     "title": "Simulation runner",
     "summary": "Set up and run quasi-steady time-series simulations of a model "
        "with arras.runner."},
    {"name": "output", "folder": "outputs", "status": "planned", "kind": "blueprint",
     "title": "Output manager",
     "summary": "Manage, view, and compare the outputs of simulation runs."},
    ]
"""Tools in workflow order: `name`, project `folder` it works on, `status`
(`available` or `planned`), `kind` (`process`: a separate server per file;
`blueprint`: mounted at `/<name>/`), `title`, `summary`"""

EDITOR_PORTS = "ARRAS_EDITOR_PORTS"
"""Environment variable that limits module editor servers to the ports
`FIRST-LAST` (`editor_ports()`, decision 16.31)"""

def editor_ports(text:str|None=None) -> range|None:
    """Ports that module editor servers may use

    Arguments
    ---------
    - `text`: `FIRST-LAST` or a single port (default: the environment
      variable `ARRAS_EDITOR_PORTS`)

    Returns
    -------
    - `range|None`: the ports from `FIRST` to `LAST`, both included, or
      `None` (any free port) when `text` and the variable are empty

    Exceptions
    ----------
    - `ValueError`: `text` is not a port or a range of ports from 1 to 65535

    Examples
    --------

        >>> editor_ports("8071-8090")
        range(8071, 8091)
        >>> editor_ports("9000")
        range(9000, 9001)
        >>> editor_ports("") is None
        True
    """
    if text is None:
        text = os.environ.get(EDITOR_PORTS, "")
    text = text.strip()
    if not text:
        return None
    first, _, last = text.partition("-")
    try:
        first, last = int(first), int(last or first)
    except ValueError:
        first, last = 0, -1
    if not 1 <= first <= last <= 65535:
        raise ValueError(f"{EDITOR_PORTS}='{text}' is not a port or a range FIRST-LAST of ports from 1 to 65535")
    return range(first, last + 1)

def free_port(host:str="127.0.0.1", ports:range|None=None) -> int:
    """Return a TCP port that is free on `host` now: any port, or the first
    free one of `ports`

    Exceptions
    ----------
    - `OSError`: no port of `ports` is free
    """
    for port in ports if ports is not None else (0,):
        with socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET) as sock:
            try:
                sock.bind((host, port))
            except OSError:
                if ports is None:
                    raise
                continue
            return sock.getsockname()[1]
    raise OSError(f"no free port in {ports.start}-{ports.stop-1} ({EDITOR_PORTS})")

class EditorServers:
    """Module editor processes, one per open model file and module"""

    STARTUP_TIMEOUT = 60.0
    """Seconds to wait for a new editor server to accept connections"""

    def __init__(self, host:str="127.0.0.1"):
        """Track editor servers listening on `host`"""
        self.host = host
        """Interface the editor servers listen on"""
        self._lock = threading.Lock()
        self._procs = {} # (path, module) -> {proc, port, token, editor, log}

    def probe_host(self) -> str:
        """Address to connect to an editor server on: `host`, or the
        loopback address when the servers listen on every interface"""
        return {"0.0.0.0": "127.0.0.1", "::": "::1", "": "127.0.0.1"}.get(self.host, self.host)

    def _alive(self, key:tuple[str, str]) -> bool:
        item = self._procs.get(key)
        if item and item["proc"].poll() is None:
            return True
        self._procs.pop(key, None)
        return False

    @staticmethod
    def log(path:str, module:str) -> str:
        """Log file of the editor process of `module` for model file `path`"""
        name = f"arras-editor-{module}-{zlib.crc32(os.path.abspath(path).encode()):08x}.log"
        return os.path.join(tempfile.gettempdir(), name)

    def open(self, path:str, editor:Editor) -> dict:
        """Start the server of `editor` for model file `path`, or reuse the
        one running, and return `port` and `token`

        Exceptions
        ----------
        - `EditorError`: the editor's command fails, the process exits, or
          it does not accept connections in time
        """
        path = os.path.abspath(path)
        key = (path, editor.module)
        with self._lock:
            if self._alive(key):
                item = self._procs[key]
                return {"port": item["port"], "token": item["token"]}
            try:
                port = free_port(self.host, editor_ports())
            except (OSError, ValueError) as err:
                raise EditorError(f"{editor.title or editor.module} cannot start: {err}") from err
            token = secrets.token_urlsafe(16)
            try:
                cmd = [str(x) for x in editor.command(path, self.host, port, token)]
            except Exception as err: # pylint: disable=broad-exception-caught
                raise EditorError(f"{editor.title or editor.module}: {type(err).__name__}: {err}") from err
            log = self.log(path, editor.module)
            _logger.info("starting %s", " ".join(cmd))
            with open(log, "w", encoding="utf-8") as fh:
                try:
                    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=fh, # pylint: disable=consider-using-with
                        stderr=subprocess.STDOUT, cwd=os.path.dirname(path))
                except OSError as err:
                    raise EditorError(f"{editor.title or editor.module} cannot start: {err}") from err
            deadline = time.monotonic() + self.STARTUP_TIMEOUT
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise EditorError(f"{editor.title or editor.module} exited: {self._last(log, proc.returncode)}")
                try:
                    with socket.create_connection((self.probe_host(), port), timeout=0.5):
                        break
                except OSError:
                    time.sleep(0.1)
            else:
                proc.terminate()
                raise EditorError(f"{editor.title or editor.module} did not start in time")
            self._procs[key] = {"proc": proc, "port": port, "token": token, "editor": editor, "log": log}
            return {"port": port, "token": token}

    @staticmethod
    def _last(log:str, code:int) -> str:
        try:
            with open(log, encoding="utf-8", errors="replace") as fh:
                lines = [x.strip() for x in fh if x.strip()]
        except OSError:
            lines = []
        return lines[-1] if lines else f"exit code {code}"

    def running(self) -> list[dict]:
        """Running servers: `path`, `module`, `title`, `port`, `token`, `pid`"""
        with self._lock:
            return [{"path": path, "module": module, "title": item["editor"].title or module,
                    "port": item["port"], "token": item["token"], "pid": item["proc"].pid,
                    "editor": item["editor"]}
                for (path, module), item in list(self._procs.items()) if self._alive((path, module))]

    def stop(self, path:str, module:str|None=None) -> bool:
        """Stop the server of `module` for `path` (all its servers when
        `module` is `None`); returns whether one was running"""
        path = os.path.abspath(path)
        with self._lock:
            keys = [k for k in list(self._procs) if k[0] == path and module in (None, k[1]) and self._alive(k)]
            procs = [self._procs.pop(k)["proc"] for k in keys]
        for proc in procs:
            proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
        return bool(procs)

    def stop_all(self) -> None:
        """Stop every server (called when the page server exits)"""
        for item in self.running():
            self.stop(item["path"], item["module"])

def python_command(module:str, *args:str) -> list[str]:
    """`[sys.executable, "-m", module, *args]`, the usual `Editor.command()` result"""
    return [sys.executable, "-m", module, *args]
