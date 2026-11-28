# pylint: disable=line-too-long,too-many-lines
"""Class `waterheater`: an electric, gas, or heat pump storage water heater

Syntax
------

    object waterheater {
        parent <house>;
        tank_volume <real> gal;
        tank_UA <real> Btu*h/degF;
        tank_diameter <real> ft;
        tank_height <real> ft;
        water_demand <real> gpm;
        heating_element_capacity <real> kW;
        inlet_water_temperature <real> degF;
        heat_mode {ELECTRIC,GASHEAT,HEAT_PUMP};
        location {INSIDE,GARAGE};
        tank_setpoint <real> degF;
        thermostat_deadband <real> degF;
        temperature <real> degF;
        // and the properties of residential_enduse
    }

Description
-----------

A `waterheater` models the hot water in a storage tank with gridlabd's
one-node model (a well-mixed tank at `temperature`) and two-node model (a
hot layer of `height` above inlet-temperature water), switching between
them as the hot water is drawn (`water_demand`) and recovered. Its
ambient temperature is the parent house's `air_temperature` inside, or the
mean of it and the `outdoor_temperature` in the garage (74 and 68 degF
without them, with a warning).

When it is created it draws a location (80% garage), a setpoint (normal,
125 degF, s.d. 5, within 90 to 160), and a deadband (1 + |normal 2, s.d.
1|, at most 10); its tank UA is 2 Btu/h/degF, its breaker 30 A on a 240 V
circuit, and its load constant impedance, unless given. When it
initializes, it completes the tank volume (50 gal), height (3.782 ft), and
diameter from those given, checks the setpoint (90 to 160 degF) and
deadband (0 to 10 degF), sizes the element (1 kW for a heat pump, 4.5 kW
for 50 gal or more, else 3.2, 3.5, or 4.5 kW at random), draws an initial
temperature within the deadband when below the inlet temperature, and is
attached to its parent house's panel.

At each time step it is expected to:

1. (top-down) advance the temperature, or the hot water height, of its
   current model over the time since its last update, with the previous
   step's water demand, and warn when it boils;
2. (bottom-up) run its thermostat (gridlabd's `plc_waterheater()`), apply
   the override, choose the model and load state (depleting, recovering,
   stable) and the time of the next transition, set its load (the element,
   or the gas fan or standby power) and ZIP parts, its heat gain to the
   house (tank losses inside, less a heat pump's heat taken from the
   air), `actual_power` at the circuit voltage, and return the next
   transition time as a soft event;
3. (commit) remember the temperatures and water demand of the step.

Caveats
-------

- The `FORTRAN` model's external solver is commented out in gridlabd, so
  the model only keeps its bookkeeping, as here.
- `water_demand` is set by users (or played); gridlabd's water demand
  loadshapes are not modeled.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. Random draws use the object's generator (see `residential.house`).

References
----------

- `arras-energy/gridlabd`: `module/residential/waterheater.cpp`, `waterheater.h`, `residential.h`
- [Waterheater](https://docs.gridlabd.us/index.html?owner=arras-energy&project=gridlabd&doc=/Module/Residential/Waterheater.md)
"""

import math
from typing import Any

from ._base import prop, keywords
from ._common import (TS_NEVER, TS_INVALID, BTUPHPKW, EUC_IS220, OV_NORMAL, OV_ON, OV_OFF, PS_ON, PS_OFF,
    msg, parent_of, object_state, object_rng, get_double, clip, sqrt, exp, fdiv, sync_failed)
from .residential_enduse import ResidentialEnduse, EnduseMembers

ONENODE, TWONODE, FORTRAN, NONE = range(4)
"""`waterheater_model` values"""

DEPLETING, RECOVERING, STABLE = range(3)
"""`load_state` values"""

INSIDE, GARAGE = range(2)
"""`location` values"""

FULL, PARTIAL, EMPTY = range(3)
"""`current_tank_status` values"""

ELECTRIC, GASHEAT, HEAT_PUMP = range(3)
"""`heat_mode` values"""

TSTAT_PRECISION = 0.01
HEIGHT_PRECISION = 0.01
RHOWATER = 62.4
GALPCF = 7.4805195
ROUNDOFF = 1e-6
CP = 1.0
PI = 3.1415926535897931

_TRIP_COUNTER = [0]
"""`actual_kW()`'s static trip counter (shared by every water heater)"""

class WrongModel(Exception):
    """gridlabd's `WRONGMODEL` exception"""

class WaterheaterMembers(EnduseMembers): # pylint: disable=too-many-instance-attributes
    """The members of a water heater"""

    MAP = (
        *EnduseMembers.MAP,
        ("tank_volume", "tank_volume", "d"),
        ("tank_UA", "tank_UA", "d"),
        ("tank_diameter", "tank_diameter", "d"),
        ("tank_height", "tank_height", "d"),
        ("water_demand", "water_demand", "d"),
        ("heating_element_capacity", "heating_element_capacity", "d"),
        ("Tinlet", "inlet_water_temperature", "d"),
        ("current_model", "waterheater_model", "i"),
        ("heat_mode", "heat_mode", "i"),
        ("location", "location", "i"),
        ("tank_setpoint", "tank_setpoint", "d"),
        ("thermostat_deadband", "thermostat_deadband", "d"),
        ("Tw", "temperature", "d"),
        ("h", "height", "d"),
        ("load.total", "demand", "c"),
        ("actual_load", "actual_load", "d"),
        ("prev_load", "previous_load", "d"),
        ("waterheater_actual_power", "actual_power", "c"),
        ("is_waterheater_on", "is_waterheater_on", "d"),
        ("gas_fan_power", "gas_fan_power", "d"),
        ("gas_standby_power", "gas_standby_power", "d"),
        ("HP_COP", "heat_pump_coefficient_of_performance", "d"),
        ("Tcontrol", "Tcontrol", "d"),
        ("current_tank_state", "current_tank_status", "i"),
        ("dr_signal", "dr_signal", "d"),
        ("fwh_cop_current", "COP", "d"),
        ("operating_mode", "operating_mode", "d"),
        ("simulation_time", "fortran_sim_time", "d"),
        ("fwh_power_now", "waterheater_power", "d"),
        ("load_state", "load_state", "i"),
        ("actual_voltage", "actual_voltage", "d"),
        ("nominal_voltage", "nominal_voltage", "d"),
        ("re_override", "re_override", "i"),
    )

    def __init__(self, model:Any, name:str):
        super().__init__(model, name)
        self.load.name = "waterheater"
        for member in ("time_to_transition", "Tset_curtail", "area", "height", "Ton", "Toff", "Cw", "Tlower",
                "Tlower_old", "Tupper", "Tupper_old", "Tw_old", "water_demand_old", "fwh_cop", "fwh_power", "fwh_energy",
                "ambient_temp", "ambient_rh", "tank_heat_loss_rate"):
            setattr(self, member, 0.0)
        self.heat_needed = False
        self.fwh_sim_time = 0
        self.coarse_tank_grid = self.fine_tank_grid = 0
        self.tank_water_temp = [0.0]*144
        self.init_tank_temp = [0.0]*144
        self.fortran: dict[str,Any] = {}

class Waterheater(ResidentialEnduse): # pylint: disable=too-many-public-methods
    """Behavior of class `waterheater`"""

    NAME = "waterheater"
    PARENT = "residential_enduse"
    PASSCONFIG = "PRETOPDOWN|BOTTOMUP|POSTTOPDOWN|AUTOLOCK"
    EVENTS = ("init", "presync", "sync", "postsync", "commit")
    MEMBERS = WaterheaterMembers

    PROPERTIES = (
        ("tank_volume[gal]", "double", prop("the volume of water in the tank when it is full")),
        ("tank_UA[Btu*h/degF]", "double", prop("the UA of the tank (surface area divided by R-value)")),
        ("tank_diameter[ft]", "double", prop("the diameter of the water heater tank")),
        ("tank_height[ft]", "double", prop("the height of the water heater tank")),
        ("water_demand[gpm]", "double", prop("the hot water draw from the water heater")),
        ("heating_element_capacity[kW]", "double", prop("the power of the heating element")),
        ("inlet_water_temperature[degF]", "double", prop("the inlet temperature of the water tank", "60")),
        ("waterheater_model", "enumeration", prop("the water heater model to use", "ONENODE", keywords=keywords(("ONENODE", ONENODE), ("TWONODE", TWONODE), ("FORTRAN", FORTRAN), ("NONE", NONE)))),
        ("heat_mode", "enumeration", prop("the energy source for heating the water heater", "ELECTRIC", keywords=keywords(("ELECTRIC", ELECTRIC), ("GASHEAT", GASHEAT), ("HEAT_PUMP", HEAT_PUMP)))),
        ("location", "enumeration", prop("whether the water heater is inside or outside", "INSIDE", keywords=keywords(("INSIDE", INSIDE), ("GARAGE", GARAGE)))),
        ("tank_setpoint[degF]", "double", prop("the temperature around which the water heater will heat its contents")),
        ("thermostat_deadband[degF]", "double", prop("the degree to heat the water tank, when needed")),
        ("temperature[degF]", "double", prop("the outlet temperature of the water tank")),
        ("height[ft]", "double", prop("the height of the hot water column within the water tank")),
        ("demand[kVA]", "complex", prop("the water heater power consumption")),
        ("actual_load[kW]", "double", prop("the actual load based on the current voltage across the coils")),
        ("previous_load[kW]", "double", prop("the previous load based on voltage across the coils at the last sync operation")),
        ("actual_power[kVA]", "complex", prop("the actual power based on the current voltage across the coils")),
        ("is_waterheater_on", "double", prop("simple logic output to determine state of waterheater (1-on, 0-off)")),
        ("gas_fan_power[kW]", "double", prop("load of a running gas waterheater", "-1")),
        ("gas_standby_power[kW]", "double", prop("load of a gas waterheater in standby", "-1")),
        ("heat_pump_coefficient_of_performance[Btu/kWh]", "double", prop("current COP of the water heater pump - currently calculated internally and not an input")),
        ("Tcontrol[degF]", "double", prop("in heat pump operation, defines the blended temperature used for turning on and off HP - currently calculated internally and not an input")),
        ("current_tank_status", "enumeration", prop(None, "FULL", keywords=keywords(("FULL", FULL), ("PARTIAL", PARTIAL), ("EMPTY", EMPTY)))),
        ("dr_signal", "double", prop("the on/off signal to send to the fortran waterheater model", "1")),
        ("COP", "double", prop("the cop of the fortran heat pump water heater model.")),
        ("operating_mode", "double", prop("the operating mode the fortran water heater should be using.")),
        ("fortran_sim_time[s]", "double", prop("the amount of time the fortran model should simulate.")),
        ("waterheater_power[kW]", "double", prop("the current power draw from the fortran water heater.")),
        ("load_state", "enumeration", prop(None, "DEPLETING", keywords=keywords(("DEPLETING", DEPLETING), ("RECOVERING", RECOVERING), ("STABLE", STABLE)))),
        ("actual_voltage", "double", prop(access="HIDDEN")),
        ("nominal_voltage", "double", prop(access="HIDDEN")),
        ("re_override", "enumeration", prop("the override setting for the water heater", "OV_NORMAL", keywords=keywords(("OV_ON", OV_ON), ("OV_NORMAL", OV_NORMAL), ("OV_OFF", OV_OFF)))),
    )

    CREATE: dict[str,Any] = {
        **ResidentialEnduse.CREATE,
        "load.breaker_amps": 30.0,
        "load.config": EUC_IS220,
        "load.power_fraction": 0.0,
        "load.impedance_fraction": 1.0,
        "load.heatgain_fraction": 0.0,
    }
    """`waterheater::create()` on the inherited members (the random values
    are drawn by `create()`)"""

    @classmethod
    def create(cls, model:Any, name:str, m:Any) -> None:
        """`waterheater::create()`: the random location, setpoint, deadband,
        and tank UA, in gridlabd's order of draws"""
        super().create(model, name, m)
        rng = object_state(model, name).setdefault("rng", object_rng(model, name))
        obj = model.objects[name]
        def unset(prop_:str) -> bool:
            return obj.get(prop_) in (None, "")
        location = GARAGE if rng.random() < 0.80 else INSIDE
        rng.gauss(130, 10)
        rng.gauss(5, 1)
        setpoint = min(160.0, max(90.0, rng.gauss(125, 5)))
        deadband = min(10.0, abs(rng.gauss(2, 1)) + 1)
        tank_ua = clip(rng.gauss(2.0, 0.20), 0.1, 10) * (m.tank_volume if not unset("tank_volume") else 0.0)/50
        if tank_ua <= 1.0:
            tank_ua = 2.0
        if unset("location"):
            m.location = location
        if unset("tank_setpoint"):
            m.tank_setpoint = setpoint
        if unset("thermostat_deadband"):
            m.thermostat_deadband = deadband
        if unset("tank_UA"):
            m.tank_UA = tank_ua

    #
    # Model
    #
    @classmethod
    def ambient(cls, model:Any, name:str, m:Any) -> float:
        """`get_Tambient()`"""
        parent = parent_of(model, name)
        def value(prop_:str, default:float) -> float:
            if parent is None or model.objects[parent].oclass.find_property(prop_) is None:
                return default
            return get_double(model, parent, prop_)
        ratio = 0.5 if m.location == GARAGE else 1.0
        return value("air_temperature", 74.0) * ratio + value("outdoor_temperature", 68.0) * (1 - ratio)

    @classmethod
    def tank_state(cls, m:Any) -> int:
        """`tank_state()`"""
        if m.h >= m.height - HEIGHT_PRECISION:
            return FULL
        if m.h <= HEIGHT_PRECISION:
            return EMPTY
        return PARTIAL

    @classmethod
    def hp_cop(cls, model:Any, name:str, m:Any) -> float:
        """Heat pump COP"""
        m.HP_COP = (1.04 + (1.21 - 1.04) * (cls.ambient(model, name, m) - 50) / (70 - 50)) * (5.259 - 0.0255 * m.Tw)
        return m.HP_COP

    @classmethod
    def actual_kw(cls, model:Any, name:str, m:Any) -> float:
        """`actual_kW()`"""
        if m.heat_needed and m.re_override != OV_OFF:
            if m.heat_mode == GASHEAT:
                return m.heating_element_capacity
            v = cls.circuit_voltage(model, name)
            m.actual_voltage = v if v is not None else m.nominal_voltage
            if m.actual_voltage > 2.0*m.nominal_voltage:
                _TRIP_COUNTER[0] += 1
                if _TRIP_COUNTER[0] - 1 > 10:
                    msg(model, name).error(f"Water heater line voltage for waterheater:{model.objects[name].id} is too high, exceeds twice nominal voltage.")
                else:
                    return 0.0
            if m.heat_mode == ELECTRIC:
                return m.heating_element_capacity * (m.actual_voltage*m.actual_voltage) / (m.nominal_voltage*m.nominal_voltage)
            m.heating_element_capacity = (1.09 + (1.17 - 1.09) * (cls.ambient(model, name, m) - 50) / (70 - 50)) * (0.379 + 0.00364 * m.Tw)
            return m.heating_element_capacity
        return 0.0

    @classmethod
    def dhdt(cls, model:Any, name:str, m:Any, h:float) -> float:
        """`dhdt()`"""
        if m.Tw - m.Tlower < ROUNDOFF:
            return 0.0
        mdot = m.water_demand * 60 * RHOWATER / GALPCF
        c1 = RHOWATER * CP * m.area * (m.Tw - m.Tlower)
        if c1 <= ROUNDOFF:
            return 0.0
        tamb = cls.ambient(model, name, m)
        gain = cls.actual_kw(model, name, m) * BTUPHPKW * (cls.hp_cop(model, name, m) if m.heat_mode == HEAT_PUMP else 1)
        ca = -mdot / (RHOWATER * m.area) + (gain + m.tank_UA * (tamb - m.Tlower)) / c1
        cb = (m.tank_UA / m.height) * (m.Tw - m.Tlower) / c1
        return ca - cb*h

    @classmethod
    def new_time_1node(cls, model:Any, name:str, m:Any, t0:float, t1:float) -> float:
        """`new_time_1node()`"""
        mdot_cp = CP * m.water_demand * 60 * RHOWATER / GALPCF
        if m.Cw <= ROUNDOFF:
            return -1.0
        tamb = cls.ambient(model, name, m)
        gain = cls.actual_kw(model, name, m)*BTUPHPKW*(cls.hp_cop(model, name, m) if m.heat_mode == HEAT_PUMP else 1)
        c1 = ((gain + m.tank_UA * tamb) + mdot_cp*m.Tinlet) / m.Cw
        c2 = -(m.tank_UA + mdot_cp) / m.Cw
        if abs(c1 + c2*t1) <= ROUNDOFF or abs(c1 + c2*t0) <= ROUNDOFF or abs(c2) <= ROUNDOFF:
            return -1.0
        return (math.log(abs(c1 + c2 * t1)) - math.log(abs(c1 + c2 * t0))) / c2

    @classmethod
    def new_temp_1node(cls, model:Any, name:str, m:Any, t0:float, delta_t:float) -> float:
        """`new_temp_1node()`"""
        mdot_cp = CP * m.water_demand_old * 60 * RHOWATER / GALPCF
        if m.Cw <= ROUNDOFF or (m.tank_UA + mdot_cp) <= ROUNDOFF:
            return t0
        c1 = (m.tank_UA + mdot_cp) / m.Cw
        tamb = cls.ambient(model, name, m)
        gain = cls.actual_kw(model, name, m)*BTUPHPKW*(cls.hp_cop(model, name, m) if m.heat_mode == HEAT_PUMP else 1)
        c2 = (gain + mdot_cp*m.Tinlet + m.tank_UA*tamb) / (m.tank_UA + mdot_cp)
        return c2 - (c2 - t0) * exp(-c1 * delta_t)

    @classmethod
    def new_time_2zone(cls, model:Any, name:str, m:Any, h0:float, h1:float) -> float:
        """`new_time_2zone()`"""
        c0 = RHOWATER * CP * m.area * (m.Tw - m.Tlower)
        if abs(c0) <= ROUNDOFF or m.height <= ROUNDOFF:
            return -1.0
        cb = (m.tank_UA / m.height) * (m.Tw - m.Tlower) / c0
        if abs(cb) <= ROUNDOFF:
            return -1.0
        dhdt1 = abs(cls.dhdt(model, name, m, h1))
        dhdt0 = abs(cls.dhdt(model, name, m, h0))
        def log(x:float) -> float:
            return math.log(x) if x > 0 else (-math.inf if x == 0 else math.nan)
        return (log(dhdt1) - log(dhdt0)) / -cb

    @classmethod
    def new_h_2zone(cls, model:Any, name:str, m:Any, h0:float, delta_t:float) -> float:
        """`new_h_2zone()`"""
        if delta_t <= ROUNDOFF:
            return h0
        mdot = m.water_demand_old * 60 * RHOWATER / GALPCF
        c1 = RHOWATER * CP * m.area * (m.Tw - m.Tlower)
        if abs(c1) <= ROUNDOFF:
            return m.height
        tamb = cls.ambient(model, name, m)
        gain = cls.actual_kw(model, name, m)*BTUPHPKW*(cls.hp_cop(model, name, m) if m.heat_mode == HEAT_PUMP else 1)
        ca = -mdot / (RHOWATER * m.area) + (gain + m.tank_UA * (tamb - m.Tlower)) / c1
        cb = (m.tank_UA / m.height) * (m.Tw - m.Tlower) / c1
        if abs(cb) <= ROUNDOFF:
            return m.height
        return ((exp(cb * delta_t) * (ca + cb * h0)) - ca) / cb

    @classmethod
    def update_T_and_or_h(cls, model:Any, name:str, m:Any, n_hours:float) -> None: # pylint: disable=invalid-name
        """`update_T_and_or_h()`"""
        model_ = m.current_model
        if model_ == TWONODE:
            m.heat_needed = True
            if m.load_state in (DEPLETING, RECOVERING):
                try:
                    m.h = cls.new_h_2zone(model, name, m, m.h, n_hours)
                except WrongModel:
                    m.current_model = model_ = ONENODE
            if model_ == TWONODE:
                if m.h < ROUNDOFF:
                    vol_over = m.tank_volume/GALPCF * m.h/m.height
                    energy_over = vol_over * RHOWATER * CP * (m.Tw - m.Tlower)
                    tnew = m.Tlower + energy_over/m.Cw
                    m.Tw = m.Tlower = tnew
                    m.h = 0
                elif m.h > m.height:
                    vol_over = m.tank_volume/GALPCF * (m.h - m.height)/m.height
                    energy_over = vol_over * RHOWATER * CP * (m.Tw - m.Tlower)
                    m.Tw = m.Tw + energy_over/m.Cw
                    m.Tlower = m.Tinlet
                    m.h = m.height
        if model_ == ONENODE:
            m.Tw = cls.new_temp_1node(model, name, m, m.Tw, n_hours)
            m.Tlower = m.Tinlet
        m.power_state = PS_ON if m.heat_needed else PS_OFF

    @classmethod
    def thermostat(cls, m:Any) -> None:
        """`waterheater::thermostat()` (gridlabd's `plc_waterheater()`)"""
        m.Ton = m.tank_setpoint - m.thermostat_deadband/2
        m.Toff = m.tank_setpoint + m.thermostat_deadband/2
        status = cls.tank_state(m)
        if status == FULL:
            if m.Tw - TSTAT_PRECISION < m.Ton:
                m.heat_needed = True
            elif m.Tw + TSTAT_PRECISION > m.Toff:
                m.heat_needed = False
        elif status == PARTIAL:
            if m.heat_mode == HEAT_PUMP:
                if m.Tcontrol - TSTAT_PRECISION < m.Ton:
                    m.heat_needed = True
                elif m.Tcontrol + TSTAT_PRECISION > m.Toff:
                    m.heat_needed = False
            else:
                m.heat_needed = True
        else:
            m.heat_needed = True

    @classmethod
    def set_current_model_and_load_state(cls, model:Any, name:str, m:Any) -> int: # pylint: disable=too-many-branches,too-many-statements
        """`set_current_model_and_load_state()`"""
        dhdt_now = cls.dhdt(model, name, m, m.h)
        dhdt_full = cls.dhdt(model, name, m, m.height)
        dhdt_empty = cls.dhdt(model, name, m, 0.0)
        m.current_model = NONE
        m.load_state = STABLE
        status = m.current_tank_state = cls.tank_state(m)
        if status == PARTIAL:
            m.Tcontrol = (m.h*m.Tw + (m.height - m.h)*m.Tinlet) / m.height
        else:
            m.Tcontrol = m.Tw
        def hp_thermostat() -> None:
            if m.Tcontrol - TSTAT_PRECISION < m.Ton:
                m.heat_needed = True
            elif m.Tcontrol + TSTAT_PRECISION > m.Toff:
                m.heat_needed = False
        def ov_off() -> None:
            m.heat_needed = False
            m.current_model = TWONODE if m.water_demand > 0 or m.h < (m.tank_height - HEIGHT_PRECISION) else ONENODE
        if status == EMPTY:
            if dhdt_empty <= 0.0:
                m.current_model = ONENODE
                m.load_state = DEPLETING
                m.Tw = m.Tupper = m.Tinlet + HEIGHT_PRECISION
                m.Tlower = m.Tinlet
                m.h = m.height
            elif dhdt_full > 0:
                m.heat_needed = True
                m.current_model = TWONODE
                m.load_state = RECOVERING
            else:
                m.load_state = STABLE
        elif status == FULL:
            if dhdt_full < 0:
                cur_heat_needed = m.heat_needed
                if m.heat_mode == HEAT_PUMP:
                    hp_thermostat()
                else:
                    m.heat_needed = True
                dhdt_full_temp = cls.dhdt(model, name, m, m.height)
                if dhdt_full_temp < 0:
                    if m.heat_mode == HEAT_PUMP and not m.heat_needed:
                        m.current_model = ONENODE
                    else:
                        m.current_model = TWONODE
                    m.load_state = DEPLETING
                else:
                    m.current_model = ONENODE
                    m.heat_needed = cur_heat_needed
                    m.load_state = RECOVERING if m.heat_needed else DEPLETING
                if m.re_override == OV_OFF:
                    m.load_state = DEPLETING
                    ov_off()
                elif dhdt_full_temp < 0:
                    m.current_model = TWONODE
                    m.load_state = DEPLETING
                else:
                    m.current_model = ONENODE
                    m.heat_needed = cur_heat_needed
                    m.load_state = RECOVERING if m.heat_needed else DEPLETING
            elif dhdt_empty > 0:
                m.current_model = ONENODE
                m.load_state = RECOVERING
                if m.re_override == OV_OFF:
                    m.heat_needed = False
                    m.load_state = DEPLETING
            else:
                m.load_state = STABLE
                if m.re_override == OV_OFF:
                    m.heat_needed = False
        else:
            if m.heat_mode == HEAT_PUMP:
                if m.Tcontrol - TSTAT_PRECISION < m.Ton or m.heat_needed:
                    m.heat_needed = True
                    m.current_model = TWONODE
                elif m.Tcontrol + TSTAT_PRECISION > m.Toff:
                    m.heat_needed = False
                    m.current_model = ONENODE
                stable_model = ONENODE
            else:
                m.current_model = TWONODE
                m.heat_needed = True
                stable_model = NONE
            if dhdt_now < 0 <= dhdt_now * dhdt_empty:
                m.load_state = DEPLETING
            elif dhdt_now > 0 and (dhdt_now * dhdt_full) >= 0:
                m.load_state = RECOVERING
            else:
                m.current_model = stable_model
                m.load_state = STABLE
            if m.re_override == OV_OFF:
                ov_off()
        return m.load_state

    @classmethod
    def set_time_to_transition(cls, model:Any, name:str, m:Any) -> None:
        """`set_time_to_transition()`"""
        cls.set_current_model_and_load_state(model, name, m)
        m.time_to_transition = -1
        if m.current_model == ONENODE:
            if not m.heat_needed:
                m.time_to_transition = cls.new_time_1node(model, name, m, m.Tw, m.Ton)
            elif m.load_state == RECOVERING:
                m.time_to_transition = cls.new_time_1node(model, name, m, m.Tw, m.Toff)
        elif m.current_model == TWONODE:
            if m.load_state == DEPLETING:
                m.time_to_transition = cls.new_time_2zone(model, name, m, m.h, 0)
            elif m.load_state == RECOVERING:
                m.time_to_transition = cls.new_time_2zone(model, name, m, m.h, m.height)

    #
    # Initialization
    #
    @classmethod
    def init_object(cls, model:Any, name:str, m:Any) -> bool|int: # pylint: disable=too-many-branches,too-many-statements
        """`waterheater::init()`"""
        from ._common import ResidentialError # pylint: disable=import-outside-toplevel
        out = msg(model, name)
        m.nominal_voltage = 240.0
        m.actual_voltage = m.nominal_voltage
        parent = parent_of(model, name)
        if m.current_model == FORTRAN:
            m.tank_setpoint = 126.05
            m.thermostat_deadband = 4.05
        for prop_ in ("air_temperature", "outdoor_temperature", "outdoor_rh"):
            if parent is None or model.objects[parent].oclass.find_property(prop_) is None:
                out.warning(f"waterheater parent lacks '{'air_temperature' if prop_ == 'air_temperature' else 'outside_temperature'}' property, using default")
        def volume_from() -> float:
            return 2 * sqrt(m.tank_volume * (1/GALPCF) / (PI * m.tank_height))
        if m.tank_volume <= 0.0:
            if m.tank_diameter <= 0:
                if m.tank_height <= 0:
                    out.warning("waterheater::init() : tank volume, diameter, and height were not specified, defaulting to 50 gallons and 3.78 ft")
                    m.tank_volume = 50
                    m.tank_height = 3.782
                else:
                    out.warning("waterheater::init() : tank volume and diameter were not specified, defaulting to 50 gallons")
                    m.tank_volume = 50
                m.tank_diameter = volume_from()
                m.area = (PI * m.tank_diameter**2)/4
            else:
                if m.tank_height <= 0:
                    out.warning("waterheater::init() : tank volume and height were not specified, defaulting to 50 gallons")
                    m.tank_volume = 50
                    m.area = (PI * m.tank_diameter**2)/4
                    m.tank_height = m.tank_volume/GALPCF / m.area
                else:
                    out.verbose("waterheater::init() : tank volume was not specified, calculating from height and diameter")
                    m.area = (PI * m.tank_diameter**2)/4
                    m.tank_volume = m.area * m.tank_height * GALPCF
        else:
            if m.tank_volume > 100.0 or m.tank_volume < 20.0:
                out.error(f"watertank volume of {m.tank_volume:f} outside the volume bounds of 20 to 100 gallons.")
            if m.tank_height <= 0:
                if m.tank_diameter <= 0:
                    out.warning("waterheater::init() : height and diameter were not specified, defaulting to 3.78 ft")
                    m.tank_height = 3.782
                    m.tank_diameter = volume_from()
                    m.area = (PI * m.tank_diameter**2)/4
                else:
                    out.verbose("waterheater::init() : tank height was not specified, calculating from volume and diameter")
                    m.area = (PI * m.tank_diameter**2)/4
                    m.tank_height = m.tank_volume/GALPCF / m.area
            else:
                if m.tank_diameter <= 0:
                    out.verbose("waterheater::init() : diameter was not specified, calculating from volume and height")
                    m.tank_diameter = volume_from()
                    m.area = (PI * m.tank_diameter**2)/4
                elif abs(volume_from() - m.tank_diameter) > 0.05:
                    out.error("waterheater::init() : tank volume, diameter, and height were all set, but did not agree with each other.  Please unspecify one variable to be calculated.")
                else:
                    m.area = (PI * m.tank_diameter**2)/4
        m.Cw = m.tank_volume/GALPCF * RHOWATER * CP
        if m.height <= 0:
            out.verbose("waterheater::init() : setting initial height to tank height.")
            m.height = m.tank_height
        elif m.height > m.tank_height:
            out.warning("waterheater::init() : height of water column was set to value greater than tank height. setting initial height to tank height.")
            m.height = m.tank_height
        if m.tank_setpoint < 90 or m.tank_setpoint > 160:
            out.error(f"watertank thermostat is set to {m.tank_setpoint:f} and is outside the bounds of 90 to 160 degrees Fahrenheit (32.2 - 71.1 Celsius).")
        if m.thermostat_deadband > 10 or m.thermostat_deadband < 0.0:
            raise ResidentialError(f"watertank deadband of {m.thermostat_deadband:f} is outside accepted bounds of 0 to 10 degrees (5.6 degC).")
        rng = object_state(model, name).setdefault("rng", object_rng(model, name))
        if m.current_model != FORTRAN:
            if m.tank_UA <= 0.0:
                raise ResidentialError("Tank UA value is negative.")
            if m.heating_element_capacity <= 0.0:
                if m.heat_mode == HEAT_PUMP:
                    m.heating_element_capacity = 1
                elif m.tank_volume >= 50:
                    m.heating_element_capacity = 4.500
                else:
                    value = rng.random()
                    m.heating_element_capacity = 3.200 if value < 0.33 else (3.500 if value < 0.67 else 4.500)
            if m.gas_fan_power < 0:
                m.gas_fan_power = m.heating_element_capacity * 0.01
            if m.gas_standby_power < 0:
                m.gas_standby_power = 0.0
        if m.Tw < m.Tinlet:
            m.Tw = m.tank_setpoint - m.thermostat_deadband + 2*m.thermostat_deadband*rng.random()
        if m.current_model != FORTRAN:
            m.current_model = NONE
            m.load_state = STABLE
            m.Tset_curtail = m.tank_setpoint - m.thermostat_deadband/2 - 10
            m.h = m.height
            m.Tlower = m.Tinlet
            if m.h == 0:
                m.Tupper = m.Tinlet + TSTAT_PRECISION
        m.Tcontrol = m.Tw
        if m.current_model == FORTRAN:
            cls.init_fortran(model, m)
        return super().init_object(model, name, m)

    @classmethod
    def init_fortran(cls, model:Any, m:Any) -> None:
        """The `FORTRAN` model's initialization (its parameters are not used
        further, since gridlabd's call of the external solver is commented
        out)"""
        from ._common import ResidentialError # pylint: disable=import-outside-toplevel
        if m.simulation_time <= 0:
            raise ResidentialError("The simulation time for the fortran water heater model must be greater than 0.")
        m.fwh_sim_time = model.globals.getvalue("clock")
        m.fwh_energy = 0.0
        if m.tank_volume == 40:
            m.h, m.tank_diameter, m.thermostat_deadband, m.tank_heat_loss_rate = 1.1, 0.3568, 0.75, 3.5
            m.coarse_tank_grid = m.fine_tank_grid = 12
        elif m.tank_volume == 80:
            if m.operating_mode == 3:
                m.h, m.tank_diameter, m.thermostat_deadband, m.tank_heat_loss_rate = 1.524, 0.508, 0.75, 3.35
            else:
                m.h, m.tank_diameter, m.thermostat_deadband, m.tank_heat_loss_rate = 1.4732, 0.5, 2.25, 3.9
            m.coarse_tank_grid = m.fine_tank_grid = 12
            for i in range(144):
                m.init_tank_temp[i] = (m.Tw - 32.0) * (5.0 / 9.0)
                m.tank_water_temp[i] = m.init_tank_temp[i]
        else:
            raise ResidentialError("Invalide tank volume for the fortran water heater_model. Valid volumes are 40 or 80 gallons.")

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
        """`waterheater::presync(obj->clock, t)`"""
        def call(m:Any) -> int:
            t0 = cls.clock(model, name, t)
            if m.current_model != FORTRAN:
                cls.update_T_and_or_h(model, name, m, (t - t0)/3600)
            if m.Tw > 212.0:
                msg(model, name).warning(f"waterheater:{model.objects[name].id} is boiling")
            return TS_NEVER
        return cls._run(model, name, call)

    @classmethod
    def sync(cls, model:Any, name:str, t:int) -> int:
        """`plc_waterheater()` (the thermostat), then `waterheater::sync(obj->clock, t)`"""
        def call(m:Any) -> int:
            t0 = cls.clock(model, name, t)
            cls.thermostat(m)
            return cls.sync_object(model, name, m, t0, t)
        return cls._run(model, name, call)

    @classmethod
    def postsync(cls, model:Any, name:str, t:int) -> int:
        """`waterheater::postsync()`: the clock is set"""
        cls.set_clock(model, name, t)
        return TS_NEVER

    @classmethod
    def commit(cls, model:Any, name:str, t:int) -> int: # pylint: disable=unused-argument
        """`waterheater::commit()`"""
        def call(m:Any) -> int:
            m.Tw_old = m.Tw
            m.Tupper_old = m.Tw
            m.Tlower_old = m.Tlower
            m.water_demand_old = m.water_demand
            return TS_NEVER
        return cls._run(model, name, call)

    @classmethod
    def sync_object(cls, model:Any, name:str, m:Any, t0:int, t1:int) -> int: # pylint: disable=too-many-branches,too-many-statements
        """`waterheater::sync()`"""
        tamb = cls.ambient(model, name, m)
        if m.current_model != FORTRAN:
            if m.re_override == OV_ON:
                m.heat_needed = True
            elif m.re_override == OV_OFF:
                m.heat_needed = False
        if m.Tw > 212.0 - m.thermostat_deadband:
            m.heat_needed = False
            m.is_waterheater_on = 0
        t2 = super().sync_object(model, name, m, t0, t1)
        if m.current_model != FORTRAN:
            cls.set_time_to_transition(model, name, m)
        internal_gain = 0.0
        if m.location == INSIDE:
            if m.current_model == ONENODE:
                internal_gain = m.tank_UA * (m.Tw - cls.ambient(model, name, m))
                if m.heat_mode == HEAT_PUMP:
                    internal_gain -= cls.actual_kw(model, name, m) * (m.HP_COP - 1) * BTUPHPKW
            elif m.current_model == TWONODE:
                internal_gain = m.tank_UA * (m.Tw - tamb) * m.h / m.height
                internal_gain += m.tank_UA * (m.Tlower - tamb) * (1 - m.h / m.height)
                if m.heat_mode == HEAT_PUMP:
                    internal_gain -= cls.actual_kw(model, name, m) * (m.HP_COP - 1) * BTUPHPKW
        if m.current_model == FORTRAN and t1 == m.fwh_sim_time:
            m.fwh_cop_current = m.fwh_cop
            m.fwh_power_now = m.fwh_power/1000
            m.Tw = (m.tank_water_temp[143 if m.operating_mode == 3 else 119] * (9.0 / 5.0)) + 32.0
            m.ambient_temp = (tamb - 32.0) * (5.0 / 9.0)
            m.init_tank_temp = list(m.tank_water_temp)
            if m.location == INSIDE:
                n = m.coarse_tank_grid*m.fine_tank_grid
                for i in range(n):
                    internal_gain += (m.tank_heat_loss_rate * (((m.init_tank_temp[i] * (9.0 / 5.0)) + 32.0) - tamb)) / n
                m.load.heatgain = internal_gain
            m.load.total = complex(fdiv(m.fwh_energy, 1000*m.simulation_time), 0)
            m.fwh_energy = 0
            m.fwh_sim_time = t1 + int(m.simulation_time)
        load = m.load
        if m.current_model != FORTRAN:
            if m.heat_needed:
                load.total = complex(m.gas_fan_power if m.heat_mode == GASHEAT else m.heating_element_capacity, 0)
                m.is_waterheater_on = 1
            else:
                load.total = complex(m.gas_standby_power if m.heat_mode == GASHEAT else 0.0, 0)
                m.is_waterheater_on = 0
        load.power = load.total * load.power_fraction
        load.admittance = load.total * load.impedance_fraction
        load.current = load.total * load.current_fraction
        if m.current_model != FORTRAN:
            load.heatgain = internal_gain
        vf = load.voltage_factor
        m.waterheater_actual_power = load.power + (load.current + load.admittance * vf) * vf
        m.actual_load = m.waterheater_actual_power.real
        m.power_state = PS_ON if m.actual_load != 0.0 else PS_OFF
        m.prev_load = m.actual_load
        if m.current_model != FORTRAN:
            if m.re_override == OV_NORMAL and m.time_to_transition >= 1.0/3600.0 and math.isfinite(m.time_to_transition):
                return -int(t1 + m.time_to_transition*3600.0)
            return TS_NEVER
        return m.fwh_sim_time if m.fwh_sim_time < t2 else t2

__all__ = ["Waterheater"]
