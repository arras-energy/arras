# pylint: disable=line-too-long
"""Class `clotheswasher`: an explicit clothes washer model

Syntax
------

    object clotheswasher {
        parent <house>;
        motor_power <real> kW;
        demand <real> unit/day;
        queue <real> unit;
        queue_min <real> unit;
        queue_max <real> unit;
        normal_perc <real>;
        perm_press_perc <real>;
        NORMAL_PREWASH_POWER <real>; // W, and so on for each mode and phase
        NORMAL_PREWASH_ENERGY <real>; // W s, and so on for each mode and phase
        state {STOPPED,PREWASH,WASH,SPIN1,SPIN2,SPIN3,SPIN4};
        // and the properties of residential_enduse
    }

Description
-----------

A `clotheswasher` (experimental in gridlabd) accumulates laundry in its
`queue` at `demand` units a day. While stopped with more than one unit
queued, it draws a run probability between `queue_min` and `queue_max`
and starts when the draw exceeds the queue, taking one unit. A wash
runs through prewash, wash, and four spin phases (low, medium, and high
spins with washes between them), each lasting `ceil(ENERGY/POWER)`
seconds at `POWER` watts of the wash mode (`NORMAL`, `PERMPRESS`, or
`GENTLE`), with defaults of 20 W for 12 minutes (prewash), 40 W for 4
minutes (wash), 25 W for 2 minutes (small wash), and 60, 150, and 220 W
for 2 minutes (spins).

When it initializes it draws its motor power (0.1 to 0.75 kW) when not
given, uses a heat gain fraction of 0.5, and is attached to its parent
house's panel; its constant power part is set from the phase power at
unity power factor. Its bottom-up pass sets its voltage factor from its
circuit voltage (120 V), updates the queue and state, and returns the end
of the phase, or of the queue reaching one unit, as a soft event (none
when that is 2 hours or more away).

Caveats
-------

- gridlabd draws the wash mode as an integer uniform draw between 0 and
  1, which is 0, so every wash uses the `NORMAL` mode unless
  `normal_perc` is negative; `arras` keeps this.
- The third spin phase's changes do not shorten its first second as the
  other phases' do, as in gridlabd.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. Random draws use the object's generator (see `residential.house`).

References
----------

- `arras-energy/gridlabd`: `module/residential/clotheswasher.cpp`, `clotheswasher.h`
- [Clotheswasher](https://docs.gridlabd.us/index.html?owner=arras-energy&project=gridlabd&doc=/Module/Residential/Clotheswasher.md)
"""

import math
from typing import Any

from ._base import prop, keywords
from ._common import TS_NEVER, msg, rng_of, uniform
from .residential_enduse import ResidentialEnduse, EnduseMembers

STOPPED, RUNNING, STALLED, TRIPPED, PREWASH, WASH, SPIN1, SPIN2, SPIN3, SPIN4 = range(10)
"""`state` values"""

SPIN_LOW, SPIN_MEDIUM, SPIN_HIGH, SPIN_WASH, SMALLWASH = range(5)
"""`spin_mode` values"""

NORMAL, PERM_PRESS, GENTLE = range(3)
"""`wash_mode` values"""

MODES = ("NORMAL", "PERMPRESS", "GENTLE")
"""Prefixes of the members of each wash mode"""

PHASES = ("PREWASH", "WASH", "SPIN_LOW", "SPIN_MEDIUM", "SPIN_HIGH", "SMALLWASH")
"""Phases of each wash mode"""

DEFAULTS = {"PREWASH": (20, 12), "WASH": (40, 4), "SMALLWASH": (25, 2), "SPIN_LOW": (60, 2), "SPIN_MEDIUM": (150, 2), "SPIN_HIGH": (220, 2)}
"""Default power (W) and duration (minutes) of each phase"""

class ClotheswasherMembers(EnduseMembers): # pylint: disable=too-many-instance-attributes
    """The members of a clothes washer"""

    MAP = (
        *EnduseMembers.MAP,
        ("shape.analog_power", "motor_power", "d"),
        ("circuit_split", "circuit_split", "d"),
        ("enduse_queue", "queue", "d"),
        ("enduse_demand", "demand", "d"),
        ("load.energy", "energy_meter", "c"),
        ("stall_voltage", "stall_voltage", "d"),
        ("start_voltage", "start_voltage", "d"),
        ("clothesWasherPower", "clothesWasherPower", "d"),
        ("stall_impedance", "stall_impedance", "c"),
        ("trip_delay", "trip_delay", "d"),
        ("reset_delay", "reset_delay", "d"),
        ("Is_on", "Is_on", "d"),
        ("normal_perc", "normal_perc", "d"),
        ("perm_press_perc", "perm_press_perc", "d"),
        ("NORMAL_PREWASH_POWER", "NORMAL_PREWASH_POWER", "d"),
        ("NORMAL_WASH_POWER", "NORMAL_WASH_POWER", "d"),
        ("NORMAL_SPIN_LOW_POWER", "NORMAL_SPIN_LOW_POWER", "d"),
        ("NORMAL_SPIN_MEDIUM_POWER", "NORMAL_SPIN_MEDIUM_POWER", "d"),
        ("NORMAL_SPIN_HIGH_POWER", "NORMAL_SPIN_HIGH_POWER", "d"),
        ("NORMAL_SMALLWASH_POWER", "NORMAL_SMALLWASH_POWER", "d"),
        ("NORMAL_PREWASH_ENERGY", "NORMAL_PREWASH_ENERGY", "d"),
        ("NORMAL_WASH_ENERGY", "NORMAL_WASH_ENERGY", "d"),
        ("NORMAL_SPIN_LOW_ENERGY", "NORMAL_SPIN_LOW_ENERGY", "d"),
        ("NORMAL_SPIN_MEDIUM_ENERGY", "NORMAL_SPIN_MEDIUM_ENERGY", "d"),
        ("NORMAL_SPIN_HIGH_ENERGY", "NORMAL_SPIN_HIGH_ENERGY", "d"),
        ("NORMAL_SMALLWASH_ENERGY", "NORMAL_SMALLWASH_ENERGY", "d"),
        ("PERMPRESS_PREWASH_POWER", "PERMPRESS_PREWASH_POWER", "d"),
        ("PERMPRESS_WASH_POWER", "PERMPRESS_WASH_POWER", "d"),
        ("PERMPRESS_SPIN_LOW_POWER", "PERMPRESS_SPIN_LOW_POWER", "d"),
        ("PERMPRESS_SPIN_MEDIUM_POWER", "PERMPRESS_SPIN_MEDIUM_POWER", "d"),
        ("PERMPRESS_SPIN_HIGH_POWER", "PERMPRESS_SPIN_HIGH_POWER", "d"),
        ("PERMPRESS_SMALLWASH_POWER", "PERMPRESS_SMALLWASH_POWER", "d"),
        ("PERMPRESS_PREWASH_ENERGY", "PERMPRESS_PREWASH_ENERGY", "d"),
        ("PERMPRESS_WASH_ENERGY", "PERMPRESS_WASH_ENERGY", "d"),
        ("PERMPRESS_SPIN_LOW_ENERGY", "PERMPRESS_SPIN_LOW_ENERGY", "d"),
        ("PERMPRESS_SPIN_MEDIUM_ENERGY", "PERMPRESS_SPIN_MEDIUM_ENERGY", "d"),
        ("PERMPRESS_SPIN_HIGH_ENERGY", "PERMPRESS_SPIN_HIGH_ENERGY", "d"),
        ("PERMPRESS_SMALLWASH_ENERGY", "PERMPRESS_SMALLWASH_ENERGY", "d"),
        ("GENTLE_PREWASH_POWER", "GENTLE_PREWASH_POWER", "d"),
        ("GENTLE_WASH_POWER", "GENTLE_WASH_POWER", "d"),
        ("GENTLE_SPIN_LOW_POWER", "GENTLE_SPIN_LOW_POWER", "d"),
        ("GENTLE_SPIN_MEDIUM_POWER", "GENTLE_SPIN_MEDIUM_POWER", "d"),
        ("GENTLE_SPIN_HIGH_POWER", "GENTLE_SPIN_HIGH_POWER", "d"),
        ("GENTLE_SMALLWASH_POWER", "GENTLE_SMALLWASH_POWER", "d"),
        ("GENTLE_PREWASH_ENERGY", "GENTLE_PREWASH_ENERGY", "d"),
        ("GENTLE_WASH_ENERGY", "GENTLE_WASH_ENERGY", "d"),
        ("GENTLE_SPIN_LOW_ENERGY", "GENTLE_SPIN_LOW_ENERGY", "d"),
        ("GENTLE_SPIN_MEDIUM_ENERGY", "GENTLE_SPIN_MEDIUM_ENERGY", "d"),
        ("GENTLE_SPIN_HIGH_ENERGY", "GENTLE_SPIN_HIGH_ENERGY", "d"),
        ("GENTLE_SMALLWASH_ENERGY", "GENTLE_SMALLWASH_ENERGY", "d"),
        ("queue_min", "queue_min", "d"),
        ("queue_max", "queue_max", "d"),
        ("clotheswasher_run_prob", "clotheswasher_run_prob", "d"),
        ("state", "state", "i"),
        ("spin_mode", "spin_mode", "i"),
        ("wash_mode", "wash_mode", "i"),
    )

    def __init__(self, model:Any, name:str):
        super().__init__(model, name)
        self.load.name = "clotheswasher"
        self.cycle_time = 0.0
        self.starttime = False
        self.new_running_state = False

class Clotheswasher(ResidentialEnduse):
    """Behavior of class `clotheswasher`"""

    NAME = "clotheswasher"
    PARENT = "residential_enduse"
    PASSCONFIG = "PRETOPDOWN|BOTTOMUP|AUTOLOCK"
    EVENTS = ("init", "sync")
    MEMBERS = ClotheswasherMembers

    PROPERTIES = (
        ("motor_power[kW]", "double", prop()),
        ("circuit_split", "double", prop()),
        ("queue[unit]", "double", prop("the total laundry accumulated")),
        ("demand[unit/day]", "double", prop("the amount of laundry accumulating daily")),
        ("energy_meter[kWh]", "complex", prop()),
        ("stall_voltage[V]", "double", prop()),
        ("start_voltage[V]", "double", prop()),
        ("clothesWasherPower", "double", prop()),
        ("stall_impedance[Ohm]", "complex", prop()),
        ("trip_delay[s]", "double", prop()),
        ("reset_delay[s]", "double", prop()),
        ("Is_on", "double", prop()),
        ("normal_perc", "double", prop()),
        ("perm_press_perc", "double", prop()),
        ("NORMAL_PREWASH_POWER", "double", prop()),
        ("NORMAL_WASH_POWER", "double", prop()),
        ("NORMAL_SPIN_LOW_POWER", "double", prop()),
        ("NORMAL_SPIN_MEDIUM_POWER", "double", prop()),
        ("NORMAL_SPIN_HIGH_POWER", "double", prop()),
        ("NORMAL_SMALLWASH_POWER", "double", prop()),
        ("NORMAL_PREWASH_ENERGY", "double", prop()),
        ("NORMAL_WASH_ENERGY", "double", prop()),
        ("NORMAL_SPIN_LOW_ENERGY", "double", prop()),
        ("NORMAL_SPIN_MEDIUM_ENERGY", "double", prop()),
        ("NORMAL_SPIN_HIGH_ENERGY", "double", prop()),
        ("NORMAL_SMALLWASH_ENERGY", "double", prop()),
        ("PERMPRESS_PREWASH_POWER", "double", prop()),
        ("PERMPRESS_WASH_POWER", "double", prop()),
        ("PERMPRESS_SPIN_LOW_POWER", "double", prop()),
        ("PERMPRESS_SPIN_MEDIUM_POWER", "double", prop()),
        ("PERMPRESS_SPIN_HIGH_POWER", "double", prop()),
        ("PERMPRESS_SMALLWASH_POWER", "double", prop()),
        ("PERMPRESS_PREWASH_ENERGY", "double", prop()),
        ("PERMPRESS_WASH_ENERGY", "double", prop()),
        ("PERMPRESS_SPIN_LOW_ENERGY", "double", prop()),
        ("PERMPRESS_SPIN_MEDIUM_ENERGY", "double", prop()),
        ("PERMPRESS_SPIN_HIGH_ENERGY", "double", prop()),
        ("PERMPRESS_SMALLWASH_ENERGY", "double", prop()),
        ("GENTLE_PREWASH_POWER", "double", prop()),
        ("GENTLE_WASH_POWER", "double", prop()),
        ("GENTLE_SPIN_LOW_POWER", "double", prop()),
        ("GENTLE_SPIN_MEDIUM_POWER", "double", prop()),
        ("GENTLE_SPIN_HIGH_POWER", "double", prop()),
        ("GENTLE_SMALLWASH_POWER", "double", prop()),
        ("GENTLE_PREWASH_ENERGY", "double", prop()),
        ("GENTLE_WASH_ENERGY", "double", prop()),
        ("GENTLE_SPIN_LOW_ENERGY", "double", prop()),
        ("GENTLE_SPIN_MEDIUM_ENERGY", "double", prop()),
        ("GENTLE_SPIN_HIGH_ENERGY", "double", prop()),
        ("GENTLE_SMALLWASH_ENERGY", "double", prop()),
        ("queue_min[unit]", "double", prop()),
        ("queue_max[unit]", "double", prop()),
        ("clotheswasher_run_prob", "double", prop()),
        ("state", "enumeration", prop(None, "STOPPED", keywords=keywords(("STOPPED", STOPPED), ("PREWASH", PREWASH), ("WASH", WASH), ("SPIN1", SPIN1), ("SPIN2", SPIN2), ("SPIN3", SPIN3), ("SPIN4", SPIN4)))),
        ("spin_mode", "enumeration", prop(None, "SPIN_LOW", keywords=keywords(("SPIN_LOW", SPIN_LOW), ("SPIN_MEDIUM", SPIN_MEDIUM), ("SPIN_HIGH", SPIN_HIGH), ("SPIN_WASH", SPIN_WASH), ("SMALLWASH", SMALLWASH)))),
        ("wash_mode", "enumeration", prop(None, "NORMAL", keywords=keywords(("NORMAL", NORMAL), ("PERM_PRESS", PERM_PRESS), ("GENTLE", GENTLE)))),
    )

    CREATE: dict[str,Any] = {
        **ResidentialEnduse.CREATE,
        "load.power": 0j,
        "load.admittance": 0j,
        "load.current": 0j,
        "load.total": 0j,
        "load.voltage_factor": 1.0,
        "load.power_factor": 0.95,
        "load.power_fraction": 1.0,
    }
    """`clotheswasher::create()` on the inherited members"""

    @classmethod
    def create(cls, model:Any, name:str, m:Any) -> None:
        super().create(model, name, m)
        msg(model, name).warning(f"explicit {cls.NAME} model is experimental")

    @classmethod
    def init_object(cls, model:Any, name:str, m:Any) -> bool|int:
        """`clotheswasher::init()`"""
        if m.shape.analog_power == 0:
            m.shape.analog_power = uniform(model, name, 0.100, 0.750)
        if m.load.heatgain_fraction == 0:
            m.load.heatgain_fraction = 0.5
        if m.load.power_factor == 0:
            m.load.power_factor = 0.95
        if m.shape.analog_power < 0.1:
            msg(model, name).error("clotheswasher motor is undersized, using 500W motor")
            m.shape.analog_power = 0.5
        res = super().init_object(model, name, m)
        m.Is_on = 0
        for mode in MODES:
            for phase, (power, minutes) in DEFAULTS.items():
                if getattr(m, f"{mode}_{phase}_ENERGY") == 0:
                    setattr(m, f"{mode}_{phase}_ENERGY", power*minutes*60)
            for phase, (power, minutes) in DEFAULTS.items():
                if getattr(m, f"{mode}_{phase}_POWER") == 0:
                    setattr(m, f"{mode}_{phase}_POWER", power)
        if m.normal_perc == 0:
            m.normal_perc = 0.5
        if m.perm_press_perc == 0:
            m.perm_press_perc = 0.8
        return res

    @staticmethod
    def phase(m:Any, phase:str, energy_phase:str|None=None, factor:float=1.0) -> None:
        """Start a phase of the current wash mode"""
        prefix = MODES[m.wash_mode] if 0 <= m.wash_mode < len(MODES) else None
        if prefix is None:
            return
        power = getattr(m, f"{prefix}_{phase}_POWER")
        m.cycle_time = math.ceil(getattr(m, f"{prefix}_{energy_phase or phase}_ENERGY")*factor/power) if power else math.nan
        m.clothesWasherPower = power

    @classmethod
    def sync_object(cls, model:Any, name:str, m:Any, t0:int, t1:int) -> int:
        """`clotheswasher::sync()`"""
        t2 = super().sync_object(model, name, m, t0, t1)
        v = cls.circuit_voltage(model, name)
        if v is not None:
            m.load.voltage_factor = v / 120
        dt = float(t1 - t0) if t0 > 0 else 0.0
        m.starttime = t0 == t1
        dt = cls.update_state(model, name, m, dt)
        if dt >= 7200:
            return TS_NEVER
        if t2 > int(dt + t1):
            return -int(dt + t1) if dt > 0 else TS_NEVER
        return t2

    @classmethod
    def update_state(cls, model:Any, name:str, m:Any, dt:float) -> float: # pylint: disable=too-many-branches,too-many-statements
        """`clotheswasher::update_state()`"""
        phase = cls.phase
        m.enduse_queue += m.enduse_demand * dt/3600/24
        done = m.cycle_time <= 0
        if m.state == STOPPED:
            if m.enduse_queue > 1:
                m.clotheswasher_run_prob = uniform(model, name, m.queue_min, m.queue_max)
            if 1 < m.enduse_queue < m.clotheswasher_run_prob:
                temp_rand = int(rng_of(model, name).random())
                if temp_rand <= m.normal_perc:
                    m.wash_mode = NORMAL
                elif temp_rand <= m.perm_press_perc:
                    m.wash_mode = PERM_PRESS
                else:
                    m.wash_mode = GENTLE
                phase(m, "PREWASH")
                m.state = PREWASH
                m.enduse_queue -= 1
                m.Is_on = 1
                m.new_running_state = True
        elif m.state == PREWASH and done:
            m.state = WASH
            phase(m, "WASH")
            m.new_running_state = True
        elif m.state == WASH and done:
            m.state = SPIN1
            m.spin_mode = SPIN_LOW
            phase(m, "SPIN_LOW")
            m.new_running_state = True
        elif m.state in (SPIN1, SPIN2) and done:
            if m.spin_mode == SPIN_LOW:
                m.spin_mode = SPIN_MEDIUM
                phase(m, "SPIN_MEDIUM")
            elif m.spin_mode == SPIN_MEDIUM:
                m.spin_mode = SPIN_HIGH
                phase(m, "SPIN_HIGH")
            elif m.spin_mode in (SPIN_HIGH, SPIN_WASH): # SPIN_HIGH falls through to SPIN_WASH in gridlabd
                m.state = SPIN2 if m.state == SPIN1 else SPIN3
                m.spin_mode = SPIN_LOW
                phase(m, "SPIN_LOW")
            m.new_running_state = True
        elif m.state == SPIN3 and done:
            if m.spin_mode == SPIN_LOW:
                m.spin_mode = SPIN_MEDIUM
                phase(m, "SPIN_MEDIUM")
            elif m.spin_mode == SPIN_MEDIUM:
                m.spin_mode = SMALLWASH
                phase(m, "SMALLWASH")
            elif m.spin_mode == SMALLWASH:
                m.state = SPIN4
                m.spin_mode = SPIN_LOW
                phase(m, "SPIN_LOW")
        elif m.state == SPIN4 and done:
            if m.spin_mode == SPIN_LOW:
                m.spin_mode = SPIN_MEDIUM
                phase(m, "SPIN_MEDIUM")
            elif m.spin_mode == SPIN_MEDIUM:
                m.spin_mode = SPIN_HIGH
                phase(m, "SPIN_HIGH", factor=3)
            elif m.spin_mode == SPIN_HIGH:
                m.spin_mode = SMALLWASH
                phase(m, "SMALLWASH")
            elif m.spin_mode == SMALLWASH:
                m.state = STOPPED
                m.cycle_time = 0
                m.clothesWasherPower = 0
                m.Is_on = 0
            m.new_running_state = True
        if m.state == STOPPED:
            m.load.power = m.load.current = m.load.admittance = 0j
            if m.enduse_demand == 0:
                dt = 0 if m.starttime else 3600
            else:
                dt = 0 if m.enduse_queue >= 1 else ((1 - m.enduse_queue)*3600)/(m.enduse_demand*24)
        else:
            if m.new_running_state:
                m.new_running_state = False
                m.cycle_time -= 1
            else:
                m.cycle_time -= dt
            m.load.power = complex(m.clothesWasherPower/1000, 0)
            m.load.current = 0j
            m.load.admittance = 0j
            dt = m.cycle_time
        m.load.total = m.load.power
        if 0 < dt < 1:
            dt = 1
        return dt

__all__ = ["Clotheswasher"]
