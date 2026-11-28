"""Helpers of the `commercial` module tests (a module of its own, because
other packages' tests import names from their `conftest`)"""

import os
import shutil
import textwrap

from arras.model import Model
from arras.runner import Runner

DATA = os.path.join(os.path.dirname(__file__), "data")
"""Test data folder (the ported gridlabd autotests and their files)"""

TMY3 = os.path.join(os.path.dirname(__file__), "..", "..", "generators", "_test", "data", "WA-Yakima_Air_Terminal.tmy3")
"""Weather file of the autotests, kept with the `generators` tests"""

def copy_data(folder:str) -> None:
    """Copy the test data and the weather file into `folder`"""
    for name in os.listdir(DATA):
        if os.path.isfile(os.path.join(DATA, name)):
            shutil.copy(os.path.join(DATA, name), folder)
    shutil.copy(TMY3, folder)

def model(glm:str, start:str="2020-01-01 00:00:00", stop:str|None=None, timezone:str="UTC", module:str="") -> Model:
    """A model with a clock, the commercial module (with `module` as its
    block's content), and GLM text"""
    m = Model()
    m.read_glm(f"""clock {{ timezone "{timezone}"; starttime "{start}"; stoptime "{stop or start}"; }}
module commercial {{ {module} }}
{textwrap.dedent(glm)}
""")
    return m

def run(glm:str, *args:str, **kwargs) -> Runner:
    """Run `model(glm, ...)`"""
    return Runner(*args, model=model(glm, **kwargs))

def errors(runner:Runner) -> list[str]:
    """Error lines of a run"""
    return [x for x in runner.stderr if x.startswith("ERROR")]

def warnings(runner:Runner) -> list[str]:
    """Warning lines of a run"""
    return [x for x in runner.stderr if x.startswith("WARNING")]

def player_values(file:str) -> list[str]:
    """The values of a gridlabd player file (one per line)"""
    with open(os.path.join(DATA, file), encoding="utf-8") as fh:
        return [x.split(",", 1)[1].strip() for x in fh if "," in x]
