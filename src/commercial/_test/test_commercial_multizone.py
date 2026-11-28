"""Class `multizone`"""

import pytest

from commercial.multizone import set_rank, _rank
from commercial._common import get_double, object_state

from commercial_helpers import model, run, errors

ZONES = """
    object office { name west; floor_area 4000; air_temperature 75; schedule "0-6 0-23"; }
    object office { name east; floor_area 4000; air_temperature 65; schedule "0-6 0-23"; }
"""

def test_ranks():
    """Both offices rank above the multizone object"""
    m = run(ZONES + "object multizone { from west; to east; ua 100; }", module="warn_control FALSE;").model
    assert int(m.objects["west"]["rank"]) == 1
    assert int(m.objects["east"]["rank"]) == 1

def test_set_rank_parents():
    """`set_rank()` raises the parents too"""
    m = model("object office { name a; } object office { name b; parent a; }")
    set_rank(m, "b", 3)
    assert _rank(m, "b") == 3
    assert _rank(m, "a") == 4

def test_heat_transfer():
    """`Qz` moves heat from the warm office to the cool one, with
    gridlabd's amounts"""
    m = run(ZONES + "object multizone { name mz; from west; to east; ua 100; }",
        stop="2020-01-01 03:00:00", module="warn_control FALSE;").model
    st = object_state(m, "mz")
    assert m.globals.getvalue("starttime") < st["clock"] <= m.globals.getvalue("stoptime")
    assert get_double(m, "west", "Qz") <= 0
    assert get_double(m, "east", "Qz") >= 0

def test_heat_transfer_values(monkeypatch):
    """One synchronization: `dQ = ua (dT + ddT/2) dt/3600`, subtracted
    times `dt` from `from` and added to `to`"""
    m = model(ZONES + "object multizone { name mz; from west; to east; ua 100; }")
    from commercial.multizone import Multizone # pylint: disable=import-outside-toplevel
    import commercial._common as common # pylint: disable=import-outside-toplevel
    monkeypatch.setattr(common, "runner", lambda: None)
    Multizone.init(m, "mz", 1000)
    for name, temp, change in (("west", 75.0, 1.0), ("east", 65.0, -1.0)):
        m.set_property(name, "air_temperature", str(temp))
        m.set_property(name, "temperature_change", str(change))
    assert Multizone.sync(m, "mz", 1360) == int(1360 + 3600/2)
    dq = 100*(10 + 1)*360/3600
    assert get_double(m, "west", "Qz") == pytest.approx(-dq*360)
    assert get_double(m, "east", "Qz") == pytest.approx(dq)
    assert Multizone.sync(m, "mz", 1360) > 0
    assert get_double(m, "east", "Qz") == pytest.approx(dq)

@pytest.mark.parametrize("glm,message", [
    ("object multizone { to east; ua 100; }", "unnamed (multizone:2): from zone is not specified"),
    ("object multizone { from west; ua 100; }", "unnamed (multizone:2): to zone is not specified"),
    ("object multizone { name mz; from west; to east; ua 0; }", "mz (multizone:2): ua must be positive (value is 0.00)"),
    ("object multizone { name mz; from west; to mz2; ua 1; } object multizone { name mz2; }", "mz (multizone:2): to object is not an commercial office space"),
])
def test_init_errors(glm, message):
    """Bad zones or UA give gridlabd's errors and end the run with
    `RUNERR`; an object without both zones does nothing"""
    r = run(ZONES + glm, stop="2020-01-01 01:00:00", module="warn_control FALSE;")
    assert r.returncode == 5
    assert any(x.endswith(message) for x in errors(r)), r.stderr
