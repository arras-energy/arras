# pylint: disable=line-too-long
"""Class `multizone`: heat transfer between two office zones

Syntax
------

    object multizone {
        from <office>;
        to <office>;
        ua <real>;      // Btu/degF/h
    }

Description
-----------

A `multizone` object models the heat that flows between two `office`
objects through a UA, as gridlabd's `multizone` does
(`module/commercial/multizone.cpp`). When it initializes, it is expected
to:

1. write gridlabd's error when `from` or `to` is missing or not an
   `office`, or when `ua` is not positive (the run goes on and ends with
   `RUNERR`, as gridlabd's `gl_error()` makes it end);
2. raise the rank of both offices above its own (gridlabd
   `gl_set_rank()`), so that it synchronizes before them on the bottom-up
   pass.

On the bottom-up pass of each time step after the first, when the time
advanced since its previous synchronization (`t0`), it is expected to:

1. compute the mean temperature difference over the interval,
   `DT = dT + ddT/2`, from the difference of the offices' air
   temperatures `dT` and of their `temperature_change` values `ddT`;
2. compute the mean heat transfer `dQ = ua DT (t1-t0)/3600`, subtract
   `dQ (t1-t0)` from `from.Qz`, and add `dQ` to `to.Qz`, as gridlabd does;
3. return the time of a 1 degF change of the difference,
   `t1 + 3600/|ddT|` (no event when `ddT` is 0).

Caveats
-------

- As in gridlabd, `Qz` is an output of the offices: their thermal models
  do not use it, and `office` clears it at each presync.
- The amounts added to the two offices differ by the factor `t1-t0`, as
  in gridlabd's code.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. An object whose `from` or `to` is missing or not an office does not
   synchronize (gridlabd dereferences the missing object, which crashes,
   or reads another class's data as an office).

References
----------

- `arras-energy/gridlabd`: `module/commercial/multizone.cpp`,
  `multizone.h`, `source/object.cpp` (`set_rank()`)
- `docs/Module/Commercial/Multizone.md`
"""

from typing import Any

from ._base import CommercialClass, prop
from ._common import (TS_NEVER, TRL_INTEGRATED, gl_error, object_state, reset_state, ref, isa,
    get_double, set_double, label)

def _rank(model:Any, name:str) -> int:
    """Rank of an object as gridlabd has it at initialization: its `rank`
    header, raised above each child's rank (gridlabd `object_set_parent()`
    at load time)"""
    objects = model.objects
    rank = int(objects[name].get("rank") or 0)
    for child in objects:
        if objects[child].get("parent") == name:
            rank = max(rank, _rank(model, child) + 1)
    return rank

def set_rank(model:Any, name:str, rank:int) -> None:
    """gridlabd `gl_set_rank()`: raise an object's rank (and its parents')
    to at least `rank`"""
    obj = model.objects[name]
    if rank > _rank(model, name):
        obj["rank"] = str(rank)
    parent = obj.get("parent")
    if parent and parent in model.objects:
        set_rank(model, parent, rank + 1)

class Multizone(CommercialClass):
    """Behavior of class `multizone`"""

    NAME = "multizone"
    PASSCONFIG = "BOTTOMUP"
    TRL = TRL_INTEGRATED
    EVENTS = ("init", "sync")
    PROPERTIES = (
        ("from", "object", prop()),
        ("to", "object", prop()),
        ("ua", "double", prop()),
    )

    @classmethod
    def init(cls, model:Any, name:str, t:int) -> bool:
        """`multizone::init()`"""
        st = reset_state(model, name)
        st["clock"] = t
        oid, text = label(model, name)
        zones = {}
        for end in ("from", "to"):
            zone = ref(model, name, end)
            if zone is None:
                gl_error(f"{text} (multizone:{oid}): {end} zone is not specified")
            elif not isa(model, zone, "office"):
                gl_error(f"{text} (multizone:{oid}): {end} object is not an commercial office space")
            else:
                zones[end] = zone
        ua = get_double(model, name, "ua")
        if ua <= 0:
            gl_error(f"{text} (multizone:{oid}): ua must be positive (value is {ua:.2f})")
        rank = _rank(model, name)
        for zone in zones.values():
            set_rank(model, zone, rank + 1)
        st["zones"] = zones if len(zones) == 2 else None
        return True

    @classmethod
    def sync(cls, model:Any, name:str, t1:int) -> int:
        """`multizone::sync()`"""
        st = object_state(model, name)
        t0, st["clock"] = st["clock"], t1
        zones = st.get("zones")
        if zones is None or t1 <= t0 or t0 <= 0:
            return TS_NEVER
        src, dst = zones["from"], zones["to"]
        d_t = get_double(model, src, "air_temperature") - get_double(model, dst, "air_temperature")
        dd_t = get_double(model, src, "temperature_change") - get_double(model, dst, "temperature_change")
        mean = d_t + dd_t/2
        dq = get_double(model, name, "ua")*mean*(t1 - t0)/3600
        set_double(model, src, "Qz", get_double(model, src, "Qz") - dq*(t1 - t0))
        set_double(model, dst, "Qz", get_double(model, dst, "Qz") + dq)
        if dd_t != 0:
            return int(t1 + abs(1/dd_t)*3600)
        return TS_NEVER

__all__ = ["Multizone", "set_rank"]
