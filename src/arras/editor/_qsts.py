# pylint: disable=line-too-long
"""@private Quasi-steady time series (QSTS) runs of the Arras Energy page

The page's *Run ▾ › QSTS* items run the active model of a project with
`arras.runner.Runner` (decision 16.35):

  - *Timeseries* (`timeseries`): the time series from `starttime` to
    `stoptime`, from one event to the next (dynamic time steps), as
    `arras --run PROJECT` does;
  - *Realtime* (`realtime`): the time series in realtime mode
    (`-D run_realtime=TRUE`): it starts now and takes 1 s time steps
    locked to the wall clock until `stoptime`, or until it is stopped
    when `stoptime` is before now or `NEVER` (`arras.runner`, Description
    13).

Each run is a separate process (decision 16.12),
`python -m arras.editor._qsts --mode MODE --output FILE MODEL`, started in
the model's folder. A model that is not a `.glm` or `.json` file (a
PYPOWER `.py` case, a PSS/E `.raw` file, or another format that
`arras.model.Model` reads) is converted first to the GLM file
`STEM.glm` in the folder of `FILE` (`convert()`): the file is written
when it is missing or older than the model, and kept otherwise, so it
follows the model's edits; the run reads it. The globals set for the
model on the page's *Settings* tab (the project record's `globals`,
passed with `--globals JSON`) are applied each time the file is written,
so they are kept when the model changes. It writes the runner's progress as protocol lines
(`MARKER` then JSON) on its standard output: one per progress callback
(`stage` `convert` when the model is converted, with `runfile`, the GLM
file run, and `converted`, whether it was written; then `stage` `init`,
`step`, or `done`, with `timestamp`, `clock`, `percent`,
`steps`, `metric`, `stdout`, and `stderr`, the lines added since the
previous one), then one `end` line with `returncode`, `stopped`, and
`steps`. Other lines (a handler's `print`) are output lines. `SIGTERM`
stops the run at the next time step (`Runner.stop()`), after which the
objects are finalized and the model is written to `FILE`.

`QstsRuns` starts the processes for the page server, reads their
progress, and stops them: one run at a time per project.

On Windows, `terminate()` ends the process at once, so a stopped run is
not finalized and its model is not written.
"""

import os
import sys
import json
import time
import signal
import datetime
import threading
import subprocess

MARKER = "##arras-qsts## "
"""Prefix of the protocol lines a run process writes"""

RUN_FORMATS = ("glm", "json")
"""Model file extensions that a run reads as they are; others are converted (`convert()`)"""

MODES = {
    "timeseries": [],
    "realtime": ["-D", "run_realtime=TRUE"],
}
"""Runner arguments of each QSTS mode"""

MAX_LINES = 2000
"""Output and message lines kept per run (the newest)"""

STOP_WAIT = 10.0
"""Seconds a stopped run may take to finalize before its process is killed"""

def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")

class QstsRuns:
    """@private The QSTS runs of the page server, one per project at most"""

    def __init__(self):
        self._runs: dict[str, dict] = {}
        self._procs: dict[str, subprocess.Popen] = {}
        self._lock = threading.Lock()

    def start(self, project:str, path:str, mode:str, output:str, env:dict|None=None, overrides:dict|None=None) -> dict: # pylint: disable=too-many-arguments,too-many-positional-arguments
        """Start a run of model `path` in `mode` for `project`, writing the
        model to `output` when it ends; returns the run (`status()`)

        Raises `ValueError` for an unknown mode or when the project's run is
        still running.
        """
        if mode not in MODES:
            raise ValueError(f"unknown QSTS mode '{mode}' (modes: {', '.join(MODES)})")
        with self._lock:
            old = self._runs.get(project)
            if old and old["status"] == "running":
                raise ValueError(f"a {old['mode']} run of project '{project}' is running: stop it first")
            command = [sys.executable, "-m", "arras.editor._qsts", "--mode", mode, "--output", output,
                "--globals", json.dumps(overrides or {}), path]
            proc = subprocess.Popen(command, cwd=os.path.dirname(path), env=env, # pylint: disable=consider-using-with
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1)
            run = {"project": project, "mode": mode, "model": os.path.basename(path),
                "output": os.path.basename(output), "status": "running", "started": _now(), "ended": None,
                "stage": None, "clock": None, "timestamp": None, "percent": None, "steps": 0,
                "metric": None, "returncode": None, "stop": False, "stdout": [], "stderr": [], "runfile": None, "players": None,
                "pid": proc.pid, "id": f"{proc.pid}-{time.time():.0f}"}
            self._runs[project] = run
            self._procs[project] = proc
        threading.Thread(target=self._read, args=(project, run, proc), name=f"qsts-{project}", daemon=True).start()
        return self.status(project)

    def _read(self, project:str, run:dict, proc:subprocess.Popen) -> None:
        for line in proc.stdout:
            line = line.rstrip("\n")
            with self._lock:
                if line.startswith(MARKER):
                    try:
                        msg = json.loads(line[len(MARKER):])
                    except ValueError:
                        self._add(run, "stdout", [line])
                        continue
                    self._update(run, msg)
                else:
                    self._add(run, "stdout", [line])
        code = proc.wait()
        with self._lock:
            if run["returncode"] is None: # the process ended without its end line
                run["returncode"] = code if code else -1
                self._add(run, "stderr", [f"ERROR [qsts]: the run process ended with code {code} before the run ended"])
            run["status"] = "done" if run["returncode"] == 0 else "stopped" if run["stop"] else "fail"
            run["ended"] = _now()
            if self._procs.get(project) is proc:
                del self._procs[project]

    @staticmethod
    def _add(run:dict, key:str, lines:list[str]) -> None:
        run[key].extend(lines)
        if len(run[key]) > MAX_LINES:
            del run[key][:len(run[key]) - MAX_LINES]

    def _update(self, run:dict, msg:dict) -> None:
        self._add(run, "stdout", [str(x) for x in msg.get("stdout") or []])
        self._add(run, "stderr", [str(x) for x in msg.get("stderr") or []])
        for key in ("stage", "clock", "timestamp", "percent", "steps", "metric", "runfile", "players"):
            if key in msg:
                run[key] = msg[key]
        if msg.get("stage") == "end":
            run["returncode"] = msg.get("returncode")

    def status(self, project:str) -> dict|None:
        """The run of `project` (the last one, or the running one), or `None`"""
        with self._lock:
            run = self._runs.get(project)
            return None if run is None else json.loads(json.dumps(run))

    def running(self, project:str) -> bool:
        """`True` while the run of `project` runs"""
        with self._lock:
            run = self._runs.get(project)
            return bool(run) and run["status"] == "running"

    def stop(self, project:str, wait:float|None=None) -> bool:
        """Stop the run of `project` at its next time step (`SIGTERM`); kill
        it when it has not ended `STOP_WAIT` seconds later. With `wait`,
        wait up to that many seconds for it to end. Returns `False` when no
        run of the project is running."""
        with self._lock:
            proc = self._procs.get(project)
            run = self._runs.get(project)
            if proc is None or run is None or run["status"] != "running":
                return False
            run["stop"] = True
        try:
            proc.terminate()
        except OSError:
            return True
        def kill():
            try:
                proc.wait(STOP_WAIT)
            except subprocess.TimeoutExpired:
                proc.kill()
        if wait is not None:
            try:
                proc.wait(wait)
            except subprocess.TimeoutExpired:
                kill()
        else:
            threading.Thread(target=kill, daemon=True).start()
        return True

    def forget(self, project:str) -> None:
        """Stop the run of `project` and drop its record (project renamed or deleted)"""
        self.stop(project, wait=STOP_WAIT)
        with self._lock:
            self._runs.pop(project, None)

    def stop_all(self, wait:float|None=STOP_WAIT) -> None:
        """Stop every run (the page server stops)"""
        with self._lock:
            projects = list(self._procs)
        for project in projects:
            self.stop(project, wait=wait)

#
# The run process
#
def _send(out, msg:dict) -> None:
    out.write(MARKER + json.dumps(msg) + "\n")
    out.flush()

def runfile(path:str, folder:str) -> str:
    """@private The GLM file that a run of model `path` reads: `path` itself
    when it is a `.glm` or `.json` file, else `folder/STEM.glm`"""
    if os.path.splitext(path)[1][1:].lower() in RUN_FORMATS:
        return path
    return os.path.join(folder, os.path.splitext(os.path.basename(path))[0] + ".glm")

def convert(path:str, folder:str, overrides:dict|None=None) -> tuple[str, bool]:
    """@private The GLM file that runs model `path` (`runfile()`): for a model
    that is not a `.glm` or `.json` file, `folder/STEM.glm` is written from
    `path` with `arras.model.Model` when it is missing or older than `path`,
    with the globals `overrides` (`{module: {name: value}}`, module
    `arras` for the globals of no module) set; returns the file and whether
    it was written. Raises `ValueError` when an override is refused."""
    # pylint: disable=import-outside-toplevel
    from arras.model import Model
    from arras.editor._modules import apply_values
    target = runfile(path, folder)
    if target == path:
        return path, False
    if os.path.isfile(target) and os.path.getmtime(target) >= os.path.getmtime(path):
        return target, False
    os.makedirs(folder, exist_ok=True)
    temp = target + ".tmp.glm"
    try:
        model = Model(path)
        for module, values in (overrides or {}).items():
            error = apply_values(model, module, values or {})
            if error:
                raise ValueError(f"the globals set for {os.path.basename(path)}: {error}")
        model.write(temp)
        os.replace(temp, target)
    finally:
        if os.path.exists(temp):
            os.remove(temp)
    return target, True

def run_model(mode:str, output:str, path:str, out=None, overrides:dict|None=None) -> int: # pylint: disable=too-many-locals
    """@private Run model `path` in `mode`, writing the model to `output`
    and the progress to `out` (default `sys.stdout`); returns the exit code

    A model that is not a `.glm` or `.json` file is converted first
    (`convert()`, into the folder of `output`); a model that cannot be
    converted ends the run with `arras.exitcodes.LDERR`. The time series
    of a PYPOWER `.py` case become players of the run
    (`arras.editor._players.attach()`, files in `STEM_players/` of the
    folder of `output`); series that cannot be played end the run with
    `LDERR` too.
    """
    # pylint: disable=import-outside-toplevel
    from arras.runner import Runner
    from arras import exitcodes
    out = out or sys.stdout
    if os.path.splitext(path)[1][1:].lower() not in RUN_FORMATS:
        name = os.path.basename(path)
        try:
            target, written = convert(path, os.path.dirname(os.path.abspath(output)), overrides)
        except Exception as err: # pylint: disable=broad-exception-caught
            # converters raise many types; any of them means the model cannot be run
            _send(out, {"stage": "convert", "runfile": None, "converted": False, "stdout": [],
                "stderr": [f"ERROR [INIT]: cannot convert {name} to GLM to run it: {err}"]})
            _send(out, {"stage": "end", "returncode": exitcodes.LDERR, "stopped": False, "steps": 0})
            return exitcodes.LDERR
        rel = os.path.basename(target)
        _send(out, {"stage": "convert", "runfile": rel, "converted": written, "stderr": [],
            "stdout": [f"{'converted' if written else 'using'} {name} as {rel} (in the folder of the output)"]})
        source, path = path, target
        model = _players(mode, output, source, path, out, overrides)
        if model is False:
            _send(out, {"stage": "end", "returncode": exitcodes.LDERR, "stopped": False, "steps": 0})
            return exitcodes.LDERR
    else:
        model = None
    seen: dict[str, Runner] = {}
    def progress(stage, timestamp, percent, stdout, stderr):
        runner = Runner.current() or seen.get("runner") # the done call runs after the run's context
        if runner is not None:
            seen["runner"] = runner
        globs = runner.model.globals if runner else None
        _send(out, {"stage": stage, "timestamp": timestamp,
            "clock": globs.timestamp_to_string(timestamp) if globs and timestamp is not None else None,
            "percent": percent, "steps": runner.steps if runner else 0,
            "metric": globs.getvalue("realtime_metric") if globs and mode == "realtime" else None,
            "stdout": stdout, "stderr": stderr})
    files = [] if model is not None else [path]  # a model with players is run as it is
    runner = Runner(*MODES[mode], "--check", *files, "-o", output, model=model, background=True, progress=progress)
    def stop(signum, frame): # pylint: disable=unused-argument
        runner.stop()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    while runner.wait(0.2) is None:
        pass
    _send(out, {"stage": "end", "returncode": runner.returncode, "stopped": runner.stopped, "steps": runner.steps})
    return runner.returncode

def _players(mode:str, output:str, source:str, path:str, out, overrides:dict|None): # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals
    """The model of `path`, the GLM converted from `source`, with the globals
    `overrides` set (also when the file was converted without them) and
    the players of the time series of a PYPOWER case `source`
    (`arras.editor._players`), or `False` when it cannot be made (the error
    was sent)"""
    # pylint: disable=import-outside-toplevel
    from arras.editor import _players
    from arras.editor._modules import apply_values
    from arras.model import Model
    name = os.path.basename(source)
    folder = os.path.join(os.path.dirname(os.path.abspath(output)), os.path.splitext(name)[0] + "_players")
    try:
        model = Model(path)
        for module, values in (overrides or {}).items():
            error = apply_values(model, module, values or {})
            if error:
                raise ValueError(f"the globals set for {name}: {error}")
        series = _players.case_series(source) if os.path.splitext(source)[1].lower() == ".py" else []
        if not series:
            return model
        info = _players.attach(model, series, folder, mode, overrides, now=time.time())
    except Exception as err: # pylint: disable=broad-exception-caught
        # the case file runs Python, and the model and tape module may refuse the players
        _send(out, {"stage": "players", "players": None, "stdout": [],
            "stderr": [f"ERROR [INIT]: cannot prepare the run of {name}: {err}"]})
        return False
    rel = os.path.basename(folder)
    _send(out, {"stage": "players", "players": {**info, "folder": rel}, "stderr": [],
        "stdout": [f"time series of {name}: {info['steps']} step(s) from {info['first']} to {info['last']}, "
            f"played into {info['objects']} object(s) by the players in {rel}/"]})
    return model

def main(argv:list[str]) -> int:
    """@private `python -m arras.editor._qsts --mode MODE --output FILE
    [--globals JSON] MODEL`, or `python -m arras.editor._qsts --convert
    FOLDER [--globals JSON] MODEL`, which converts the model (`convert()`)
    and prints `{"runfile", "converted", "error"}`"""
    import argparse # pylint: disable=import-outside-toplevel
    parser = argparse.ArgumentParser(prog="python -m arras.editor._qsts")
    parser.add_argument("--mode", choices=list(MODES))
    parser.add_argument("--output")
    parser.add_argument("--convert", metavar="FOLDER")
    parser.add_argument("--globals", default="{}")
    parser.add_argument("model")
    args = parser.parse_args(argv)
    overrides = json.loads(args.globals)
    if args.convert:
        try:
            target, written = convert(args.model, args.convert, overrides)
        except Exception as err: # pylint: disable=broad-exception-caught
            print(json.dumps({"runfile": None, "converted": False, "error": f"cannot convert {os.path.basename(args.model)} to GLM: {err}"}))
            return 1
        print(json.dumps({"runfile": target, "converted": written, "error": None}))
        return 0
    if not args.mode or not args.output:
        parser.error("--mode and --output are required to run")
    return run_model(args.mode, args.output, args.model, overrides=overrides)

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
