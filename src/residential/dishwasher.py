# pylint: disable=line-too-long
"""Class `dishwasher`: an explicit dishwasher model

Syntax
------

    object dishwasher {
        parent <house>;
        control_power <real> W;
        dishwasher_coil_power_1 <real> W;
        dishwasher_coil_power_2 <real> W;
        dishwasher_coil_power_3 <real> W;
        motor_power <real> W;
        energy_baseline <real> kWh;
        daily_dishwasher_demand <real> kWh;
        Heateddry_option_check {TRUE,FALSE};
        state {STOPPED,STALLED,TRIPPED,MOTOR_ONLY,MOTOR_COIL_ONLY,COIL_ONLY,CONTROL_ONLY,HEATEDDRY_ONLY};
        // and the properties of residential_enduse
    }

Description
-----------

A `dishwasher` (experimental in gridlabd) accumulates loads in its
`queue` at `daily_dishwasher_demand` a day. While stopped with more than
one load queued, it draws a run probability between `queue_min` (0) and
`queue_max` (2) and starts when the draw exceeds the queue, taking one
load and needing `energy_baseline` (with heated drying) or 66% of it.
A wash steps through control, motor, coil, motor and coil, and heated
dry phases, each lasting one of gridlabd's pulse intervals (8 s to 1150
s), until it has used the energy it needs; the motor is a constant power
load at power factor 0.95, the coils and controls constant impedance
loads. A circuit voltage below `stall_voltage` stalls it (an impedance
load of `stall_impedance`) and it trips after `trip_delay`, resetting
after `reset_delay`.

When it initializes it sets its powers (controls 10 W, coils 580, 695,
and 950 W, motor 250 W), pulse intervals, queue (1), breaker (30 A),
heat fraction (0.2), and stall voltage (60% of 240 V), and is attached to
its parent house's panel. Its bottom-up pass adds the energy used since
the step before the last to `energy` and updates its state.

Caveats
-------

- gridlabd's `dishwasher::init()` attaches the dishwasher to its house
  twice, so the house panel carries its load on two circuits; `arras`
  keeps this.
- The dishwasher's events (from the end of a phase) are never earlier
  than the core's `TS_NEVER`, so it is updated only when other objects
  advance the clock, and with the time step before the last, as in
  gridlabd.
- With no `energy_baseline`, a wash ends at the first update after it
  starts; with no `daily_dishwasher_demand`, the queue stays at 1 and no
  wash starts.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. A dishwasher without a house parent does not stall (gridlabd
   dereferences the missing circuit).
2. Random draws use the object's generator (see `residential.house`).

References
----------

- `arras-energy/gridlabd`: `module/residential/dishwasher.cpp`, `dishwasher.h`
- [Dishwasher](https://docs.gridlabd.us/index.html?owner=arras-energy&project=gridlabd&doc=/Module/Residential/Dishwasher.md)
"""

from typing import Any

from ._base import prop, keywords
from ._common import TS_ZERO, EUC_IS220, ResidentialError, msg, uniform, set_power_factor, cdiv
from .residential_enduse import ResidentialEnduse, EnduseMembers

STOPPED, STALLED, TRIPPED, COIL_ONLY, MOTOR_COIL_ONLY, MOTOR_ONLY, CONTROL_ONLY, HEATEDDRY_ONLY = range(8)
"""`state` values"""

PULSE_INTERVALS = (8, 18, 21, 28, 38, 50, 65, 118, 150, 220, 320, 355, 460, 580, 615, 780, 800, 950, 1150)
"""Pulse intervals (s)"""

CHECKS = (*(f"control_check{n}" for n in range(1, 13)), *(f"motor_only_check{n}" for n in range(1, 10)),
    "motor_coil_only_check1", "motor_coil_only_check2", "heateddry_check1", "heateddry_check2",
    "coil_only_check1", "coil_only_check2", "coil_only_check3")
"""Phase flags cleared when a wash ends"""

class DishwasherMembers(EnduseMembers): # pylint: disable=too-many-instance-attributes
    """The members of a dishwasher"""

    MAP = (
        *EnduseMembers.MAP,
        ("coil_power_0", "control_power", "d"),
        ("coil_power_1", "dishwasher_coil_power_1", "d"),
        ("coil_power_2", "dishwasher_coil_power_2", "d"),
        ("coil_power_3", "dishwasher_coil_power_3", "d"),
        ("motor_power", "motor_power", "d"),
        ("circuit_split", "circuit_split", "d"),
        ("enduse_queue", "queue", "d"),
        ("stall_voltage", "stall_voltage", "d"),
        ("start_voltage", "start_voltage", "d"),
        ("stall_impedance", "stall_impedance", "c"),
        ("trip_delay", "trip_delay", "d"),
        ("reset_delay", "reset_delay", "d"),
        ("total_power", "total_power", "d"),
        ("state", "state", "i"),
        ("energy_baseline", "energy_baseline", "d"),
        ("energy_used", "energy_used", "d"),
        ("control_check1", "control_check1", "i"),
        ("control_check2", "control_check2", "i"),
        ("control_check3", "control_check3", "i"),
        ("control_check4", "control_check4", "i"),
        ("control_check5", "control_check5", "i"),
        ("control_check6", "control_check6", "i"),
        ("control_check7", "control_check7", "i"),
        ("control_check8", "control_check8", "i"),
        ("control_check9", "control_check9", "i"),
        ("control_check10", "control_check10", "i"),
        ("control_check11", "control_check11", "i"),
        ("control_check12", "control_check12", "i"),
        ("control_check_temp", "control_check_temp", "i"),
        ("motor_only_check1", "motor_only_check1", "i"),
        ("motor_only_check2", "motor_only_check2", "i"),
        ("motor_only_check3", "motor_only_check3", "i"),
        ("motor_only_check4", "motor_only_check4", "i"),
        ("motor_only_check5", "motor_only_check5", "i"),
        ("motor_only_check6", "motor_only_check6", "i"),
        ("motor_only_check7", "motor_only_check7", "i"),
        ("motor_only_check8", "motor_only_check8", "i"),
        ("motor_only_check9", "motor_only_check9", "i"),
        ("motor_only_temp1", "motor_only_temp1", "i"),
        ("motor_only_temp2", "motor_only_temp2", "i"),
        ("motor_coil_only_check1", "motor_coil_only_check1", "i"),
        ("motor_coil_only_check2", "motor_coil_only_check2", "i"),
        ("heateddry_check1", "heateddry_check1", "i"),
        ("heateddry_check2", "heateddry_check2", "i"),
        ("coil_only_check1", "coil_only_check1", "i"),
        ("coil_only_check2", "coil_only_check2", "i"),
        ("coil_only_check3", "coil_only_check3", "i"),
        ("Heateddry_option_check", "Heateddry_option_check", "i"),
        ("queue_min", "queue_min", "d"),
        ("queue_max", "queue_max", "d"),
        ("pulse_interval_0", "pulse_interval_1", "d"),
        ("pulse_interval_1", "pulse_interval_2", "d"),
        ("pulse_interval_2", "pulse_interval_3", "d"),
        ("pulse_interval_3", "pulse_interval_4", "d"),
        ("pulse_interval_4", "pulse_interval_5", "d"),
        ("pulse_interval_5", "pulse_interval_6", "d"),
        ("pulse_interval_6", "pulse_interval_7", "d"),
        ("pulse_interval_7", "pulse_interval_8", "d"),
        ("pulse_interval_8", "pulse_interval_9", "d"),
        ("pulse_interval_9", "pulse_interval_10", "d"),
        ("pulse_interval_10", "pulse_interval_11", "d"),
        ("pulse_interval_11", "pulse_interval_12", "d"),
        ("pulse_interval_12", "pulse_interval_13", "d"),
        ("pulse_interval_13", "pulse_interval_14", "d"),
        ("pulse_interval_14", "pulse_interval_15", "d"),
        ("pulse_interval_15", "pulse_interval_16", "d"),
        ("pulse_interval_16", "pulse_interval_17", "d"),
        ("pulse_interval_17", "pulse_interval_18", "d"),
        ("pulse_interval_18", "pulse_interval_19", "d"),
        ("dishwasher_run_prob", "dishwasher_run_prob", "d"),
        ("energy_needed", "energy_needed", "d"),
        ("dishwasher_demand", "dishwasher_demand", "d"),
        ("daily_dishwasher_demand", "daily_dishwasher_demand", "d"),
        ("actual_dishwasher_demand", "actual_dishwasher_demand", "d"),
        ("motor_on_off", "motor_on_off", "d"),
        ("motor_coil_on_off", "motor_coil_on_off", "d"),
        ("is_240", "is_240", "i"),
    )

    def __init__(self, model:Any, name:str):
        super().__init__(model, name)
        self.load.name = "dishwasher"
        for member in ("count_motor_only", "count_motor_only1", "count_motor_only_25", "count_coil_only", "count_motor_only_68",
                "count_control_only", "count_control_only1", "cycle_duration", "cycle_time", "state_time", "heat_fraction",
                "both_coils_on_off"):
            setattr(self, member, 0.0)
        self.new_running_state = False
        self.last_t = 0

class Dishwasher(ResidentialEnduse):
    """Behavior of class `dishwasher`"""

    NAME = "dishwasher"
    PARENT = "residential_enduse"
    PASSCONFIG = "PRETOPDOWN|BOTTOMUP|AUTOLOCK"
    EVENTS = ("init", "sync")
    MEMBERS = DishwasherMembers

    PROPERTIES = (
        ("control_power[W]", "double", prop()),
        ("dishwasher_coil_power_1[W]", "double", prop()),
        ("dishwasher_coil_power_2[W]", "double", prop()),
        ("dishwasher_coil_power_3[W]", "double", prop()),
        ("motor_power[W]", "double", prop()),
        ("circuit_split", "double", prop()),
        ("queue[unit]", "double", prop("number of loads accumulated")),
        ("stall_voltage[V]", "double", prop()),
        ("start_voltage[V]", "double", prop()),
        ("stall_impedance[Ohm]", "complex", prop()),
        ("trip_delay[s]", "double", prop()),
        ("reset_delay[s]", "double", prop()),
        ("total_power[W]", "double", prop()),
        ("state", "enumeration", prop(None, "STOPPED", keywords=keywords(("STOPPED", 0), ("STALLED", 1), ("TRIPPED", 2), ("MOTOR_ONLY", 5), ("MOTOR_COIL_ONLY", 4), ("COIL_ONLY", 3), ("CONTROL_ONLY", 6), ("HEATEDDRY_ONLY", 7)))),
        ("energy_baseline[kWh]", "double", prop()),
        ("energy_used[kWh]", "double", prop()),
        ("control_check1", "bool", prop()),
        ("control_check2", "bool", prop()),
        ("control_check3", "bool", prop()),
        ("control_check4", "bool", prop()),
        ("control_check5", "bool", prop()),
        ("control_check6", "bool", prop()),
        ("control_check7", "bool", prop()),
        ("control_check8", "bool", prop()),
        ("control_check9", "bool", prop()),
        ("control_check10", "bool", prop()),
        ("control_check11", "bool", prop()),
        ("control_check12", "bool", prop()),
        ("control_check_temp", "bool", prop()),
        ("motor_only_check1", "bool", prop()),
        ("motor_only_check2", "bool", prop()),
        ("motor_only_check3", "bool", prop()),
        ("motor_only_check4", "bool", prop()),
        ("motor_only_check5", "bool", prop()),
        ("motor_only_check6", "bool", prop()),
        ("motor_only_check7", "bool", prop()),
        ("motor_only_check8", "bool", prop()),
        ("motor_only_check9", "bool", prop()),
        ("motor_only_temp1", "bool", prop()),
        ("motor_only_temp2", "bool", prop()),
        ("motor_coil_only_check1", "bool", prop()),
        ("motor_coil_only_check2", "bool", prop()),
        ("heateddry_check1", "bool", prop()),
        ("heateddry_check2", "bool", prop()),
        ("coil_only_check1", "bool", prop()),
        ("coil_only_check2", "bool", prop()),
        ("coil_only_check3", "bool", prop()),
        ("Heateddry_option_check", "bool", prop()),
        ("queue_min[unit]", "double", prop()),
        ("queue_max[unit]", "double", prop()),
        ("pulse_interval_1[s]", "double", prop()),
        ("pulse_interval_2[s]", "double", prop()),
        ("pulse_interval_3[s]", "double", prop()),
        ("pulse_interval_4[s]", "double", prop()),
        ("pulse_interval_5[s]", "double", prop()),
        ("pulse_interval_6[s]", "double", prop()),
        ("pulse_interval_7[s]", "double", prop()),
        ("pulse_interval_8[s]", "double", prop()),
        ("pulse_interval_9[s]", "double", prop()),
        ("pulse_interval_10[s]", "double", prop()),
        ("pulse_interval_11[s]", "double", prop()),
        ("pulse_interval_12[s]", "double", prop()),
        ("pulse_interval_13[s]", "double", prop()),
        ("pulse_interval_14[s]", "double", prop()),
        ("pulse_interval_15[s]", "double", prop()),
        ("pulse_interval_16[s]", "double", prop()),
        ("pulse_interval_17[s]", "double", prop()),
        ("pulse_interval_18[s]", "double", prop()),
        ("pulse_interval_19[s]", "double", prop()),
        ("dishwasher_run_prob", "double", prop()),
        ("energy_needed[kWh]", "double", prop()),
        ("dishwasher_demand[kWh]", "double", prop()),
        ("daily_dishwasher_demand[kWh]", "double", prop()),
        ("actual_dishwasher_demand[kWh]", "double", prop()),
        ("motor_on_off", "double", prop()),
        ("motor_coil_on_off", "double", prop()),
        ("is_240", "bool", prop("load is 220/240 V (across both phases)", "TRUE")),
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
        "energy_used": 0.0,
        "coil_power_0": -1.0,
        "motor_on_off": 0.0,
        "motor_coil_on_off": 0.0,
    }
    """`dishwasher::create()` on the inherited members"""

    @classmethod
    def create(cls, model:Any, name:str, m:Any) -> None:
        super().create(model, name, m)
        msg(model, name).warning(f"explicit {cls.NAME} model is experimental and has not been validated")

    @classmethod
    def init_object(cls, model:Any, name:str, m:Any) -> bool|int:
        """`dishwasher::init()`"""
        if m.motor_power == 0:
            m.motor_power = uniform(model, name, 150, 350)
        if m.heat_fraction == 0:
            m.heat_fraction = 0.2
        if m.is_240:
            m.load.config = EUC_IS220
            if m.stall_voltage == 0:
                m.stall_voltage = 0.6*240
        elif m.stall_voltage == 0:
            m.stall_voltage = 0.6*120
        if m.trip_delay == 0:
            m.trip_delay = 10
        if m.reset_delay == 0:
            m.reset_delay = 60
        for member in ("count_motor_only", "count_motor_only1", "count_motor_only_25", "count_coil_only", "count_control_only",
                "count_control_only1", "count_motor_only_68"):
            setattr(m, member, 0)
        for n, interval in enumerate(PULSE_INTERVALS):
            setattr(m, f"pulse_interval_{n}", interval)
        m.coil_power_0, m.coil_power_1, m.coil_power_2, m.coil_power_3 = 10, 580, 695, 950
        m.motor_power = 250
        m.enduse_queue = 1
        m.queue_min = 0
        m.queue_max = 2
        for check in CHECKS:
            setattr(m, check, False)
        m.load.power_factor = 0.95
        m.load.breaker_amps = 30
        m.actual_dishwasher_demand = 0
        m.energy_needed = 0
        rv = super().init_object(model, name, m)
        if rv is not True:
            return rv
        cls.update_state(model, name, m, 0.0)
        msg(model, name).warning(f"This device, {name}, is considered very experimental and has not been validated.")
        return super().init_object(model, name, m)

    @classmethod
    def sync_object(cls, model:Any, name:str, m:Any, t0:int, t1:int) -> int:
        """`dishwasher::sync()`"""
        dt = 0.0
        t2 = super().sync_object(model, name, m, t0, t1)
        if m.last_t not in (t0, 0):
            dt = float(t0 - m.last_t) if t0 > 0 else 0.0
            if t0 > TS_ZERO and dt > 0:
                m.load.energy += m.load.total * dt/3600.0
                m.last_t = t0
            dt = cls.update_state(model, name, m, dt)
        elif m.last_t == 0:
            m.last_t = t0
        t3 = int(dt + t0)
        return -t3 if t3 > t2 else t2

    @classmethod
    def update_state(cls, model:Any, name:str, m:Any, dt:float) -> float: # pylint: disable=too-many-branches,too-many-statements
        """`dishwasher::update_state()`"""
        v = cls.circuit_voltage(model, name)
        def stalls() -> bool:
            return v is not None and v < m.stall_voltage
        def starts() -> bool:
            return v is not None and v > m.start_voltage
        def pulse(state:int, power:float, n:int) -> None:
            m.state = state
            cycle_t = 1000 * (m.energy_needed - m.energy_used) / power * 60 * 60 if power else float("inf")
            interval = getattr(m, f"pulse_interval_{n}")
            m.cycle_time = interval if cycle_t > interval else cycle_t
        def stop() -> None:
            m.state = STOPPED
            m.cycle_time = 0
            m.energy_used = 0
            for check in CHECKS:
                setattr(m, check, False)
            m.new_running_state = True
        m.energy_used += m.total_power/1000 * dt/3600
        due = m.cycle_time <= 0
        finished = m.energy_used >= m.energy_needed
        if m.state == STOPPED:
            if m.enduse_queue > 1:
                m.dishwasher_run_prob = uniform(model, name, m.queue_min, m.queue_max)
            if 1 < m.enduse_queue < m.dishwasher_run_prob:
                m.state = CONTROL_ONLY
                m.energy_needed = m.energy_baseline if m.Heateddry_option_check else 0.66*m.energy_baseline
                m.cycle_duration = 1000 * (m.energy_needed - m.energy_used) / m.coil_power_0 * 60 * 60 if m.coil_power_0 else float("inf")
                m.cycle_time = m.pulse_interval_5
                m.enduse_queue -= 1
                m.new_running_state = True
            elif stalls():
                m.state = STALLED
                m.state_time = 0
        elif m.state in (CONTROL_ONLY, MOTOR_ONLY, MOTOR_COIL_ONLY, HEATEDDRY_ONLY, COIL_ONLY) and (finished or due):
            if finished:
                stop()
            elif m.state == CONTROL_ONLY:
                cls.control_only(m, pulse)
                m.new_running_state = True
            elif m.state == MOTOR_ONLY:
                cls.motor_only(m, pulse)
                m.new_running_state = True
            elif m.state == MOTOR_COIL_ONLY:
                m.state = MOTOR_ONLY
                if m.cycle_time <= 0 and not m.motor_coil_only_check1:
                    pulse(MOTOR_ONLY, m.motor_power, 11)
                    m.motor_coil_only_check1 = m.motor_coil_only_check2 = True
                if m.cycle_time <= 0 and m.motor_coil_only_check2:
                    pulse(MOTOR_ONLY, m.motor_power, 13)
                    m.motor_coil_only_check2 = False
                m.new_running_state = True
            elif m.state == HEATEDDRY_ONLY:
                if not m.heateddry_check1:
                    m.heateddry_check1 = m.heateddry_check2 = True
                    pulse(CONTROL_ONLY, m.coil_power_0, 7)
                    m.new_running_state = True
                elif m.heateddry_check2:
                    pulse(CONTROL_ONLY, m.coil_power_0, 18)
                    m.motor_only_check2 = False
                    m.new_running_state = True
            else: # COIL_ONLY
                m.state = MOTOR_ONLY
                if m.cycle_time <= 0 and not m.coil_only_check1:
                    pulse(MOTOR_ONLY, m.motor_power, 8)
                    m.coil_only_check1 = m.coil_only_check2 = True
                if m.cycle_time <= 0 and m.coil_only_check2 and m.count_coil_only < 4:
                    pulse(MOTOR_ONLY, m.motor_power, 4)
                    m.count_coil_only += 1
                    if m.count_coil_only == 3:
                        m.coil_only_check2 = False
                        m.coil_only_check3 = True
                if m.cycle_time <= 0 and m.coil_only_check3:
                    pulse(MOTOR_ONLY, m.motor_power, 14)
                    m.coil_only_check3 = False
                m.new_running_state = True
        elif m.state == STALLED:
            if starts():
                m.state = MOTOR_ONLY
                m.state_time = m.cycle_time
            elif m.state_time > m.trip_delay:
                m.state = TRIPPED
                m.state_time = 0
        elif m.state == TRIPPED:
            if m.state_time > m.reset_delay:
                m.state = MOTOR_ONLY if starts() else STALLED
                m.state_time = 0
        m.enduse_queue += m.daily_dishwasher_demand * dt/3600/24
        if m.state == STOPPED:
            m.load.power = m.load.current = m.load.admittance = 0j
            dt = 0 if m.enduse_queue >= 1 or m.enduse_queue == 0 else ((1 - m.enduse_queue)*3600)/(m.enduse_queue*24)
        elif m.state in (MOTOR_COIL_ONLY, MOTOR_ONLY):
            if m.state == MOTOR_ONLY:
                m.motor_on_off = 1
                m.motor_coil_on_off = m.both_coils_on_off = 0
            m.cycle_time -= dt
            m.load.power = set_power_factor(m.motor_power/1000, m.load.power_factor)
            m.load.admittance = complex(m.coil_power_3/1000, 0) if m.state == MOTOR_COIL_ONLY else 0j
            m.load.current = 0j
            dt = m.cycle_time
        elif m.state in (COIL_ONLY, HEATEDDRY_ONLY):
            m.cycle_time -= dt
            m.load.power = m.load.current = 0j
            m.load.admittance = complex((m.coil_power_1 if m.state == COIL_ONLY else m.coil_power_2)/1000, 0)
            dt = m.cycle_time
        elif m.state == CONTROL_ONLY:
            if m.new_running_state:
                m.new_running_state = False
            else:
                m.cycle_time -= dt
            m.load.power = m.load.current = 0j
            m.load.admittance = complex(m.coil_power_0/1000, 0)
            dt = m.cycle_time
        elif m.state == STALLED:
            m.load.power = m.load.current = 0j
            m.load.admittance = cdiv(1, m.stall_impedance)
            dt = m.trip_delay
        elif m.state == TRIPPED:
            m.load.power = m.load.current = m.load.admittance = 0j
            dt = m.reset_delay
        else:
            raise ResidentialError("unexpected motor state")
        m.load.total = m.load.power + m.load.current + m.load.admittance
        vf = m.load.voltage_factor
        m.total_power = (m.load.power.real + (m.load.current.real + m.load.admittance.real*vf)*vf) * 1000
        m.load.heatgain = abs(m.load.total) * m.heat_fraction
        if 0 < dt < 1:
            dt = 1
        return dt

    @staticmethod
    def control_only(m:Any, pulse:Any) -> None: # pylint: disable=too-many-branches
        """The end of a control phase"""
        if m.cycle_time <= 0 and (not m.control_check1 or m.control_check_temp):
            pulse(MOTOR_ONLY, m.motor_power, 0)
            m.control_check1 = m.control_check2 = True
        if m.cycle_time <= 0 and m.control_check2:
            pulse(MOTOR_ONLY, m.motor_power, 7)
            m.control_check2, m.control_check6 = False, True
        if m.cycle_time <= 0 and m.control_check3:
            pulse(MOTOR_ONLY, m.motor_power, 6)
            m.control_check3, m.control_check7 = False, True
        if m.cycle_time <= 0 and m.control_check4:
            pulse(MOTOR_ONLY, m.motor_power, 9)
            m.control_check4, m.control_check5 = False, True
        if m.cycle_time <= 0 and m.control_check5:
            pulse(MOTOR_ONLY, m.motor_power, 4)
            m.control_check5, m.control_check8 = False, True
        if m.cycle_time <= 0 and m.control_check6:
            pulse(COIL_ONLY, m.coil_power_1, 0)
            m.control_check6, m.control_check3 = False, True
        if m.cycle_time <= 0 and m.control_check7:
            pulse(MOTOR_COIL_ONLY, m.motor_power + m.coil_power_3, 10)
            m.control_check7, m.control_check4 = False, True
        if m.cycle_time <= 0 and m.control_check8 and m.count_control_only < 5:
            pulse(COIL_ONLY, m.coil_power_1, 0)
            m.count_control_only += 1
            if m.count_control_only == 4:
                m.control_check8, m.control_check9 = False, True
        if m.cycle_time <= 0 and m.control_check9 and m.count_control_only1 < 7:
            pulse(MOTOR_ONLY, m.motor_power, 0)
            m.count_control_only1 += 1
            if m.count_control_only1 == 6:
                m.control_check9, m.control_check10 = False, True
        if m.cycle_time <= 0 and m.control_check10:
            pulse(MOTOR_COIL_ONLY, m.motor_power + m.coil_power_3, 17)
            m.control_check10, m.control_check11 = False, True
        if m.cycle_time <= 0 and m.control_check11 and m.Heateddry_option_check:
            pulse(HEATEDDRY_ONLY, m.coil_power_2, 16)
            m.control_check11, m.control_check12 = False, True
        if m.cycle_time <= 0 and m.control_check12 and m.Heateddry_option_check:
            pulse(HEATEDDRY_ONLY, m.coil_power_2, 15)
            m.control_check12 = False

    @staticmethod
    def motor_only(m:Any, pulse:Any) -> None:
        """The end of a motor phase"""
        m.state = CONTROL_ONLY
        power = m.coil_power_0
        if m.cycle_time <= 0 and not m.motor_only_check1:
            pulse(CONTROL_ONLY, power, 5)
            m.motor_only_check1 = m.motor_only_check2 = True
        if m.cycle_time <= 0 and m.motor_only_check2:
            pulse(CONTROL_ONLY, power, 3)
            m.motor_only_check2, m.motor_only_check3 = False, True
        if m.cycle_time <= 0 and m.motor_only_check3 and m.count_motor_only_68 < 3:
            pulse(CONTROL_ONLY, power, 5)
            m.count_motor_only_68 += 1
            if m.count_motor_only_68 == 2:
                m.motor_only_check3, m.motor_only_check4 = False, True
        if m.cycle_time <= 0 and m.motor_only_check4:
            pulse(CONTROL_ONLY, power, 2)
            m.motor_only_check4, m.motor_only_check5 = False, True
        if m.cycle_time <= 0 and m.motor_only_check5 and m.count_motor_only_25 < 6:
            pulse(CONTROL_ONLY, power, 1)
            m.count_motor_only_25 += 1
            if m.count_motor_only_25 == 5:
                m.motor_only_check5, m.motor_only_check6 = False, True
        if m.cycle_time <= 0 and m.motor_only_check6:
            pulse(CONTROL_ONLY, power, 7)
            m.motor_only_check6, m.motor_only_check7 = False, True
        if m.cycle_time <= 0 and m.motor_only_check7 and m.count_motor_only < 6:
            pulse(CONTROL_ONLY, power, 4)
            m.count_motor_only += 1
            if m.count_motor_only == 5:
                m.motor_only_check7, m.motor_only_check8 = False, True
        if m.cycle_time <= 0 and m.motor_only_check8:
            pulse(CONTROL_ONLY, power, 8)
            m.motor_only_check8, m.motor_only_check9 = False, True
        if m.cycle_time <= 0 and m.motor_only_check9:
            pulse(CONTROL_ONLY, power, 12)
            m.count_motor_only1 += 1
            m.motor_only_check9 = False

__all__ = ["Dishwasher"]
