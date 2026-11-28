# pylint: disable=line-too-long
"""Class `plugload`: residential plug loads

Syntax
------

    object plugload {
        parent <house>;
        demand <real>;
        installed_power <real> kW;
        circuit_split <real>;
        // and the properties of residential_enduse
    }

Description
-----------

A `plugload` is a `residential_enduse` whose ZIP parts are its ZIP
fractions times `demand` (kW). Its `demand` starts at a random value
between 0 and 0.1 when not given; its power factor is 0.9 and its heat
gain fraction 0.9 unless given. When it initializes, its breaker is 40 A,
its fractions default to all constant power, and it is attached to its
parent house's panel.

When it synchronizes (bottom-up), it sets its voltage factor from its
circuit voltage (120 V); while its breaker is closed it caps a negative
`demand` to 0 (with an error), sets the parts, and gives the constant
power part the reactive power of its power factor, else it clears them;
then it updates the enduse (total, peak demand, heat gain) and
`actual_power`.

Caveats
-------

- `demand` is the loadshape output in gridlabd; `arras` models no
  loadshapes, so users set `demand` (or play it). `installed_power` is
  published and not used without a loadshape, as in gridlabd.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. A plug load without a house parent computes its load as with a closed
   breaker (gridlabd dereferences the missing circuit).
2. The random initial `demand` uses the object's generator (see
   `residential.house`).

References
----------

- `arras-energy/gridlabd`: `module/residential/plugload.cpp`, `plugload.h`
- [Plugload](https://docs.gridlabd.us/index.html?owner=arras-energy&project=gridlabd&doc=/Module/Residential/Plugload.md)
"""

from typing import Any

from ._base import prop
from ._common import TRL_QUALIFIED, enduse_sync_bottomup, msg, object_state, object_rng, sqrt
from .residential_enduse import ResidentialEnduse, EnduseMembers

class PlugloadMembers(EnduseMembers):
    """The members of a plug load"""

    MAP = (
        *EnduseMembers.MAP,
        ("circuit_split", "circuit_split", "d"),
        ("shape.load", "demand", "d"),
        ("shape.analog_power", "installed_power", "d"),
        ("plugs_actual_power", "actual_power", "c"),
    )

def _random_demand(model:Any, name:str) -> float:
    rng = object_state(model, name).setdefault("rng", object_rng(model, name))
    return 0.1*rng.random()

class Plugload(ResidentialEnduse):
    """Behavior of class `plugload`"""

    NAME = "plugload"
    PARENT = "residential_enduse"
    PASSCONFIG = "BOTTOMUP|AUTOLOCK"
    TRL = TRL_QUALIFIED
    EVENTS = ("init", "sync")
    MEMBERS = PlugloadMembers

    PROPERTIES = (
        ("circuit_split", "double", prop()),
        ("demand[unit]", "double", prop()),
        ("installed_power[kW]", "double", prop("installed plugs capacity")),
        ("actual_power[kVA]", "complex", prop("actual power demand")),
    )

    CREATE: dict[str,Any] = {
        **ResidentialEnduse.CREATE,
        "load.power": 0j,
        "load.admittance": 0j,
        "load.current": 0j,
        "load.total": 0j,
        "load.power_fraction": 0.0,
        "load.current_fraction": 0.0,
        "load.impedance_fraction": 0.0,
        "load.heatgain_fraction": 0.90,
        "load.power_factor": 0.90,
        "load.voltage_factor": 1.0,
        "shape.load": _random_demand,
    }
    """`plugload::create()`"""

    @classmethod
    def create(cls, model:Any, name:str, m:Any) -> None:
        super().create(model, name, m)
        m.load.name = "plugload"

    @classmethod
    def init_object(cls, model:Any, name:str, m:Any) -> bool|int:
        """`plugload::init()`"""
        m.load.breaker_amps = 40
        if m.load.power_fraction + m.load.current_fraction + m.load.impedance_fraction == 0.0:
            m.load.power_fraction = 1.0
            m.load.current_fraction = 0.0
            m.load.impedance_fraction = 0.0
        return super().init_object(model, name, m)

    @classmethod
    def sync_object(cls, model:Any, name:str, m:Any, t0:int, t1:int) -> int:
        """`plugload::sync()`"""
        v = cls.circuit_voltage(model, name)
        if v is not None:
            m.load.voltage_factor = v / 120
        t2 = super().sync_object(model, name, m, t0, t1)
        load = m.load
        if cls.breaker_closed(model, name):
            if m.shape.load < 0.0:
                msg(model, name).error("plugload demand cannot be negative, capping")
                m.shape.load = 0.0
            load.power = complex(load.power_fraction * m.shape.load, 0)
            load.current = complex(load.current_fraction * m.shape.load, 0)
            load.admittance = complex(load.impedance_fraction * m.shape.load, 0)
            pf = load.power_factor
            q = (-1.0 if pf < 0 else 1.0) * load.power.real * sqrt(1/(pf*pf) - 1) if abs(pf) < 1 and pf != 0.0 else 0.0
            load.power = complex(load.power.real, q)
        else:
            load.power = load.current = load.admittance = 0j
        enduse_sync_bottomup(load, m.shape, t1)
        vf = load.voltage_factor
        m.plugs_actual_power = load.power + (load.current + load.admittance * vf) * vf
        return t2

__all__ = ["Plugload"]
