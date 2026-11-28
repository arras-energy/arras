# pylint: disable=line-too-long
"""Class `thermal_storage`: ice storage for a house's air conditioning

Syntax
------

    object thermal_storage {
        parent <house>;
        total_capacity <real> Btu;
        stored_capacity <real> Btu;
        SOC <real> %;
        recharge_power <real> kW;
        discharge_power <real> kW;
        recharge_pf <real>;
        discharge_pf <real>;
        discharge_rate <real> Btu/h;
        k <real> W/m/K;
        recharge_schedule_type {INTERNAL,EXTERNAL};
        discharge_schedule_type {INTERNAL,EXTERNAL};
        recharge_time <real>;
        discharge_time <real>;
        // and the properties of residential_enduse
    }

Description
-----------

A `thermal_storage` object stores cooling for its parent house: while
recharging (when the recharge schedule is 1 and the state of charge is
below 100%) its compressor draws `recharge_power` (corrected for the
outdoor temperature), and while discharging (when the discharge schedule
is 1 and the house's cooling calls for it) its pump draws
`discharge_power` and it removes `discharge_rate` from the house's air
(a negative heat gain), with the house's own cooling off
(`thermal_storage_present`, `thermal_storage_in_use`). The stored energy
also leaks with the outdoor temperature (`k`).

When it initializes, its discharge rate is the house's
`design_cooling_capacity`, its capacity six hours of that, its state of
charge 100% unless `SOC` or `stored_capacity` are given, its powers and
power factors default by size (3.36 kW and 0.3 kW per 5 tons, power
factors 0.97 and 1), and it is attached to the house's panel; it fails
without a parent house. With `INTERNAL` schedules (the default), it
recharges from 0:00 to 10:59 and 21:00 to 23:59 and discharges from 11:00
to 20:59, local time (gridlabd's default schedules); with `EXTERNAL`
schedules, `recharge_time` and `discharge_time` (1 or 0) are set by users
or players.

Caveats
-------

- The internal schedules are evaluated by the class, since `arras` models
  no schedules; the class asks for an event at each hour at which they
  change (gridlabd's schedules make those events).

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. The time at which the storage fills or empties is counted from the
   current time (gridlabd counts it from the object's previous
   synchronization, which can be in the past, and so stops the clock).

References
----------

- `arras-energy/gridlabd`: `module/residential/thermal_storage.cpp`, `thermal_storage.h`
- [Thermal storage](https://docs.gridlabd.us/index.html?owner=arras-energy&project=gridlabd&doc=/Module/Residential/Thermal_storage.md)
"""

from typing import Any

from ._base import prop, keywords
from ._common import TS_NEVER, INIT_DEFER, msg, isa, parent_of, module_state, get_double, set_double, localtime
from .residential_enduse import ResidentialEnduse, EnduseMembers

INTERNAL, EXTERNAL = range(2)
"""Schedule types"""

def internal_schedule(model:Any, t:int, discharge:bool) -> tuple[float,int]:
    """The value of gridlabd's default discharge (1 from 11:00 to 20:59) or
    recharge (the complement) schedule at `t`, and the time of its next
    change"""
    local = localtime(model, t)
    hour = local.hour
    on = 11 <= hour <= 20
    value = (1.0 if on else 0.0) if discharge else (0.0 if on else 1.0)
    target = 21 if on else 11
    hours = (target - hour) % 24 or 24
    nxt = t - local.minute*60 - local.second + hours*3600
    return value, nxt

class ThermalStorageMembers(EnduseMembers): # pylint: disable=too-many-instance-attributes
    """The members of a thermal storage object"""

    MAP = (
        *EnduseMembers.MAP,
        ("total_capacity", "total_capacity", "d"),
        ("stored_capacity", "stored_capacity", "d"),
        ("recharge_power", "recharge_power", "d"),
        ("discharge_power", "discharge_power", "d"),
        ("recharge_power_factor", "recharge_pf", "d"),
        ("discharge_power_factor", "discharge_pf", "d"),
        ("discharge_schedule_type", "discharge_schedule_type", "i"),
        ("recharge_schedule_type", "recharge_schedule_type", "i"),
        ("recharge_time", "recharge_time", "d"),
        ("discharge_time", "discharge_time", "d"),
        ("discharge_rate", "discharge_rate", "d"),
        ("state_of_charge", "SOC", "d"),
        ("k", "k", "d"),
    )

    def __init__(self, model:Any, name:str):
        super().__init__(model, name)
        self.recharge = 0
        self.water_capacity = 0.0
        self.surface_area = 0.0
        self.last_timestep = 0
        self.next_timestep = 0

class ThermalStorage(ResidentialEnduse):
    """Behavior of class `thermal_storage`"""

    NAME = "thermal_storage"
    PARENT = "residential_enduse"
    PASSCONFIG = "BOTTOMUP|AUTOLOCK"
    EVENTS = ("init", "sync")
    MEMBERS = ThermalStorageMembers

    PROPERTIES = (
        ("total_capacity[Btu]", "double", prop("total storage capacity of unit")),
        ("stored_capacity[Btu]", "double", prop("amount of capacity that is stored", "-1")),
        ("recharge_power[kW]", "double", prop("installed compressor power usage")),
        ("discharge_power[kW]", "double", prop("installed pump power usage")),
        ("recharge_pf", "double", prop("installed compressor power factor")),
        ("discharge_pf", "double", prop("installed pump power factor")),
        ("discharge_schedule_type", "enumeration", prop("Scheduling method for discharging", "INTERNAL", keywords=keywords(("INTERNAL", INTERNAL), ("EXTERNAL", EXTERNAL)))),
        ("recharge_schedule_type", "enumeration", prop("Scheduling method for charging", "INTERNAL", keywords=keywords(("INTERNAL", INTERNAL), ("EXTERNAL", EXTERNAL)))),
        ("recharge_time", "double", prop("Flag indicating if recharging is available at the current time (1 or 0)")),
        ("discharge_time", "double", prop("Flag indicating if discharging is available at the current time (1 or 0)")),
        ("discharge_rate[Btu/h]", "double", prop("rating of discharge or cooling")),
        ("SOC[%]", "double", prop("state of charge as percentage of total capacity", "-1")),
        ("k[W/m/K]", "double", prop("coefficient of thermal conductivity (W/m/K)", "-1")),
    )

    CREATE: dict[str,Any] = {
        **ResidentialEnduse.CREATE,
        "load.power": 0j,
        "load.power_factor": 1.0,
        "load.heatgain": 0.0,
    }
    """`thermal_storage::create()` on the inherited members"""

    @classmethod
    def create(cls, model:Any, name:str, m:Any) -> None:
        super().create(model, name, m)
        m.load.name = "thermal_storage"

    @classmethod
    def init_object(cls, model:Any, name:str, m:Any) -> bool|int: # pylint: disable=too-many-branches
        """`thermal_storage::init()`"""
        from ._common import ResidentialError # pylint: disable=import-outside-toplevel
        parent = parent_of(model, name)
        if parent is not None and isa(model, parent, "house") and parent not in module_state(model).initialized:
            msg(model, name).verbose(f"thermal_storage::init(): deferring initialization on {parent}")
            return INIT_DEFER
        if parent is None or not isa(model, parent, "house"):
            raise ResidentialError(f"thermal_storage:{name} must be parented to a house!")
        m.discharge_rate = get_double(model, parent, "design_cooling_capacity")
        m.water_capacity = 1.7413 * (m.discharge_rate / (5 * 12000))
        m.surface_area = 6 * m.water_capacity**0.6667
        if m.total_capacity == 0:
            m.total_capacity = (30 / 5) * m.discharge_rate
        if m.state_of_charge < 0 and m.stored_capacity < 0:
            m.stored_capacity = m.total_capacity
            m.state_of_charge = 100
        elif m.state_of_charge < 0 <= m.stored_capacity:
            m.state_of_charge = m.stored_capacity / m.total_capacity
        elif m.stored_capacity < 0 <= m.state_of_charge:
            m.stored_capacity = (m.state_of_charge / 100) * m.total_capacity
        else:
            m.stored_capacity = (m.state_of_charge / 100) * m.total_capacity
            msg(model, name).warning("stored_capacity and SOC are both defined, SOC being used for initial energy state")
        if m.recharge_power == 0:
            m.recharge_power = (3.360 * m.discharge_rate) / (5 * 12000)
        if m.discharge_power == 0:
            m.discharge_power = (0.300 * m.discharge_rate) / (5 * 12000)
        if m.recharge_power_factor == 0:
            m.recharge_power_factor = 0.97
        if m.discharge_power_factor == 0:
            m.discharge_power_factor = 1
        m.k = max(m.k, 0)
        m.k = m.k * 0.00052667
        if m.recharge_schedule_type == INTERNAL:
            msg(model, name).verbose("thermal_storage charging defaulting to internal schedule")
        if m.discharge_schedule_type == INTERNAL:
            msg(model, name).verbose("thermal_storage discharging defaulting to internal schedule")
        return super().init_object(model, name, m)

    @classmethod
    def sync_object(cls, model:Any, name:str, m:Any, t0:int, t1:int) -> int: # pylint: disable=too-many-branches,too-many-statements,too-many-locals
        """`thermal_storage::sync()`"""
        house = parent_of(model, name)
        t2 = TS_NEVER
        m.next_timestep = TS_NEVER
        schedule_next = TS_NEVER
        if m.recharge_schedule_type == INTERNAL:
            recharge_time, nxt = internal_schedule(model, t1, False)
            schedule_next = min(schedule_next, nxt)
        else:
            recharge_time = m.recharge_time
        if m.discharge_schedule_type == INTERNAL:
            discharge_time, nxt = internal_schedule(model, t1, True)
            schedule_next = min(schedule_next, nxt)
        else:
            discharge_time = m.discharge_time
        tout = get_double(model, house, "outdoor_temperature")
        available = get_double(model, house, "thermal_storage_present")
        active = get_double(model, house, "thermal_storage_in_use")
        load = m.load
        if t0 != 0:
            if recharge_time == 1 and discharge_time == 1:
                msg(model, name).warning("recharge and discharge can not both be scheduled to be concurrently on ~ defaulting to recharge")
                discharge_time = 0
                if m.discharge_schedule_type != INTERNAL:
                    m.discharge_time = 0
            if recharge_time == 1 and discharge_time != 1 and m.state_of_charge < 100:
                if m.recharge == 0:
                    m.last_timestep = t0
                m.recharge = 1
            else:
                m.recharge = 0
            if m.stored_capacity > 0:
                m.surface_area = 6 * m.water_capacity**0.6667
                m.stored_capacity = m.stored_capacity + ((m.k * m.surface_area * (32 - tout) / 0.05) * (t0 - m.last_timestep))
                m.state_of_charge = m.stored_capacity / m.total_capacity * 100
                if m.stored_capacity < 0:
                    m.stored_capacity = 0
                    m.state_of_charge = 0
                if m.stored_capacity >= m.total_capacity:
                    m.stored_capacity = m.total_capacity
                    m.state_of_charge = 100
            actual_recharge_power = m.recharge_power * (1 + (75 - tout) * 0.0106)
            if m.recharge and recharge_time == 1 and 15 <= tout <= 115:
                available = 0
                rate = (m.total_capacity / 30) / (9 * tout + 705)
                if m.last_timestep != t0:
                    m.stored_capacity = m.stored_capacity + rate * (t0 - m.last_timestep)
                if m.stored_capacity >= m.total_capacity:
                    m.recharge = 0
                    m.stored_capacity = m.total_capacity
                    m.state_of_charge = 100
                    load.power = 0j
                    load.power_factor = m.recharge_power_factor
                    load.heatgain = 0
                else:
                    m.recharge = 1
                    m.state_of_charge = m.stored_capacity / m.total_capacity * 100
                    m.next_timestep = int((m.total_capacity - m.stored_capacity) / rate) or 1
                    load.power = complex(actual_recharge_power, 0)
                    load.power_factor = m.recharge_power_factor
                    load.heatgain = 0
            if recharge_time != 1 and discharge_time == 1 and m.state_of_charge > 0 and tout >= 15:
                if available == 0:
                    m.last_timestep = t0
                available = 1
            else:
                available = 0
            if m.recharge == 0 and discharge_time == 1 and active > 0:
                if m.stored_capacity > 0:
                    available = 1
                    if m.last_timestep != t0:
                        m.stored_capacity = m.stored_capacity - (m.discharge_rate * (t0 - m.last_timestep) / 3600)
                    m.state_of_charge = m.stored_capacity / m.total_capacity * 100
                    m.next_timestep = int((m.stored_capacity / m.discharge_rate) * 3600) or 1
                    load.power = complex(m.discharge_power, 0)
                    load.power_factor = m.discharge_power_factor
                    load.heatgain = -m.discharge_rate
                else:
                    available = 0
                    m.state_of_charge = 0
                    load.power = 0j
                    load.power_factor = m.discharge_power_factor
                    load.heatgain = 0
                m.stored_capacity = max(m.stored_capacity, 0)
            else:
                load.heatgain = 0
                if discharge_time == 1 and recharge_time != 1:
                    load.power = 0j
                    load.power_factor = 1
            t2 = super().sync_object(model, name, m, t0, t1)
            if m.next_timestep != TS_NEVER and t2 > t1 + m.next_timestep:
                t2 = t1 + m.next_timestep
            m.last_timestep = t0
        else:
            m.last_timestep = t1
        set_double(model, house, "thermal_storage_present", available)
        return min(t2, schedule_next)

__all__ = ["ThermalStorage"]
