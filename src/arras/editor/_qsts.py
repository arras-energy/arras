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
the model's folder. It writes the runner's progress as protocol lines
(`MARKER` then JSON) on its standard output: one per progress callback
(`stage` `init`, `step`, or `done`, with `timestamp`, `clock`, `percent`,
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

    def start(self, project:str, path:str, mode:str, output:str, env:dict|None=None) -> dict:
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
            command = [sys.executable, "-m", "arras.editor._qsts", "--mode", mode, "--output", output, path]
            proc = subprocess.Popen(command, cwd=os.path.dirname(path), env=env, # pylint: disable=consider-using-with
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1)
            run = {"project": project, "mode": mode, "model": os.path.basename(path),
                "output": os.path.basename(output), "status": "running", "started": _now(), "ended": None,
                "stage": None, "clock": None, "timestamp": None, "percent": None, "steps": 0,
                "metric": None, "returncode": None, "stop": False, "stdout": [], "stderr": [],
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
        for key in ("stage", "clock", "timestamp", "percent", "steps", "metric"):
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

def run_model(mode:str, output:str, path:str, out=None) -> int:
    """@private Run model `path` in `mode`, writing the model to `output`
    and the progress to `out` (default `sys.stdout`); returns the exit code"""
    # pylint: disable=import-outside-toplevel
    from arras.runner import Runner
    out = out or sys.stdout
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
    runner = Runner(*MODES[mode], "--check", path, "-o", output, background=True, progress=progress)
    def stop(signum, frame): # pylint: disable=unused-argument
        runner.stop()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    while runner.wait(0.2) is None:
        pass
    _send(out, {"stage": "end", "returncode": runner.returncode, "stopped": runner.stopped, "steps": runner.steps})
    return runner.returncode

def main(argv:list[str]) -> int:
    """@private `python -m arras.editor._qsts --mode MODE --output FILE MODEL`"""
    import argparse # pylint: disable=import-outside-toplevel
    parser = argparse.ArgumentParser(prog="python -m arras.editor._qsts")
    parser.add_argument("--mode", choices=list(MODES), required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("model")
    args = parser.parse_args(argv)
    return run_model(args.mode, args.output, args.model)

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
