# pylint: disable=line-too-long
"""Class `appliance`: a load with states, durations, and transitions

Syntax
------

    object appliance {
        parent <house>;
        durations "<d0> <d1> ...";
        transitions "<p0> <p1> ...";          // or one row per state
        powers "<S0> <S1> ...";               // kVA
        impedances "<Z0> <Z1> ...";
        currents "<I0> <I1> ...";
        heatgains "<H0> <H1> ...";
        // and the properties of residential_enduse
    }

Description
-----------

An `appliance` is an experimental `residential_enduse` that moves through
`n` states, each with its own constant power, current, and impedance
(`powers`, `currents`, `impedances`, complex arrays of one row of `n`
values) and heat gain (`heatgains`). `durations` (one row of `n` seconds)
and `transitions` (one row of `n` probabilities, or `n` rows of `n` for a
matrix of transitions) say when it leaves its state:

- with an infinite (`inf` or `nan`) transition value, after the state's
  duration;
- else with that probability, at a random time within the duration, or
  otherwise not before the end of the duration, when the draw is made
  again.

With one row of transitions the next state is the following one
(cyclically), with a matrix the next state is drawn from the state's row.
The appliance warns at initialization that it is experimental, checks the
array sizes (empty power, current, impedance, and heat gain arrays are
zeros), and is attached to its parent house's panel. It works in its
`precommit` handler (the transitions) and its top-down pass, which
returns the next transition time (negative for an unscheduled one).

Caveats
-------

- The appliance's loads change only at its first transition; its enduse
  total is not computed (as in gridlabd, which does not call
  `gl_enduse_sync()`), so the house panel adds its ZIP parts to the meter
  but not to `panel.power`.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. Random draws use the object's generator (see `residential.house`).

References
----------

- `arras-energy/gridlabd`: `module/residential/appliance.cpp`, `appliance.h`
- [Appliance](https://docs.gridlabd.us/index.html?owner=arras-energy&project=gridlabd&doc=/Module/Residential/Appliance.md)
"""

import math
from typing import Any

from ._base import prop
from ._common import TS_NEVER, TS_INVALID, msg, object_state, object_rng, get_text, parse_array, sync_failed
from .residential_enduse import ResidentialEnduse, EnduseMembers

class ApplianceMembers(EnduseMembers):
    """The members of an appliance"""

    def __init__(self, model:Any, name:str):
        super().__init__(model, name)
        self.state = 0
        self.n_states = 0
        self.next_t = 0
        self.arrays: dict[str,list[list[Any]]] = {}

class Appliance(ResidentialEnduse):
    """Behavior of class `appliance`"""

    NAME = "appliance"
    PARENT = "residential_enduse"
    PASSCONFIG = "PRETOPDOWN|AUTOLOCK"
    EVENTS = ("init", "precommit", "presync")
    MEMBERS = ApplianceMembers

    PROPERTIES = (
        ("powers", "complex_array", prop()),
        ("impedances", "complex_array", prop()),
        ("currents", "complex_array", prop()),
        ("durations", "double_array", prop()),
        ("transitions", "double_array", prop()),
        ("heatgains", "double_array", prop()),
    )

    @classmethod
    def init_object(cls, model:Any, name:str, m:Any) -> bool|int: # pylint: disable=too-many-branches
        """`appliance::init()`"""
        from ._common import ResidentialError # pylint: disable=import-outside-toplevel
        msg(model, name).warning(f"This device, {name}, is considered very experimental and has not been validated.")
        arrays = {}
        for prop_, kind in (("powers", complex), ("impedances", complex), ("currents", complex),
                ("durations", float), ("transitions", float), ("heatgains", float)):
            arrays[prop_] = parse_array(get_text(model, name, prop_), kind)
        duration = arrays["durations"]
        if len(duration) != 1:
            raise ResidentialError(f"duration must have 1 rows (it has {len(duration)})")
        n = m.n_states = len(duration[0])
        if m.state < 0 or m.state >= n:
            raise ResidentialError(f"initial state must be between 0 and {n-1}, inclusive")
        transition = arrays["transitions"]
        if (len(transition) not in (1, n)) or any(len(row) != n for row in transition):
            raise ResidentialError(f"transition must have either 1r x {n}c or {n}r x {n}c (it is {len(transition)}r c {len(transition[0]) if transition else 0}c)")
        for prop_, label_ in (("impedances", "impedance"), ("currents", "current"), ("powers", "power"), ("heatgains", "current")):
            if not arrays[prop_]:
                arrays[prop_] = [[0j if prop_ != "heatgains" else 0.0]*n]
            rows = arrays[prop_]
            if len(rows) != 1 or len(rows[0]) != n:
                raise ResidentialError(f"{label_} must 1r x {n}c (it is {len(rows)}r x {len(rows[0])}c)")
        m.arrays = arrays
        cls.update_next_t(model, name, m, model.globals.getvalue("clock"))
        return super().init_object(model, name, m)

    @classmethod
    def update_next_t(cls, model:Any, name:str, m:Any, now:int) -> None:
        """`appliance::update_next_t()`"""
        rng = object_state(model, name).setdefault("rng", object_rng(model, name))
        probability = m.arrays["transitions"][0][m.state]
        duration = m.arrays["durations"][0][m.state]
        if not math.isfinite(probability):
            m.next_t = now + int(duration)
        elif rng.random() < probability:
            m.next_t = now + int(1 + (duration - 1)*rng.random())
        else:
            m.next_t = -(now + int(duration))

    @classmethod
    def update_power(cls, m:Any) -> None:
        """`appliance::update_power()`"""
        z = m.arrays["impedances"][0][m.state]
        m.load.admittance = 0j if abs(z) == 0 else 1/z
        m.load.current = m.arrays["currents"][0][m.state]
        m.load.power = m.arrays["powers"][0][m.state]
        m.load.heatgain = m.arrays["heatgains"][0][m.state]

    @classmethod
    def update_state(cls, model:Any, name:str, m:Any) -> None:
        """`appliance::update_state()`"""
        transition = m.arrays["transitions"]
        if len(transition) <= 1:
            m.state = (m.state + 1) % m.n_states
        else:
            rng = object_state(model, name).setdefault("rng", object_rng(model, name))
            rn = rng.random()
            for n, p in enumerate(transition[m.state]):
                rn -= p
                if rn < 0:
                    m.state = n
                    break
        cls.update_power(m)

    @classmethod
    def precommit(cls, model:Any, name:str, t:int) -> int:
        """`appliance::precommit()`: `TS_NEVER`, or `TS_INVALID` for a
        missed transition"""
        m = cls.members(model, name)
        m.read()
        try:
            now = t
            result = TS_NEVER
            if now == abs(m.next_t):
                cls.update_state(model, name, m)
                cls.update_next_t(model, name, m, now)
            elif m.next_t < 0:
                if now > -m.next_t:
                    cls.update_next_t(model, name, m, now)
            elif now > m.next_t:
                msg(model, name).error(f"{name}: transition at {m.next_t} missed")
                result = TS_INVALID
        except Exception as err: # pylint: disable=broad-exception-caught
            sync_failed(model, name, err)
            return TS_INVALID
        m.write()
        return result

    @classmethod
    def presync(cls, model:Any, name:str, t:int) -> int: # pylint: disable=unused-argument
        """`appliance::presync()`: the next transition time"""
        m = cls.members(model, name)
        return m.next_t if m.next_t != 0 else TS_NEVER

__all__ = ["Appliance"]
