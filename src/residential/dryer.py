# pylint: disable=line-too-long
"""Class `dryer`: an explicit clothes dryer model

Syntax
------

    object dryer {
        parent <house>;
        motor_power <real> W;
        dryer_coil_power <real> W;
        controls_power <real> W;
        energy_baseline <real> kWh;
        daily_dryer_demand <real> kWh;
        state {STOPPED,STALLED,TRIPPED,MOTOR_ONLY,MOTOR_COIL_ONLY,CONTROL_ONLY};
        // and the properties of residential_enduse
    }

Description
-----------

A `dryer` (experimental in gridlabd) accumulates loads in its `queue`,
adding `daily_dryer_demand * dt / 24` at each update that falls on the
hour from its start. While stopped with more than one load queued, it
draws a run probability between `queue_min` (0) and `queue_max` (2) and
starts when the draw exceeds the queue, taking one load and needing
`energy_baseline`. A load steps through control, motor and coil, and
motor phases, each lasting one of gridlabd's pulse intervals (21.6 s to
1287 s), until it has used the energy it needs; the motor is a constant
power load at power factor 0.95, the coil and controls constant impedance
loads. A circuit voltage below `stall_voltage` stalls it, as for the
`dishwasher`.

When it initializes it sets its powers (controls 10 W, motor 200 W, coil
5800 W), pulse intervals, queue (0.8), breaker (30 A), heat fraction
(0.2), and stall voltage (60% of 240 V), and is attached to its parent
house's panel. Its top-down pass records its start time; its bottom-up
pass adds the energy used since the step before the last to `energy` and
updates its state.

Caveats
-------

- The dryer's events are never earlier than the core's `TS_NEVER`, so it
  is updated only when other objects advance the clock, and with the time
  step before the last, as in gridlabd.
- The last motor and coil phase sets `motor_only_check6`, not
  `motor_coil_only_check6`, as in gridlabd, so the dryer stays in the
  motor phase without a new duration.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. A dryer without a house parent does not stall (gridlabd dereferences
   the missing circuit).
2. Random draws use the object's generator (see `residential.house`).

References
----------

- `arras-energy/gridlabd`: `module/residential/dryer.cpp`, `dryer.h`
- [Dryer](https://docs.gridlabd.us/index.html?owner=arras-energy&project=gridlabd&doc=/Module/Residential/Dryer.md)
"""

from typing import Any

from ._base import prop, keywords
from ._common import TS_NEVER, TS_ZERO, EUC_IS220, ResidentialError, msg, uniform, set_power_factor, cdiv
from .residential_enduse import ResidentialEnduse, EnduseMembers

STOPPED, STALLED, TRIPPED, MOTOR_COIL_ONLY, MOTOR_ONLY, CONTROL_ONLY = range(6)
"""`state` values"""

PULSE_INTERVALS = (21.6, 32.4, 1287, 85.8, 129, 138, 60)
"""Pulse intervals (s)"""

CHECKS = ("control_check", *(f"motor_coil_only_check{n}" for n in range(1, 7)), *(f"motor_only_check{n}" for n in range(1, 7)))
"""Phase flags cleared when a load ends"""

MOTOR_COIL_STEPS = ((1, 0, 2), (2, 3, 3), (3, 3, 4), (4, 3, 5), (5, 5, 6))
"""Ends of motor and coil phases: (flag, pulse interval, next flag)"""

MOTOR_STEPS = ((2, 4, 3), (3, 4, 4), (4, 4, 5), (5, 6, None))
"""Ends of motor phases after the first: (flag, pulse interval, next flag)"""

class DryerMembers(EnduseMembers): # pylint: disable=too-many-instance-attributes
    """The members of a dryer"""

    MAP = (
        *EnduseMembers.MAP,
        ("motor_power", "motor_power", "d"),
        ("coil_power_0", "dryer_coil_power", "d"),
        ("controls_power", "controls_power", "d"),
        ("circuit_split", "circuit_split", "d"),
        ("enduse_queue", "queue", "d"),
        ("queue_min", "queue_min", "d"),
        ("queue_max", "queue_max", "d"),
        ("stall_voltage", "stall_voltage", "d"),
        ("start_voltage", "start_voltage", "d"),
        ("stall_impedance", "stall_impedance", "c"),
        ("trip_delay", "trip_delay", "d"),
        ("reset_delay", "reset_delay", "d"),
        ("total_power", "total_power", "d"),
        ("state", "state", "i"),
        ("energy_baseline", "energy_baseline", "d"),
        ("energy_used", "energy_used", "d"),
        ("next_t", "next_t", "d"),
        ("control_check", "control_check", "i"),
        ("motor_only_check1", "motor_only_check1", "i"),
        ("motor_only_check2", "motor_only_check2", "i"),
        ("motor_only_check3", "motor_only_check3", "i"),
        ("motor_only_check4", "motor_only_check4", "i"),
        ("motor_only_check5", "motor_only_check5", "i"),
        ("motor_only_check6", "motor_only_check6", "i"),
        ("dryer_on", "dryer_on", "i"),
        ("dryer_ready", "dryer_ready", "i"),
        ("dryer_check", "dryer_check", "i"),
        ("motor_coil_only_check1", "motor_coil_only_check1", "i"),
        ("motor_coil_only_check2", "motor_coil_only_check2", "i"),
        ("motor_coil_only_check3", "motor_coil_only_check3", "i"),
        ("motor_coil_only_check4", "motor_coil_only_check4", "i"),
        ("motor_coil_only_check5", "motor_coil_only_check5", "i"),
        ("motor_coil_only_check6", "motor_coil_only_check6", "i"),
        ("dryer_run_prob", "dryer_run_prob", "d"),
        ("dryer_turn_on", "dryer_turn_on", "d"),
        ("pulse_interval_0", "pulse_interval_1", "d"),
        ("pulse_interval_1", "pulse_interval_2", "d"),
        ("pulse_interval_2", "pulse_interval_3", "d"),
        ("pulse_interval_3", "pulse_interval_4", "d"),
        ("pulse_interval_4", "pulse_interval_5", "d"),
        ("pulse_interval_5", "pulse_interval_6", "d"),
        ("pulse_interval_6", "pulse_interval_7", "d"),
        ("energy_needed", "energy_needed", "d"),
        ("daily_dryer_demand", "daily_dryer_demand", "d"),
        ("actual_dryer_demand", "actual_dryer_demand", "d"),
        ("motor_on_off", "motor_on_off", "d"),
        ("motor_coil_on_off", "motor_coil_on_off", "d"),
        ("is_240", "is_240", "i"),
    )

    def __init__(self, model:Any, name:str):
        super().__init__(model, name)
        self.load.name = "dryer"
        for member in ("cycle_duration", "cycle_time", "state_time", "heat_fraction"):
            setattr(self, member, 0.0)
        self.new_running_state = False
        self.last_t = 0
        self.start_time = 0

class Dryer(ResidentialEnduse):
    """Behavior of class `dryer`"""

    NAME = "dryer"
    PARENT = "residential_enduse"
    PASSCONFIG = "PRETOPDOWN|BOTTOMUP|AUTOLOCK"
    EVENTS = ("init", "presync", "sync")
    MEMBERS = DryerMembers

    PROPERTIES = (
        ("motor_power[W]", "double", prop()),
        ("dryer_coil_power[W]", "double", prop()),
        ("controls_power[W]", "double", prop()),
        ("circuit_split", "double", prop()),
        ("queue[unit]", "double", prop("number of loads accumulated")),
        ("queue_min[unit]", "double", prop()),
        ("queue_max[unit]", "double", prop()),
        ("stall_voltage[V]", "double", prop()),
        ("start_voltage[V]", "double", prop()),
        ("stall_impedance[Ohm]", "complex", prop()),
        ("trip_delay[s]", "double", prop()),
        ("reset_delay[s]", "double", prop()),
        ("total_power[W]", "double", prop()),
        ("state", "enumeration", prop(None, "STOPPED", keywords=keywords(("STOPPED", 0), ("STALLED", 1), ("TRIPPED", 2), ("MOTOR_ONLY", 4), ("MOTOR_COIL_ONLY", 3), ("CONTROL_ONLY", 5)))),
        ("energy_baseline[kWh]", "double", prop()),
        ("energy_used[kWh]", "double", prop()),
        ("next_t", "double", prop()),
        ("control_check", "bool", prop()),
        ("motor_only_check1", "bool", prop()),
        ("motor_only_check2", "bool", prop()),
        ("motor_only_check3", "bool", prop()),
        ("motor_only_check4", "bool", prop()),
        ("motor_only_check5", "bool", prop()),
        ("motor_only_check6", "bool", prop()),
        ("dryer_on", "bool", prop()),
        ("dryer_ready", "bool", prop()),
        ("dryer_check", "bool", prop()),
        ("motor_coil_only_check1", "bool", prop()),
        ("motor_coil_only_check2", "bool", prop()),
        ("motor_coil_only_check3", "bool", prop()),
        ("motor_coil_only_check4", "bool", prop()),
        ("motor_coil_only_check5", "bool", prop()),
        ("motor_coil_only_check6", "bool", prop()),
        ("dryer_run_prob", "double", prop()),
        ("dryer_turn_on", "double", prop()),
        ("pulse_interval_1[s]", "double", prop()),
        ("pulse_interval_2[s]", "double", prop()),
        ("pulse_interval_3[s]", "double", prop()),
        ("pulse_interval_4[s]", "double", prop()),
        ("pulse_interval_5[s]", "double", prop()),
        ("pulse_interval_6[s]", "double", prop()),
        ("pulse_interval_7[s]", "double", prop()),
        ("energy_needed[kWh]", "double", prop()),
        ("daily_dryer_demand[kWh]", "double", prop()),
        ("actual_dryer_demand[kWh]", "double", prop()),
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
        "coil_power_0": -1.0,
        "energy_used": 0.0,
    }
    """`dryer::create()` on the inherited members"""

    @classmethod
    def create(cls, model:Any, name:str, m:Any) -> None:
        super().create(model, name, m)
        msg(model, name).warning(f"explicit {cls.NAME} model is experimental")

    @classmethod
    def init_object(cls, model:Any, name:str, m:Any) -> bool|int:
        """`dryer::init()`"""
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
        m.start_time = 0
        m.dryer_run_prob = 0
        m.control_check = False
        m.dryer_check = False
        m.next_t = 0
        for n, interval in enumerate(PULSE_INTERVALS):
            setattr(m, f"pulse_interval_{n}", interval)
        m.controls_power = 10
        m.motor_power = 200
        m.coil_power_0 = 5800
        m.enduse_queue = 0.8
        m.queue_min = 0
        m.queue_max = 2
        m.load.power_factor = 0.95
        m.load.breaker_amps = 30
        m.actual_dryer_demand = 0
        m.energy_needed = 0
        rv = super().init_object(model, name, m)
        if rv is True:
            cls.update_state(model, name, m, 0.0)
            msg(model, name).warning(f"This device, {name}, is considered very experimental and has not been validated.")
        return rv

    @classmethod
    def presync(cls, model:Any, name:str, t:int) -> int:
        """`dryer::presync(obj->clock, t)`"""
        m = cls.members(model, name)
        m.read()
        if m.start_time == 0:
            m.start_time = cls.clock(model, name, t)
        m.write()
        return TS_NEVER

    @classmethod
    def sync_object(cls, model:Any, name:str, m:Any, t0:int, t1:int) -> int:
        """`dryer::sync()`"""
        dt = 0.0
        m.dryer_on = (t1 - m.start_time) % 3600 == 0 and m.start_time > 0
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
    def update_state(cls, model:Any, name:str, m:Any, dt:float) -> float: # pylint: disable=too-many-branches,too-many-statements,too-many-locals
        """`dryer::update_state()`"""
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
            m.new_running_state = True
        def stop() -> None:
            m.state = STOPPED
            m.cycle_time = 0
            m.energy_used = 0
            for check in CHECKS:
                setattr(m, check, False)
            m.new_running_state = True
        def stall() -> None:
            m.state = STALLED
            m.state_time = 0
        m.energy_used += m.total_power/1000 * dt/3600
        due = m.cycle_time <= 0
        finished = m.energy_used >= m.energy_needed
        if m.state == STOPPED:
            if m.enduse_queue > 1:
                m.dryer_run_prob = uniform(model, name, m.queue_min, m.queue_max)
            if 1 < m.enduse_queue < m.dryer_run_prob:
                m.state = CONTROL_ONLY
                m.energy_needed = m.energy_baseline
                m.cycle_duration = 1000 * (m.energy_needed - m.energy_used) / m.controls_power * 60 * 60 if m.controls_power else float("inf")
                m.cycle_time = m.pulse_interval_0
                m.enduse_queue -= 1
                m.new_running_state = True
            elif stalls():
                stall()
        elif m.state == CONTROL_ONLY:
            if finished and due:
                stop()
            elif due and not m.control_check:
                m.control_check = True
                m.motor_coil_only_check1 = True
                pulse(MOTOR_COIL_ONLY, m.motor_power + m.coil_power_0, 1)
            elif stalls():
                stall()
        elif m.state == MOTOR_COIL_ONLY:
            if finished and due:
                stop()
            else:
                for flag, n, after in MOTOR_COIL_STEPS:
                    if due and getattr(m, f"motor_coil_only_check{flag}"):
                        setattr(m, f"motor_coil_only_check{flag}", False)
                        setattr(m, f"motor_coil_only_check{after}", True)
                        pulse(MOTOR_ONLY, m.motor_power, n)
                        break
                else:
                    if due and m.motor_coil_only_check6:
                        m.state = MOTOR_ONLY
                        m.motor_only_check6 = False
                        m.new_running_state = True
                    elif stalls():
                        stall()
        elif m.state == MOTOR_ONLY:
            if finished:
                stop()
            elif due and not m.motor_only_check1:
                m.motor_only_check1 = m.motor_only_check2 = True
                pulse(MOTOR_COIL_ONLY, m.motor_power + m.coil_power_0, 2)
            else:
                for flag, n, after in MOTOR_STEPS:
                    if due and getattr(m, f"motor_only_check{flag}"):
                        setattr(m, f"motor_only_check{flag}", False)
                        if after is not None:
                            setattr(m, f"motor_only_check{after}", True)
                        pulse(MOTOR_COIL_ONLY, m.motor_power + m.coil_power_0, n)
                        break
                else:
                    if stalls():
                        stall()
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
        if m.dryer_on:
            m.enduse_queue += m.daily_dryer_demand * dt/24
        m.actual_dryer_demand = m.actual_dryer_demand + m.daily_dryer_demand
        if m.state == STOPPED:
            m.motor_on_off = m.motor_coil_on_off = 0
            m.load.power = m.load.current = m.load.admittance = 0j
            dt = 0 if m.enduse_queue >= 1 or m.enduse_queue == 0 else ((1 - m.enduse_queue)*3600)/(m.enduse_queue*24)
        elif m.state in (MOTOR_COIL_ONLY, MOTOR_ONLY):
            m.motor_on_off = 1
            if m.state == MOTOR_COIL_ONLY:
                m.motor_coil_on_off = 1
            m.cycle_time -= dt
            m.load.power = set_power_factor(m.motor_power/1000, m.load.power_factor)
            m.load.admittance = complex(m.coil_power_0/1000, 0) if m.state == MOTOR_COIL_ONLY else 0j
            m.load.current = 0j
            dt = m.cycle_time
        elif m.state == CONTROL_ONLY:
            if m.new_running_state:
                m.new_running_state = False
            else:
                m.cycle_time -= dt
            m.load.power = m.load.current = 0j
            m.load.admittance = complex(m.controls_power/1000, 0)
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

__all__ = ["Dryer"]
