# pylint: disable=line-too-long
"""Class `evcharger`: an electric vehicle charger

Syntax
------

    object evcharger {
        parent <house>;
        charger_type {LOW,MEDIUM,HIGH};
        vehicle_type {ELECTRIC,HYBRID};
        state {UNKNOWN,HOME,WORK};
        p_go_home <real> unit/h;
        p_go_work <real> unit/h;
        work_dist <real> mile;
        capacity <real> kWh;
        charge <real> unit;
        charge_at_work {TRUE,FALSE};
        charge_throttle <real> unit;
        charger_efficiency <real> unit;
        power_train_efficiency <real> mile/kWh;
        mileage_classification <real> mile;
        demand_profile <string>;
        // and the properties of residential_enduse
    }

Description
-----------

An `evcharger` charges a vehicle's battery while the vehicle is at home.
At each update with a time step, the vehicle leaves home with probability
`p_go_home * dt` per hour (gridlabd's names), returns with probability
`p_go_work * dt`, and loses the charge of the trip to work (`work_dist`,
both ways unless `charge_at_work`) at `power_train_efficiency`; a
hybrid keeps at least 25% charge. At home, the charger draws 12, 28, or
55 A (`charger_type`) at its circuit voltage times `charge_throttle`, at
power factor 0.95, storing `charger_efficiency` of it, until the battery
is full.

With a `demand_profile` (found in the search path), the hourly
probabilities of departure (`p_go_home`) and arrival (`p_go_work`) come
from the profile's `HOME` table (both from `DEP HOME` and `ARR HOME`, as
gridlabd reads them), for the day type (see the caveats). A profile has
`[WEEKDAY]` and `[WEEKEND]` blocks, a heading line of 7-character items
(`ARR` or `DEP` and `HOME`, `WORK`, `SHRT`, or `LONG`), and 24 lines of
comma-separated probabilities.

Caveats
-------

- gridlabd does not restart the hour at a new block, so the rows of a
  second block fill the following hours of gridlabd's tables, that is the
  next rows in memory (the weekend `DEP HOME` rows land in the weekend
  `ARR HOME` hours, and so on); `arras` keeps the tables as one array laid
  out as gridlabd's and drops values past its end (gridlabd writes them
  past its structure).
- gridlabd's day type is 1 (the second block's index) on weekdays and 0
  on weekends, the reverse of its block names.

When it initializes it draws its power train efficiency (0.8 to 1.2
mile/kWh), its capacity (from 20 to 80 kWh, or `mileage_classification`
over the efficiency), its charge (25% to 100%), and its distance to work
(lognormal, 3, 1) when not given, and is attached to its parent house's
panel. When it synchronizes (bottom-up) it adds `total * dt` to `energy`,
updates its state, and returns the end of charging, at most an hour away,
as a hard event.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. A charger without a house parent uses 120 V as its circuit voltage
   (gridlabd dereferences the missing circuit).
2. Random draws use the object's generator (see `residential.house`).

References
----------

- `arras-energy/gridlabd`: `module/residential/evcharger.cpp`, `evcharger.h`
- [EVcharger](https://docs.gridlabd.us/index.html?owner=arras-energy&project=gridlabd&doc=/Module/Residential/Evcharger.md)
"""

import math
from types import SimpleNamespace
from typing import Any

from ._base import prop, keywords
from ._common import (TS_NEVER, TS_ZERO, TRL_DEMONSTRATED, ResidentialError, module_state, msg, rng_of, uniform, set_power_factor,
    localtime)
from .residential_enduse import ResidentialEnduse, EnduseMembers

VS_UNKNOWN, VS_HOME, VS_WORK = -1, 0, 1
"""`state` values"""

CT_LOW, CT_MEDIUM, CT_HIGH = range(3)
"""`charger_type` values"""

VT_ELECTRIC, VT_HYBRID = range(2)
"""`vehicle_type` values"""

WEEKDAY, WEEKEND = range(2)
DEPART, ARRIVE = range(2)

AMPS = (12, 28, 55)
"""Charger currents (A)"""

SIZES = (20, 30, 30, 40, 40, 40, 50, 50, 50, 50, 60, 60, 60, 70, 70, 80)
"""Battery capacities (kWh)"""

class Demand: # pylint: disable=too-few-public-methods
    """A demand profile (gridlabd's `EVDEMAND`): the `home`, `work`,
    `shorttrip`, and `longtrip` tables of `[daytype][event][hour]`
    probabilities, kept as one flat array as gridlabd lays them out in
    memory"""

    TABLES = {"HOME": 0, "WORK": 1, "SHRT": 2, "LONG": 3}
    """Order of the tables"""

    def __init__(self, name:str):
        self.name = name
        self.n_daytypes = 0
        self.values = [0.0]*(4*2*2*24)

    @staticmethod
    def offset(table:str, daytype:int, event:int) -> int:
        """Offset of a table's row of 24 hours"""
        return ((Demand.TABLES[table]*2 + daytype)*2 + event)*24

    def get(self, table:str, daytype:int, event:int, hour:int) -> float:
        """A probability"""
        return self.values[self.offset(table, daytype, event) + hour]

def load_demand_profile(filename:str) -> Demand: # pylint: disable=too-many-branches,too-many-locals
    """`load_demand_profile()`: read a demand profile

    Exceptions
    ----------
    - `ResidentialError`: the file is not found, or its contents are invalid
    """
    from arras.folders import findfile # pylint: disable=import-outside-toplevel
    filepath = findfile(filename)
    if filepath is None:
        raise ResidentialError("unable to find demand profile")
    data = Demand(filepath)
    daytype, hour = WEEKDAY, 0
    hdr:list = []
    with open(filepath, encoding="utf-8") as fh:
        for linenum, line in enumerate(fh, start=1):
            if not line or line[0].isspace() or line[0] == "#":
                continue
            if line[0] == "[":
                block = line[1:].split("]")[0][:7] if "]" in line else None
                if not block:
                    raise ResidentialError(f"{filename}({linenum}): daytype name syntax is not recognized")
                if block == "WEEKDAY":
                    daytype = WEEKDAY
                elif block == "WEEKEND":
                    daytype = WEEKEND
                else:
                    raise ResidentialError(f"{filename}({linenum}): '{block}' is an invalid daytype name")
                data.n_daytypes += 1
            elif line[0].isalpha():
                hdr = []
                for offset in range(0, len(line), 8):
                    item = line[offset:offset+8].split()
                    if len(item) < 2:
                        item = "".join(item)
                        if len(item) < 4:
                            break
                        item = [item[:3], item[3:]]
                    direction, trip = item[0][:3], item[1][:4]
                    if len(hdr) > 8:
                        raise ResidentialError("too many heading items in demand profile")
                    if direction not in ("ARR", "DEP"):
                        raise ResidentialError(f"{filename}({linenum}): '{direction}' is not an appropriate event direction (e.g., ARR, DEP)")
                    event = ARRIVE if direction == "ARR" else DEPART
                    if trip not in Demand.TABLES:
                        raise ResidentialError(f"{filename}({linenum}): '{direction}' is not an appropriate trip location (e.g., HOME, WORK)")
                    hdr.append(Demand.offset(trip, daytype, event))
            elif line[0].isdigit():
                for col, value in enumerate(line.split(",")):
                    try:
                        prob = float(value.split()[0])
                    except (ValueError, IndexError):
                        break
                    if col < len(hdr) and hdr[col] + hour < len(data.values):
                        data.values[hdr[col] + hour] = prob
                hour += 1
    return data

def get_demand_profile(model:Any, name:str) -> Demand:
    """`get_demand_profile()`: a profile, read once per model"""
    profiles = module_state(model).ev_demand_profiles
    if name not in profiles:
        profiles[name] = load_demand_profile(name)
    return profiles[name]

class EvchargerMembers(EnduseMembers): # pylint: disable=too-many-instance-attributes
    """The members of an electric vehicle charger"""

    MAP = (
        *EnduseMembers.MAP,
        ("charger_type", "charger_type", "i"),
        ("vehicle_type", "vehicle_type", "i"),
        ("vehicle_state", "state", "i"),
        ("demand.home", "p_go_home", "d"),
        ("demand.work", "p_go_work", "d"),
        ("distance.work", "work_dist", "d"),
        ("capacity", "capacity", "d"),
        ("charge", "charge", "d"),
        ("charge_at_work", "charge_at_work", "i"),
        ("charge_throttle", "charge_throttle", "d"),
        ("charging_efficiency", "charger_efficiency", "d"),
        ("mileage", "power_train_efficiency", "d"),
        ("mileage_classification", "mileage_classification", "d"),
        ("demand_profile", "demand_profile", "s"),
    )

    def __init__(self, model:Any, name:str):
        self.demand = SimpleNamespace(home=0.0, work=0.0)
        self.distance = SimpleNamespace(work=0.0)
        super().__init__(model, name)
        self.load.name = "evcharger"
        self.heat_fraction = 0.0
        self.power_factor = 0.0
        self.pDemand = None # pylint: disable=invalid-name

class Evcharger(ResidentialEnduse):
    """Behavior of class `evcharger`"""

    NAME = "evcharger"
    PARENT = "residential_enduse"
    PASSCONFIG = "BOTTOMUP|AUTOLOCK"
    TRL = TRL_DEMONSTRATED
    EVENTS = ("init", "sync")
    MEMBERS = EvchargerMembers

    PROPERTIES = (
        ("charger_type", "enumeration", prop(None, "LOW", keywords=keywords(("LOW", CT_LOW), ("MEDIUM", CT_MEDIUM), ("HIGH", CT_HIGH)))),
        ("vehicle_type", "enumeration", prop(None, "HYBRID", keywords=keywords(("ELECTRIC", VT_ELECTRIC), ("HYBRID", VT_HYBRID)))),
        ("state", "enumeration", prop(None, "HOME", keywords=keywords(("UNKNOWN", VS_UNKNOWN), ("HOME", VS_HOME), ("WORK", VS_WORK)))),
        ("p_go_home[unit/h]", "double", prop()),
        ("p_go_work[unit/h]", "double", prop()),
        ("work_dist[mile]", "double", prop()),
        ("capacity[kWh]", "double", prop()),
        ("charge[unit]", "double", prop()),
        ("charge_at_work", "bool", prop()),
        ("charge_throttle[unit]", "double", prop()),
        ("charger_efficiency[unit]", "double", prop("Efficiency of the charger in terms of energy in to battery stored", "1.0")),
        ("power_train_efficiency[mile/kWh]", "double", prop("Miles per kWh of battery charge")),
        ("mileage_classification[mile]", "double", prop("Miles expected range on battery only")),
        ("demand_profile", "char1024", prop()),
    )

    CREATE: dict[str,Any] = {
        **ResidentialEnduse.CREATE,
        "load.power": 0j,
        "load.admittance": 0j,
        "load.current": 0j,
        "load.total": 0j,
    }
    """`evcharger::create()` on the inherited members"""

    @classmethod
    def init_object(cls, model:Any, name:str, m:Any) -> bool|int:
        """`evcharger::init()`"""
        rng = rng_of(model, name)
        if m.mileage == 0:
            m.mileage = uniform(model, name, 0.8, 1.2)
        if m.mileage_classification > 0.0 and m.mileage > 0.0:
            m.capacity = m.mileage_classification/m.mileage
        if m.capacity == 0:
            m.capacity = SIZES[int(rng.random()*len(SIZES))]
        if m.power_factor == 0:
            m.power_factor = 0.95
        if m.charge == 0:
            m.charge = uniform(model, name, 0.25, 1.0)
        if m.charge_throttle == 0:
            m.charge_throttle = 1.0
        if m.distance.work == 0:
            m.distance.work = rng.lognormvariate(3, 1)
        if m.charging_efficiency > 1.0 or m.charging_efficiency < 0.0:
            raise ResidentialError("Please specify a charging efficiency between 0.0 and 1.0!")
        if m.demand_profile:
            m.pDemand = get_demand_profile(model, m.demand_profile)
        retval = super().init_object(model, name, m)
        if retval is True:
            cls.update_state(model, name, m, cls.clock(model, name, model.globals.getvalue("clock")), 0.0)
        return retval

    @classmethod
    def sync_object(cls, model:Any, name:str, m:Any, t0:int, t1:int) -> int:
        """`evcharger::sync()`"""
        if TS_ZERO < t0 < t1:
            m.load.energy += m.load.total * (t1 - t0)/3600
        dt = cls.update_state(model, name, m, t0, float(t1 - t0))
        if dt == 0:
            obj = model.objects[name]
            msg(model, name).warning(f"{name} ({obj.oclass.name}:{obj.id}) didn't advance the clock")
        return TS_NEVER if dt < 0 else int(t1 + dt)

    @classmethod
    def update_state(cls, model:Any, name:str, m:Any, clock:int, dt:float) -> float: # pylint: disable=too-many-branches,too-many-arguments,too-many-positional-arguments,too-many-statements
        """`evcharger::update_state()` (`clock` is gridlabd's `obj->clock`)"""
        obj = model.objects[name]
        label = f"{name} ({obj.oclass.name}:{obj.id})"
        rng = rng_of(model, name)
        if clock > TS_ZERO and dt > 0:
            now = localtime(model, clock)
            if m.pDemand is not None:
                weekday = (now.weekday() + 1) % 7
                daytype = int(0 < weekday < 6) if m.pDemand.n_daytypes > 0 else 0
                m.demand.home = m.pDemand.get("HOME", daytype, DEPART, now.hour)
                m.demand.work = m.pDemand.get("HOME", daytype, ARRIVE, now.hour)
            if m.vehicle_state == VS_HOME:
                if rng.random() < m.demand.home*dt/3600:
                    msg(model, name).debug(f"{label} leaves for work with {m.charge*100:.0f}% charge")
                    m.vehicle_state = VS_WORK
            elif m.vehicle_state == VS_WORK:
                if rng.random() < m.demand.work*dt/3600:
                    m.vehicle_state = VS_HOME
                    m.charge -= (1 if m.charge_at_work else 2) * (m.distance.work / m.mileage)/m.capacity
                    if m.charge < 0.25 and m.vehicle_type == VT_HYBRID:
                        m.charge = 0.25
                    if m.charge <= 0:
                        msg(model, name).warning(f"{label} vehicle has run out of charge while away from home")
                    else:
                        msg(model, name).debug(f"{label} returns from work with {m.charge*100:.0f}% charge")
            else:
                raise ResidentialError("invalid state")
        if m.vehicle_state == VS_HOME:
            if m.charge < 1.0 and clock > 0:
                if m.charger_type not in (CT_LOW, CT_MEDIUM, CT_HIGH):
                    raise ResidentialError("invalid charger_type")
                v = cls.circuit_voltage(model, name)
                charge_kw = AMPS[m.charger_type] * (v if v is not None else 120.0) * m.charge_throttle/1000
                m.charge += charge_kw*dt/3600*m.charging_efficiency/m.capacity
                if m.charge > 1.0:
                    msg(model, name).warning(f"{label} overcharge by {(m.charge - 1)*100:.0f}% truncated")
                    m.charge = 1.0
                elif m.charge < 0.0:
                    msg(model, name).warning(f"{label} 100% discharged")
                    m.charge = 0.0
                elif m.charge > 0.999:
                    msg(model, name).debug(f"{label} charge complete")
                    m.charge = 1.0
                if charge_kw > 0:
                    dt = (m.capacity*(1 - m.charge))/charge_kw*3600
                    if dt < 1:
                        m.charge = 1.0
                        dt = -1
                else:
                    dt = -1
                m.load.power = set_power_factor(charge_kw, m.power_factor)
            else:
                m.load.power = 0j
                dt = -1
        elif m.vehicle_state == VS_WORK:
            m.load.power = 0j
            dt = -1
        else:
            raise ResidentialError("invalid state")
        if not math.isfinite(m.charge):
            raise ResidentialError("charge state error (not a number)")
        m.load.total = m.load.power
        m.load.heatgain = abs(m.load.total) * m.heat_fraction
        return dt if 0 <= dt < 3600 else 3600

__all__ = ["Evcharger"]
