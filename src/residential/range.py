# pylint: disable=line-too-long
"""Class `range`: an explicit kitchen range (oven and cooktop) model

Syntax
------

    object range {
        parent <house>;
        oven_volume <real> gal;
        oven_UA <real> Btu/degF/h;
        oven_setpoint <real> degF;
        thermostat_deadband <real> degF;
        heating_element_capacity <real> kW;
        heat_mode {ELECTRIC,GASHEAT};
        location {INSIDE,GARAGE};
        demand_oven <real> unit/day;
        demand_cooktop <real> unit/day;
        cooktop_coil_setting_1 <real> kW;
        cooktop_interval_setting_1 <real> s;
        state_cooktop {CT_STOPPED,STAGE_6_ONLY,STAGE_7_ONLY,STAGE_8_ONLY,CT_STALLED,CT_TRIPPED};
        // and the properties of residential_enduse
    }

Description
-----------

A `range` (experimental in gridlabd) models its oven as gridlabd's
one-node water heater model with food in place of water: the oven
temperature (`temperature`) follows its heating element, its UA to the
ambient air (the house air temperature, or halfway to the outdoor
temperature in a garage), and the food taken out (`oven_demand`). Its
thermostat (gridlabd's `plc_range()`) heats the oven when its
temperature falls below `oven_setpoint - thermostat_deadband/2` while a
use (drawn from `queue_oven`, which grows at `demand_oven` a day) lasts
less than `time_oven_setting`, and stops above `oven_setpoint +
thermostat_deadband/2`. Its cooktop steps through three coil settings
(2, 1, and 1.7 kW for 240 s, 900 s, and the rest of
`time_cooktop_setting`) when a use is drawn from `queue_cooktop`.

When it is created it draws its location (garage with probability 0.8),
setpoint (normal 125 degF, 5 degF, within 90 to 160 degF), and deadband
(1 plus the magnitude of a normal draw of 2 degF, 1 degF, at most 10
degF); when it initializes it checks them, draws its element capacity
(3.2, 3.5, or 4.5 kW) when not given, and is attached to its parent
house's panel on a 240 V, 30 A circuit as an impedance load. Its
top-down pass advances the oven temperature; its bottom-up pass runs the
thermostat, accumulates the energy, sets the load from the element and
cooktop, and returns the next thermostat transition as a soft event or
the cooktop's next change as a hard event; its clock is set in its
bottom-up-after-top-down (postsync) pass, as in gridlabd.

Caveats
-------

- A stopped cooktop with less than one use queued returns an event
  `(1 - queue)*3600/(queue*24)` seconds away (1.5 s for the queue of
  0.99 it is created with), so a range forces short time steps, as in
  gridlabd.
- gridlabd's cooktop stage keywords (`STAGE_6_ONLY` to `STAGE_8_ONLY`)
  do not match its member names (`CT_STAGE_1_ONLY` to `CT_STAGE_3_ONLY`);
  `arras` keeps the keywords.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. A range without a house parent does not stall, and uses 240 V for its
   element (gridlabd dereferences the missing circuit when it checks for
   a stall).
2. Random draws use the object's generator (see `residential.house`).

References
----------

- `arras-energy/gridlabd`: `module/residential/range.cpp`, `range.h`
- [Range](https://docs.gridlabd.us/index.html?owner=arras-energy&project=gridlabd&doc=/Module/Residential/Range.md)
"""

import math
from typing import Any

from ._base import prop, keywords
from ._common import (TS_NEVER, TS_INVALID, TS_ZERO, EUC_IS220, OV_NORMAL, OV_ON, OV_OFF, PS_OFF, PS_ON,
    BTUPHPKW, ROUNDOFF, ResidentialError, msg, parent_of, rng_of, uniform, clip, get_double, sync_failed, cdiv)
from .residential_enduse import ResidentialEnduse, EnduseMembers

CT_STOPPED, CT_STAGE_1_ONLY, CT_STAGE_2_ONLY, CT_STAGE_3_ONLY, CT_STALLED, CT_TRIPPED = 1, 2, 3, 4, 5, 6
"""`state_cooktop` values"""

ONENODE, NONE = range(2)
"""Oven models"""

DEPLETING, RECOVERING, STABLE = range(3)
"""Oven load states"""

INSIDE, GARAGE = range(2)
"""`location` values"""

FULL, PARTIAL, EMPTY = range(3)
"""Oven states"""

ELECTRIC, GASHEAT = range(2)
"""`heat_mode` values"""

HEIGHT_PRECISION = 0.01
GALPCF = 7.4805195
DEFAULT_AIR_TEMPERATURE = 74.0
DEFAULT_OUTDOOR_TEMPERATURE = 68.0

class RangeMembers(EnduseMembers): # pylint: disable=too-many-instance-attributes
    """The members of a range"""

    MAP = (
        *EnduseMembers.MAP,
        ("oven_volume", "oven_volume", "d"),
        ("oven_UA", "oven_UA", "d"),
        ("oven_diameter", "oven_diameter", "d"),
        ("oven_demand", "oven_demand", "d"),
        ("heating_element_capacity", "heating_element_capacity", "d"),
        ("Tinlet", "inlet_food_temperature", "d"),
        ("heat_mode", "heat_mode", "i"),
        ("location", "location", "i"),
        ("oven_setpoint", "oven_setpoint", "d"),
        ("thermostat_deadband", "thermostat_deadband", "d"),
        ("Tw", "temperature", "d"),
        ("h", "height", "d"),
        ("food_density", "food_density", "d"),
        ("specificheat_food", "specificheat_food", "d"),
        ("enduse_queue_cooktop", "queue_cooktop", "d"),
        ("enduse_queue_oven", "queue_oven", "d"),
        ("queue_min", "queue_min", "d"),
        ("queue_max", "queue_max", "d"),
        ("time_cooktop_operation", "time_cooktop_operation", "d"),
        ("time_cooktop_setting", "time_cooktop_setting", "d"),
        ("cooktop_run_prob", "cooktop_run_prob", "d"),
        ("oven_run_prob", "oven_run_prob", "d"),
        ("cooktop_coil_power_0", "cooktop_coil_setting_1", "d"),
        ("cooktop_coil_power_1", "cooktop_coil_setting_2", "d"),
        ("cooktop_coil_power_2", "cooktop_coil_setting_3", "d"),
        ("total_power_oven", "total_power_oven", "d"),
        ("total_power_cooktop", "total_power_cooktop", "d"),
        ("total_power_range", "total_power_range", "d"),
        ("enduse_demand_cooktop", "demand_cooktop", "d"),
        ("enduse_demand_oven", "demand_oven", "d"),
        ("stall_voltage", "stall_voltage", "d"),
        ("start_voltage", "start_voltage", "d"),
        ("stall_impedance", "stall_impedance", "c"),
        ("trip_delay", "trip_delay", "d"),
        ("reset_delay", "reset_delay", "d"),
        ("time_oven_operation", "time_oven_operation", "d"),
        ("time_oven_setting", "time_oven_setting", "d"),
        ("state_cooktop", "state_cooktop", "i"),
        ("cooktop_energy_baseline", "cooktop_energy_baseline", "d"),
        ("cooktop_energy_used", "cooktop_energy_used", "d"),
        ("Toff", "Toff", "d"),
        ("Ton", "Ton", "d"),
        ("cooktop_interval_0", "cooktop_interval_setting_1", "d"),
        ("cooktop_interval_1", "cooktop_interval_setting_2", "d"),
        ("cooktop_interval_2", "cooktop_interval_setting_3", "d"),
        ("cooktop_energy_needed", "cooktop_energy_needed", "d"),
        ("heat_needed", "heat_needed", "i"),
        ("oven_check", "oven_check", "i"),
        ("remainon", "remainon", "i"),
        ("cooktop_check", "cooktop_check", "i"),
        ("actual_load", "actual_load", "d"),
        ("prev_load", "previous_load", "d"),
        ("range_actual_power", "actual_power", "c"),
        ("is_range_on", "is_range_on", "d"),
    )

    def __init__(self, model:Any, name:str):
        super().__init__(model, name)
        self.load.name = "range"
        for member in ("time_to_transition", "Tset_curtail", "area", "height", "Cw", "heat_fraction", "cycle_duration_cooktop",
                "cycle_time_cooktop", "state_time", "Tlower", "Tlower_old", "Tupper", "Tupper_old", "Tw_old", "oven_demand_old"):
            setattr(self, member, 0.0)
        self.TSTAT_PRECISION = 0.01 # pylint: disable=invalid-name
        self.current_model = NONE
        self.load_state = STABLE
        self.trip_counter = 0

class Range(ResidentialEnduse):
    """Behavior of class `range`"""

    NAME = "range"
    PARENT = "residential_enduse"
    PASSCONFIG = "PRETOPDOWN|BOTTOMUP|POSTTOPDOWN"
    EVENTS = ("init", "presync", "sync", "postsync", "commit")
    MEMBERS = RangeMembers

    PROPERTIES = (
        ("oven_volume[gal]", "double", prop("the volume of the oven")),
        ("oven_UA[Btu/degF/h]", "double", prop("the UA of the oven (surface area divided by R-value)")),
        ("oven_diameter[ft]", "double", prop("the diameter of the oven")),
        ("oven_demand[gpm]", "double", prop("the hot food take out from the oven")),
        ("heating_element_capacity[kW]", "double", prop("the power of the heating element")),
        ("inlet_food_temperature[degF]", "double", prop("the inlet temperature of the food")),
        ("heat_mode", "enumeration", prop("the energy source for heating the oven", keywords=keywords(("ELECTRIC", 0), ("GASHEAT", 1)))),
        ("location", "enumeration", prop("whether the range is inside or outside", keywords=keywords(("INSIDE", 0), ("GARAGE", 1)))),
        ("oven_setpoint[degF]", "double", prop("the temperature around which the oven will heat its contents")),
        ("thermostat_deadband[degF]", "double", prop("the degree to heat the food in the oven, when needed")),
        ("temperature[degF]", "double", prop("the outlet temperature of the oven")),
        ("height[ft]", "double", prop("the height of the oven")),
        ("food_density", "double", prop("food density")),
        ("specificheat_food", "double", prop()),
        ("queue_cooktop[unit]", "double", prop("number of loads accumulated")),
        ("queue_oven[unit]", "double", prop("number of loads accumulated")),
        ("queue_min[unit]", "double", prop()),
        ("queue_max[unit]", "double", prop()),
        ("time_cooktop_operation", "double", prop()),
        ("time_cooktop_setting", "double", prop()),
        ("cooktop_run_prob", "double", prop()),
        ("oven_run_prob", "double", prop()),
        ("cooktop_coil_setting_1[kW]", "double", prop()),
        ("cooktop_coil_setting_2[kW]", "double", prop()),
        ("cooktop_coil_setting_3[kW]", "double", prop()),
        ("total_power_oven[kW]", "double", prop()),
        ("total_power_cooktop[kW]", "double", prop()),
        ("total_power_range[kW]", "double", prop()),
        ("demand_cooktop[unit/day]", "double", prop("number of loads accumulating daily")),
        ("demand_oven[unit/day]", "double", prop("number of loads accumulating daily")),
        ("stall_voltage[V]", "double", prop()),
        ("start_voltage[V]", "double", prop()),
        ("stall_impedance[Ohm]", "complex", prop()),
        ("trip_delay[s]", "double", prop()),
        ("reset_delay[s]", "double", prop()),
        ("time_oven_operation[s]", "double", prop()),
        ("time_oven_setting[s]", "double", prop()),
        ("state_cooktop", "enumeration", prop(None, "CT_STOPPED", keywords=keywords(("CT_STOPPED", 1), ("STAGE_6_ONLY", 2), ("STAGE_7_ONLY", 3), ("STAGE_8_ONLY", 4), ("CT_STALLED", 5), ("CT_TRIPPED", 6)))),
        ("cooktop_energy_baseline[kWh]", "double", prop()),
        ("cooktop_energy_used", "double", prop()),
        ("Toff", "double", prop()),
        ("Ton", "double", prop()),
        ("cooktop_interval_setting_1[s]", "double", prop()),
        ("cooktop_interval_setting_2[s]", "double", prop()),
        ("cooktop_interval_setting_3[s]", "double", prop()),
        ("cooktop_energy_needed[kWh]", "double", prop()),
        ("heat_needed", "bool", prop()),
        ("oven_check", "bool", prop()),
        ("remainon", "bool", prop()),
        ("cooktop_check", "bool", prop()),
        ("actual_load[kW]", "double", prop("the actual load based on the current voltage across the coils")),
        ("previous_load[kW]", "double", prop("the actual load based on current voltage stored for use in controllers")),
        ("actual_power[kVA]", "complex", prop("the actual power based on the current voltage across the coils")),
        ("is_range_on", "double", prop("simple logic output to determine state of range (1-on, 0-off)")),
    )

    CREATE: dict[str,Any] = {
        **ResidentialEnduse.CREATE,
        "oven_diameter": 1.5,
        "Tinlet": 60.0,
        "heat_needed": False,
        "heat_mode": ELECTRIC,
        "is_range_on": 0.0,
        "time_oven_operation": 0.0,
        "oven_check": False,
        "remainon": False,
        "cooktop_check": False,
        "time_cooktop_operation": 0.0,
        "oven_volume": 5.0,
        "heating_element_capacity": 1.0,
        "Tw": 70.0,
        "oven_demand": 0.01,
        "food_density": 5.0,
        "specificheat_food": 1.0,
        "time_oven_setting": 3600.0,
        "enduse_queue_oven": 0.85,
        "load.breaker_amps": 30.0,
        "load.config": EUC_IS220,
        "load.power_fraction": 0.0,
        "load.impedance_fraction": 1.0,
        "load.heatgain_fraction": 0.0,
        "state_cooktop": CT_STOPPED,
        "cooktop_energy_baseline": 0.5,
        "cooktop_coil_power_0": 2.0,
        "cooktop_coil_power_1": 1.0,
        "cooktop_coil_power_2": 1.7,
        "cooktop_interval_0": 240.0,
        "cooktop_interval_1": 900.0,
        "cooktop_interval_2": 120.0,
        "time_cooktop_setting": 2000.0,
        "enduse_queue_cooktop": 0.99,
    }
    """`range::create()` on the members"""

    @classmethod
    def create(cls, model:Any, name:str, m:Any) -> None:
        """`range::create()`: the constants, then the random location,
        setpoint, deadband, and UA in gridlabd's order of draws"""
        super().create(model, name, m)
        rng = rng_of(model, name)
        obj = model.objects[name]
        def unset(prop_:str) -> bool:
            return obj.get(prop_) in (None, "")
        location = GARAGE if rng.random() < 0.80 else INSIDE
        rng.gauss(130, 10)
        rng.gauss(5, 1)
        setpoint = min(160.0, max(90.0, rng.gauss(125, 5)))
        deadband = min(10.0, abs(rng.gauss(2, 1)) + 1)
        oven_ua = clip(rng.gauss(2.0, 0.20), 0.1, 10) * 5/50
        if oven_ua <= 1.0:
            oven_ua = 2.0
        for prop_, member, value in (("location", "location", location), ("oven_setpoint", "oven_setpoint", setpoint),
                ("thermostat_deadband", "thermostat_deadband", deadband), ("oven_UA", "oven_UA", oven_ua)):
            if unset(prop_):
                setattr(m, member, value)

    @classmethod
    def init_object(cls, model:Any, name:str, m:Any) -> bool|int:
        """`range::init()`"""
        if m.heat_fraction == 0:
            m.heat_fraction = 0.2
        parent = parent_of(model, name)
        oclass = model.objects[parent].oclass if parent is not None else None
        if oclass is None or oclass.find_property("air_temperature") is None:
            msg(model, name).warning("range parent lacks 'air_temperature' property, using default")
        if oclass is None or oclass.find_property("outdoor_temperature") is None:
            msg(model, name).warning("range parent lacks 'outside_temperature' property, using default")
        if m.oven_volume <= 0.0:
            m.oven_volume = 100.0 if m.oven_volume > 100.0 else 20.0
        if m.oven_setpoint < 90 or m.oven_setpoint > 160:
            raise ResidentialError(f"This model is experimental and not validated: oven thermostat is set to {m.oven_setpoint:f} and is outside the bounds of 90 to 160 degrees Fahrenheit (32.2 - 71.1 Celsius).")
        if m.thermostat_deadband > 10 or m.thermostat_deadband < 0.0:
            raise ResidentialError(f"oven deadband of {m.thermostat_deadband:f} is outside accepted bounds of 0 to 10 degrees (5.6 degC).")
        if m.oven_UA <= 0.0:
            raise ResidentialError("Range UA value is negative.")
        if m.heating_element_capacity <= 0.0:
            if m.oven_volume >= 50:
                m.heating_element_capacity = 4.500
            else:
                x = uniform(model, name, 0, 1)
                m.heating_element_capacity = 3.200 if x < 0.33 else 3.500 if x < 0.67 else 4.500
        if m.Tw < m.Tinlet:
            m.Tw = uniform(model, name, m.oven_setpoint - m.thermostat_deadband, m.oven_setpoint + m.thermostat_deadband)
        m.current_model = NONE
        m.load_state = STABLE
        m.Tset_curtail = m.oven_setpoint - m.thermostat_deadband/2 - 10
        m.area = (math.pi * m.oven_diameter**2)/4
        m.height = m.oven_volume/GALPCF / m.area
        m.Cw = m.oven_volume/GALPCF * m.food_density * m.specificheat_food
        m.h = m.height
        m.Tlower = m.Tinlet
        if m.h == 0:
            m.Tupper = m.Tinlet + m.TSTAT_PRECISION
        msg(model, name).warning(f"This device, {name}, is considered very experimental and has not been validated.")
        return super().init_object(model, name, m)

    #
    # Event handlers
    #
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
        """`range::presync(obj->clock, t)`"""
        def call(m:Any) -> int:
            t0 = cls.clock(model, name, t)
            cls.update_T_and_or_h(model, name, m, (t - t0)/3600)
            if m.Tw > 212.0:
                msg(model, name).warning(f"range:{model.objects[name].id} is using an experimental model and should not be considered reliable")
            return TS_NEVER
        return cls._run(model, name, call)

    @classmethod
    def sync(cls, model:Any, name:str, t:int) -> int:
        """`plc_range()` (the thermostat), then `range::sync(obj->clock, t)`"""
        def call(m:Any) -> int:
            t0 = cls.clock(model, name, t)
            cls.thermostat(model, name, m)
            return cls.sync_object(model, name, m, t0, t)
        return cls._run(model, name, call)

    @classmethod
    def postsync(cls, model:Any, name:str, t:int) -> int:
        """`range::postsync()`: the clock is set"""
        cls.set_clock(model, name, t)
        return TS_NEVER

    @classmethod
    def commit(cls, model:Any, name:str, t:int) -> int: # pylint: disable=unused-argument
        """`range::commit()`"""
        def call(m:Any) -> int:
            m.Tw_old = m.Tw
            m.Tupper_old = m.Tw
            m.Tlower_old = m.Tlower
            m.oven_demand_old = m.oven_demand
            return TS_NEVER
        return cls._run(model, name, call)

    #
    # Model
    #
    @classmethod
    def thermostat(cls, model:Any, name:str, m:Any) -> None:
        """`range::thermostat()`"""
        m.Ton = m.oven_setpoint - m.thermostat_deadband/2
        m.Toff = m.oven_setpoint + m.thermostat_deadband/2
        state = cls.range_state(m)
        if state == FULL:
            precision = m.TSTAT_PRECISION
            if m.enduse_queue_oven > 1:
                m.oven_run_prob = uniform(model, name, m.queue_min, m.queue_max)
                if m.Tw - precision < m.Ton and (m.oven_run_prob > m.enduse_queue_oven or m.oven_run_prob > 1) and m.time_oven_operation < m.time_oven_setting:
                    m.heat_needed = m.oven_check = m.remainon = True
                    if m.time_oven_operation == 0:
                        m.enduse_queue_oven -= 1
            if m.Tw + precision > m.Toff or m.time_oven_operation >= m.time_oven_setting:
                m.heat_needed = m.oven_check = False
            if m.Tw - precision < m.Ton and m.time_oven_operation < m.time_oven_setting and m.remainon:
                m.heat_needed = m.oven_check = True
            if m.time_oven_operation >= m.time_oven_setting:
                m.remainon = False
                m.time_oven_operation = 0
        else:
            m.heat_needed = True

    @classmethod
    def sync_object(cls, model:Any, name:str, m:Any, t0:int, t1:int) -> int: # pylint: disable=too-many-branches
        """`range::sync()`"""
        internal_gain = 0.0
        dt = float(t1 - t0) if t0 > 0 else 0.0
        if m.oven_check or m.remainon:
            m.time_oven_operation += dt
        if not m.remainon:
            m.time_oven_operation = 0
        m.enduse_queue_oven += m.enduse_demand_oven * dt/3600/24
        if TS_ZERO < t0 < t1:
            m.load.energy += m.load.total * dt/3600.0
        if m.re_override == OV_ON:
            m.heat_needed = True
        elif m.re_override == OV_OFF:
            m.heat_needed = False
        if m.Tw > 212.0 - m.thermostat_deadband:
            m.heat_needed = False
            m.is_range_on = 0
        if m.heat_needed:
            m.load.total = complex(m.heating_element_capacity * (0.01 if m.heat_mode == GASHEAT else 1.0), 0)
            m.is_range_on = 1
        else:
            m.load.total = 0j
            m.is_range_on = 0
        super().sync_object(model, name, m, t0, t1)
        cls.set_time_to_transition(model, name, m)
        if m.location == INSIDE:
            if m.current_model == ONENODE:
                internal_gain = m.oven_UA * (m.Tw - cls.ambient(model, name, m))
        dt = cls.update_state(model, name, m, dt)
        load = m.load
        load.power = load.total * load.power_fraction
        load.admittance = load.total * load.impedance_fraction
        load.current = load.total * load.current_fraction
        load.heatgain = internal_gain
        vf = load.voltage_factor
        m.range_actual_power = load.power + (load.current + load.admittance * vf) * vf
        m.actual_load = m.range_actual_power.real
        m.total_power_oven = m.actual_load if m.heat_needed else 0
        if m.actual_load != 0.0:
            m.prev_load = m.actual_load
            m.power_state = PS_ON
        else:
            m.power_state = PS_OFF
        if m.re_override == OV_NORMAL:
            if m.time_to_transition < dt:
                if m.time_to_transition >= 1.0/3600.0:
                    return -int(t1 + m.time_to_transition*3600.0)
                return TS_NEVER
            return int(t1 + dt)
        return TS_NEVER

    @classmethod
    def update_state(cls, model:Any, name:str, m:Any, dt1:float) -> float: # pylint: disable=too-many-branches,too-many-statements
        """`range::update_state()`: the cooktop"""
        v = cls.circuit_voltage(model, name)
        def stalls() -> bool:
            return v is not None and v < m.stall_voltage
        def starts() -> bool:
            return v is not None and v > m.start_voltage
        def stop() -> None:
            m.state_cooktop = CT_STOPPED
            m.cycle_time_cooktop = 0
            m.cooktop_energy_used = 0
            m.cooktop_check = False
        m.cooktop_energy_used += m.total_power_cooktop * dt1/3600
        done = m.cooktop_energy_used >= m.cooktop_energy_needed or m.time_cooktop_operation >= m.time_cooktop_setting
        if m.state_cooktop == CT_STOPPED:
            if m.enduse_queue_cooktop > 1:
                m.cooktop_run_prob = uniform(model, name, m.queue_min, m.queue_max)
            if 1 < m.enduse_queue_cooktop < m.cooktop_run_prob:
                m.state_cooktop = CT_STAGE_1_ONLY
                m.cooktop_energy_needed = m.cooktop_energy_baseline
                m.cycle_duration_cooktop = 1000 * (m.cooktop_energy_needed - m.cooktop_energy_used) / m.cooktop_coil_power_0 * 60 * 60 if m.cooktop_coil_power_0 else math.inf
                m.cycle_time_cooktop = m.cooktop_interval_0
                m.cooktop_check = True
                m.enduse_queue_cooktop -= 1
            else:
                stop()
                m.state_time = 0
        elif m.state_cooktop == CT_STAGE_1_ONLY:
            if done:
                stop()
            elif m.cycle_time_cooktop <= 0:
                m.state_cooktop = CT_STAGE_2_ONLY
                cycle_t = 1000 * (m.cooktop_energy_needed - m.cooktop_energy_used) / m.cooktop_coil_power_2 * 60 * 60 if m.cooktop_coil_power_2 else math.inf
                interval = m.cooktop_interval_1
                m.cooktop_check = True
                m.cycle_time_cooktop = interval if cycle_t > interval else cycle_t
        elif m.state_cooktop == CT_STAGE_2_ONLY:
            if done:
                stop()
            elif m.cycle_time_cooktop <= 0:
                m.state_cooktop = CT_STAGE_3_ONLY
                m.cooktop_check = True
                m.cycle_time_cooktop = m.time_cooktop_setting - m.cooktop_interval_0 - m.cooktop_interval_1
        elif m.state_cooktop == CT_STAGE_3_ONLY:
            if m.cooktop_energy_used >= m.cooktop_energy_needed or m.cycle_time_cooktop <= 0:
                stop()
            elif stalls():
                m.state_cooktop = CT_STALLED
                m.state_time = 0
        elif m.state_cooktop == CT_STALLED:
            if starts():
                m.state_cooktop = CT_STAGE_1_ONLY
                m.state_time = m.cycle_time_cooktop
                m.cooktop_check = False
        elif m.state_cooktop == CT_TRIPPED:
            if m.state_time > m.reset_delay:
                m.state_cooktop = CT_STAGE_1_ONLY if starts() else CT_STALLED
                m.state_time = 0
        m.state_time += dt1
        m.enduse_queue_cooktop += m.enduse_demand_cooktop * dt1/3600/24
        m.time_cooktop_operation = m.time_cooktop_operation + 1 if m.cooktop_check else 0
        load = m.load
        coils = {CT_STAGE_1_ONLY: m.cooktop_coil_power_0, CT_STAGE_2_ONLY: m.cooktop_coil_power_1, CT_STAGE_3_ONLY: m.cooktop_coil_power_2}
        if m.state_cooktop == CT_STOPPED:
            load.power = load.current = load.admittance = 0j
            dt1 = 0 if m.enduse_queue_cooktop >= 1 else ((1 - m.enduse_queue_cooktop)*3600)/(m.enduse_queue_cooktop*24) if m.enduse_queue_cooktop else math.inf
        elif m.state_cooktop in coils:
            m.cycle_time_cooktop -= dt1
            load.power = load.current = 0j
            load.admittance = complex(coils[m.state_cooktop]/1000, 0)
            dt1 = m.cycle_time_cooktop
        elif m.state_cooktop == CT_STALLED:
            load.power = load.current = 0j
            load.admittance = cdiv(1, m.stall_impedance)
            dt1 = m.trip_delay
        elif m.state_cooktop == CT_TRIPPED:
            load.power = load.current = load.admittance = 0j
            dt1 = m.reset_delay
        else:
            raise ResidentialError("unexpected motor state")
        load.total += load.power + load.current + load.admittance
        vf = load.voltage_factor
        m.total_power_cooktop = (load.power.real + (load.current.real + load.admittance.real*vf)*vf)*1000
        load.heatgain = abs(load.total) * m.heat_fraction
        if 0 < dt1 < 1:
            dt1 = 1
        return dt1

    @staticmethod
    def range_state(m:Any) -> int:
        """`range::range_state()`"""
        if m.h >= m.height - HEIGHT_PRECISION:
            return FULL
        if m.h <= HEIGHT_PRECISION:
            return EMPTY
        return PARTIAL

    @classmethod
    def set_time_to_transition(cls, model:Any, name:str, m:Any) -> None:
        """`range::set_time_to_transition()`"""
        cls.set_current_model_and_load_state(model, name, m)
        m.time_to_transition = -1
        if m.current_model == ONENODE:
            if not m.heat_needed:
                m.time_to_transition = cls.new_time_1node(model, name, m, m.Tw, m.Ton)
            elif m.load_state == RECOVERING:
                m.time_to_transition = cls.new_time_1node(model, name, m, m.Tw, m.Toff)

    @classmethod
    def set_current_model_and_load_state(cls, model:Any, name:str, m:Any) -> int: # pylint: disable=too-many-branches
        """`range::set_current_model_and_load_state()`"""
        dhdt_now = cls.dhdt(model, name, m, m.h)
        dhdt_full = cls.dhdt(model, name, m, m.height)
        dhdt_empty = cls.dhdt(model, name, m, 0.0)
        m.current_model = NONE
        m.load_state = STABLE
        state = cls.range_state(m)
        if state == EMPTY:
            if dhdt_empty <= 0.0:
                m.current_model = ONENODE
                m.load_state = DEPLETING
                m.Tw = m.Tupper = m.Tinlet + HEIGHT_PRECISION
                m.Tlower = m.Tinlet
                m.h = m.height
            elif dhdt_full > 0:
                m.heat_needed = True
                m.current_model = ONENODE
                m.load_state = RECOVERING
        elif state == FULL:
            if dhdt_full < 0:
                heat_needed = m.heat_needed
                m.heat_needed = True
                m.current_model = ONENODE
                if cls.dhdt(model, name, m, m.height) < 0:
                    m.load_state = DEPLETING
                else:
                    m.heat_needed = heat_needed
                    m.load_state = RECOVERING if m.heat_needed else DEPLETING
            elif dhdt_empty > 0:
                m.current_model = ONENODE
                m.load_state = RECOVERING
        else:
            m.current_model = ONENODE
            m.heat_needed = True
            if dhdt_now < 0 <= dhdt_now * dhdt_empty:
                m.load_state = DEPLETING
            elif dhdt_now > 0 and dhdt_now * dhdt_full >= 0:
                m.load_state = RECOVERING
            else:
                m.current_model = NONE
                m.load_state = STABLE
        return m.load_state

    @classmethod
    def update_T_and_or_h(cls, model:Any, name:str, m:Any, n_hours:float) -> None: # pylint: disable=invalid-name
        """`range::update_T_and_or_h()`"""
        if m.current_model == ONENODE:
            m.Tw = cls.new_temp_1node(model, name, m, m.Tw, n_hours)
            m.Tlower = m.Tinlet
        m.power_state = PS_ON if m.heat_needed else PS_OFF

    @classmethod
    def dhdt(cls, model:Any, name:str, m:Any, h:float) -> float:
        """`range::dhdt()`"""
        if m.Tw - m.Tlower < ROUNDOFF:
            return 0.0
        mdot = m.oven_demand * 60 * m.food_density / GALPCF
        c1 = m.food_density * m.specificheat_food * m.area * (m.Tw - m.Tlower)
        if c1 <= ROUNDOFF:
            return 0.0
        ca = -mdot / (m.food_density * m.area) + (cls.actual_kw(model, name, m) * BTUPHPKW + m.oven_UA * (cls.ambient(model, name, m) - m.Tlower)) / c1
        cb = (m.oven_UA / m.height) * (m.Tw - m.Tlower) / c1
        return ca - cb*h

    @classmethod
    def actual_kw(cls, model:Any, name:str, m:Any) -> float:
        """`range::actual_kW()`"""
        nominal_voltage = 240.0
        if m.heat_needed and m.re_override != OV_OFF:
            if m.heat_mode == GASHEAT:
                return m.heating_element_capacity
            v = cls.circuit_voltage(model, name)
            actual_voltage = v if v is not None else nominal_voltage
            if actual_voltage > 2.0*nominal_voltage:
                m.trip_counter += 1
                if m.trip_counter > 11:
                    raise ResidentialError(f"oven line voltage for range:{model.objects[name].id} is too high, exceeds twice nominal voltage.")
                return 0.0
            return m.heating_element_capacity * actual_voltage**2 / nominal_voltage**2
        return 0.0

    @classmethod
    def new_time_1node(cls, model:Any, name:str, m:Any, t0:float, t1:float) -> float:
        """`range::new_time_1node()`"""
        mdot_cp = m.specificheat_food * m.oven_demand * 60 * m.food_density / GALPCF
        if m.Cw <= ROUNDOFF:
            return -1.0
        c1 = ((cls.actual_kw(model, name, m)*BTUPHPKW + m.oven_UA * cls.ambient(model, name, m)) + mdot_cp*m.Tinlet) / m.Cw
        c2 = -(m.oven_UA + mdot_cp) / m.Cw
        if abs(c1 + c2*t1) <= ROUNDOFF or abs(c1 + c2*t0) <= ROUNDOFF or abs(c2) <= ROUNDOFF:
            return -1.0
        return (math.log(abs(c1 + c2 * t1)) - math.log(abs(c1 + c2 * t0))) / c2

    @classmethod
    def new_temp_1node(cls, model:Any, name:str, m:Any, t0:float, delta_t:float) -> float:
        """`range::new_temp_1node()`"""
        mdot_cp = m.specificheat_food * m.oven_demand_old * 60 * m.food_density / GALPCF
        if m.Cw <= ROUNDOFF or (m.oven_UA + mdot_cp) <= ROUNDOFF:
            return t0
        c1 = (m.oven_UA + mdot_cp) / m.Cw
        c2 = (cls.actual_kw(model, name, m)*BTUPHPKW + mdot_cp*m.Tinlet + m.oven_UA*cls.ambient(model, name, m)) / (m.oven_UA + mdot_cp)
        return c2 - (c2 - t0) * math.exp(-c1 * delta_t)

    @classmethod
    def ambient(cls, model:Any, name:str, m:Any) -> float:
        """`range::get_Tambient()`"""
        parent = parent_of(model, name)
        oclass = model.objects[parent].oclass if parent is not None else None
        tair = get_double(model, parent, "air_temperature") if oclass is not None and oclass.find_property("air_temperature") is not None else DEFAULT_AIR_TEMPERATURE
        tout = get_double(model, parent, "outdoor_temperature") if oclass is not None and oclass.find_property("outdoor_temperature") is not None else DEFAULT_OUTDOOR_TEMPERATURE
        ratio = 0.5 if m.location == GARAGE else 1.0
        return tair * ratio + tout * (1 - ratio)

__all__ = ["Range"]
