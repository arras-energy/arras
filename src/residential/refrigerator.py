# pylint: disable=line-too-long
"""Class `refrigerator`: an explicit refrigerator model

Syntax
------

    object refrigerator {
        parent <house>;
        size <real> cf;
        setpoint <real> degF;
        deadband <real> degF;
        daily_door_opening <integer>;
        door_opening_criterion <real>;
        defrost_criterion {TIMED,DOOR_OPENINGS,COMPRESSOR_TIME};
        state {DEFROST,COMPRESSSOR_OFF_NORMAL,COMPRESSSOR_ON_NORMAL,COMPRESSSOR_ON_LONG};
        // and the properties of residential_enduse
    }

Description
-----------

A `refrigerator` (experimental in gridlabd, which warns when one is
created) moves between defrost, compressor off, compressor on, and long
compressor cycles, each lasting until it has used its energy (`*_energy`,
W s) at its power (`*_power`, W). Door openings (drawn each hour from
`daily_door_opening * door_opening_criterion`) add the door power and
lengthen or shorten the current cycle, the ice maker runs for a minute
with probability `ice_making_probability` each minute, and defrosts come
every `delay_defrost_time` (timed), after `compressor_defrost_time` of
compressor run time, or after `DO_Thershold` door openings.

When it initializes it draws its size (20 to 40 cf), deadband (2 to 3
degF), setpoint (35 to 39 degF), UAs, COP coefficient, and air temperature
when not given, fills in the energies and powers of its cycles, and is
attached to its parent house's panel on a 240 V circuit (`is_240`). Its
top-down pass draws the first door opening offset at the first step; its
bottom-up pass adds `power * dt` to `energy` (in addition to the core's
accumulation, as gridlabd does), advances the state machine, sets the
constant power part from the posted power at its power factor (0.95), and
returns the next cycle, door, or ice maker change as a soft event.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. `door_opening_energy` and `door_opening_power` are `int32`, and
   `DO_Thershold` `double`, properties of members of other types in
   gridlabd; `arras` keeps each property's value whole.
2. Random draws use the object's generator (see `residential.house`).

References
----------

- `arras-energy/gridlabd`: `module/residential/refrigerator.cpp`, `refrigerator.h`
- [Refrigerator](https://docs.gridlabd.us/index.html?owner=arras-energy&project=gridlabd&doc=/Module/Residential/Refrigerator.md)
"""

import math
from typing import Any

from ._base import prop, keywords
from ._common import (TS_NEVER, TS_INVALID, TS_ZERO, EUC_IS220, BTUPHPW, KWPBTUPH, msg, parent_of, object_state, object_rng,
    set_power_factor, cint, sync_failed)
from .residential_enduse import ResidentialEnduse, EnduseMembers

RS_DEFROST, RS_COMPRESSSOR_OFF_NORMAL, RS_COMPRESSSOR_ON_NORMAL, RS_COMPRESSSOR_ON_LONG = 1, 2, 3, 4
"""`state` values"""

DM_UNKNOWN, DM_LOW, DM_NORMAL, DM_HIGH, DM_CRITICAL = range(5)
"""Demand response modes"""

DC_TIMED, DC_DOOR_OPENINGS, DC_COMPRESSOR_TIME = 1, 2, 3
"""`defrost_criterion` values"""

RHOWATER = 62.4
CWATER = 0.9994

class RefrigeratorMembers(EnduseMembers): # pylint: disable=too-many-instance-attributes
    """The members of a refrigerator"""

    MAP = (
        *EnduseMembers.MAP,
        ("size", "size", "d"),
        ("rated_capacity", "rated_capacity", "d"),
        ("Tair", "temperature", "d"),
        ("Tset", "setpoint", "d"),
        ("thermostat_deadband", "deadband", "d"),
        ("cycle_time", "cycle_time", "d"),
        ("Qr", "output", "d"),
        ("Tevent", "event_temp", "d"),
        ("UA", "UA", "d"),
        ("compressor_off_normal_energy", "compressor_off_normal_energy", "d"),
        ("compressor_off_normal_power", "compressor_off_normal_power", "d"),
        ("compressor_on_normal_energy", "compressor_on_normal_energy", "d"),
        ("compressor_on_normal_power", "compressor_on_normal_power", "d"),
        ("defrost_energy", "defrost_energy", "d"),
        ("defrost_power", "defrost_power", "d"),
        ("icemaking_energy", "icemaking_energy", "d"),
        ("icemaking_power", "icemaking_power", "d"),
        ("ice_making_probability", "ice_making_probability", "d"),
        ("FF_Door_Openings", "FF_Door_Openings", "i"),
        ("door_opening_energy", "door_opening_energy", "i"),
        ("door_opening_power", "door_opening_power", "i"),
        ("DO_Thershold", "DO_Thershold", "d"),
        ("dr_mode_double", "dr_mode_double", "d"),
        ("energy_needed", "energy_needed", "d"),
        ("energy_used", "energy_used", "d"),
        ("refrigerator_power", "refrigerator_power", "d"),
        ("icemaker_running", "icemaker_running", "i"),
        ("check_DO", "check_DO", "i"),
        ("is_240", "is_240", "i"),
        ("defrostDelayed", "defrostDelayed", "d"),
        ("long_compressor_cycle_due", "long_compressor_cycle_due", "i"),
        ("long_compressor_cycle_time", "long_compressor_cycle_time", "d"),
        ("long_compressor_cycle_power", "long_compressor_cycle_power", "d"),
        ("long_compressor_cycle_energy", "long_compressor_cycle_energy", "d"),
        ("long_compressor_cycle_threshold", "long_compressor_cycle_threshold", "d"),
        ("defrost_criterion", "defrost_criterion", "i"),
        ("run_defrost", "run_defrost", "i"),
        ("door_opening_criterion", "door_opening_criterion", "d"),
        ("compressor_defrost_time", "compressor_defrost_time", "d"),
        ("delay_defrost_time", "delay_defrost_time", "d"),
        ("daily_door_opening", "daily_door_opening", "i"),
        ("state", "state", "i"),
    )

    def __init__(self, model:Any, name:str):
        super().__init__(model, name)
        self.load.name = "refrigerator"
        for member in ("UAr", "UAf", "Tout", "Cf", "COPcoef", "total_compressor_time", "ice_making", "ice_making_no", "total_power"):
            setattr(self, member, 0.0)
        for member in ("start_time", "DO_random_opening", "return_time", "door_return_time", "door_next_open_time",
                "hourly_door_opening", "door_open_time", "door_time", "no_of_defrost", "last_dr_mode", "dr_mode"):
            setattr(self, member, 0)
        self.check_icemaking = False
        self.check_defrost = False
        self.door_open = False
        self.door_to_open = False
        self.door_energy_calc = False

class Refrigerator(ResidentialEnduse):
    """Behavior of class `refrigerator`"""

    NAME = "refrigerator"
    PARENT = "residential_enduse"
    PASSCONFIG = "PRETOPDOWN|BOTTOMUP|AUTOLOCK"
    EVENTS = ("init", "presync", "sync")
    MEMBERS = RefrigeratorMembers

    PROPERTIES = (
        ("size[cf]", "double", prop("volume of the refrigerator")),
        ("rated_capacity[Btu/h]", "double", prop()),
        ("temperature[degF]", "double", prop()),
        ("setpoint[degF]", "double", prop()),
        ("deadband[degF]", "double", prop()),
        ("cycle_time[s]", "double", prop()),
        ("output", "double", prop()),
        ("event_temp", "double", prop()),
        ("UA[Btu/degF/h]", "double", prop()),
        ("compressor_off_normal_energy", "double", prop()),
        ("compressor_off_normal_power[W]", "double", prop()),
        ("compressor_on_normal_energy", "double", prop()),
        ("compressor_on_normal_power[W]", "double", prop()),
        ("defrost_energy", "double", prop()),
        ("defrost_power[W]", "double", prop()),
        ("icemaking_energy", "double", prop()),
        ("icemaking_power[W]", "double", prop()),
        ("ice_making_probability", "double", prop()),
        ("FF_Door_Openings", "int32", prop()),
        ("door_opening_energy", "int32", prop()),
        ("door_opening_power", "int32", prop()),
        ("DO_Thershold", "double", prop()),
        ("dr_mode_double", "double", prop()),
        ("energy_needed", "double", prop()),
        ("energy_used", "double", prop()),
        ("refrigerator_power", "double", prop()),
        ("icemaker_running", "bool", prop()),
        ("check_DO", "int32", prop()),
        ("is_240", "bool", prop(None, "TRUE")),
        ("defrostDelayed", "double", prop()),
        ("long_compressor_cycle_due", "bool", prop()),
        ("long_compressor_cycle_time", "double", prop()),
        ("long_compressor_cycle_power", "double", prop()),
        ("long_compressor_cycle_energy", "double", prop()),
        ("long_compressor_cycle_threshold", "double", prop()),
        ("defrost_criterion", "enumeration", prop(keywords=keywords(("TIMED", DC_TIMED), ("DOOR_OPENINGS", DC_DOOR_OPENINGS), ("COMPRESSOR_TIME", DC_COMPRESSOR_TIME)))),
        ("run_defrost", "bool", prop()),
        ("door_opening_criterion", "double", prop()),
        ("compressor_defrost_time", "double", prop()),
        ("delay_defrost_time", "double", prop()),
        ("daily_door_opening", "int32", prop()),
        ("state", "enumeration", prop(keywords=keywords(("DEFROST", RS_DEFROST), ("COMPRESSSOR_OFF_NORMAL", RS_COMPRESSSOR_OFF_NORMAL), ("COMPRESSSOR_ON_LONG", RS_COMPRESSSOR_ON_LONG), ("COMPRESSSOR_ON_NORMAL", RS_COMPRESSSOR_ON_NORMAL)))),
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
    """`refrigerator::create()` on the inherited members"""

    @classmethod
    def create(cls, model:Any, name:str, m:Any) -> None:
        super().create(model, name, m)
        msg(model, name).warning(f"explicit {cls.NAME} model is experimental")

    @classmethod
    def rng(cls, model:Any, name:str) -> Any:
        """The object's random generator"""
        return object_state(model, name).setdefault("rng", object_rng(model, name))

    @classmethod
    def init_object(cls, model:Any, name:str, m:Any) -> bool|int: # pylint: disable=too-many-branches,too-many-statements
        """`refrigerator::init()`"""
        rng = cls.rng(model, name)
        def uniform(a:float, b:float) -> float:
            return a + (b - a)*rng.random()
        if m.size == 0:
            m.size = uniform(20, 40)
        if m.thermostat_deadband == 0:
            m.thermostat_deadband = uniform(2, 3)
        if m.Tset == 0:
            m.Tset = uniform(35, 39)
        if m.UA == 0:
            m.UA = 0.6
        if m.UAr == 0:
            m.UAr = m.UA + m.size/40*uniform(0.9, 1.1)
        if m.UAf == 0:
            m.UAf = uniform(0.9, 1.1)
        if m.COPcoef == 0:
            m.COPcoef = uniform(0.9, 1.1)
        if m.Tout == 0:
            m.Tout = 59.0
        if m.load.power_factor == 0:
            m.load.power_factor = 0.95
        parent = parent_of(model, name)
        if parent is None or model.objects[parent].oclass.find_property("air_temperature") is None:
            obj = model.objects[name]
            msg(model, name).warning(f"{name} ({obj.oclass.name}:{obj.id}) parent object lacks air temperature, using 72.000000 degF instead")
        m.Tair = uniform(m.Tset - m.thermostat_deadband/2, m.Tset + m.thermostat_deadband/2)
        m.Cf = m.size/10.0 * RHOWATER * CWATER
        m.rated_capacity = BTUPHPW * m.size*10
        m.start_time = 0
        defaults = (("compressor_off_normal_energy", 15*45*60), ("compressor_off_normal_power", 15),
            ("long_compressor_cycle_energy", 120*100*60), ("long_compressor_cycle_power", 120),
            ("compressor_on_normal_energy", 120*35*60), ("compressor_on_normal_power", 120),
            ("defrost_energy", 40*550*60), ("defrost_power", 550), ("icemaking_energy", 300*60), ("icemaking_power", 300),
            ("ice_making_probability", 0.02), ("DO_Thershold", 24), ("long_compressor_cycle_threshold", 0.05),
            ("door_opening_power", 16), ("delay_defrost_time", 28800), ("defrost_criterion", DC_TIMED))
        for member, value in defaults:
            if getattr(m, member) == 0:
                setattr(m, member, value)
        m.refrigerator_power = 0
        m.return_time = 0
        m.no_of_defrost = 0
        m.total_compressor_time = 0
        if m.door_open_time == 0:
            m.door_open_time = 7
        m.long_compressor_cycle_due = False
        m.door_energy_calc = False
        m.icemaker_running = False
        m.check_defrost = False
        cycles = {RS_DEFROST: ("defrost_energy", "defrost_power"),
            RS_COMPRESSSOR_OFF_NORMAL: ("compressor_off_normal_energy", "compressor_off_normal_power"),
            RS_COMPRESSSOR_ON_NORMAL: ("compressor_on_normal_energy", "compressor_on_normal_power")}
        if m.state in cycles:
            energy, power = cycles[m.state]
            if m.energy_needed == 0:
                m.energy_needed = getattr(m, energy)
            m.cycle_time = math.ceil((m.energy_needed - m.energy_used)/getattr(m, power))
        m.run_defrost = False
        if m.is_240:
            m.load.config = EUC_IS220
        m.load.total = complex(m.Qr * KWPBTUPH, 0)
        return super().init_object(model, name, m)

    @classmethod
    def presync(cls, model:Any, name:str, t:int) -> int:
        """`refrigerator::presync(obj->clock, t)`"""
        m = cls.members(model, name)
        m.read()
        if m.start_time == 0:
            m.start_time = cls.clock(model, name, t)
            m.DO_random_opening = cint(1800*cls.rng(model, name).random())
        m.write()
        return TS_NEVER

    @classmethod
    def sync(cls, model:Any, name:str, t:int) -> int:
        """`refrigerator::sync(obj->clock, t)`, then the clock is set"""
        m = cls.members(model, name)
        m.read()
        t0 = cls.clock(model, name, t)
        try:
            dt0 = float(t - t0) if t0 > 0 else 0.0
            if TS_ZERO < t0 < t:
                m.load.energy += m.load.total * dt0/3600.0
            dt1 = cls.update_state(model, name, m, dt0, t)
            result = -int(dt1 + t) if dt1 > 0 else TS_NEVER
        except Exception as err: # pylint: disable=broad-exception-caught
            sync_failed(model, name, err)
            return TS_INVALID
        m.write()
        cls.set_clock(model, name, t)
        return result

    @classmethod
    def update_state(cls, model:Any, name:str, m:Any, dt0:float, t1:int) -> float: # pylint: disable=too-many-branches,too-many-statements,too-many-locals
        """`refrigerator::update_refrigerator_state()`"""
        rng = cls.rng(model, name)
        def uniform(a:float, b:float) -> float:
            return a + (b - a)*rng.random()
        m.energy_used += m.refrigerator_power*dt0
        if m.cycle_time > 0:
            m.cycle_time -= dt0
        if m.defrostDelayed > 0:
            m.defrostDelayed -= dt0
        if m.defrostDelayed <= 0:
            if m.defrost_criterion == DC_TIMED:
                m.run_defrost = True
            elif m.defrost_criterion == DC_COMPRESSOR_TIME and m.total_compressor_time >= m.compressor_defrost_time:
                m.run_defrost = True
                m.total_compressor_time = 0
                m.check_defrost = False
            elif m.no_of_defrost > 0 and m.defrost_criterion == DC_DOOR_OPENINGS:
                m.run_defrost = True
                m.FF_Door_Openings = 0
                m.check_defrost = False
        elif m.defrost_criterion == DC_TIMED:
            m.check_defrost = True
        elif m.defrost_criterion == DC_COMPRESSOR_TIME and m.total_compressor_time >= m.compressor_defrost_time:
            m.check_defrost = True
        elif m.no_of_defrost > 0 and m.defrost_criterion == DC_DOOR_OPENINGS:
            m.check_defrost = True
        if m.long_compressor_cycle_time > 0:
            m.long_compressor_cycle_time -= dt0
        m.dr_mode = {0: DM_UNKNOWN, 1: DM_LOW, 2: DM_NORMAL, 3: DM_HIGH, 4: DM_CRITICAL}.get(m.dr_mode_double, DM_UNKNOWN)
        if m.door_return_time > 0:
            m.door_return_time = cint(m.door_return_time - dt0)
        if m.door_next_open_time > 0:
            m.door_next_open_time = cint(m.door_next_open_time - dt0)
        if m.door_return_time <= 0 and m.door_open:
            m.door_return_time = 0
            m.door_open = False
        since_start = (t1 - m.start_time) % 3600
        if m.door_next_open_time <= 0 < m.hourly_door_opening:
            m.door_next_open_time = 0
            m.door_open = True
            m.FF_Door_Openings += 1
            m.door_return_time += cint(math.ceil(uniform(0, m.door_open_time)))
            m.door_energy_calc = True
            m.hourly_door_opening -= 1
            if m.hourly_door_opening > 0:
                m.door_next_open_time = cint(uniform(0, 3600 - since_start))
                m.door_to_open = True
            else:
                m.door_to_open = False
            m.check_DO = m.FF_Door_Openings % cint(m.DO_Thershold) if cint(m.DO_Thershold) else 0
            if m.check_DO == 0:
                m.no_of_defrost += 1
        if since_start == 0 and m.start_time > 0:
            x = m.door_opening_criterion*m.daily_door_opening
            hourly = math.ceil(x) if x - math.floor(x) >= 0.5 else math.floor(x)
            hourly = math.floor(rng.gauss(hourly, hourly/3))
            m.hourly_door_opening = max(0, cint(hourly))
            if m.hourly_door_opening > m.long_compressor_cycle_threshold*m.daily_door_opening:
                m.long_compressor_cycle_due = True
                m.long_compressor_cycle_time = cint(uniform(0, 3600))
            if m.hourly_door_opening > 0:
                m.door_to_open = True
                m.door_next_open_time = cint(uniform(0, 3600))
            else:
                m.door_to_open = False
        def go(state:int, power:float, energy:float) -> None:
            m.state = state
            m.refrigerator_power = power
            m.energy_needed = energy
            m.energy_used = 0
            m.cycle_time = math.ceil((m.energy_needed - m.energy_used)/m.refrigerator_power)
        def defrost() -> None:
            go(RS_DEFROST, m.defrost_power, m.defrost_energy)
            m.run_defrost = False
            m.no_of_defrost -= 1
            m.defrostDelayed = m.delay_defrost_time
        done = m.energy_used >= m.energy_needed or m.cycle_time <= 0
        if m.state == RS_DEFROST:
            if done:
                go(RS_COMPRESSSOR_ON_LONG, m.long_compressor_cycle_power, m.long_compressor_cycle_energy)
            else:
                m.refrigerator_power = m.defrost_power
        elif m.state in (RS_COMPRESSSOR_ON_NORMAL, RS_COMPRESSSOR_ON_LONG):
            if m.run_defrost:
                defrost()
            elif done:
                go(RS_COMPRESSSOR_OFF_NORMAL, m.compressor_off_normal_power, m.compressor_off_normal_energy)
            else:
                if m.state == RS_COMPRESSSOR_ON_NORMAL:
                    m.refrigerator_power = m.compressor_on_normal_power
                    m.total_compressor_time += dt0
                else:
                    m.refrigerator_power = m.long_compressor_cycle_power
                if m.door_energy_calc:
                    m.door_energy_calc = False
                    m.energy_needed += m.door_return_time*m.refrigerator_power
                    m.cycle_time = math.ceil((m.energy_needed - m.energy_used)/m.refrigerator_power)
        elif m.state == RS_COMPRESSSOR_OFF_NORMAL:
            if m.run_defrost:
                defrost()
            elif done:
                if m.long_compressor_cycle_due and m.long_compressor_cycle_time <= 0:
                    go(RS_COMPRESSSOR_ON_LONG, m.long_compressor_cycle_power, m.long_compressor_cycle_energy)
                    m.long_compressor_cycle_due = False
                else:
                    go(RS_COMPRESSSOR_ON_NORMAL, m.compressor_on_normal_power, m.compressor_on_normal_energy)
            else:
                m.refrigerator_power = m.compressor_off_normal_power
                if m.door_energy_calc:
                    m.door_energy_calc = False
                    m.energy_needed -= m.door_return_time*m.compressor_off_normal_power
                    m.cycle_time = max(0, math.ceil((m.energy_needed - m.energy_used)/m.refrigerator_power))
        posted_power = m.refrigerator_power
        if m.door_open:
            posted_power += m.door_opening_power
        if m.check_icemaking:
            posted_power += m.icemaking_power
            m.icemaker_running = True
            m.return_time = cint(60 - dt0)
            if (t1 - m.start_time) % 60 == 0 or m.return_time <= 0:
                m.ice_making_no -= 1
                if m.ice_making_no == 0:
                    m.check_icemaking = False
                m.return_time = 60
        elif (t1 - m.start_time) % 60 == 0:
            m.ice_making = rng.random()
            if m.ice_making <= m.ice_making_probability:
                m.check_icemaking = True
                m.icemaker_running = True
                m.ice_making_no = 0 # 1, then decremented
                posted_power += m.icemaking_power
                m.return_time = 60
                m.check_icemaking = False
            else:
                m.icemaker_running = False
                m.return_time = 60
        else:
            m.icemaker_running = False
        m.load.power = set_power_factor(posted_power/1000, m.load.power_factor)
        m.load.admittance = 0j
        m.load.current = 0j
        if m.door_open and m.door_to_open:
            m.door_time = min(m.door_return_time, m.door_next_open_time)
        elif m.door_to_open:
            m.door_time = m.door_next_open_time
        elif m.door_open:
            m.door_time = m.door_return_time
        elif m.start_time > 0:
            m.door_time = 3600 - since_start
        cycle, ret, door, long_ = m.cycle_time, m.return_time, m.door_time, m.long_compressor_cycle_time
        if ret == 0:
            dt1 = door if cycle > door else cycle
        elif cycle > ret:
            if ret > door:
                dt1 = long_ if door > long_ else door
            else:
                dt1 = long_ if ret > long_ else ret
        elif cycle > door:
            dt1 = long_ if door > long_ else door
        else:
            dt1 = long_ if cycle > long_ else cycle
        if m.check_defrost and dt1 > m.defrostDelayed:
            dt1 = m.defrostDelayed
        m.load.total = m.load.power + m.load.current + m.load.admittance
        vf = m.load.voltage_factor
        m.total_power = m.load.power.real + (m.load.current.real + m.load.admittance.real*vf)*vf
        m.last_dr_mode = m.dr_mode
        if 0 < dt1 < 1:
            dt1 = 1
        return dt1

__all__ = ["Refrigerator"]
