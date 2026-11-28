# pylint: disable=line-too-long
"""Class `office`: a single-zone office building with HVAC, lights, and plugs

Syntax
------

    module commercial {
        warn_control TRUE;          // temperature and equipment warnings
        warn_low_temp 50.0;         // degF
        warn_high_temp 90.0;        // degF
    }
    object office {
        floor_area <real> sf;               // default 10000 sf
        floor_height <real> ft;             // default 9 ft
        exterior_ua <real> Btu/degF/h;      // default 0.375
        interior_ua <real> Btu/degF/h;      // default 1
        interior_mass <real> Btu/degF;      // default 40000
        glazing.<direction> <real> sf;      // north ... northwest, horizontal
        glazing.coefficient <real> pu;
        schedule "<days> <hours>[;...]";    // default "1-5 8-17"
        heating_setpoint <real> degF;       // default 70
        cooling_setpoint <real> degF;       // default 75
        thermostat_deadband <real> degF;    // default 1
        lights.capacity <real> kW;
        lights.fraction <real> pu;
        plugs.capacity <real> kW;
        plugs.fraction <real> pu;
        hvac.heating.capacity <real> Btu/h; // 0: autosized
        hvac.cooling.capacity <real> Btu/h; // 0: autosized (negative)
        // and the other properties listed in the class table
    }

Outputs: `air_temperature`, `mass_temperature`, `temperature_change`,
`outdoor_temperature`, `occupancy`, `hvac_mode`, `Qh`, `Qs`, `Qi`, `Qz`,
`total_load`, `energy`, and the `load`, `energy`, and `heatgain` of the
end uses.

Description
-----------

An `office` is gridlabd's single-zone equivalent thermal parameter (ETP)
model of an office building (`module/commercial/office.cpp`). The air
temperature `Ti` and the mass temperature `Tm` (degF) follow

    Ti' = (Tm Um - Ti (Ua + Um) + To Ua + Qa) / Ca
    Tm' = (Ti - Tm) Um / Cm + Qm / Cm

with `Ua` the exterior UA, `Um` the interior UA, `Cm` the interior mass,
`Ca = 0.2402 * 0.0735 * floor_height * floor_area` the air heat capacity,
`To` the outdoor temperature, and the gains split between air and mass
(all of them to the air: `Qa = Qh + Qi + Qs`, `Qm = 0`). The model is
solved exactly between events: `Ti(t) = k1 e^(r1 t) + k2 e^(r2 t) + Teq`.

When it initializes, an office is expected to:

1. compute its thermostat points (`TheatOn`, `TheatOff`, `TcoolOn`,
   `TcoolOff`: the setpoints minus and plus the deadband) and set
   `control.ventilation_fraction` to `ACH` when `occupancy` is positive,
   else 0;
2. replace zero values by gridlabd's defaults: `floor_area` 10000 sf,
   `floor_height` 9 ft, `interior_mass` 40000 Btu/degF, `interior_ua` 1
   and `exterior_ua` 0.375 Btu/degF/h, design temperatures 93 degF
   (cooling) and -6 degF (heating), `ACH` 1.5, schedule `1-5 8-17`, COPs
   -3 (cooling) and 1.25 (heating), and the unpublished economizer cut-in
   60 degF and auxiliary cut-in 2 degF;
3. read its occupancy schedule (see Schedules);
4. size zero heating and cooling capacities with gridlabd's formulas
   (envelope, ventilation, and for cooling the solar and lights and plugs
   gains, times 1.2);
5. take its outdoor temperature and its nine solar fluxes from the first
   `climate` object of the model (with a warning when there are several),
   else use 59 degF and no sun;
6. fail with gridlabd's message when a check of `office::init()` fails
   (floor height, interior mass, UAs, floor area, deadband, setpoints,
   capacity and COP signs, `ACH`, cut-ins).

At each time step, it is expected to:

1. (presync) clear `Qz`, set `outdoor_temperature`, and set `occupancy`
   from the schedule at the time of its previous synchronization;
2. (sync, bottom-up, gridlabd's class `plc()` first) choose the HVAC mode:
   `VENT` (occupied) or `OFF` between the heating and cooling off points;
   `HEAT` or, at or below `heating_setpoint - 2`, `AUX` when heating;
   `COOL`, or `ECON` with the ventilation needed for free cooling when the
   outdoor air is below the economizer cut-in, when cooling;
3. (sync) set the lights and plugs loads (`capacity * fraction` at their
   power factors) and heat gains, add their energy since the previous
   synchronization, advance `Ti` and `Tm` over that interval with the
   previous coefficients, then compute the gains (`Qi` from the heat
   gains, `Qs` from the glazing and the solar fluxes, `Qh` from the HVAC
   mode), the HVAC load (`Qactive/cop/1000` kW at its power factor plus
   0.1-0.01j W/sf of fan power when ventilating), the new coefficients,
   `temperature_change`, and `total_load`;
4. return the next event: the time the air temperature reaches the
   thermostat event temperature of the mode (`e2solve()`), a second later
   when that is within a second, else a soft event no more than an hour
   away (no more than 1 degF of change).

With `commercial::warn_control`, it warns of air and mass temperatures
outside `warn_low_temp` to `warn_high_temp` and of undersized heating or
cooling and insufficient economizer control, with gridlabd's messages.

Schedules
---------

`schedule` lists entries `DAYS HOURS` separated by `;`. `DAYS` and
`HOURS` are comma-separated numbers or ranges `a-b` (both ends included),
or `*` for all: days 0 (Sunday) to 7 (holiday), hours 0 (midnight to 1am)
to 23. For example `"1-5 8-17;6,7 10,11,13,14"` is Monday to Friday from
8am to 6pm, and Saturday and holidays from 10am to noon and 1pm to 3pm.
Other characters fail the initialization with gridlabd's message.

Caveats
-------

- The occupancy at a time step is the schedule's at the time of the
  office's previous synchronization, as in gridlabd; holidays (day 7)
  are never in effect.
- Kept from gridlabd: `Qi` adds the lights and plugs heat gains in kW as
  if they were Btu/h; `hvac.energy` adds the HVAC load (kW) at each
  synchronization without multiplying by the time; the HVAC load divides
  Btu/h by 1000; `Qz` (written by `multizone`) does not enter the thermal
  model; the `demand`, `power_factor`, `power`, `current`, and
  `admittance` totals, the `efficiency` of the HVAC equipment, and
  `control.lighting_fraction` are published but not computed or used.
- The thermostat logic runs before the object's sync handler, as
  gridlabd's core calls a class's `plc()` on the bottom-up pass, so a
  model can not replace it with an external PLC (`HASPLC`).
- The object keeps its own clock (the time of its last bottom-up
  synchronization), as gridlabd's does, so iterations at the same time
  do not advance the thermal state again.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. The schedule is read as the comment in `office.cpp` documents it.
   gridlabd's parser reads numbers of two digits or more wrongly (`17` as
   18, `10` as 11), starts single numbers and lists at -1 and `*` one past
   the end (out of bounds), and carries the days and hours of an entry
   into the entries after it. `0-6 0-23` occupies every hour in both.
2. `glazing` and `glazing.horizontal` are separate properties, reconciled
   at initialization in the order the object set them (the last one
   wins); gridlabd publishes `glazing`, an array of nine areas, at the
   address of `glazing.horizontal`, so only its first area can be set.

References
----------

- `arras-energy/gridlabd`: `module/commercial/office.cpp`, `office.h`,
  `solvers.cpp`, `module/climate/climate.h` (compass point order),
  `source/object.cpp` (`_object_sync()`: the class `plc()` before
  `sync` on the bottom-up pass), `source/complex.h` (`SetPowerFactor()`)
- `docs/Module/Commercial/Office.md`
"""

import math
from typing import Any

from ._base import CommercialClass, prop, keywords
from ._common import (MODULE, TS_NEVER, TS_INVALID, TRL_DEMONSTRATED, Throw, catchall, gl_warning, object_state,
    reset_state, get_double, get_complex, get_int, get_text, set_double, set_complex, set_int,
    text_to_double, localtime, weekday, g, g_double)
from .solvers import e2solve

HC_OFF, HC_HEAT, HC_AUX, HC_COOL, HC_ECON, HC_VENT = range(6)
"""`hvac_mode` values"""

AIR = 0.2402 * 0.0735
"""Heat capacity of air per cubic foot (Btu/degF/cf), as gridlabd uses it"""

OVERSIZE = 1.2
"""Autosizing factor"""

DIRECTIONS = ("horizontal", "north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest")
"""Glazing directions in compass point order (gridlabd `CP_H` ... `CP_NW`), the order of the climate solar fluxes"""

STATIC_TEMPERATURE = 59.0
"""Outdoor temperature without a climate object (degF)"""

ECONOMIZER_CUTIN = 60.0
"""`zone.control.economizer_cutin` (degF; not published)"""

AUXILIARY_CUTIN = 2.0
"""`zone.control.auxiliary_cutin` (degF; not published)"""

def _d(model:Any, name:str, prop_:str) -> float:
    return get_double(model, name, prop_)

def _c(model:Any, name:str, prop_:str) -> complex:
    return get_complex(model, name, prop_)

def set_power_factor(mag:float, pf:float) -> complex:
    """gridlabd `complex::SetPowerFactor(mag, pf)`: `SetPolar(mag/pf,
    acos(pf))`, with C's arithmetic (infinities and `nan` instead of
    exceptions)"""
    if pf == 0:
        radius = math.copysign(math.inf, mag) if mag else math.nan
    else:
        radius = mag/pf
    angle = math.acos(pf) if -1 <= pf <= 1 else math.nan
    return complex(radius*math.cos(angle), radius*math.sin(angle))

def parse_schedule(text:str) -> list[int]:
    """Occupancy bitmaps of a schedule, by hour (bit `d` set when day `d`
    is occupied at that hour; see Schedules)

    Exceptions
    ----------
    - `Throw`: a character other than digits, `,`, `-`, `*`, a space, and
      `;` (gridlabd's message)
    """
    occupied = [0]*24
    for entry in text.split(";"):
        fields = entry.split(" ", 1)
        if not entry.strip():
            continue
        days = _items(fields[0], 8)
        hours = _items(fields[1] if len(fields) > 1 else "", 24)
        for d in days:
            for h in hours:
                occupied[h] |= 1 << d
    return occupied

def _items(text:str, size:int) -> set[int]:
    result: set[int] = set()
    for item in text.split(","):
        item = item.strip()
        if any(c not in "0123456789-* " for c in item):
            raise Throw("office/occupancy_schedule(): schedule syntax error")
        if not item:
            continue
        if item == "*":
            result.update(range(size))
            continue
        if "-" in item:
            start, stop = item.split("-", 1)
            if not start.isdigit() or not stop.isdigit():
                raise Throw("office/occupancy_schedule(): schedule syntax error")
            result.update(x for x in range(int(start), int(stop)+1) if x < size)
        elif item.isdigit():
            if int(item) < size:
                result.add(int(item))
        else:
            raise Throw("office/occupancy_schedule(): schedule syntax error")
    return result

class Office(CommercialClass):
    """Behavior of class `office`"""

    NAME = "office"
    PASSCONFIG = "PRETOPDOWN|BOTTOMUP|AUTOLOCK"
    TRL = TRL_DEMONSTRATED
    EVENTS = ("init", "presync", "sync")
    HC_KEYWORDS = keywords(("HEAT", HC_HEAT), ("AUX", HC_AUX), ("COOL", HC_COOL), ("ECON", HC_ECON), ("VENT", HC_VENT), ("OFF", HC_OFF))
    PROPERTIES = (
        ("floor_area[sf]", "double", prop()),
        ("floor_height[ft]", "double", prop()),
        ("exterior_ua[Btu/degF/h]", "double", prop()),
        ("interior_ua[Btu/degF/h]", "double", prop()),
        ("interior_mass[Btu/degF]", "double", prop()),
        ("glazing[sf]", "double", prop()),
        ("glazing.north[sf]", "double", prop()),
        ("glazing.northeast[sf]", "double", prop()),
        ("glazing.east[sf]", "double", prop()),
        ("glazing.southeast[sf]", "double", prop()),
        ("glazing.south[sf]", "double", prop()),
        ("glazing.southwest[sf]", "double", prop()),
        ("glazing.west[sf]", "double", prop()),
        ("glazing.northwest[sf]", "double", prop()),
        ("glazing.horizontal[sf]", "double", prop()),
        ("glazing.coefficient[pu]", "double", prop()),
        ("occupancy", "double", prop()),
        ("occupants", "double", prop()),
        ("schedule", "char256", prop()),
        ("air_temperature[degF]", "double", prop(default="59")),
        ("mass_temperature[degF]", "double", prop(default="59")),
        ("temperature_change[degF/h]", "double", prop()),
        ("outdoor_temperature[degF]", "double", prop()),
        ("Qh[Btu/h]", "double", prop()),
        ("Qs[Btu/h]", "double", prop()),
        ("Qi[Btu/h]", "double", prop()),
        ("Qz[Btu/h]", "double", prop()),
        ("hvac_mode", "enumeration", prop(keywords=HC_KEYWORDS)),
        ("hvac.cooling.balance_temperature[degF]", "double", prop()),
        ("hvac.cooling.capacity[Btu/h]", "double", prop()),
        ("hvac.cooling.capacity_perF[Btu/degF/h]", "double", prop()),
        ("hvac.cooling.design_temperature[degF]", "double", prop()),
        ("hvac.cooling.efficiency[pu]", "double", prop()),
        ("hvac.cooling.cop[pu]", "double", prop()),
        ("hvac.heating.balance_temperature[degF]", "double", prop()),
        ("hvac.heating.capacity[Btu/h]", "double", prop()),
        ("hvac.heating.capacity_perF[Btu/degF/h]", "double", prop()),
        ("hvac.heating.design_temperature[degF]", "double", prop()),
        ("hvac.heating.efficiency[pu]", "double", prop()),
        ("hvac.heating.cop[pu]", "double", prop()),
        ("lights.capacity[kW]", "double", prop()),
        ("lights.fraction[pu]", "double", prop()),
        ("plugs.capacity[kW]", "double", prop()),
        ("plugs.fraction[pu]", "double", prop()),
        ("demand[kW]", "complex", prop()),
        ("total_load[kW]", "complex", prop()),
        ("energy[kWh]", "complex", prop()),
        ("power_factor", "double", prop()),
        ("power[kW]", "complex", prop()),
        ("current[A]", "complex", prop()),
        ("admittance[1/Ohm]", "complex", prop()),
        ("hvac.demand[kW]", "complex", prop()),
        ("hvac.load[kW]", "complex", prop()),
        ("hvac.energy[kWh]", "complex", prop()),
        ("hvac.power_factor", "double", prop(default="1")),
        ("lights.demand[kW]", "complex", prop()),
        ("lights.load[kW]", "complex", prop()),
        ("lights.energy[kWh]", "complex", prop()),
        ("lights.power_factor", "double", prop(default="1")),
        ("lights.heatgain_fraction", "double", prop()),
        ("lights.heatgain[kW]", "double", prop()),
        ("plugs.demand[kW]", "complex", prop()),
        ("plugs.load[kW]", "complex", prop()),
        ("plugs.energy[kWh]", "complex", prop()),
        ("plugs.power_factor", "double", prop(default="1")),
        ("plugs.heatgain_fraction", "double", prop()),
        ("plugs.heatgain[kW]", "double", prop()),
        ("cooling_setpoint[degF]", "double", prop(default="75")),
        ("heating_setpoint[degF]", "double", prop(default="70")),
        ("thermostat_deadband[degF]", "double", prop(default="1")),
        ("control.ventilation_fraction", "double", prop(default="1")),
        ("control.lighting_fraction", "double", prop(default="0.5")),
        ("ACH", "double", prop()),
    )

    #
    # Initialization
    #
    @classmethod
    def glazing(cls, model:Any, name:str) -> list[float]:
        """The nine glazing areas in compass point order; `glazing` and
        `glazing.horizontal` in the order the object set them (the last
        one wins)"""
        obj = model.objects[name]
        areas = [_d(model, name, f"glazing.{x}") for x in DIRECTIONS]
        horizontal = 0.0
        for key in list(obj):
            if key in ("glazing", "glazing.horizontal"):
                horizontal = text_to_double(obj[key], "sf")
        areas[0] = horizontal
        set_double(model, name, "glazing", horizontal)
        set_double(model, name, "glazing.horizontal", horizontal)
        return areas

    @classmethod
    def update_control_setpoints(cls, model:Any, name:str) -> None:
        """`office::update_control_setpoints()`

        Exceptions
        ----------
        - `Throw`: the thermostat points overlap
        """
        st = object_state(model, name)
        cool, heat, band = (_d(model, name, x) for x in ("cooling_setpoint", "heating_setpoint", "thermostat_deadband"))
        st["TcoolOn"], st["TcoolOff"] = cool + band, cool - band
        st["TheatOn"], st["TheatOff"] = heat - band, heat + band
        if st["TcoolOff"] - st["TheatOff"] <= 0:
            raise Throw("thermostat deadband causes heating/cooling turn-off points to overlap")
        set_double(model, name, "control.ventilation_fraction", _d(model, name, "ACH") if _d(model, name, "occupancy") > 0 else 0.0)

    @classmethod
    def init(cls, model:Any, name:str, t:int) -> bool: # pylint: disable=too-many-locals,too-many-statements
        """`office::init()`

        Exceptions
        ----------
        - `Throw`: a check fails (see the module description)
        """
        st = reset_state(model, name)
        st["clock"] = t
        st.update(Teq=0.0, Tevent=0.0, r1=0.0, r2=0.0, k1=0.0, k2=0.0, cop=0.0,
            c1=0.0, c2=0.0, c3=0.0, c4=0.0, c5=0.0, c6=0.0, c7=0.0)
        st["windows"] = cls.glazing(model, name)
        cls.update_control_setpoints(model, name)
        for prop_, default in (("floor_area", 10000), ("floor_height", 9), ("interior_mass", 40000),
                ("interior_ua", 1), ("exterior_ua", 0.375), ("hvac.cooling.design_temperature", 93),
                ("hvac.heating.design_temperature", -6), ("ACH", 1.5)):
            if _d(model, name, prop_) == 0:
                set_double(model, name, prop_, default)
        if get_text(model, name, "schedule") == "":
            model.objects[name]["schedule"] = "1-5 8-17"
        st["occupied"] = parse_schedule(get_text(model, name, "schedule"))

        area, height, ua, ach = (_d(model, name, x) for x in ("floor_area", "floor_height", "exterior_ua", "ACH"))
        heat_sp, cool_sp = _d(model, name, "heating_setpoint"), _d(model, name, "cooling_setpoint")
        if _d(model, name, "hvac.heating.capacity") == 0:
            design = _d(model, name, "hvac.heating.design_temperature")
            set_double(model, name, "hvac.heating.capacity", OVERSIZE*(ua*(heat_sp - design)
                - (design - heat_sp)*(AIR*height*area)*ach))
        if _d(model, name, "hvac.cooling.capacity") == 0:
            design = _d(model, name, "hvac.cooling.design_temperature")
            set_double(model, name, "hvac.cooling.capacity", OVERSIZE*(-ua*(design - cool_sp)
                - sum(st["windows"])*100*3.412*_d(model, name, "glazing.coefficient")
                - (design - cool_sp)*(AIR*height*area)*ach
                - (_d(model, name, "lights.capacity") + _d(model, name, "plugs.capacity"))*3.412))
        if _d(model, name, "hvac.cooling.cop") == 0:
            set_double(model, name, "hvac.cooling.cop", -3)
        if _d(model, name, "hvac.heating.cop") == 0:
            set_double(model, name, "hvac.heating.cop", 1.25)

        # climate data: the first climate object
        climates = [x for x in model.objects if model.objects[x].oclass.name == "climate"]
        if len(climates) > 1:
            gl_warning(f"house: {len(climates)} climates found, using first one defined")
        st["climate"] = climates[0] if climates else None

        checks = (
            ("floor height is not valid", _d(model, name, "floor_height") <= 0),
            ("interior mass is not valid", _d(model, name, "interior_mass") <= 0),
            ("interior UA is not valid", _d(model, name, "interior_ua") <= 0),
            ("exterior UA is not valid", _d(model, name, "exterior_ua") <= 0),
            ("floor area is not valid", _d(model, name, "floor_area") <= 0),
            ("control setpoint deadpoint is invalid", _d(model, name, "thermostat_deadband") <= 0),
            ("heating and cooling setpoints conflict", st["TheatOn"] >= st["TcoolOff"]),
            ("cooling capacity is not negative", _d(model, name, "hvac.cooling.capacity") >= 0),
            ("heating capacity is not positive", _d(model, name, "hvac.heating.capacity") <= 0),
            ("cooling cop is not negative", _d(model, name, "hvac.cooling.cop") >= 0),
            ("heating cop is not positive", _d(model, name, "hvac.heating.cop") <= 0),
            ("minimum ach is not positive", _d(model, name, "ACH") <= 0),
            ("auxiliary cutin is not positive", AUXILIARY_CUTIN <= 0),
            ("economizer cutin is above cooling setpoint deadband", ECONOMIZER_CUTIN >= cool_sp - _d(model, name, "thermostat_deadband")),
        )
        for text, failed in checks:
            if failed:
                raise Throw(text)
        return True

    #
    # Climate
    #
    @classmethod
    def outdoor(cls, model:Any, name:str) -> float:
        """Outdoor temperature (degF): the climate's, else 59 degF"""
        climate = object_state(model, name).get("climate")
        if climate is None:
            return STATIC_TEMPERATURE
        return text_to_double(model.get_property(climate, "temperature"), "degF")

    @classmethod
    def solar(cls, model:Any, name:str) -> list[float]:
        """The nine solar fluxes (W/sf) in compass point order: the
        climate's, else 0"""
        climate = object_state(model, name).get("climate")
        if climate is None:
            return [0.0]*9
        from climate.climate import FLUX # pylint: disable=import-outside-toplevel
        return [text_to_double(model.get_property(climate, x), "W/sf") for x in FLUX]

    #
    # Synchronization
    #
    @classmethod
    def presync(cls, model:Any, name:str, t:int) -> int: # pylint: disable=unused-argument
        """`office::presync()`"""
        st = object_state(model, name)
        t0 = st["clock"]
        set_double(model, name, "Qz", 0.0)
        set_double(model, name, "outdoor_temperature", cls.outdoor(model, name))
        if t0 > 0:
            when = localtime(model, t0)
            if get_text(model, name, "schedule") != "":
                occupied = st["occupied"][when.hour] >> weekday(when) & 1
                set_double(model, name, "occupancy", float(occupied))
        return TS_NEVER

    @classmethod
    def plc(cls, model:Any, name:str, t:int) -> int: # pylint: disable=unused-argument
        """`office::plc()`: the thermostat (called before `sync()`)"""
        st = object_state(model, name)
        tout = cls.outdoor(model, name)
        tair = _d(model, name, "air_temperature")
        tmass = _d(model, name, "mass_temperature")
        taux = _d(model, name, "heating_setpoint") - AUXILIARY_CUTIN
        min_ach = _d(model, name, "ACH")
        mode = get_int(model, name, "hvac_mode")
        cls.update_control_setpoints(model, name)
        vent = _d(model, name, "control.ventilation_fraction")
        if st["TheatOff"] < tair < st["TcoolOff"]:
            mode = HC_VENT if vent > 0 else HC_OFF
        elif tair <= st["TheatOn"] or mode in (HC_AUX, HC_HEAT):
            mode = HC_AUX if tair <= taux else HC_HEAT
        elif tair >= st["TcoolOn"] or mode in (HC_ECON, HC_COOL):
            if tout < ECONOMIZER_CUTIN:
                area, height = _d(model, name, "floor_area"), _d(model, name, "floor_height")
                qgain = (_d(model, name, "Qs") + _d(model, name, "Qi") - _d(model, name, "exterior_ua")*(tair - tout)
                    - _d(model, name, "interior_ua")*(tair - tmass))
                try:
                    vent = qgain / ((tair - tout)*(AIR*height*area))
                except ZeroDivisionError:
                    vent = math.copysign(math.inf, qgain) if qgain else math.nan
                if vent < min_ach:
                    vent = min_ach
                    mode = HC_ECON
                elif vent > 5.0:
                    if tout > tair:
                        vent = min_ach
                    mode = HC_COOL
                else:
                    mode = HC_ECON
                set_double(model, name, "control.ventilation_fraction", vent)
            else:
                mode = HC_COOL
        set_int(model, name, "hvac_mode", mode)
        return TS_NEVER

    @classmethod
    def update_enduse(cls, model:Any, name:str, enduse:str, t0:int, t1:int) -> None:
        """`office::update_lighting()` and `update_plugs()`"""
        power = set_power_factor(_d(model, name, f"{enduse}.capacity")*_d(model, name, f"{enduse}.fraction"),
            _d(model, name, f"{enduse}.power_factor"))
        set_complex(model, name, f"{enduse}.load", power, "j")
        if 0 < t0 < t1:
            energy = _c(model, name, f"{enduse}.energy") + power*(t1 - t0)/3600
            set_complex(model, name, f"{enduse}.energy", energy, "j")
        set_double(model, name, f"{enduse}.heatgain", abs(power)*_d(model, name, f"{enduse}.heatgain_fraction"))

    @classmethod
    def update_hvac(cls, model:Any, name:str) -> float: # pylint: disable=too-many-locals,too-many-branches,too-many-statements
        """`office::update_hvac()`: the HVAC heat gain (Btu/h), with the
        HVAC load and the event temperature set

        Exceptions
        ----------
        - `Throw`: the mode is not valid, or the HVAC load is negative or
          not finite
        """
        st = object_state(model, name)
        ti = _d(model, name, "air_temperature")
        dti = _d(model, name, "temperature_change")
        tout = cls.outdoor(model, name)
        trange = 40.0
        heat_balance = _d(model, name, "hvac.heating.balance_temperature")
        taux = heat_balance - trange
        tecon = _d(model, name, "hvac.cooling.balance_temperature")
        tmax_cool = _d(model, name, "hvac.cooling.design_temperature")
        mode = get_int(model, name, "hvac_mode")
        area, height = _d(model, name, "floor_area"), _d(model, name, "floor_height")
        ventilation = (tout - ti)*(AIR*height*area)*_d(model, name, "control.ventilation_fraction")
        qvent = qactive = 0.0
        if mode in (HC_OFF, HC_VENT):
            st["cop"] = 0.0
            if mode == HC_VENT:
                qvent = ventilation
            if dti < 0 and ti < st["TcoolOn"]:
                st["Tevent"] = st["TheatOn"]
            elif dti > 0 and ti > st["TheatOn"]:
                st["Tevent"] = st["TcoolOn"]
            else:
                st["Tevent"] = st["Teq"]
        elif mode == HC_HEAT:
            st["cop"] = 1.0 + (_d(model, name, "hvac.heating.cop") - 1)*(tout - taux)/trange
            qactive = _d(model, name, "hvac.heating.capacity") + _d(model, name, "hvac.heating.capacity_perF")*(heat_balance - tout)
            qvent = ventilation
            st["Tevent"] = st["TheatOff"]
        elif mode == HC_AUX:
            st["cop"] = 1.0
            qactive = _d(model, name, "hvac.heating.capacity")
            qvent = ventilation
            st["Tevent"] = st["TheatOff"]
        elif mode == HC_COOL:
            try:
                st["cop"] = -1.0 - (_d(model, name, "hvac.cooling.cop") + 1)*(tout - tmax_cool)/(tmax_cool - tecon)
            except ZeroDivisionError:
                st["cop"] = math.nan
            qactive = _d(model, name, "hvac.cooling.capacity") - _d(model, name, "hvac.cooling.capacity_perF")*(tout - tecon)
            qvent = ventilation
            st["Tevent"] = st["TcoolOff"]
        elif mode == HC_ECON:
            st["cop"] = 0.0
            qvent = ventilation
            st["Tevent"] = st["TcoolOff"]
        else:
            raise Throw("hvac mode is invalid")

        if qactive != 0:
            try:
                kw = qactive/st["cop"]/1000
            except ZeroDivisionError:
                kw = math.copysign(math.inf, qactive)
            power = set_power_factor(kw, _d(model, name, "hvac.power_factor"))
        else:
            power = 0j
        if qvent != 0:
            power += complex(.1, -0.01)/1000*area
        set_complex(model, name, "hvac.load", power, "j")
        set_complex(model, name, "hvac.energy", _c(model, name, "hvac.energy") + power, "j")
        if power.real < 0:
            raise Throw("hvac unit is generating electricity")
        if not math.isfinite(power.real) or not math.isfinite(power.imag):
            raise Throw("hvac power is not finite")
        return qvent + qactive

    @classmethod
    def _warn(cls, model:Any, name:str, text:str, *times:int) -> None:
        """A warning `office:ID (NAME) TEXT` with local times"""
        obj = model.objects[name]
        label = name if name != f"{obj.oclass.name}:{obj.id}" else "anonymous"
        stamps = [model.globals.timestamp_to_string(x) for x in times]
        gl_warning(f"office:{obj.id} ({label}) {text}".format(*stamps))

    @classmethod
    def sync(cls, model:Any, name:str, t1:int) -> int: # pylint: disable=too-many-locals,too-many-statements,too-many-branches
        """`office::plc()` then `office::sync()`

        Exceptions
        ----------
        - `Throw`: the model has no stable solution (see `update_hvac()`)
        """
        st = object_state(model, name)
        t0 = st["clock"]
        failed = False
        try:
            cls.plc(model, name, t1)
        except Throw as err:
            # gridlabd's core writes the T_CATCHALL() message, runs sync,
            # and returns the earlier time, TS_INVALID
            catchall(model, name, "plc", err)
            failed = True
        cls.update_enduse(model, name, "lights", t0, t1)
        cls.update_enduse(model, name, "plugs", t0, t1)

        tout = cls.outdoor(model, name)
        ua, cm, um = (_d(model, name, x) for x in ("exterior_ua", "interior_mass", "interior_ua"))
        mode = get_int(model, name, "hvac_mode")
        warn = bool(g(model, "warn_control"))
        low, high = g_double(model, "warn_low_temp"), g_double(model, "warn_high_temp")

        dt1 = float(t1 - t0) if t0 > 0 else 0.0
        if dt1 > 0:
            dt = dt1/3600
            if st["c2"] != 0:
                e1 = st["k1"]*math.exp(st["r1"]*dt)
                e2 = st["k2"]*math.exp(st["r2"]*dt)
                ti = e1 + e2 + st["Teq"]
                tm = ((st["r1"] - st["c1"])*e1 + (st["r2"] - st["c1"])*e2 + st["c6"])/st["c2"] + st["Teq"]
                set_double(model, name, "air_temperature", ti)
                set_double(model, name, "mass_temperature", tm)
                if warn:
                    if ti < low or ti > high:
                        cls._warn(model, name, f"air temperature excursion ({ti:.1f} degF) at between {{}} and {{}}", t0, t1)
                    if tm < low or tm > high:
                        cls._warn(model, name, f"mass temperature excursion ({tm:.1f} degF) at between {{}} and {{}}", t0, t1)
                energy = _c(model, name, "energy") + _c(model, name, "total_load")*dt
                set_complex(model, name, "energy", energy, "j")

            area, height = _d(model, name, "floor_area"), _d(model, name, "floor_height")
            ca = AIR*height*area
            qi = _d(model, name, "lights.heatgain") + _d(model, name, "plugs.heatgain")
            set_double(model, name, "Qi", qi)
            solar = cls.solar(model, name)
            qs = sum(st["windows"][i]*solar[i]/10 for i in range(9))*3.412
            set_double(model, name, "Qs", qs)
            if qs < 0:
                raise Throw("solar gain is negative?!?")
            qh = cls.update_hvac(model, name)
            set_double(model, name, "Qh", qh)
            if ca <= 0:
                raise Throw("Ca must be positive")
            if cm <= 0:
                raise Throw("Cm must be positive")

            f_air = 1.0
            qa = qh + f_air*(qi + qs)
            qm = (1 - f_air)*(qi + qs)
            c1 = -(ua + um)/ca
            c2 = um/ca
            c3 = (qa + tout*ua)/ca
            c6 = qm/cm
            c7 = qa/ca
            c4 = um/cm
            c5 = -c4
            if c2 <= 0:
                raise Throw("Um must be positive")
            p1 = 1/c2
            p2 = -(c5 + c1)/c2
            p3 = c1*c5/c2 - c4
            p4 = -c3*c5/c2 + c6
            if p3 == 0:
                raise Throw("Teq is not finite")
            teq = p4/p3
            ra = 2*p1
            rb = -p2/ra
            rr = p2*p2 - 4*p1*p3
            if rr < 0:
                raise Throw("thermal solution does not exist")
            rc = math.sqrt(rr)/ra
            r1, r2 = rb + rc, rb - rc
            if r1 > 0 or r2 > 0:
                raise Throw("thermal solution has runaway condition")
            ti = _d(model, name, "air_temperature")
            tm = _d(model, name, "mass_temperature")
            dti = c2*tm + c1*ti - (c1 + c2)*tout + c7
            set_double(model, name, "temperature_change", dti)
            k1 = (r2*ti - r2*teq - dti)/(r2 - r1)
            k2 = (dti - r1*k1)/r2
            st.update(c1=c1, c2=c2, c3=c3, c4=c4, c5=c5, c6=c6, c7=c7, Teq=teq, r1=r1, r2=r2, k1=k1, k2=k2)

            total = _c(model, name, "lights.load") + _c(model, name, "plugs.load") + _c(model, name, "hvac.load")
            set_complex(model, name, "total_load", total, "j")

            if warn:
                if mode in (HC_HEAT, HC_AUX) and teq < st["TheatOff"]:
                    cls._warn(model, name, f"{'primary' if mode == HC_HEAT else 'auxiliary'} heating undersized between {{}} and {{}}", t0, t1)
                elif mode == HC_COOL and teq > st["TcoolOff"]:
                    cls._warn(model, name, "cooling undersized between {} and {}", t0, t1)
                elif mode == HC_ECON and teq > st["TcoolOff"]:
                    cls._warn(model, name, "insufficient economizer control at {}", t1)

        st["clock"] = t1
        result = cls.next_event(model, name, t1)
        return TS_INVALID if failed else result

    @classmethod
    def next_event(cls, model:Any, name:str, t1:int) -> int:
        """The time of the next event (`office::sync()`'s result)"""
        st = object_state(model, name)
        if st["Tevent"] == st["Teq"]:
            return -(t1 + 3600)
        dt2 = e2solve(st["k1"], st["r1"], st["k2"], st["r2"], st["Teq"] - st["Tevent"])*3600
        if math.isnan(dt2) or not math.isfinite(dt2) or dt2 < 0:
            dti = _d(model, name, "temperature_change")
            if dti == 0:
                return -(t1 + 3600)
            dt2 = min(abs(3600/dti), 3600)
            return -(t1 + int(dt2))
        if dt2 < 1:
            return t1 + 1
        return t1 + int(dt2)

__all__ = ["Office", "parse_schedule", "set_power_factor", "MODULE"]
