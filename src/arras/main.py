"""Arras command line processing

`arras [PROJECT] [OPTIONS]` (or `arras --edit [PROJECT] [OPTIONS]`) opens the
Arras Energy page (`arras.editor.cli`), with project `PROJECT` open if named; `arras --run FILE|PROJECT [OPTIONS]` runs a simulation
with `arras.runner.Runner` (decision 2.1).
"""

import os
import sys

import arras.exitcodes
import arras.exceptions
import arras.runner
import arras.urls

RUNNER_VALUES = ("-D", "--define", "-o", "--output")
"""Runner options followed by a value (`arras.runner`)"""

MODEL_FORMATS = ("glm", "json")
"""Model file extensions that the runner reads"""

class RunError(arras.exceptions.ArrasException):
    """`arras --run` argument error (unknown project, project not ready)"""

def _print(stdout:list[str], stderr:list[str]) -> None:
    """Print the runner's new output lines as they arrive"""
    for line in stderr:
        print(line, file=sys.stderr, flush=True)
    for line in stdout:
        print(line, file=sys.stdout, flush=True)

def project_model(name:str, root:str|None=None) -> str:
    """Path of the model that `arras --run PROJECT` runs: the active model of
    project `name` (`Project.active_model()`, decision 16.15)

    Arguments
    ---------
    - `name`: project name
    - `root`: projects folder (default `ARRAS_PROJECTS`, else `~/arras-projects`)

    Returns
    -------
    - `str`: absolute path of the active model in the project's `models/`

    Exceptions
    ----------
    - `RunError`: the projects folder or the project does not exist, or the
      project is not ready to run: its record cannot be read, it has no
      active model, or its active model is not a `.glm` or `.json` file
    """
    # pylint: disable=import-outside-toplevel
    from arras.editor.cli import DEFAULT_ROOT
    from arras.editor.project import Workspace, ProjectError
    root = os.path.abspath(os.path.expanduser(root or DEFAULT_ROOT))
    if not os.path.isdir(root):
        raise RunError(f"'{name}' is not a model file, and the projects folder '{root}' does not exist")
    try:
        project = Workspace(root).get(name)
        model = project.active_model(MODEL_FORMATS)
        files = [x["name"] for x in project.files("models")]
    except ProjectError as err:
        raise RunError(f"'{name}' is not a model file, and {err} in '{root}'") from err
    if model is None:
        raise RunError(f"project '{name}' is not ready to run: it has no model "
            f"({', '.join('.'+x for x in MODEL_FORMATS)} file in models/)" + ("" if not files else
            f"; models/ holds {', '.join(files)}"))
    if os.path.splitext(model)[1][1:].lower() not in MODEL_FORMATS:
        raise RunError(f"project '{name}' is not ready to run: its active model '{model}' is not a "
            f"{' or '.join('.'+x for x in MODEL_FORMATS)} file; save it as GLM in the Arras Energy page")
    return project.resolve("models", model)

def run_arguments(args:list[str]) -> tuple[list[str], str|None]: # pylint: disable=too-many-branches
    """Runner arguments and working folder of `arras --run ARGS`

    A positional argument that is neither an existing file, a file name
    ending in `.glm` or `.json`, nor an `http` or `https` URL names a
    project (`project_model()`), which is run with `--check` from its
    `models/` folder; `--root DIR` (or `--root=DIR`) chooses the projects
    folder. Other paths are made absolute when a project is run, since the
    run changes folder. A URL is passed to the runner as it is, which reads
    the `.glm` or `.json` file at the URL (`arras.model.Model.read()`); a
    URL of any other file is refused (a project is downloaded with
    `arras -P URL`).

    Arguments
    ---------
    - `args`: the arguments other than `--run`

    Returns
    -------
    - `list[str]`: the arguments for `arras.runner.Runner`
    - `str|None`: folder to run in (the project's `models/`), or `None`

    Exceptions
    ----------
    - `RunError`: more than one project, `--root` without a folder, a URL
      that does not end in `.glm` or `.json`, or `project_model()`'s errors
    """
    root, rest, i = None, [], 0
    while i < len(args):
        arg = args[i]
        if arg == "--root":
            if i + 1 >= len(args):
                raise RunError("--root needs a projects folder")
            root, i = args[i+1], i + 2
            continue
        if arg.startswith("--root="):
            root, i = arg[7:], i + 1
            continue
        rest.append(arg)
        i += 1
    projects, out, paths, value = [], [], [], False
    for arg in rest:
        if value:
            value = False
            if out[-1] in ("-o", "--output"):
                paths.append(len(out))
            out.append(arg)
        elif arg in RUNNER_VALUES:
            value = True
            out.append(arg)
        elif arg.startswith("-"):
            if arg.startswith("--output="):
                paths.append(len(out))
            out.append(arg)
        elif arras.urls.is_url(arg):
            if arras.urls.extension(arg) not in tuple("."+x for x in MODEL_FORMATS):
                formats = " or ".join("."+x for x in MODEL_FORMATS)
                raise RunError(f"'{arg}' is not the URL of a {formats} model "
                    "(download a project with arras -P URL)")
            out.append(arg)
        elif os.path.exists(arg) or os.path.splitext(arg)[1][1:].lower() in MODEL_FORMATS:
            paths.append(len(out))
            out.append(arg)
        else:
            projects.append(arg)
            out.append(None) # the project's model, below
    if not projects:
        return out, None
    if len(projects) > 1:
        raise RunError(f"arras --run runs one project, not {', '.join(projects)}")
    model = project_model(projects[0], root)
    for k in paths:
        if out[k].startswith("--output="):
            out[k] = "--output=" + os.path.abspath(out[k][9:])
        else:
            out[k] = os.path.abspath(out[k])
    k = out.index(None)
    out[k:k+1] = ["--check", model]
    return out, os.path.dirname(model)

def main(args:list[str]=None):
    """Arras Energy main command line processor

    Without `--run`, opens the Arras Energy page with the other arguments
    (`arras.editor.cli.main()`; `--edit` is accepted and ignored). With
    `--run`, runs the simulation of a model file or a project
    (`run_arguments()`) with `arras.runner.Runner` and prints its output and
    error lines after each time step and when the run ends.

    Arguments
    ---------
    - `args`: command line argument list (default is `sys.argv[1:]`)

    Returns
    -------
    - `int`: the editor's exit code, or the runner's (see `arras.exitcodes`)
    """
    try:
        if args is None:
            args = sys.argv[1:] if len(sys.argv) > 1 else []

        if "--run" not in args:
            # the Arras Energy page, the default (decisions 2.1, 16.1); its options are its own
            from arras.editor import cli as editor_cli # pylint: disable=import-outside-toplevel
            try:
                return editor_cli.main([x for x in args if x != "--edit"])
            except SystemExit as err: # argparse: --help, or an argument error
                return err.code if isinstance(err.code, int) else arras.exitcodes.ARGERR

        if "--edit" in args:
            print("ERROR [arras]: use --run to run a simulation or --edit to edit, not both", file=sys.stderr)
            return arras.exitcodes.ARGERR
        try:
            runargs, folder = run_arguments([x for x in args if x != "--run"])
        except RunError as err:
            print(f"ERROR [arras --run]: {err}", file=sys.stderr)
            return arras.exitcodes.ARGERR
        if folder:
            os.chdir(folder)
        result = arras.runner.Runner(*runargs, progress=_print)
        return result.returncode

    # pylint: disable=bare-except
    except:

        _,e_value,_ = sys.exc_info()
        arras.exceptions.exception(e_value)
        return arras.exitcodes.EXCEPTION
