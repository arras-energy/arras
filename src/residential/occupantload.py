# pylint: disable=line-too-long
"""Class `occupantload`: heat gain of the occupants of a house

Syntax
------

    object occupantload {
        parent <house>;
        number_of_occupants <integer>;
        occupancy_fraction <real>;
        heatgain_per_person <real> Btu/h;
        // and the properties of residential_enduse
    }

Description
-----------

An `occupantload` is a heat load (`configuration` `HEATLOAD|IS220`, no
electric load) whose heat gain is `number_of_occupants *
occupancy_fraction * heatgain_per_person`. When it initializes, it takes 4
occupants and 400 Btu/h per person (DOE-2, sensible and latent) unless
given, and attaches itself to its parent house's panel on a 240 V circuit
with a 20 A breaker; it fails without a parent house.

When it synchronizes (bottom-up), it resets a heat gain per person below
0 or above 1600 Btu/h to 400 Btu/h, a negative number of occupants or
occupancy fraction to 0, and an occupancy above 300 people to 0 (each with
an error), and computes the heat gain, which the house adds to its
internal gains.

Caveats
-------

- `occupancy_fraction` is set by users (or played); gridlabd's loadshape
  for it is not modeled.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

None.

References
----------

- `arras-energy/gridlabd`: `module/residential/occupantload.cpp`, `occupantload.h`
- [Occupantload](https://docs.gridlabd.us/index.html?owner=arras-energy&project=gridlabd&doc=/Module/Residential/Occupantload.md)
"""

from typing import Any

from ._base import prop
from ._common import TS_NEVER, INIT_DEFER, TRL_QUALIFIED, EUC_HEATLOAD, EUC_IS220, msg, isa, parent_of, module_state
from .residential_enduse import ResidentialEnduse, EnduseMembers

class OccupantloadMembers(EnduseMembers):
    """The members of an occupant load"""

    MAP = (
        *EnduseMembers.MAP,
        ("number_of_occupants", "number_of_occupants", "i"),
        ("occupancy_fraction", "occupancy_fraction", "d"),
        ("heatgain_per_person", "heatgain_per_person", "d"),
    )

class Occupantload(ResidentialEnduse):
    """Behavior of class `occupantload`"""

    NAME = "occupantload"
    PARENT = "residential_enduse"
    PASSCONFIG = "BOTTOMUP|AUTOLOCK"
    TRL = TRL_QUALIFIED
    EVENTS = ("init", "sync")
    MEMBERS = OccupantloadMembers

    PROPERTIES = (
        ("number_of_occupants", "int32", prop()),
        ("occupancy_fraction[unit]", "double", prop()),
        ("heatgain_per_person[Btu/h]", "double", prop()),
    )

    CREATE: dict[str,Any] = {
        **ResidentialEnduse.CREATE,
        "load.power": 0j,
        "load.admittance": 0j,
        "load.current": 0j,
        "load.total": 0j,
        "load.config": EUC_HEATLOAD | EUC_IS220,
    }
    """`occupantload::create()`"""

    @classmethod
    def create(cls, model:Any, name:str, m:Any) -> None:
        super().create(model, name, m)
        m.load.name = "occupantload"

    @classmethod
    def init_object(cls, model:Any, name:str, m:Any) -> bool|int:
        """`occupantload::init()`"""
        parent = parent_of(model, name)
        if parent is not None and isa(model, parent, "house") and parent not in module_state(model).initialized:
            msg(model, name).verbose(f"occupantload::init(): deferring initialization on {parent}")
            return INIT_DEFER
        if m.number_of_occupants == 0:
            m.number_of_occupants = 4
        if m.heatgain_per_person == 0:
            m.heatgain_per_person = 400.0
        if parent is None or not isa(model, parent, "house"):
            msg(model, name).error("occupantload must have a parent house")
            return False
        cls.attach(model, name, m, 20, True)
        m.load.heatgain = m.number_of_occupants * m.occupancy_fraction * m.heatgain_per_person
        return True

    @classmethod
    def sync_object(cls, model:Any, name:str, m:Any, t0:int, t1:int) -> int:
        """`occupantload::sync()`"""
        error = msg(model, name).error
        if m.heatgain_per_person < 0:
            error("negative heatgain per person, reseting to 400 BTU/hr")
            m.heatgain_per_person = 400.0
        if m.heatgain_per_person > 1600:
            error("heatgain per person above 1600 Btu/hr (470W), reseting to 400 Btu/hr")
            m.heatgain_per_person = 400.0
        if m.number_of_occupants < 0:
            error("negative number of occupants, reseting to zero")
            m.number_of_occupants = 0
        if m.occupancy_fraction < 0.0:
            error("negative occupancy_fraction, reseting to zero")
            m.occupancy_fraction = 0.0
        if m.occupancy_fraction * m.number_of_occupants > 300.0:
            error("attempting to fit 300 warm bodies into a house, reseting to zero")
            m.occupancy_fraction = 0
        m.load.heatgain = m.number_of_occupants * m.occupancy_fraction * m.heatgain_per_person
        return TS_NEVER

__all__ = ["Occupantload"]
