# pylint: disable=line-too-long
"""Class `evcharger_det`: a deterministic electric vehicle charger

Syntax
------

    object evcharger_det {
        parent <house>;
        data_file <string>;
        vehicle_index <integer>;
        vehicle_location {UNKNOWN,HOME,WORK,DRIVING_HOME,DRIVING_WORK};
        travel_distance <real> mile;
        arrival_at_work <real>; // HHMM
        duration_at_work <real> s;
        arrival_at_home <real>; // HHMM
        duration_at_home <real> s;
        battery_capacity <real> kWh;
        battery_SOC <real> %;
        battery_size <real> kWh;
        mileage_classification <real> mile;
        mileage_efficiency <real> mile/kWh;
        maximum_charge_rate <real> W;
        charging_efficiency <real> unit;
        work_charging_available {TRUE,FALSE};
        variation_mean <real> s;
        variation_std_dev <real> s;
        variation_trip_mean <real> mile;
        variation_trip_std_dev <real> mile;
        // and the properties of residential_enduse
    }

Description
-----------

An `evcharger_det` follows a daily schedule: the vehicle arrives home at
`arrival_at_home` (HHMM) and stays `duration_at_home`, drives to work,
arrives at work at `arrival_at_work` and stays `duration_at_work`, and
drives home, using half of `travel_distance` each way at
`mileage_efficiency`. At home it charges at `maximum_charge_rate` (a
constant power load) until its battery is full, storing
`charging_efficiency` of it; with `work_charging_available`, a stay at
work adds `duration_at_work` times the maximum rate. Normal variations
of the schedule (`variation_mean`, `variation_std_dev`) and trip
(`variation_trip_mean`, `variation_trip_std_dev`) apply when given.

With a `data_file` (NHTS data, a CSV file) and a `vehicle_index`, the
schedule and distance come from the vehicle's record. When it
initializes it finds the vehicle's location and next change from the
schedule and the time of day, fills in the battery size, efficiency, or
mileage classification from the others, and the state of charge from the
time at home or the trip, and is attached to its parent house's panel.
When it synchronizes (bottom-up) it moves the vehicle at its scheduled
changes, updates the battery, and returns the next change as a soft
event (no earlier than `minimum_timestep` ahead).

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. The NHTS data file's fields are read as comma-separated values of the
   line after the vehicle's `vehicle_index * 9` commas, from its fourth
   field (gridlabd reads them character by character in the same way).
2. Random draws use the object's generator (see `residential.house`).

References
----------

- `arras-energy/gridlabd`: `module/residential/evcharger_det.cpp`, `evcharger_det.h`
- [EVcharger_det](https://docs.gridlabd.us/index.html?owner=arras-energy&project=gridlabd&doc=/Module/Residential/Evcharger_det.md)
"""

import math
from types import SimpleNamespace
from typing import Any

from ._base import prop, keywords
from ._common import TS_NEVER, EUC_IS220, ResidentialError, msg, rng_of, localtime
from .residential_enduse import ResidentialEnduse, EnduseMembers

VL_UNKNOWN, VL_HOME, VL_WORK, VL_WORK_TO_HOME, VL_HOME_TO_WORK = range(5)
"""`vehicle_location` values"""

def _car() -> SimpleNamespace:
    """gridlabd's `VEHICLEDATA`"""
    return SimpleNamespace(travel_distance=0.0, WorkArrive=0.0, WorkDuration=0.0, WorkHomeDuration=0.0, HomeArrive=0.0,
        HomeDuration=0.0, HomeWorkDuration=0.0, Location=VL_UNKNOWN, battery_capacity=0.0, battery_SOC=0.0, battery_size=0.0,
        MaxChargeRate=0.0, ChargeEfficiency=0.0, mileage_efficiency=0.0, next_state_change=0)

class EvchargerDetMembers(EnduseMembers): # pylint: disable=too-many-instance-attributes
    """The members of a deterministic electric vehicle charger"""

    MAP = (
        *EnduseMembers.MAP,
        ("ChargeRate", "charge_rate", "d"),
        ("variation_mean", "variation_mean", "d"),
        ("variation_std_dev", "variation_std_dev", "d"),
        ("variation_trip_mean", "variation_trip_mean", "d"),
        ("variation_trip_std_dev", "variation_trip_std_dev", "d"),
        ("mileage_classification", "mileage_classification", "d"),
        ("Work_Charge_Available", "work_charging_available", "i"),
        ("NHTSDataFile", "data_file", "s"),
        ("VehicleLocation", "vehicle_index", "i"),
        ("CarInformation.Location", "vehicle_location", "i"),
        ("CarInformation.travel_distance", "travel_distance", "d"),
        ("CarInformation.WorkArrive", "arrival_at_work", "d"),
        ("CarInformation.WorkDuration", "duration_at_work", "d"),
        ("CarInformation.HomeArrive", "arrival_at_home", "d"),
        ("CarInformation.HomeDuration", "duration_at_home", "d"),
        ("CarInformation.battery_capacity", "battery_capacity", "d"),
        ("CarInformation.battery_SOC", "battery_SOC", "d"),
        ("CarInformation.battery_size", "battery_size", "d"),
        ("CarInformation.mileage_efficiency", "mileage_efficiency", "d"),
        ("CarInformation.MaxChargeRate", "maximum_charge_rate", "d"),
        ("CarInformation.ChargeEfficiency", "charging_efficiency", "d"),
    )

    def __init__(self, model:Any, name:str):
        self.CarInformation = _car() # pylint: disable=invalid-name
        super().__init__(model, name)
        self.load.name = "evcharger_det"
        self.glob_min_timestep = 0
        self.off_nominal_time = False
        self.prev_time = 0

class EvchargerDet(ResidentialEnduse):
    """Behavior of class `evcharger_det`"""

    NAME = "evcharger_det"
    PARENT = "residential_enduse"
    PASSCONFIG = "BOTTOMUP"
    EVENTS = ("init", "sync")
    MEMBERS = EvchargerDetMembers

    PROPERTIES = (
        ("charge_rate[W]", "double", prop("Current demanded charge rate of the vehicle")),
        ("variation_mean[s]", "double", prop("Mean of normal variation of schedule variation")),
        ("variation_std_dev[s]", "double", prop("Standard deviation of normal variation of schedule times")),
        ("variation_trip_mean[mile]", "double", prop("Mean of normal variation of trip distance variation")),
        ("variation_trip_std_dev[mile]", "double", prop("Standard deviation of normal variation of trip distance")),
        ("mileage_classification[mile]", "double", prop("Mileage classification of electric vehicle", "33")),
        ("work_charging_available", "bool", prop("Charging available when at work")),
        ("data_file", "char1024", prop("Path to .CSV file with vehicle travel information")),
        ("vehicle_index", "int32", prop("Index of vehicles in file this particular vehicle's data")),
        ("vehicle_location", "enumeration", prop(None, "HOME", keywords=keywords(("UNKNOWN", VL_UNKNOWN), ("HOME", VL_HOME), ("WORK", VL_WORK), ("DRIVING_HOME", VL_WORK_TO_HOME), ("DRIVING_WORK", VL_HOME_TO_WORK)))),
        ("travel_distance[mile]", "double", prop("Distance vehicle travels from home to home", "15.0")),
        ("arrival_at_work", "double", prop("Time vehicle arrives at work - HHMM", "500.0")),
        ("duration_at_work[s]", "double", prop("Duration the vehicle remains at work", "41400.0")),
        ("arrival_at_home", "double", prop("Time vehicle arrives at home - HHMM", "1700.0")),
        ("duration_at_home[s]", "double", prop("Duration the vehicle remains at home", "41400.0")),
        ("battery_capacity[kWh]", "double", prop("Current capacity of the battery in kWh", "-1.0")),
        ("battery_SOC[%]", "double", prop("State of charge of battery", "-1.0")),
        ("battery_size[kWh]", "double", prop("Full capacity of battery", "-1.0")),
        ("mileage_efficiency[mile/kWh]", "double", prop("Efficiency of drive train in mile/kWh", "3.846")),
        ("maximum_charge_rate[W]", "double", prop("Maximum output rate of charger in kW", "1700.0")),
        ("charging_efficiency[unit]", "double", prop("Efficiency of charger (ratio) when charging", "0.90")),
    )

    CREATE: dict[str,Any] = {
        **ResidentialEnduse.CREATE,
        "load.power_factor": 0.99,
        "load.heatgain_fraction": 0.0,
    }
    """`evcharger_det::create()` on the inherited members"""

    @classmethod
    def create(cls, model:Any, name:str, m:Any) -> None:
        super().create(model, name, m)
        m.CarInformation.HomeWorkDuration = 1800.0
        m.CarInformation.WorkHomeDuration = 1800.0
        m.CarInformation.next_state_change = 0

    @staticmethod
    def read_nhts(model:Any, name:str, m:Any) -> None:
        """Read the vehicle's schedule from the NHTS data file"""
        if m.VehicleLocation == 0:
            msg(model, name).warning("Vehicle location not set, using defaults")
            return
        try:
            with open(m.NHTSDataFile, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            msg(model, name).warning("NHTS data file not found, using defaults")
            return
        pos, commas = 0, 0
        while pos < len(text) and commas < m.VehicleLocation*9:
            if text[pos] == ",":
                commas += 1
            pos += 1
        eol = text.find("\n", pos)
        if eol < 0:
            raise ResidentialError("Invalid entry in NHTS file - may have exceeded file length!")
        fields = text[eol+1:].split(",")
        if len(fields) < 4:
            raise ResidentialError("Invalid entry in NHTS file - may have exceeded file length!")
        values = fields[3:9]
        if any(len(v) > 31 for v in values):
            raise ResidentialError("NHTS entry exceeded 32 characters")
        def number(n:int) -> float:
            try:
                return float(values[n].split()[0]) if n < len(values) and values[n].split() else 0.0
            except ValueError:
                return 0.0
        car = m.CarInformation
        car.HomeArrive = number(0)
        car.HomeDuration = number(1) * 60.0
        car.travel_distance = number(3)
        car.WorkArrive = number(4)
        car.WorkDuration = number(5) * 60.0

    @classmethod
    def init_object(cls, model:Any, name:str, m:Any) -> bool|int: # pylint: disable=too-many-branches,too-many-statements,too-many-locals
        """`evcharger_det::init()`"""
        car = m.CarInformation
        warn = msg(model, name).warning
        digits = str(model.globals.getvalue("minimum_timestep") or "0")
        m.glob_min_timestep = int(digits) if digits.isdigit() else 0
        if m.glob_min_timestep > 1:
            m.off_nominal_time = True
            msg(model, name).verbose(f"evcharger_det:{name} - minimum_timestep set - problems may emerge")
        if car.MaxChargeRate > 1700 and m.load.config != EUC_IS220:
            warn(f"evcharger_det:{name} - The max charge rate is over 1.7 kW (Level 1), but the load is still 110-V connected.")
        temp_amps = math.floor(car.MaxChargeRate * 1.1 / (220.0 if m.load.config == EUC_IS220 else 110.0) + 0.5)
        if temp_amps > m.load.breaker_amps:
            warn(f"evcharger_det:{name} - the breaker rating may be too low for this maximum charge rate.")
        init_res = super().init_object(model, name, m)
        if init_res is not True:
            return init_res
        if m.NHTSDataFile:
            cls.read_nhts(model, name, m)
        else:
            warn("NHTS data file not found, using defaults")
        now = int(model.globals.getvalue("clock"))
        m.prev_time = now
        date = localtime(model, now)
        def seconds(hhmm:float, duration:float) -> tuple[float,float,float,float]:
            hours = math.floor(hhmm/100)
            hours_a = hours + (hhmm - hours*100)/60.0
            hours_b = hours_a + duration/3600.0
            sec_a = hours*3600.0 + (hhmm - hours*100)*60.0
            sec_b = sec_a + duration
            if hours_b > 24.0:
                hours_b -= 24.0
            if sec_b > 86400.0:
                sec_b -= 86400.0
            return hours_a, hours_b, sec_a, sec_b
        hours_a, hours_b, sec_a, sec_b = seconds(car.HomeArrive, car.HomeDuration)
        hours_c, hours_d, sec_c, sec_d = seconds(car.WorkArrive, car.WorkDuration)
        car.WorkHomeDuration = 86400.0 - sec_d + sec_a if hours_d > hours_a else sec_a - sec_d
        car.HomeWorkDuration = 86400.0 - sec_b + sec_c if hours_c < hours_b else sec_c - sec_b
        cur = date.hour*3600.0 + date.minute*60.0 + date.second
        def until(target:float, wrap:bool=False) -> int:
            return now + int(math.floor(target + (86400.0 if wrap else 0.0) - cur))
        def place(location:int, target:float, wrap_target:bool=False) -> None:
            car.Location = location
            car.next_state_change = until(target, wrap_target and cur >= target)
        # the four segments of the day, from the first one that wraps around midnight
        if sec_a < sec_b:
            if sec_c < sec_d:
                if sec_a < sec_c:
                    if cur < sec_a or cur >= sec_d:
                        place(VL_WORK_TO_HOME, sec_a, True)
                    elif sec_a <= cur < sec_b:
                        place(VL_HOME, sec_b)
                    elif sec_b <= cur < sec_c:
                        place(VL_HOME_TO_WORK, sec_c)
                    else:
                        place(VL_WORK, sec_d)
                elif cur < sec_c or cur >= sec_b:
                    place(VL_HOME_TO_WORK, sec_c, True)
                elif sec_c <= cur < sec_d:
                    place(VL_WORK, sec_d)
                elif sec_d <= cur < sec_a:
                    place(VL_WORK_TO_HOME, sec_a)
                else:
                    place(VL_HOME, sec_b)
            elif cur < sec_d or cur >= sec_c:
                place(VL_WORK, sec_d, True)
            elif sec_d <= cur < sec_a:
                place(VL_WORK_TO_HOME, sec_a)
            elif sec_a <= cur < sec_b:
                place(VL_HOME, sec_b)
            else:
                place(VL_HOME_TO_WORK, sec_c)
        elif cur < sec_b or cur >= sec_a:
            place(VL_HOME, sec_b, True)
        elif sec_b <= cur < sec_c:
            place(VL_HOME_TO_WORK, sec_c)
        elif sec_c <= cur < sec_d:
            place(VL_WORK, sec_d)
        else:
            place(VL_WORK_TO_HOME, sec_a)
        if car.battery_size <= 0.0:
            if m.mileage_classification != 0.0 and car.mileage_efficiency != 0.0:
                car.battery_size = m.mileage_classification / car.mileage_efficiency
            else:
                raise ResidentialError("Battery size is not specified, nor are the mileage classification or efficiency!")
        elif m.mileage_classification != 0.0:
            car.mileage_efficiency = m.mileage_classification / car.battery_size
        elif car.mileage_efficiency != 0.0:
            m.mileage_classification = car.battery_size * car.mileage_efficiency
        else:
            raise ResidentialError("Mileage efficiency not specified, more information needed!")
        if car.battery_capacity < 0.0 <= car.battery_SOC:
            car.battery_capacity = car.battery_size * car.battery_SOC / 100.0
        if car.battery_SOC < 0.0 <= car.battery_capacity:
            car.battery_SOC = car.battery_capacity / car.battery_size * 100.0
        if car.battery_SOC < 0.0 or car.battery_capacity < 0.0:
            if car.Location == VL_HOME:
                car.battery_SOC = (1.0 - (car.next_state_change - now) / car.HomeDuration) * 100.0
                if car.battery_SOC > 100.0 or car.battery_SOC < 0.0:
                    car.battery_SOC = 50.0
                    warn("Battery SOC calculation messed up and somehow went outsize 0 - 100 range!")
                car.battery_capacity = car.battery_size * car.battery_SOC / 100.0
            else:
                trip = car.travel_distance / (2.0 if car.Location in (VL_HOME_TO_WORK, VL_WORK) else 1.0)
                car.battery_capacity = car.battery_size - trip / car.mileage_efficiency
                if car.battery_capacity < 0.0 or car.battery_capacity > car.battery_size:
                    car.battery_capacity = car.battery_size / 2.0 if car.Location in (VL_HOME_TO_WORK, VL_WORK) else 0.0
                    warn("Battery attempted to discharge too far!")
                car.battery_SOC = car.battery_capacity / car.battery_size * 100.0
        if car.ChargeEfficiency < 0 or car.ChargeEfficiency > 1.0:
            raise ResidentialError("Charger efficiency is outside of practical bounds!")
        return init_res

    @classmethod
    def sync_object(cls, model:Any, name:str, m:Any, t0:int, t1:int) -> int: # pylint: disable=too-many-branches,too-many-statements,too-many-locals
        """`evcharger_det::sync()`"""
        car = m.CarInformation
        rng = rng_of(model, name)
        def clamp() -> None:
            car.battery_capacity = min(max(car.battery_capacity, 0.0), car.battery_size)
        def charge(tdiff:float) -> None:
            car.battery_capacity += tdiff / 3600.0 * m.ChargeRate / 1000.0 * car.ChargeEfficiency
            clamp()
            car.battery_SOC = car.battery_capacity / car.battery_size * 100.0
        def plug_in() -> None:
            m.ChargeRate = car.MaxChargeRate * (100 if car.battery_SOC < 100.0 else 0.0) / 100.0
            m.load.power = complex(m.ChargeRate / 1000.0, 0)
        def drive() -> None:
            if m.variation_trip_std_dev > 0.0 or m.variation_trip_mean != 0.0:
                distance = rng.gauss(m.variation_trip_mean, m.variation_trip_std_dev) + car.travel_distance / 2.0
                if distance < 0:
                    distance = car.travel_distance / 2.0
            else:
                distance = car.travel_distance / 2.0
            car.battery_capacity -= distance / car.mileage_efficiency
            clamp()
            car.battery_SOC = car.battery_capacity / car.battery_size * 100.0
        def schedule(duration:float) -> None:
            if m.variation_std_dev > 0.0 or m.variation_mean != 0.0:
                delay = rng.gauss(m.variation_mean, m.variation_std_dev) + duration
                if delay < 0:
                    delay = duration
            else:
                delay = duration
            car.next_state_change = t1 + int(math.floor(delay))
        if m.prev_time != t1:
            m.load.power = 0j
            due = t1 >= car.next_state_change
            if car.Location == VL_HOME:
                if due:
                    car.Location = VL_HOME_TO_WORK
                    charge(car.next_state_change - t0)
                    drive()
                    schedule(car.HomeWorkDuration)
                    m.ChargeRate = 0.0
                else:
                    charge(t1 - t0)
                    plug_in()
            elif car.Location == VL_HOME_TO_WORK:
                m.ChargeRate = 0.0
                if due:
                    car.Location = VL_WORK
                    if m.Work_Charge_Available:
                        car.battery_capacity += car.WorkDuration / 3600.0 * car.MaxChargeRate
                        clamp()
                        car.battery_SOC = car.battery_capacity / car.battery_size * 100.0
                    schedule(car.WorkDuration)
            elif car.Location == VL_WORK:
                m.ChargeRate = 0.0
                if due:
                    car.Location = VL_WORK_TO_HOME
                    drive()
                    schedule(car.WorkHomeDuration)
            elif car.Location == VL_WORK_TO_HOME:
                m.ChargeRate = 0.0
                if due:
                    car.Location = VL_HOME
                    charge(t1 - car.next_state_change)
                    plug_in()
                    schedule(car.HomeDuration)
            else:
                raise ResidentialError("Vehicle is at an unknown location!")
            m.prev_time = t1
        m.load.total = m.load.power
        tret = car.next_state_change
        if m.off_nominal_time and tret < t1 + m.glob_min_timestep:
            tret = t1 + m.glob_min_timestep
        t2 = super().sync_object(model, name, m, t0, t1)
        if tret < t2:
            return tret if tret == TS_NEVER else -tret
        return t2 if t2 == TS_NEVER else -t2

__all__ = ["EvchargerDet"]
