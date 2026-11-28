# pylint: disable=line-too-long
"""Class `microwave`: an explicit microwave oven model

Syntax
------

    object microwave {
        parent <house>;
        installed_power <real> kW;
        standby_power <real> kW;
        cycle_length <real> s;
        state {OFF,ON};
        // and the properties of residential_enduse
    }

Description
-----------

A `microwave` (experimental in gridlabd) is on at `installed_power` and
otherwise draws `standby_power` (0.01 kW), at power factor 0.95, with a
heat gain fraction of 0.25. Its demand (the loadshape output, not
published) is drawn between 0 and 0.1 when it is created.

- With `cycle_length` 0, it stays off for `15 * (1 - demand) / demand`
  seconds (gridlabd divides the 2520 s sum of its run times by the size
  of the array in bytes, 168) and then runs for a duration drawn from
  gridlabd's table of run times (30 s to 10 minutes); a circuit voltage
  below 0.25 V turns it off.
- With a `cycle_length`, it is on for `demand` of each cycle, from a
  random start.

When it initializes it checks its installed power (0 to 4 kW, warnings
outside 0.7 to 1.8 kW), standby power, and cycle length, and is attached
to its parent house's panel. When it synchronizes (bottom-up, from its
second step), it sets its voltage factor from its circuit voltage (120 V),
updates its state, sets its constant power part, updates the enduse, and
returns the next change as a soft event.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. A microwave without a house parent uses 120 V as its circuit voltage
   (gridlabd dereferences the missing circuit).
2. Random draws use the object's generator (see `residential.house`).

References
----------

- `arras-energy/gridlabd`: `module/residential/microwave.cpp`, `microwave.h`
- [Microwave](https://docs.gridlabd.us/index.html?owner=arras-energy&project=gridlabd&doc=/Module/Residential/Microwave.md)
"""

import math
from typing import Any

from ._base import prop, keywords
from ._common import (TS_NEVER, TRL_DEMONSTRATED, ResidentialError, enduse_sync_bottomup, msg, object_state, object_rng,
    set_power_factor)
from .residential_enduse import ResidentialEnduse, EnduseMembers

OFF, ON = range(2)
"""`state` values"""

RUN_TIMES = (30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 60, 60, 60, 60, 90, 90, 120, 150, 180, 450, 600)
"""Run times (s)"""

AVERAGE_RUN_TIME = 2520/(len(RUN_TIMES)*8)
"""gridlabd's `avgrt`: the sum of the run times over the size of the
array in bytes"""

class MicrowaveMembers(EnduseMembers):
    """The members of a microwave"""

    MAP = (
        *EnduseMembers.MAP,
        ("shape.analog_power", "installed_power", "d"),
        ("standby_power", "standby_power", "d"),
        ("circuit_split", "circuit_split", "d"),
        ("state", "state", "i"),
        ("cycle_time", "cycle_length", "d"),
        ("runtime", "runtime", "d"),
        ("state_time", "state_time", "d"),
    )

    def __init__(self, model:Any, name:str):
        super().__init__(model, name)
        self.load.name = "microwave"
        self.prev_demand = 0.0
        self.cycle_start = self.cycle_on = self.cycle_off = 0

def _random_demand(model:Any, name:str) -> float:
    rng = object_state(model, name).setdefault("rng", object_rng(model, name))
    return 0.1*rng.random()

class Microwave(ResidentialEnduse):
    """Behavior of class `microwave`"""

    NAME = "microwave"
    PARENT = "residential_enduse"
    PASSCONFIG = "BOTTOMUP|AUTOLOCK"
    TRL = TRL_DEMONSTRATED
    EVENTS = ("init", "sync")
    MEMBERS = MicrowaveMembers

    PROPERTIES = (
        ("installed_power[kW]", "double", prop("rated microwave power level")),
        ("standby_power[kW]", "double", prop("standby microwave power draw (unshaped only)", "0.01")),
        ("circuit_split", "double", prop()),
        ("state", "enumeration", prop("on/off state of the microwave", "OFF", keywords=keywords(("OFF", OFF), ("ON", ON)))),
        ("cycle_length[s]", "double", prop("length of the combined on/off cycle between uses")),
        ("runtime[s]", "double", prop("")),
        ("state_time[s]", "double", prop("")),
    )

    CREATE: dict[str,Any] = {
        **ResidentialEnduse.CREATE,
        "load.power": 0j,
        "load.admittance": 0j,
        "load.current": 0j,
        "load.total": 0j,
        "load.heatgain_fraction": 0.25,
        "load.power_factor": 0.95,
    }
    """`microwave::create()` on the inherited members"""

    @classmethod
    def create(cls, model:Any, name:str, m:Any) -> None:
        super().create(model, name, m)
        m.shape.load = _random_demand(model, name)
        msg(model, name).warning(f"explicit {cls.NAME} model is experimental")

    @classmethod
    def init_object(cls, model:Any, name:str, m:Any) -> bool|int:
        """`microwave::init()` (`init_noshape()`)"""
        warn = msg(model, name).warning
        if m.load.voltage_factor == 0:
            m.load.voltage_factor = 1.0
        power = m.shape.analog_power
        if power < 0:
            raise ResidentialError(f"microwave power must be positive (read as {power:f})")
        if power > 4.000:
            raise ResidentialError("microwave power can not exceed 4 kW (and most don't exceed 2 kW)")
        if power < 0.700:
            warn("microwave installed power is smaller than traditional microwave ovens")
        elif power > 1.800:
            warn("microwave installed power is greater than traditional microwave ovens")
        if m.standby_power < 0:
            warn("negative standby power, resetting to 1% of installed power")
            m.standby_power = power * 0.01
        elif m.standby_power > power:
            warn("standby power exceeds installed power, resetting to 1% of installed power")
            m.standby_power = power * 0.01
        if m.cycle_time < 0:
            raise ResidentialError("negative cycle_length is an invalid value")
        if m.cycle_time > 14400:
            warn("cycle_length is abnormally long and may give unusual results")
        warn(f"This device, {name}, is considered very experimental and has not been validated.")
        cls.update_state(model, name, m, 0.0)
        m.load.total = m.load.power = complex(m.standby_power, 0)
        return super().init_object(model, name, m)

    @classmethod
    def update_state_cycle(cls, model:Any, name:str, m:Any, t0:int, t1:int) -> int:
        """`microwave::update_state_cycle()`"""
        if m.shape.load == 0:
            m.state = OFF
            m.cycle_start = 0
            return TS_NEVER
        if m.shape.load == 1:
            m.state = ON
            m.cycle_start = 0
            return TS_NEVER
        if m.cycle_start == 0:
            rng = object_state(model, name).setdefault("rng", object_rng(model, name))
            off = m.cycle_time*rng.random()
            m.cycle_start = int(t1 + off)
            m.cycle_on = int((1 - m.shape.load) * m.cycle_time) + m.cycle_start
            m.cycle_off = int(m.cycle_time) + m.cycle_start
            m.state = OFF
            return m.cycle_on
        if t0 == m.cycle_on:
            m.state = ON
        if t0 == m.cycle_off:
            m.state = OFF
            m.cycle_start = m.cycle_off
        if t0 == m.cycle_start:
            m.cycle_on = int((1 - m.shape.load) * m.cycle_time) + m.cycle_start
            m.state = OFF
            m.cycle_off = int(m.cycle_time) + m.cycle_start
        return m.cycle_off if m.state == ON else m.cycle_on

    @classmethod
    def update_state(cls, model:Any, name:str, m:Any, dt:float) -> float:
        """`microwave::update_state()`"""
        if m.shape.load < 0.0:
            msg(model, name).error("microwave demand less than 0, reseting to zero")
            m.shape.load = 0.0
        if m.shape.load > 1.0:
            msg(model, name).error("microwave demand greater than 1, reseting to one")
            m.shape.load = 1.0
        if m.state == OFF:
            if m.state_time == 0 or m.prev_demand != m.shape.load:
                if m.shape.load != 0.0:
                    m.runtime = AVERAGE_RUN_TIME * (1 - m.shape.load) / m.shape.load
                else:
                    m.runtime = 0.0
                    return 0
                m.prev_demand = m.shape.load
                m.state_time = 0
            if m.state_time > m.runtime:
                m.state = ON
                rng = object_state(model, name).setdefault("rng", object_rng(model, name))
                m.runtime = RUN_TIMES[int(rng.random()*len(RUN_TIMES))]
                m.state_time = 0
            else:
                m.state_time += dt
        elif m.state == ON:
            m.runtime = math.floor(m.runtime)
            v = cls.circuit_voltage(model, name)
            if (v if v is not None else 120.0) < 0.25 or m.state_time > m.runtime:
                m.state = OFF
                m.state_time = 0
            else:
                m.state_time += dt
        else:
            raise ResidentialError("unknown microwave state")
        return m.runtime

    @classmethod
    def sync_object(cls, model:Any, name:str, m:Any, t0:int, t1:int) -> int:
        """`microwave::sync()`"""
        if t0 <= 0:
            return TS_NEVER
        v = cls.circuit_voltage(model, name)
        if v is not None:
            m.load.voltage_factor = v / 120
        super().sync_object(model, name, m, t0, t1)
        ct, dt = 0, 0.0
        if m.cycle_time > 0:
            ct = cls.update_state_cycle(model, name, m, t0, t1)
        else:
            dt = cls.update_state(model, name, m, float(t1 - t0))
        m.load.power = set_power_factor(m.shape.analog_power if m.state == ON else m.standby_power, m.load.power_factor)
        enduse_sync_bottomup(m.load, m.shape, t1)
        if m.cycle_time == 0:
            return -int(t1 + dt) if dt > 0 else TS_NEVER
        return TS_NEVER if ct == TS_NEVER else -ct

__all__ = ["Microwave"]
