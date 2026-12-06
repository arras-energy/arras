"""Tests of the example models in `examples/`

Each example folder has a `README.md` that records the source, the copy
date, and the license of its files, and lists every file. The PYPOWER,
PowerWorld, PSLF, and PSS/E examples are read as `module pypower` objects,
so those tests run only when the `arras-pypower` distribution is installed
(CI installs no module distribution); they check the object counts listed
in the folder's `README.md`. The CYME databases are read as
`module powerflow` objects when the `arras-powerflow` distribution is
installed and the installed `converters` reads `.mdb` files
(arras-energy/converters#17), and the SynerGEE model database when it has
the `synergee` format (arras-energy/converters#19); its warehouse is not
a model by itself, so its README row has no object count. The DEW model is
read likewise when it has the `dew` format (arras-energy/converters#21); its
equipment database (`.xlsx`) row has no object count either. The taxonomy feeders are not read here: they
need `arras-powerflow` and arras-energy/converters#15 (see
`examples/taxonomy/README.md`).
"""
# pylint: disable=missing-function-docstring,line-too-long

import os
import re
import glob
import importlib.metadata

import pytest

from arras.oclass import Class
from arras.model import Model

EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "..", "..", "examples")
FOLDERS = ["pypower", "powerworld", "pslf", "psse", "cyme", "synergee", "dew", "taxonomy"]
TRANSMISSION = ["pypower", "powerworld", "pslf", "psse"]

try:
    importlib.metadata.distribution("arras-pypower")
    HAS_PYPOWER = True
except importlib.metadata.PackageNotFoundError:
    HAS_PYPOWER = False

try:
    importlib.metadata.distribution("arras-powerflow")
    import converters.arras
    HAS_CYME = "mdb" in converters.arras.FORMATS
    HAS_SYNERGEE = "synergee" in converters.arras.FORMATS
    HAS_DEW = "dew" in converters.arras.FORMATS
except (importlib.metadata.PackageNotFoundError, ImportError):
    HAS_CYME = HAS_SYNERGEE = HAS_DEW = False

pytestmark = pytest.mark.skipif(not os.path.isdir(EXAMPLES), reason="examples/ is not in this checkout")

def readme(folder):
    with open(os.path.join(EXAMPLES, folder, "README.md"), encoding="utf-8") as fh:
        return fh.read()

def models(folder):
    return sorted(os.path.basename(x) for x in glob.glob(os.path.join(EXAMPLES, folder, "*.*"))
        if not x.endswith(".md"))

def listed(folder):
    """Files named in the first column of the README table"""
    return re.findall(r"^\| `([^`]+)` \|", readme(folder), re.MULTILINE)

def counts(folder):
    """{file: objects} from the README table rows whose last column is a count"""
    return {name: int(n) for name, n in re.findall(r"^\| `([^`]+)` \|.*\| *(\d+) \|$", readme(folder), re.MULTILINE)}

@pytest.fixture(autouse=True)
def registry():
    Class.reset()
    yield
    Class.reset()

def test_folders():
    assert sorted(FOLDERS) == sorted(x for x in os.listdir(EXAMPLES) if os.path.isdir(os.path.join(EXAMPLES, x)))
    assert os.path.exists(os.path.join(EXAMPLES, "README.md"))

@pytest.mark.parametrize("folder", FOLDERS)
def test_readme(folder):
    text = readme(folder)
    for item in ("Source", "Copied", "License"):
        assert f"| {item} |" in text, f"{folder}/README.md has no {item} row"
    assert sorted(listed(folder)) == models(folder), f"{folder}/README.md does not list every file"

@pytest.mark.skipif(not HAS_PYPOWER, reason="arras-pypower is not installed")
@pytest.mark.parametrize("path", [f"{folder}/{name}" for folder in TRANSMISSION for name in models(folder)]
    if os.path.isdir(EXAMPLES) else [])
def test_read(path):
    folder, name = path.split("/")
    model = Model(os.path.join(EXAMPLES, folder, name))
    assert "pypower" in model.modules
    assert len(list(model.object_ids())) == counts(folder)[name]

@pytest.mark.skipif(not HAS_CYME, reason="arras-powerflow is not installed, or converters does not read CYME databases")
@pytest.mark.parametrize("name", models("cyme") if os.path.isdir(EXAMPLES) else [])
def test_read_cyme(name):
    model = Model(os.path.join(EXAMPLES, "cyme", name))
    assert "powerflow" in model.modules
    assert len(list(model.object_ids())) == counts("cyme")[name]

@pytest.mark.skipif(not HAS_SYNERGEE, reason="arras-powerflow is not installed, or converters does not read SynerGEE databases")
@pytest.mark.parametrize("name", sorted(counts("synergee")) if os.path.isdir(EXAMPLES) else [])
def test_read_synergee(name):
    model = Model(os.path.join(EXAMPLES, "synergee", name))
    assert "powerflow" in model.modules
    assert len(list(model.object_ids())) == counts("synergee")[name]

@pytest.mark.skipif(not HAS_DEW, reason="arras-powerflow is not installed, or converters does not read DEW models")
@pytest.mark.parametrize("name", sorted(counts("dew")) if os.path.isdir(EXAMPLES) else [])
def test_read_dew(name):
    model = Model(os.path.join(EXAMPLES, "dew", name))
    assert "powerflow" in model.modules
    assert len(list(model.object_ids())) == counts("dew")[name]
