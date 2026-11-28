# pylint: disable=line-too-long
"""Class `lights`: residential lighting

Syntax
------

    object lights {
        parent <house>;
        type {INCANDESCENT,FLUORESCENT,CFL,SSL,HID};
        placement {INDOOR,OUTDOOR};
        installed_power <real> kW;
        power_density <real> W/sf;
        demand <real> pu;
        // and the properties of residential_enduse
    }

Description
-----------

A `lights` object is a `residential_enduse` whose load is `installed_power
* demand` at the power factor of its lighting `type` (incandescent 1.00,
fluorescent 0.95, CFL 0.92, SSL 0.90, HID 0.97). When it initializes:

1. without a power factor (0), it takes that of its type, with a warning;
2. without ZIP fractions, it takes those of its type (incandescent all
   constant impedance; fluorescent and CFL 0.6 power and 0.4 impedance;
   SSL and HID 0.1, 0.1, 0.8);
3. without `installed_power`, it is `power_density` (random between 0.75
   and 1.25 W/sf, triangular, when 0) times the parent's `floor_area`
   (2500 sf with an error when the parent has none); with
   `installed_power` and no `power_density`, the density follows;
4. the breaker is 40 A unless given, and the heat gain fraction is 0.9
   indoors and 0 outdoors;
5. it is attached to its parent house's panel.

When it synchronizes (bottom-up), it sets its voltage factor from its
circuit voltage (120 V), caps `demand` to 0 to 1 with a warning, sets the
constant power part to `installed_power * demand` at its power factor,
updates the enduse (the total of the ZIP parts, the peak demand, and the
heat gain), and sets `actual_power` to the ZIP parts at the circuit
voltage.

Caveats
-------

- `demand` is the loadshape output in gridlabd; `arras` models no
  loadshapes, so users set `demand` (or play it).

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

None.

References
----------

- `arras-energy/gridlabd`: `module/residential/lights.cpp`, `lights.h`
- [Lights](https://docs.gridlabd.us/index.html?owner=arras-energy&project=gridlabd&doc=/Module/Residential/Lights.md)
"""

from typing import Any

from ._base import prop, keywords
from ._common import TRL_QUALIFIED, enduse_sync_bottomup, msg, parent_of, object_state, object_rng, get_double, sqrt
from .residential_enduse import ResidentialEnduse, EnduseMembers

INCANDESCENT, FLUORESCENT, CFL, SSL, HID = range(5)
"""`type` values"""

INDOOR, OUTDOOR = range(2)
"""`placement` values"""

POWER_FACTOR = (1.00, 0.95, 0.92, 0.90, 0.97)
"""Power factor of each lighting type"""

POWER_FRACTION = ((1, 0, 0), (0.4, 0, 0.6), (0.4, 0, 0.6), (0.80, 0.1, 0.1), (0.80, 0.1, 0.1))
"""Impedance, current, and power fractions of each lighting type"""

class LightsMembers(EnduseMembers):
    """The members of a lights object"""

    MAP = (
        *EnduseMembers.MAP,
        ("type", "type", "i"),
        ("placement", "placement", "i"),
        ("shape.analog_power", "installed_power", "d"),
        ("power_density", "power_density", "d"),
        ("curtailment", "curtailment", "d"),
        ("shape.load", "demand", "d"),
        ("lights_actual_power", "actual_power", "c"),
    )

class Lights(ResidentialEnduse):
    """Behavior of class `lights`"""

    NAME = "lights"
    PARENT = "residential_enduse"
    PASSCONFIG = "BOTTOMUP|AUTOLOCK"
    TRL = TRL_QUALIFIED
    EVENTS = ("init", "sync")
    MEMBERS = LightsMembers

    PROPERTIES = (
        ("type", "enumeration", prop("lighting type (affects power_factor)", "INCANDESCENT", keywords=keywords(("INCANDESCENT", INCANDESCENT), ("FLUORESCENT", FLUORESCENT), ("CFL", CFL), ("SSL", SSL), ("HID", HID)))),
        ("placement", "enumeration", prop("lighting location (affects where heatgains go)", "INDOOR", keywords=keywords(("INDOOR", INDOOR), ("OUTDOOR", OUTDOOR)))),
        ("installed_power[kW]", "double", prop("installed lighting capacity")),
        ("power_density[W/sf]", "double", prop("installed power density")),
        ("curtailment[pu]", "double", prop("lighting curtailment factor")),
        ("demand[pu]", "double", prop("the current lighting demand")),
        ("actual_power[kVA]", "complex", prop("actual power demand of lights object")),
    )

    CREATE: dict[str,Any] = {
        **ResidentialEnduse.CREATE,
        "load.power_fraction": 0.0,
        "load.current_fraction": 0.0,
        "load.impedance_fraction": 0.0,
        "load.power": 0j,
        "load.admittance": 0j,
        "load.current": 0j,
        "load.total": 0j,
        "load.voltage_factor": 1.0,
        "load.breaker_amps": 0.0,
    }
    """`lights::create()`"""

    @classmethod
    def create(cls, model:Any, name:str, m:Any) -> None:
        super().create(model, name, m)
        m.load.name = "lights"

    @classmethod
    def init_object(cls, model:Any, name:str, m:Any) -> bool|int: # pylint: disable=too-many-branches
        """`lights::init()`"""
        from ._common import ResidentialError # pylint: disable=import-outside-toplevel
        warn = msg(model, name).warning
        if m.shape.load > 1.0:
            warn(f"lighting load {m.shape.load:f} exceeds installed capacity")
        elif m.shape.load < 0.0:
            warn(f"lights load {m.shape.load:f} is negative")
        if m.load.power_factor == 0:
            m.load.power_factor = POWER_FACTOR[m.type]
            warn("No value was given for power factor. Defaulting to power factor 1.00 and incandescent light type.")
        if m.load.voltage_factor == 0:
            m.load.voltage_factor = 1.0
            warn("No value was given for voltage factor.  Defaulting to voltage factor 1.00")
        if m.load.power_fraction + m.load.current_fraction + m.load.impedance_fraction == 0.0:
            m.load.power_fraction = POWER_FRACTION[m.type][2]
            m.load.current_fraction = POWER_FRACTION[m.type][1]
            m.load.impedance_fraction = POWER_FRACTION[m.type][0]
            warn("No value was given for power fraction. Defaulting to incandescent light type and corresponding power fraction 1,0,0.")
        if m.shape.analog_energy > 0:
            raise ResidentialError("residential lighting does not support fixed energy")
        parent = parent_of(model, name)
        floor_area = None
        if parent is not None and model.objects[parent].oclass.find_property("floor_area") is not None:
            floor_area = get_double(model, parent, "floor_area")
        if m.shape.analog_power == 0 and m.shape.schedule is None:
            if m.power_density == 0:
                rng = object_state(model, name).setdefault("rng", object_rng(model, name))
                m.power_density = rng.triangular(0.75, 1.25)
            if floor_area is None:
                msg(model, name).error("lights parent must publish 'floor_area' to work properly if no installed_power is given ~ default 2500 sf")
                m.shape.analog_power = m.power_density * 2500 / 1000
            else:
                m.shape.analog_power = m.power_density * floor_area / 1000
        elif m.power_density == 0 and m.shape.analog_power > 0:
            m.power_density = m.shape.analog_power / (floor_area if floor_area is not None else 2500)
        if m.load.breaker_amps == 0:
            m.load.breaker_amps = 40
        if m.placement == INDOOR:
            m.load.heatgain_fraction = 0.90
        elif m.placement == OUTDOOR:
            m.load.heatgain_fraction = 0.0
        return super().init_object(model, name, m)

    @classmethod
    def sync_object(cls, model:Any, name:str, m:Any, t0:int, t1:int) -> int:
        """`lights::sync()`"""
        v = cls.circuit_voltage(model, name)
        if v is not None:
            m.load.voltage_factor = v / 120
        t2 = super().sync_object(model, name, m, t0, t1)
        if m.shape.load < 0:
            msg(model, name).warning("lights shape demand is negative, capping to 0")
            m.shape.load = 0.0
        elif m.shape.load > 1.0:
            msg(model, name).warning("lights shape demand exceeds installed lighting power, capping to 100%")
            m.shape.load = 1.0
        p = m.shape.analog_power * m.shape.load
        pf = m.load.power_factor
        q = (-1.0 if pf < 0 else 1.0) * p * sqrt(1/(pf*pf) - 1) if abs(pf) < 1 else 0.0
        m.load.power = complex(p, q)
        enduse_sync_bottomup(m.load, m.shape, t1)
        vf = m.load.voltage_factor
        m.lights_actual_power = m.load.power + (m.load.current + m.load.admittance * vf) * vf
        return t2

__all__ = ["Lights"]
