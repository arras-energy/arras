# pylint: disable=line-too-long
"""Class `freezer`: an explicit freezer model

Syntax
------

    object freezer {
        parent <house>;
        size <real> cf;
        setpoint <real> degF;
        deadband <real> degF;
        UA <real> Btu/degF/h;
        state {OFF,ON};
        // and the properties of residential_enduse
    }

Description
-----------

A `freezer` (experimental in gridlabd) models the air temperature of a
freezer with a thermostat that switches its compressor between `OFF` and
`ON` around `setpoint`. When it initializes it draws its size (20 to 40
cf), deadband (2 to 3 degF), setpoint (10 to 20 degF), UAs, COP
coefficient, and air temperature when not given, starts with its motor on
with probability 0.04, and is attached to its parent house's panel; it
fails when the parent has no `air_temperature`.

Its top-down pass advances its air temperature and heat gain from the
parent's air temperature; its bottom-up pass runs the thermostat (gridlabd's
`plc_freezer()`), adds `total * dt` to `energy`, and sets the load from the
compressor state and COP; with a circuit voltage below 72 V the motor
stalls (verbose message).

Caveats
-------

- gridlabd's `freezer::sync()` throws "freezer control logic error, dt =
  0" whenever the motor has not stalled (the time to the next event is
  never computed), so a freezer fails the run at its first bottom-up pass,
  in gridlabd and here.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. A freezer without a house parent uses 120 V as its circuit voltage
   (gridlabd dereferences the missing circuit).
2. Random draws use the object's generator (see `residential.house`).

References
----------

- `arras-energy/gridlabd`: `module/residential/freezer.cpp`, `freezer.h`
- [Freezer](https://docs.gridlabd.us/index.html?owner=arras-energy&project=gridlabd&doc=/Module/Residential/Freezer.md)
"""

from typing import Any

from ._base import prop, keywords
from ._common import (TS_NEVER, TS_INVALID, TRL_DEMONSTRATED, BTUPHPW, KWPBTUPH, ResidentialError,
    msg, parent_of, object_state, object_rng, get_double, exp, sync_failed)
from .residential_enduse import ResidentialEnduse, EnduseMembers

S_OFF, S_ON = range(2)
"""Motor states"""

RHOWATER = 62.4
CWATER = 0.9994

class FreezerMembers(EnduseMembers): # pylint: disable=too-many-instance-attributes
    """The members of a freezer"""

    MAP = (
        *EnduseMembers.MAP,
        ("size", "size", "d"),
        ("rated_capacity", "rated_capacity", "d"),
        ("Tair", "temperature", "d"),
        ("Tset", "setpoint", "d"),
        ("thermostat_deadband", "deadband", "d"),
        ("last_time", "next_time", "t"),
        ("Qr", "output", "d"),
        ("Tevent", "event_temp", "d"),
        ("UA", "UA", "d"),
        ("motor_state", "state", "i"),
    )

    def __init__(self, model:Any, name:str):
        super().__init__(model, name)
        self.load.name = "freezer"
        for member in ("UAr", "UAf", "Tout", "Cf", "COPcoef", "power_factor"):
            setattr(self, member, 0.0)
        self.next_time = 0

class Freezer(ResidentialEnduse):
    """Behavior of class `freezer`"""

    NAME = "freezer"
    PARENT = "residential_enduse"
    PASSCONFIG = "PRETOPDOWN|BOTTOMUP|AUTOLOCK"
    TRL = TRL_DEMONSTRATED
    EVENTS = ("init", "presync", "sync")
    MEMBERS = FreezerMembers

    PROPERTIES = (
        ("size[cf]", "double", prop()),
        ("rated_capacity[Btu/h]", "double", prop()),
        ("temperature[degF]", "double", prop()),
        ("setpoint[degF]", "double", prop()),
        ("deadband[degF]", "double", prop()),
        ("next_time", "timestamp", prop()),
        ("output", "double", prop()),
        ("event_temp", "double", prop()),
        ("UA[Btu/degF/h]", "double", prop()),
        ("state", "enumeration", prop(None, "OFF", keywords=keywords(("OFF", S_OFF), ("ON", S_ON)))),
    )

    @classmethod
    def create(cls, model:Any, name:str, m:Any) -> None:
        super().create(model, name, m)
        msg(model, name).warning(f"explicit {cls.NAME} model is experimental")

    @classmethod
    def init_object(cls, model:Any, name:str, m:Any) -> bool|int:
        """`freezer::init()`"""
        msg(model, name).warning(f"This device, {name}, is considered very experimental and has not been validated.")
        rng = object_state(model, name).setdefault("rng", object_rng(model, name))
        def uniform(a:float, b:float) -> float:
            return a + (b - a)*rng.random()
        if m.size == 0:
            m.size = uniform(20, 40)
        if m.thermostat_deadband == 0:
            m.thermostat_deadband = uniform(2, 3)
        if m.Tset == 0:
            m.Tset = uniform(10, 20)
        if m.UA == 0:
            m.UA = 0.3
        if m.UAr == 0:
            m.UAr = m.UA + m.size/40*uniform(0.9, 1.1)
        if m.UAf == 0:
            m.UAf = uniform(0.9, 1.1)
        if m.COPcoef == 0:
            m.COPcoef = uniform(0.9, 1.1)
        if m.Tout == 0:
            m.Tout = 59.0
        if m.power_factor == 0:
            m.power_factor = 0.95
        parent = parent_of(model, name)
        if parent is None or model.objects[parent].oclass.find_property("air_temperature") is None:
            raise ResidentialError("Parent house of freezer lacks property 'air_temperature'")
        m.Tair = uniform(m.Tset - m.thermostat_deadband/2, m.Tset + m.thermostat_deadband/2)
        m.Cf = m.size/10.0 * RHOWATER * CWATER
        m.rated_capacity = BTUPHPW * m.size*10
        m.Qr = m.rated_capacity if rng.random() < 0.04 else 0
        m.load.total = complex(m.Qr * KWPBTUPH, 0)
        return super().init_object(model, name, m)

    @classmethod
    def _run(cls, model:Any, name:str, call:Any) -> int:
        m = cls.members(model, name)
        m.read()
        try:
            result = call(m)
        except Exception as err: # pylint: disable=broad-exception-caught
            sync_failed(model, name, err)
            return TS_INVALID
        m.write()
        return result

    @classmethod
    def presync(cls, model:Any, name:str, t:int) -> int:
        """`freezer::presync(obj->clock, t)`"""
        def call(m:Any) -> int:
            t0 = cls.clock(model, name, t)
            n_hours = (t - t0)/3600
            m.Tout = get_double(model, parent_of(model, name), "air_temperature")
            if n_hours > 0 and t0 > 0:
                cop = m.COPcoef*((-3.5/45)*(m.Tout - 70) + 4.5)
                m.load.heatgain = -((m.Tair - m.Tout) * exp(-(m.UAr + m.UAf)/m.Cf) + m.Tout - m.Tair) * m.Cf * n_hours + m.Qr * n_hours * cop
                if t == m.next_time:
                    m.Tair = m.Tevent
                else:
                    c1 = m.Cf/(m.UAr + m.UAf)
                    c2 = m.Tout - m.Qr/m.UAr
                    m.Tair = (m.Tair - c2)*exp(-n_hours/c1) + c2
                if m.Tair < 0 or m.Tair > 32:
                    msg(model, name).warning("freezer air temperature out of control")
                m.last_time = t
            return TS_NEVER
        return cls._run(model, name, call)

    @classmethod
    def sync(cls, model:Any, name:str, t:int) -> int:
        """`plc_freezer()` (the thermostat), then `freezer::sync(obj->clock, t)`"""
        def call(m:Any) -> int:
            t0 = cls.clock(model, name, t)
            cls.thermostat(m)
            result = cls.sync_object(model, name, m, t0, t)
            cls.set_clock(model, name, t)
            return result
        return cls._run(model, name, call)

    @classmethod
    def thermostat(cls, m:Any) -> None:
        """`freezer::thermostat()`"""
        ton = m.Tset + m.thermostat_deadband / 2
        toff = m.Tset - m.thermostat_deadband / 2
        if m.motor_state == S_OFF:
            if m.Tair >= ton:
                m.motor_state = S_ON
                m.Tevent = toff
            else:
                m.Tevent = ton
        elif m.motor_state == S_ON:
            if m.Tair <= toff:
                m.motor_state = S_OFF
                m.Tevent = ton
            else:
                m.Tevent = toff

    @classmethod
    def sync_object(cls, model:Any, name:str, m:Any, t0:int, t1:int) -> int:
        """`freezer::sync()`"""
        n_hours = (t1 - t0)/3600
        cop = m.COPcoef*((-3.5/45)*(m.Tout - 70) + 4.5)
        m.load.energy += m.load.total * n_hours
        if m.motor_state == S_ON:
            m.Qr = m.rated_capacity
        elif m.motor_state == S_OFF:
            m.Qr = 0
        else:
            raise ResidentialError("freezer motor state is ambiguous")
        m.load.total = complex(m.Qr * KWPBTUPH * cop, 0)
        v = cls.circuit_voltage(model, name)
        if (v if v is not None else 120.0) < 120.0 * 0.6:
            msg(model, name).verbose("freezer motor has stalled")
            m.motor_state = S_OFF
            m.Qr = 0
            return TS_NEVER
        raise ResidentialError("freezer control logic error, dt = 0")

__all__ = ["Freezer"]
