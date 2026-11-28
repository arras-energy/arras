# pylint: disable=line-too-long,too-many-lines
"""Class `battery`: a battery, internal model (with an inverter) or legacy
model (on a meter)

Syntax
------

    object battery {                    // internal model
        parent <inverter>;              // FOUR_QUADRANT inverter
        use_internal_battery_model TRUE;
        battery_type LI_ION|LEAD_ACID;
        rfb_size HOUSEHOLD|SMALL|MED_COMMERCIAL|MED_HIGH_ENERGY|LARGE;
        nominal_voltage <real> V;
        battery_capacity <real> Wh;
        round_trip_efficiency <real> pu;
        state_of_charge <real> pu;
    }

    object battery {                    // legacy model
        parent <meter>|<triplex_meter>|<inverter>;
        generator_mode CONSTANT_PQ|POWER_DRIVEN|POWER_VOLTAGE_HYBRID|CONSTANT_V;
        additional_controls NONE|LINEAR_TEMPERATURE;
        rfb_size HOUSEHOLD|SMALL|MED_COMMERCIAL|MED_HIGH_ENERGY|LARGE;
        V_Max <real> V; I_Max <complex> A; P_Max <real> W; E_Max <real> Wh;
        base_efficiency <real>;
        Energy <real> Wh;
        scheduled_power <real> W;       // CONSTANT_PQ
        power_set_high <real> W;        // POWER_DRIVEN
        power_set_low <real> W;
    }

Arguments
---------

See the published properties (`Battery.PROPERTIES`).

Description
-----------

Given a `battery` object, the class is expected to satisfy:

1. **Internal model** (`use_internal_battery_model TRUE`): the parent is
   an inverter. The size preset, else the given values (with gridlabd's
   defaults and warnings), set the voltage, rating, capacity, and
   round-trip efficiency. A state of charge below 0 or above 1 becomes 1
   (`FULL`); `EMPTY` and `FULL` states set it to the reserve (the
   inverter's `soc_reserve`) or 1.
2. In each pre-top-down pass the state of charge grows by the internal
   load times the time since the object's clock over the capacity, and
   stops at 0 (`EMPTY`), 1 (`FULL`), or the reserve at the expected state
   change time (`EMPTY`); the inverter's `battery_soc` gets it.
3. In each post-top-down pass the battery load is minus the inverter's
   `power_in`, limited to the inverter's `rated_battery_power`. The
   battery charges or discharges unless it is full or empty; the internal
   load follows from the open-circuit voltage (Li-ion cell curve, or the
   nominal voltage) and the internal resistance that the round-trip
   efficiency implies; the result is the time at which the battery reaches
   its reserve or full charge.
4. **Legacy model**: on a three-phase `meter` or a `triplex_meter`, the
   battery follows the parent's `measured_power` (`POWER_DRIVEN`, and
   `POWER_VOLTAGE_HYBRID` on split phase, with `LINEAR_TEMPERATURE` set
   points from the climate temperature) or a scheduled power
   (`CONSTANT_PQ`), within its voltage, current, power, and energy limits,
   tracking `Energy` with `base_efficiency`; it posts its current to the
   parent's `current_X` (or `current_12`) in the bottom-up pass, removes it
   in the post-top-down pass, and asks for an event when the energy limit
   would be reached. In `CONSTANT_V` it tracks the energy of the current
   its parent draws.
5. The first bottom-up pass of each battery asks for another iteration,
   as in gridlabd.

Examples
--------

    >>> from arras import Model, Runner, Class
    >>> Class.reset()
    >>> m = Model()
    >>> m.read_glm('''
    ... clock { starttime "2020-06-01 00:00:00 UTC"; stoptime "2020-06-01 00:00:00 UTC"; }
    ... module powerflow;
    ... module generators;
    ... object node { name n1; phases ABCN; nominal_voltage 2401.7771; bustype SWING; }
    ... object link { name l1; from n1; to m1; phases ABCN; }
    ... object meter { name m1; phases ABCN; nominal_voltage 2401.7771; }
    ... object inverter {
    ...     name inv; parent m1; inverter_type FOUR_QUADRANT; four_quadrant_control_mode CONSTANT_PQ;
    ...     generator_status ONLINE; rated_power 10 kVA; inverter_efficiency 0.95; P_Out 10 kW;
    ... }
    ... object battery {
    ...     name bat; parent inv; use_internal_battery_model TRUE; battery_type LI_ION;
    ...     nominal_voltage 260 V; battery_capacity 50 kWh; round_trip_efficiency 0.9; state_of_charge 0.8;
    ... }
    ... ''')
    >>> Runner(model=m).returncode
    0
    >>> m.get_property("bat", "battery_state")
    'DISCHARGING'
    >>> round(float(m.get_property("bat", "battery_load").split()[0]), 1)
    -10526.3
    >>> Class.reset()

Caveats
-------

- Deltamode (the `preupdate`, `interupdate`, and `postupdate` functions)
  is not ported: a battery with the `DELTAMODE` flag gets gridlabd's
  warnings and runs in event mode.
- The legacy model's `POWER_VOLTAGE_HYBRID` mode is split phase only, and
  `VOLTAGE_CONTROLLED`, `CONSTANT_PF`, and `SUPPLY_DRIVEN` fail at init, as
  in gridlabd.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. A negative initial `Energy` in the legacy model is drawn from a normal
   distribution (mean `E_Max/2`, standard deviation `E_Max/20`) with
   Python's `random.gauss`, seeded with the `randomseed` global when it is
   set; gridlabd's random number generator gives other values.
2. The two- and single-phase meter errors print the battery's id where
   gridlabd's message has a `%d` without an argument.
3. Energy limit times that are not finite (no power transferred) are
   `NEVER`; gridlabd casts them to a timestamp, which C leaves undefined.

gridlabd's quirks are kept: a complex compared with a number compares its
magnitude, so the legacy energy model never takes its discharging branch
and an event time is computed only for charging; the legacy model on an
inverter parent posts nothing; three-phase posts reuse one module-wide
default voltage and current for batteries without a parent.

References
----------

- `arras-energy/gridlabd`: `module/generators/battery.cpp`, `battery.h`,
  `init.cpp` (default line voltages), and the autotests in
  `module/generators/autotest/`
"""

import math
import random
from typing import Any

from ._common import (register, MODULE, TS_NEVER, INIT_DEFER, OFFLINE, OF_DELTAMODE, Throw,
    keywords, prop, msg, object_state, object_flags, isa, ref, label, object_id, class_name,
    get_double, get_complex, get_int, set_complex, set_double, set_int, post, arg, polar)

GM_UNKNOWN, GM_CONSTANT_V, GM_CONSTANT_PQ, GM_CONSTANT_PF, GM_SUPPLY_DRIVEN, GM_POWER_DRIVEN, \
    GM_VOLTAGE_CONTROLLED, GM_POWER_VOLTAGE_HYBRID = range(8)
"""`generator_mode` values"""

AC_NONE, AC_LINEAR_TEMPERATURE = 0, 1
"""`additional_controls` values"""

SMALL, MED_COMMERCIAL, MED_HIGH_ENERGY, LARGE, HOUSEHOLD = 1, 2, 3, 4, 5
"""`rfb_size` values"""

BS_WAITING, BS_CHARGING, BS_DISCHARGING, BS_FULL, BS_EMPTY, BS_CONFLICTED = range(6)
"""`battery_state` values"""

UNKNOWN, LI_ION, LEAD_ACID = 0, 1, 2
"""`battery_type` values"""

LEGACY_PRESETS = {
    HOUSEHOLD: (260, 15, None, None, 0.9),
    SMALL: (75.2, 250, 18800, 160000, 0.7),
    MED_COMMERCIAL: (115, 435, 50000, 175000, 0.8),
    MED_HIGH_ENERGY: (115, 435, 50000, 400000, 0.8),
    LARGE: (8000, 30, None, None, 0.9),
}
"""Legacy presets: `V_Max`, `I_Max`, `P_Max` (`None`: `V_Max*I_Max`),
`E_Max` (`None`: 6 or 24 hours of `P_Max`), `base_efficiency`"""

INTERNAL_PRESETS = {
    HOUSEHOLD: (260, 3900, 23400, 0.9),
    SMALL: (75.2, 18800, 160000, 0.7),
    MED_COMMERCIAL: (115, 50000, 175000, 0.8),
    MED_HIGH_ENERGY: (115, 50000, 400000, 0.8),
    LARGE: (8000, 240000, 5760000, 0.9),
}
"""Internal model presets: `nominal_voltage`, `rated_power`,
`battery_capacity`, `round_trip_efficiency`"""

DEFAULT_LINE_VOLTAGE = (complex(480.0, 0.0), complex(-240.0, -415.69219), complex(-240.0, 415.69219))
"""gridlabd `default_line_voltage` (`init.cpp`)"""

def _ts(x:float) -> int:
    """`TIMESTAMP(x)`: truncated toward 0; not finite is `NEVER` (difference 3)"""
    if not math.isfinite(x):
        return TS_NEVER
    return int(x)

class Battery: # pylint: disable=too-many-public-methods
    """Class `battery`; see the module documentation"""

    NAME = "battery"
    """gridlabd class name"""

    PASSCONFIG = "PRETOPDOWN|BOTTOMUP|POSTTOPDOWN|AUTOLOCK"
    """Pass configuration"""

    EVENTS = ("init", "presync", "sync", "postsync")
    """Event handlers of the class"""

    PROPERTIES: tuple[tuple[str,str,dict[str,Any]],...] = (
        ('generator_mode', 'enumeration', prop(description='LEGACY MODEL: Selects generator control mode when using legacy model; in non-legacy models, this should be SUPPLY_DRIVEN.', default='UNKNOWN', keywords=keywords(('UNKNOWN', 0), ('CONSTANT_V', 1), ('CONSTANT_PQ', 2), ('CONSTANT_PF', 3), ('SUPPLY_DRIVEN', 4), ('POWER_DRIVEN', 5), ('VOLTAGE_CONTROLLED', 6), ('POWER_VOLTAGE_HYBRID', 7)))),
        ('additional_controls', 'enumeration', prop(description='LEGACY MODEL: In conjunction with POWER_DRIVEN, VOLTAGE_CONTROLLED, and POWER_VOLTAGE_HYBRID, this will activate control set points that adjust with temperature', default='NONE', keywords=keywords(('NONE', 0), ('LINEAR_TEMPERATURE', 1)))),
        ('generator_status', 'enumeration', prop(description='describes whether the generator is online or offline', default='ONLINE', keywords=keywords(('OFFLINE', 1), ('ONLINE', 2)))),
        ('rfb_size', 'enumeration', prop(description='Default settings for certain sizes of batteries', keywords=keywords(('HOUSEHOLD', 5), ('SMALL', 1), ('MED_COMMERCIAL', 2), ('MED_HIGH_ENERGY', 3), ('LARGE', 4)))),
        ('power_type', 'enumeration', prop(description='LEGACY MODEL: Not currently used', keywords=keywords(('AC', 2), ('DC', 1)))),
        ('battery_state', 'enumeration', prop(description='Describes the current state of the battery', keywords=keywords(('CHARGING', 1), ('DISCHARGING', 2), ('WAITING', 0), ('FULL', 3), ('EMPTY', 4), ('CONFLICTED', 5)))),
        ('number_battery_state_changes', 'double', prop(description='LEGACY MODEL: Number of times battery switches between charging and discharging')),
        ('monitored_power[W]', 'double', prop(description='LEGACY MODEL: output only; power output value of parent meter when performing load following modes (POWER_DRIVEN)')),
        ('power_set_high[W]', 'double', prop(description='LEGACY MODEL: high set point of dead band for load following (POWER_DRIVEN)')),
        ('power_set_low[W]', 'double', prop(description='LEGACY MODEL: low set point of dead band for load following (POWER_DRIVEN)')),
        ('power_set_high_highT[W]', 'double', prop(description='LEGACY MODEL: high set point of dead band for load following at higher temperatures (POWER_DRIVEN + LINEAR_TEMPERATURE)')),
        ('power_set_low_highT[W]', 'double', prop(description='LEGACY MODEL: low set point of dead band for load following at higher temperatures (POWER_DRIVEN + LINEAR_TEMPERATURE)')),
        ('check_power_low[W]', 'double', prop(description='LEGACY MODEL: high set point of dead band for load following at lower temperatures (POWER_DRIVEN + LINEAR_TEMPERATURE)')),
        ('check_power_high[W]', 'double', prop(description='LEGACY MODEL: low set point of dead band for load following at lower temperatures (POWER_DRIVEN + LINEAR_TEMPERATURE)')),
        ('voltage_set_high[V]', 'double', prop(description='LEGACY MODEL: high set point for voltage control')),
        ('voltage_set_low[V]', 'double', prop(description='LEGACY MODEL: low set point for voltage control')),
        ('deadband[V]', 'double', prop(description='LEGACY MODEL: voltage deadband', default='0 V')),
        ('sensitivity', 'double', prop(description='LEGACY MODEL: describes how sensitive the control is to temperature excursions; defines slope of linear control')),
        ('high_temperature[degF]', 'double', prop(description='LEGACY MODEL: high temperature of linear control; defines slope', default='100 degF')),
        ('midpoint_temperature[degF]', 'double', prop(description='LEGACY MODEL: midpoint temperature of linear control; defines slope', default='50 degF')),
        ('low_temperature[degF]', 'double', prop(description='LEGACY MODEL: low temperature of linear control; defines slope', default='0 degF')),
        ('scheduled_power[W]', 'double', prop(description='LEGACY MODEL: real power output of battery/inverter system')),
        ('Rinternal[Ohm]', 'double', prop(description='LEGACY MODEL: the internal resistance of the battery.', default='10 Ohm')),
        ('V_Max[V]', 'double', prop(description='LEGACY MODEL: the maximum terminal voltage of the battery.', default='0 V')),
        ('I_Max[A]', 'complex', prop(description='LEGACY MODEL: the maximum current output of the battery.', default='0 A')),
        ('E_Max[Wh]', 'double', prop(description='LEGACY MODEL: the maximum capacity of the battery.', default='0 Wh')),
        ('P_Max[W]', 'double', prop(description='LEGACY MODEL: the maximum power output of the battery.', default='0 W')),
        ('power_factor', 'double', prop(description='LEGACY MODEL: the power factor output of the battery.')),
        ('Energy[Wh]', 'double', prop(description='LEGACY MODEL: the available capacity of the battery.', default='-1')),
        ('efficiency[unit]', 'double', prop(description='LEGACY MODEL: the efficiency of the battery.', default='0 unit')),
        ('base_efficiency[unit]', 'double', prop(description='LEGACY MODEL: the efficiency of the battery at rated voltaged and current.', default='0 unit')),
        ('parasitic_power_draw[W]', 'double', prop(description='LEGACY MODEL: the parasytic power draw of the battery when idle.', default='0 W')),
        ('V_Out[V]', 'complex', prop(description='LEGACY MODEL: the AC voltage at the terminals of the battery.')),
        ('I_Out[A]', 'complex', prop(description='LEGACY MODEL: the AC current output of the battery.')),
        ('VA_Out[VA]', 'complex', prop(description='LEGACY MODEL: the power output of the battery.')),
        ('V_In[V]', 'complex', prop(description='LEGACY MODEL: the voltage at the terminals of the battery.')),
        ('I_In[A]', 'complex', prop(description='LEGACY MODEL: the current flowing into the battery of the battery.')),
        ('V_Internal[V]', 'complex', prop(description='LEGACY MODEL: the internal voltage of the battery.')),
        ('I_Internal[A]', 'complex', prop(description='LEGACY MODEL: the internal current of the battery.')),
        ('I_Prev[A]', 'complex', prop(description='LEGACY MODEL: the previous current output of the battery.')),
        ('power_transferred', 'double', prop(description='LEGACY MODEL: the power output of the battery.')),
        ('use_internal_battery_model', 'bool', prop(description='Enables the INTERNAL BATTERY MODEL.', default='FALSE')),
        ('battery_type', 'enumeration', prop(description='INTERNAL BATTERY MODEL: the type of the battery. Used to determine the soc vs voltage curve.', keywords=keywords(('UNKNOWN', 0), ('LI_ION', 1), ('LEAD_ACID', 2)))),
        ('nominal_voltage[V]', 'double', prop(description='INTERNAL BATTERY MODEL: the rated DC voltage at the terminals of the battery.')),
        ('rated_power[W]', 'double', prop(description='INTERNAL BATTERY MODEL: the rated power output of the battery.')),
        ('battery_capacity[Wh]', 'double', prop(description='INTERNAL BATTERY MODEL: the rated battery capacity of the battery.')),
        ('round_trip_efficiency[pu]', 'double', prop(description='INTERNAL BATTERY MODEL: the round trip efficiency of the battery according to a full discharge/charge cycle.')),
        ('state_of_charge[pu]', 'double', prop(description='INTERNAL BATTERY MODEL: the current state of charge of the battery.', default='-1 pu')),
        ('battery_load[W]', 'double', prop(description='INTERNAL BATTERY MODEL: the current power output of the battery.')),
        ('reserve_state_of_charge[pu]', 'double', prop(description='INTERNAL BATTERY MODEL: the reserve state of charge the battery can reach.', default='0 pu')),
    )
    """Published properties as `(name, type, Class.publish() options)`, in
    gridlabd's publication order, with gridlabd's defaults"""

    @classmethod
    def register(cls, module:Any) -> Any:
        """Register the class for `module` with its properties and event
        handlers"""
        return register(cls, module)

    #
    # Initialization
    #
    @classmethod
    def init(cls, model:Any, name:str, t:int) -> bool|int: # pylint: disable=too-many-branches,too-many-statements
        """`battery::init()`: `False` fails, 2 defers"""
        out = msg(model, name)
        parent = ref(model, name, "parent")
        from .solar import initialized # pylint: disable=import-outside-toplevel
        if parent is not None and not initialized(model, parent):
            out.verbose(f"battery::init(): deferring initialization on {parent}")
            return INIT_DEFER
        enabled = model.globals.isdefined(f"{MODULE}::enable_subsecond_models") and \
            str(model.globals.get(f"{MODULE}::enable_subsecond_models")).upper() in ("TRUE", "1")
        if object_flags(model, name) & OF_DELTAMODE:
            if not enabled:
                out.warning(f"battery:{label(model, name)} indicates it wants to run deltamode, but the module-level flag is not set!")
        elif enabled:
            out.warning(f"battery:{object_id(model, name)} {label(model, name, 'Unnamed')} - Deltamode is enabled for the module, but not this generator!")
        st = object_state(model, name)
        st.update({"first_run": True, "recalculate": True, "margin": 1000.0, "E_Next": 0.0, "connected": True,
            "Iteration_Toggle": False, "state_change_time": 0, "prev_time": 0, "prev_state": 0, "first_time_step": 0,
            "last_current": [0j]*4, "internal_battery_load": 0.0, "v_oc": 0.0, "n_series": 0.0, "clock": t, "parent": parent})
        if not get_int(model, name, "use_internal_battery_model"):
            return cls._init_legacy(model, name, st, parent)
        return cls._init_internal(model, name, st, parent)

    @classmethod
    def _init_legacy(cls, model:Any, name:str, st:dict[str,Any], parent:str|None) -> bool: # pylint: disable=too-many-branches,too-many-statements,too-many-locals
        """Legacy model init"""
        out = msg(model, name)
        oid = object_id(model, name)
        if parent is not None and isa(model, parent, "meter"):
            phases = get_int(model, parent, "phases")
            st["phases"] = phases
            if phases & 0x07 == 0x07:
                st["number_of_phases_out"] = 3
            elif phases & 0x03 == 0x03 or phases & 0x05 == 0x05 or phases & 0x06 == 0x06 or phases & 0x07:
                raise Throw(f"Battery {oid}: The battery can only be connected to a meter with all three phases. Please check parent meter's phases.")
            else:
                raise Throw("Invalid phase configuration specified!")
            st["kind"] = "meter"
        elif parent is not None and isa(model, parent, "triplex_meter"):
            st["phases"] = get_int(model, parent, "phases")
            st["number_of_phases_out"] = 1
            for prop_ in ("voltage_12", "current_1", "current_12", "measured_power"):
                if model.objects[parent].oclass.find_property(prop_) is None:
                    pobj = model.objects[parent]
                    raise Throw(f"{label(model, parent, 'unnamed object')} ({pobj.oclass.name}:{pobj.id}) does not implement triplex_meter variable {prop_} for {label(model, name)} (battery:{oid})")
            st["kind"] = "triplex_meter"
        elif parent is not None and class_name(model, parent) == "inverter":
            st["number_of_phases_out"] = 0
            st["phases"] = 0
            st["kind"] = "inverter"
        elif parent is not None:
            raise Throw("Battery must have a meter or triplex meter or inverter as it's parent")
        else:
            st["number_of_phases_out"] = 3
            st["phases"] = 0x07
            st["kind"] = None
            out.warning(f"Battery:{oid} has no parent meter object defined; using static voltages")
        mode = get_int(model, name, "generator_mode")
        if mode == GM_UNKNOWN:
            raise Throw(f"Generator (id:{oid}) generator_mode is not specified")
        if mode == GM_VOLTAGE_CONTROLLED:
            raise Throw("VOLTAGE_CONTROLLED generator_mode is not yet implemented.")
        if mode == GM_CONSTANT_PF:
            raise Throw("CONSTANT_PF generator_mode is not yet implemented.")
        if mode == GM_SUPPLY_DRIVEN:
            raise Throw("SUPPLY_DRIVEN generator_mode is not yet implemented.")
        st["climate"] = None
        if get_int(model, name, "additional_controls") == AC_LINEAR_TEMPERATURE:
            climates = [x for x in model.objects if class_name(model, x) == "climate"]
            if len(climates) > 1:
                out.warning(f"battery: {len(climates)} climates found, using first one defined")
            st["climate"] = climates[0] if climates else None
        if get_int(model, name, "generator_status") == OFFLINE:
            out.warning(f"Generator (id:{oid}) is out of service!")
        else:
            size = get_int(model, name, "rfb_size")
            if size in LEGACY_PRESETS:
                vmax, imax, pmax, emax, eff = LEGACY_PRESETS[size]
                pmax = vmax*imax if pmax is None else pmax
                emax = (6 if size == HOUSEHOLD else 24)*pmax if emax is None else emax
                set_double(model, name, "V_Max", vmax)
                set_complex(model, name, "I_Max", complex(imax, 0))
                set_double(model, name, "P_Max", pmax)
                set_double(model, name, "E_Max", emax)
                set_double(model, name, "base_efficiency", eff)
            else:
                if get_double(model, name, "V_Max") == 0:
                    out.warning(f"V_max was not given -- using default value (battery: {oid})")
                    set_double(model, name, "V_Max", 115)
                if get_complex(model, name, "I_Max") == 0:
                    out.warning(f"I_max was not given -- using default value (battery: {oid})")
                    set_complex(model, name, "I_Max", complex(435, 0))
                if get_double(model, name, "P_Max") == 0:
                    out.warning(f"Max_P was not given -- using default value (battery: {oid})")
                    set_double(model, name, "P_Max", get_double(model, name, "V_Max")*get_complex(model, name, "I_Max").real)
                if get_double(model, name, "E_Max") == 0:
                    out.warning(f"E_max was not given -- using default value (battery: {oid})")
                    set_double(model, name, "E_Max", 6*get_double(model, name, "P_Max"))
                if get_double(model, name, "base_efficiency") == 0:
                    out.warning(f"base_efficiency was not given -- using default value (battery: {oid})")
                    set_double(model, name, "base_efficiency", 0.8)
        if get_double(model, name, "power_set_high") <= get_double(model, name, "power_set_low") and mode in (GM_POWER_DRIVEN, GM_POWER_VOLTAGE_HYBRID):
            out.warning("power_set_high is less than power_set_low -- oscillations will most likely occur")
        if get_double(model, name, "Energy") < 0:
            out.warning("Initial Energy was not set, or set to a negative number.  Randomizing initial value.")
            seed = model.globals.get("randomseed") if model.globals.isdefined("randomseed") else None
            rng = random.Random(int(seed) + object_id(model, name) if seed not in (None, "", "0") else None)
            emax = get_double(model, name, "E_Max")
            set_double(model, name, "Energy", rng.gauss(emax/2, emax/20))
        set_double(model, name, "power_transferred", 0)
        return True

    @classmethod
    def _init_internal(cls, model:Any, name:str, st:dict[str,Any], parent:str|None) -> bool: # pylint: disable=too-many-branches
        """Internal battery model init"""
        out = msg(model, name)
        oid = object_id(model, name)
        if parent is None or class_name(model, parent) != "inverter":
            raise Throw("Battery must have an inverter as it's parent")
        size = get_int(model, name, "rfb_size")
        if size in INTERNAL_PRESETS:
            for prop_, value in zip(("nominal_voltage", "rated_power", "battery_capacity", "round_trip_efficiency"), INTERNAL_PRESETS[size]):
                set_double(model, name, prop_, value)
        else:
            if get_double(model, name, "nominal_voltage") == 0:
                out.warning(f"v_max was not given -- using default value (battery: {oid})")
                set_double(model, name, "nominal_voltage", 115)
            if get_double(model, name, "battery_capacity") == 0:
                out.warning(f"e_max was not given -- using default value (battery: {oid})")
                set_double(model, name, "battery_capacity", 400000)
            if get_double(model, name, "round_trip_efficiency") == 0:
                out.warning(f"eta_rt was not given -- using default value (battery: {oid})")
                set_double(model, name, "round_trip_efficiency", 0.8)
        btype = get_int(model, name, "battery_type")
        if btype == UNKNOWN:
            out.warning(f"(battery: {label(model, name, '(null)')}) the battery type is unknown. Using static voltage curve")
        elif btype == LI_ION:
            st["n_series"] = math.floor(get_double(model, name, "nominal_voltage")/4.1)
        reserve = get_double(model, parent, "soc_reserve")
        set_double(model, name, "reserve_state_of_charge", 0 if reserve == 0 else reserve)
        reserve = get_double(model, name, "reserve_state_of_charge")
        soc = get_double(model, name, "state_of_charge")
        state = get_int(model, name, "battery_state")
        if state == BS_EMPTY and soc != reserve:
            soc = reserve
        if state == BS_FULL and soc != 1:
            soc = 1
        if soc < 0:
            out.warning(f"no initial state of charge given -- using default value (battery: {label(model, name, '(null)')})")
            soc, state = 1, BS_FULL
        elif soc > 1:
            out.warning(f"initial state of charge is greater than 1 setting to 1 (battery: {label(model, name, '(null)')})")
            soc, state = 1, BS_FULL
        set_double(model, name, "state_of_charge", soc)
        set_int(model, name, "battery_state", state)
        return True

    #
    # Synchronization
    #
    @classmethod
    def presync(cls, model:Any, name:str, t:int) -> int:
        """`battery::presync()`: the internal model's state of charge"""
        st = object_state(model, name)
        if get_int(model, name, "use_internal_battery_model"):
            parent = st["parent"]
            t0 = st["clock"]
            soc = get_double(model, name, "state_of_charge")
            state = get_int(model, name, "battery_state")
            if t0 != 0:
                reserve = get_double(model, parent, "soc_reserve")
                set_double(model, name, "reserve_state_of_charge", reserve)
                if state in (BS_DISCHARGING, BS_CHARGING):
                    dt = float(t - t0)
                    if 0 <= soc <= 1:
                        soc += (st["internal_battery_load"]*dt/3600)/get_double(model, name, "battery_capacity")
                        st["internal_battery_load"] = 0.0
                        if soc <= 0:
                            state, soc = BS_EMPTY, 0
                        elif soc >= 1:
                            state, soc = BS_FULL, 1
                        elif soc <= reserve and t == st["state_change_time"]:
                            state, soc = BS_EMPTY, reserve
                set_double(model, name, "state_of_charge", soc)
                set_int(model, name, "battery_state", state)
            set_double(model, parent, "battery_soc", soc)
        return TS_NEVER

    @classmethod
    def sync(cls, model:Any, name:str, t:int) -> int: # pylint: disable=too-many-return-statements
        """`battery::sync()`: the legacy model's output"""
        st = object_state(model, name)
        try:
            if st["first_run"]:
                st["first_run"] = False
                return t
            if get_int(model, name, "use_internal_battery_model"):
                return TS_NEVER
            mode = get_int(model, name, "generator_mode")
            if mode in (GM_POWER_DRIVEN, GM_POWER_VOLTAGE_HYBRID):
                if st["number_of_phases_out"] == 3:
                    if mode == GM_POWER_VOLTAGE_HYBRID:
                        raise Throw("generator_mode POWER_VOLTAGE_HYBRID is not supported in 3-phase yet (only split phase is supported")
                    return cls._power_driven_3(model, name, st, t)
                if st["phases"] & 0x10 and st["number_of_phases_out"] == 1:
                    return cls._power_driven_split(model, name, st, t, mode)
                return TS_NEVER
            if mode == GM_CONSTANT_PQ:
                if st["number_of_phases_out"] == 3:
                    return cls._constant_pq_3(model, name, st, t)
                if st["phases"] & 0x10 and st["number_of_phases_out"] == 1:
                    return cls._constant_pq_split(model, name, st, t)
                return TS_NEVER
            return cls._energy_model(model, name, st, st["clock"], t)
        finally:
            st["clock"] = t

    #
    # Legacy model helpers
    #
    @staticmethod
    def _volts(model:Any, st:dict[str,Any]) -> list[complex]:
        """`pCircuit_V[]`"""
        kind = st["kind"]
        if kind == "meter":
            return [get_complex(model, st["parent"], f"voltage_{x}") for x in "ABC"]
        if kind == "triplex_meter":
            return [get_complex(model, st["parent"], x) for x in ("voltage_12", "voltage_2N", "voltage_1N")]
        if kind == "inverter":
            return [get_complex(model, st["parent"], "V_In"), 0j, 0j]
        return list(DEFAULT_LINE_VOLTAGE)

    @staticmethod
    def _line(model:Any, st:dict[str,Any]) -> list[complex]:
        """`pLine_I[]`"""
        kind = st["kind"]
        if kind == "meter":
            return [get_complex(model, st["parent"], f"current_{x}") for x in "ABC"]
        if kind == "triplex_meter":
            return [get_complex(model, st["parent"], x) for x in ("current_1", "current_2", "current_N")]
        if kind == "inverter":
            return [get_complex(model, st["parent"], "I_In"), 0j, 0j]
        shared = object_state(model, "__generators_default_line_current__")
        return list(shared.get("current", [0j, 0j, 0j]))

    @staticmethod
    def _post3(model:Any, st:dict[str,Any], currents:list[complex]) -> None:
        """`pLine_I[k] += last_current[k]` for three phases"""
        st["last_current"][0:3] = currents
        if st["kind"] == "meter":
            for k, x in enumerate("ABC"):
                post(model, st["parent"], f"current_{x}", currents[k])
        elif st["kind"] is None:
            shared = object_state(model, "__generators_default_line_current__")
            line = shared.setdefault("current", [0j, 0j, 0j])
            for k in range(3):
                line[k] += currents[k]

    @staticmethod
    def _post12(model:Any, st:dict[str,Any], current:complex) -> None:
        """`*pLine12 += last_current[0]`"""
        st["last_current"][0] = current
        post(model, st["parent"], "current_12", current)

    @staticmethod
    def _dt(st:dict[str,Any], t:int) -> int:
        if st["first_time_step"] == 0:
            return 0
        if st["prev_time"] == 0:
            st["prev_time"] = t
            return 0
        if st["prev_time"] < t:
            dt = t - st["prev_time"]
            st["prev_time"] = t
            return dt
        return 0

    @staticmethod
    def _energy(model:Any, name:str, st:dict[str,Any], dt:int, cap:bool) -> float:
        energy = get_double(model, name, "Energy")
        eff = get_double(model, name, "base_efficiency")
        transferred = get_double(model, name, "power_transferred")
        if st["prev_state"] == -1:
            energy = energy - (1 / eff) * transferred * float(dt) / 3600
            energy = max(energy, 0)
        elif st["prev_state"] == 1:
            energy = energy + eff * transferred * float(dt) / 3600
            if cap and energy > get_double(model, name, "E_Max"):
                energy = get_double(model, name, "E_Max")
        set_double(model, name, "Energy", energy)
        return energy

    @staticmethod
    def _idle_state(energy:float, emax:float) -> int:
        if energy <= 0:
            return BS_EMPTY
        if energy >= emax:
            return BS_FULL
        return BS_WAITING

    @classmethod
    def _power_driven_3(cls, model:Any, name:str, st:dict[str,Any], t:int) -> int: # pylint: disable=too-many-locals,too-many-return-statements
        """Three-phase `POWER_DRIVEN`"""
        volts = cls._volts(model, st)
        dt = cls._dt(st, t)
        energy = cls._energy(model, name, st, dt, cap=False)
        emax = get_double(model, name, "E_Max")
        check_power = abs(get_complex(model, st["parent"], "measured_power")) if st["kind"] == "meter" else 0.0
        set_double(model, name, "monitored_power", check_power)
        if st["first_time_step"] == 0:
            set_int(model, name, "battery_state", cls._idle_state(energy, emax))
            st["first_time_step"] = 1
            return TS_NEVER
        vmax = get_double(model, name, "V_Max")
        draw = get_double(model, name, "parasitic_power_draw")
        pmax = get_double(model, name, "P_Max")
        imax = abs(get_complex(model, name, "I_Max"))
        high, low = get_double(model, name, "power_set_high"), get_double(model, name, "power_set_low")
        mags = [abs(v) for v in volts]
        if any(m > vmax for m in mags):
            msg(model, name).warning("The voltages at the batteries meter are higher than rated. No power output.")
            set_int(model, name, "battery_state", BS_WAITING)
            cls._post3(model, st, [polar(draw/3/mags[k], arg(volts[k])) for k in range(3)])
            return TS_NEVER

        def run(sign:int, state:int, prev:int, va_sign:int, energy_left:float) -> int:
            st["prev_state"] = prev
            set_int(model, name, "battery_state", state)
            test = pmax / sum(mags)
            test = min(test, imax/3)
            currents = [polar(sign*test + draw/3/mags[k], arg(volts[k])) for k in range(3)]
            cls._post3(model, st, currents)
            transferred = sum(abs(currents[k])*mags[k] for k in range(3))
            set_double(model, name, "power_transferred", transferred)
            set_complex(model, name, "VA_Out", complex(va_sign*transferred, 0))
            limit = _ts(3600 * energy_left / transferred if transferred else math.inf)
            if limit == 0:
                limit = 1
            return -(t + limit) if limit != TS_NEVER else TS_NEVER

        if check_power > high and energy > 0:
            return run(-1, BS_DISCHARGING, -1, 1, energy)
        if check_power < low and energy < emax:
            return run(1, BS_CHARGING, 1, 1, emax - energy)
        if check_power < high - pmax and st["prev_state"] == 1 and energy < emax:
            return run(1, BS_CHARGING, 1, 1, emax - energy)
        if check_power > low + pmax and st["prev_state"] == -1 and energy > 0:
            return run(-1, BS_DISCHARGING, -1, -1, energy)
        set_int(model, name, "battery_state", cls._idle_state(energy, emax))
        cls._post3(model, st, [polar(draw/3/mags[k], arg(volts[k])) for k in range(3)])
        st["prev_state"] = 0
        set_double(model, name, "power_transferred", 0)
        set_complex(model, name, "VA_Out", 0j)
        return TS_NEVER

    @classmethod
    def _power_driven_split(cls, model:Any, name:str, st:dict[str,Any], t:int, mode:int) -> int: # pylint: disable=too-many-locals,too-many-branches,too-many-statements,too-many-return-statements
        """Split-phase `POWER_DRIVEN` and `POWER_VOLTAGE_HYBRID`"""
        volt = cls._volts(model, st)[0]
        dt = cls._dt(st, t)
        energy = cls._energy(model, name, st, dt, cap=True)
        emax = get_double(model, name, "E_Max")
        check_power = abs(get_complex(model, st["parent"], "measured_power"))
        set_double(model, name, "monitored_power", check_power)
        g = {x: get_double(model, name, x) for x in ("power_set_high", "power_set_low", "power_set_high_highT",
            "power_set_low_highT", "sensitivity", "high_temperature", "midpoint_temperature", "low_temperature",
            "voltage_set_high", "voltage_set_low", "deadband", "parasitic_power_draw", "P_Max", "V_Max")}
        if get_int(model, name, "additional_controls") == AC_LINEAR_TEMPERATURE:
            tout = get_double(model, st["climate"], "temperature") if st["climate"] else 59.0
            sens2 = (1 - g["sensitivity"])/(-g["sensitivity"])
            mid = g["midpoint_temperature"]
            slope1_hi = g["power_set_high_highT"] / (g["high_temperature"] - mid * sens2)
            yint1_hi = -mid * sens2 * slope1_hi
            slope1_lo = (g["power_set_high"] - (slope1_hi * mid + yint1_hi)) / (g["low_temperature"] - mid)
            yint1_lo = g["power_set_high"] - g["low_temperature"] * slope1_lo
            slope2_hi = g["power_set_low_highT"] / (g["high_temperature"] - mid * sens2)
            yint2_hi = -mid * sens2 * slope2_hi
            slope2_lo = (g["power_set_low"] - (slope2_hi * mid + yint2_hi)) / (g["low_temperature"] - mid)
            yint2_lo = g["power_set_low"] - g["low_temperature"] * slope2_lo
            if tout > mid:
                check_high, check_low = slope1_hi * tout + yint1_hi, slope2_hi * tout + yint2_hi
            else:
                check_high, check_low = slope1_lo * tout + yint1_lo, slope2_lo * tout + yint2_lo
        else:
            check_high, check_low = g["power_set_high"], g["power_set_low"]
        set_double(model, name, "check_power_high", check_high)
        set_double(model, name, "check_power_low", check_low)
        if st["first_time_step"] == 0:
            set_int(model, name, "battery_state", cls._idle_state(energy, emax))
            st["first_time_step"] = 1
            return TS_NEVER
        vmag = abs(volt)
        draw = g["parasitic_power_draw"]
        imax = abs(get_complex(model, name, "I_Max"))
        hybrid = mode == GM_POWER_VOLTAGE_HYBRID
        cycles = get_double(model, name, "number_battery_state_changes")

        def parasitic() -> None:
            cls._post12(model, st, polar(draw/vmag, arg(volt)))

        def conflicted() -> int:
            nonlocal cycles
            if st["prev_state"] != 0:
                cycles += 1
            set_double(model, name, "number_battery_state_changes", cycles)
            parasitic()
            set_double(model, name, "power_transferred", 0)
            set_complex(model, name, "VA_Out", 0j)
            set_int(model, name, "battery_state", BS_CONFLICTED)
            return TS_NEVER

        def act(charge:bool) -> int:
            nonlocal cycles
            target = 1 if charge else -1
            if st["prev_state"] != target:
                cycles += 1
            set_double(model, name, "number_battery_state_changes", cycles)
            st["prev_state"] = target
            set_int(model, name, "battery_state", BS_CHARGING if charge else BS_DISCHARGING)
            desired = check_low - check_power if charge else check_power - check_high
            if desired <= 0:
                current = polar(target*imax, arg(volt))
            else:
                desired = min(desired, g["P_Max"])
                current = polar(target*desired/vmag, arg(volt))
            cls._post12(model, st, current)
            transferred = abs(current)*vmag
            set_double(model, name, "power_transferred", transferred)
            set_complex(model, name, "VA_Out", complex(transferred, 0))
            left = emax - energy if charge else energy
            limit = _ts(3600 * left / transferred if transferred else math.inf)
            if limit == 0:
                limit = 1
            return -(t + limit) if limit != TS_NEVER else TS_NEVER

        if vmag > g["V_Max"] or vmag/240 < 0.9 or vmag/240 > 1.1:
            msg(model, name).verbose("The voltages at the batteries meter are higher than rated, or outside of ANSI emergency specifications. No power output.")
            set_int(model, name, "battery_state", BS_WAITING)
            parasitic()
            return TS_NEVER
        if (check_power > check_high or (vmag < g["voltage_set_low"] and hybrid)) and energy > 0:
            return conflicted() if vmag > g["voltage_set_high"] else act(False)
        if (check_power < check_low or (hybrid and vmag > g["voltage_set_high"])) and energy < emax:
            return conflicted() if vmag < g["voltage_set_low"] else act(True)
        if (check_power < check_low or (hybrid and vmag > g["voltage_set_high"] - g["deadband"])) and st["prev_state"] == 1 and energy < emax:
            return conflicted() if vmag < g["voltage_set_low"] else act(True)
        if (check_power > check_high or (hybrid and vmag < g["voltage_set_low"] + g["deadband"])) and st["prev_state"] == -1 and energy > 0:
            return conflicted() if vmag > g["voltage_set_high"] else act(False)
        if st["prev_state"] != 0:
            cycles += 1
        set_double(model, name, "number_battery_state_changes", cycles)
        parasitic()
        st["prev_state"] = 0
        set_int(model, name, "battery_state", cls._idle_state(energy, emax))
        set_double(model, name, "power_transferred", 0)
        set_complex(model, name, "VA_Out", 0j)
        return TS_NEVER

    @classmethod
    def _constant_pq_3(cls, model:Any, name:str, st:dict[str,Any], t:int) -> int: # pylint: disable=too-many-locals
        """Three-phase `CONSTANT_PQ`"""
        volts = cls._volts(model, st)
        mags = [abs(v) for v in volts]
        dt = cls._dt(st, t)
        energy = cls._energy(model, name, st, dt, cap=True)
        emax = get_double(model, name, "E_Max")
        if st["first_time_step"] == 0:
            state = cls._idle_state(energy, emax)
            st["prev_state"] = -1 if state == BS_FULL else 0
            set_int(model, name, "battery_state", state)
            st["first_time_step"] = 1
            return TS_NEVER
        draw = get_double(model, name, "parasitic_power_draw")
        pmax = get_double(model, name, "P_Max")
        if max(mags) > get_double(model, name, "V_Max"):
            msg(model, name).verbose("The voltages at the battery meter are higher than rated. No power output.")
            set_int(model, name, "battery_state", BS_WAITING)
            st["prev_state"] = 0
            cls._post3(model, st, [polar(draw/3/mags[k], arg(volts[k])) for k in range(3)])
            return TS_NEVER
        scheduled = get_double(model, name, "scheduled_power")
        desired = scheduled if abs(scheduled) < abs(pmax) else pmax

        def run(state:int, prev:int, power:float, left:float) -> int:
            set_int(model, name, "battery_state", state)
            st["prev_state"] = prev
            currents = [polar(power/3/mags[k], arg(volts[k])) for k in range(3)]
            cls._post3(model, st, currents)
            va = sum(abs(currents[k])*mags[k] for k in range(3))
            set_complex(model, name, "VA_Out", complex(va, 0))
            set_double(model, name, "power_transferred", abs(va))
            limit = _ts(3600 * left / abs(va) if va else math.inf)
            if limit == 0:
                limit = 1
            return -(t + limit) if limit != TS_NEVER else TS_NEVER

        if desired < 0.0 and energy < emax:
            return run(BS_CHARGING, 1, -desired + draw, emax - energy)
        if desired > 0.0 and energy > 0.0:
            return run(BS_DISCHARGING, -1, -desired + draw, energy)
        if energy <= 0.0:
            set_int(model, name, "battery_state", BS_EMPTY)
            st["prev_state"] = 0
            set_complex(model, name, "VA_Out", 0j)
            set_double(model, name, "power_transferred", 0)
            st["last_current"][0:3] = [0j, 0j, 0j]
            return TS_NEVER
        return run(BS_FULL if energy >= emax else BS_WAITING, -1, draw, energy)

    @classmethod
    def _constant_pq_split(cls, model:Any, name:str, st:dict[str,Any], t:int) -> int: # pylint: disable=too-many-locals
        """Split-phase `CONSTANT_PQ`"""
        volt = cls._volts(model, st)[0]
        dt = cls._dt(st, t)
        energy = cls._energy(model, name, st, dt, cap=True)
        emax = get_double(model, name, "E_Max")
        if st["first_time_step"] == 0:
            state = cls._idle_state(energy, emax)
            st["prev_state"] = -1 if state == BS_FULL else 0
            set_int(model, name, "battery_state", state)
            st["first_time_step"] = 1
            return TS_NEVER
        vmag = abs(volt)
        draw = get_double(model, name, "parasitic_power_draw")
        pmax = get_double(model, name, "P_Max")
        if vmag > get_double(model, name, "V_Max") or vmag/240 < 0.9 or vmag/240 > 1.1:
            msg(model, name).verbose("The voltages at the battery meter are higher than rated, or outside of ANSI emergency specifications. No power output.")
            set_int(model, name, "battery_state", BS_WAITING)
            st["prev_state"] = -1
            cls._post12(model, st, polar(draw/vmag, arg(volt)))
            return TS_NEVER
        scheduled = get_double(model, name, "scheduled_power")
        desired = scheduled if abs(scheduled) < abs(pmax) else pmax

        def run(state:int, prev:int, current:float, left:float) -> int:
            set_int(model, name, "battery_state", state)
            st["prev_state"] = prev
            value = polar(current, arg(volt))
            cls._post12(model, st, value)
            transferred = abs(value)*vmag
            set_complex(model, name, "VA_Out", complex(transferred, 0))
            set_double(model, name, "power_transferred", transferred)
            limit = _ts(3600 * left / transferred if transferred else math.inf)
            if limit == 0:
                limit = 1
            return -(t + limit) if limit != TS_NEVER else TS_NEVER

        if desired < 0.0 and energy < emax:
            return run(BS_CHARGING, 1, -(desired - draw)/vmag, emax - energy)
        if desired > 0.0 and energy > 0.0:
            return run(BS_DISCHARGING, -1, -(desired - draw)/vmag, energy)
        if energy <= 0.0:
            set_int(model, name, "battery_state", BS_EMPTY)
            st["prev_state"] = 0
            set_complex(model, name, "VA_Out", 0j)
            set_double(model, name, "power_transferred", 0)
            st["last_current"][0] = 0j
            return TS_NEVER
        return run(BS_FULL if energy >= emax else BS_WAITING, -1, draw/vmag, energy)

    @classmethod
    def _energy_model(cls, model:Any, name:str, st:dict[str,Any], t0:int, t1:int) -> int: # pylint: disable=too-many-locals,too-many-branches,too-many-statements
        """Legacy energy model of the other modes (`CONSTANT_V`)"""
        while True:
            v_out = cls._volts(model, st)[0]
            i_out = cls._line(model, st)[0]
            v_in = v_out
            rint = get_double(model, name, "Rinternal")
            v_internal = v_out - i_out * rint
            base = get_double(model, name, "base_efficiency")
            efficiency = base * _efficiency(v_out, i_out)
            i_internal = get_complex(model, name, "I_Internal")
            if abs(i_out) > 0:
                i_internal = i_out * efficiency
            va_out = v_out * i_out.conjugate()
            va_internal = v_internal * i_internal
            set_double(model, name, "efficiency", efficiency)
            if not st["recalculate"]:
                set_double(model, name, "Energy", st["E_Next"])
                st["recalculate"] = True
                if t0 != st["prev_time"]:
                    t0 = st["prev_time"]
                continue
            hours = t1/3600 - t0/3600
            vmax = get_double(model, name, "V_Max")
            imax = get_complex(model, name, "I_Max")
            pmax = get_double(model, name, "P_Max")
            if abs(v_out.real) > abs(vmax):
                v_out = complex(vmax, 0)
                v_in = v_out
                v_internal = v_out - i_out * rint
            if abs(i_out.real) > abs(imax.real):
                i_out = imax
            if abs(va_out.real) > abs(pmax):
                va_out = complex(pmax, 0)
                va_internal = va_out - i_out * i_out * rint
            st["prev_time"] = t1
            energy = get_double(model, name, "Energy")
            emax = get_double(model, name, "E_Max")
            margin = st["margin"]
            i_in = get_complex(model, name, "I_In")
            i_prev = get_complex(model, name, "I_Prev")
            result = TS_NEVER
            if abs(va_out) > 0: # gridlabd's VA_Out > 0 compares the magnitude
                if energy >= emax - margin:
                    st["E_Next"] = energy
                    i_in = i_out = i_prev = 0j
                    if st["connected"]:
                        st["recalculate"] = False
                    else:
                        va_out = 0j
                elif energy + ((v_internal * i_prev.real) * efficiency * hours).real >= emax - margin:
                    result = cls._event_time(st, emax, t0, va_internal, energy)
                    i_in = i_prev = 0j
                    st["E_Next"] = emax - margin
                    st["recalculate"] = False
                elif st["connected"]:
                    i_in = imax - i_out
                    i_prev = imax * efficiency
                    st["E_Next"] = energy + ((imax * v_internal) * efficiency * hours).real
                    st["recalculate"] = False
                    result = cls._event_time(st, emax, t0, imax * v_internal * efficiency, energy)
                else:
                    i_in = i_prev = 0j
                    st["E_Next"] = energy + (va_internal * hours).real
                    st["recalculate"] = False
                    result = cls._event_time(st, emax, t0, va_internal, energy)
            else:
                st["recalculate"] = False
                i_in = i_prev = 0j
                st["E_Next"] = energy
            for prop_, value in (("V_Out", v_out), ("I_Out", i_out), ("V_In", v_in), ("V_Internal", v_internal),
                    ("I_Internal", i_internal), ("VA_Out", va_out), ("I_In", i_in), ("I_Prev", i_prev)):
                set_complex(model, name, prop_, value)
            return result

    @staticmethod
    def _event_time(st:dict[str,Any], emax:float, t0:int, power:complex, e:float) -> int:
        """`battery::rfb_event_time()`; power compared by magnitude"""
        margin = st["margin"]
        if e > emax - margin and abs(power) > 0:
            return TS_NEVER
        if abs(power) > 0:
            hours = (emax - e) / power.real if power.real else math.copysign(math.inf, emax - e)
            seconds = _ts(hours * 60 * 60)
            return TS_NEVER if seconds == TS_NEVER else t0 + seconds
        return TS_NEVER

    @classmethod
    def postsync(cls, model:Any, name:str, t:int) -> int: # pylint: disable=too-many-locals,too-many-branches,too-many-statements
        """`battery::postsync()`: remove the legacy currents; the internal
        model's load and state change time"""
        st = object_state(model, name)
        if not get_int(model, name, "use_internal_battery_model"):
            st["Iteration_Toggle"] = not st["Iteration_Toggle"]
            if st["number_of_phases_out"] == 3:
                if st["kind"] == "meter":
                    for k, x in enumerate("ABC"):
                        post(model, st["parent"], f"current_{x}", -st["last_current"][k])
                elif st["kind"] is None:
                    line = object_state(model, "__generators_default_line_current__").setdefault("current", [0j, 0j, 0j])
                    for k in range(3):
                        line[k] -= st["last_current"][k]
            elif st["phases"] & 0x10 and st["number_of_phases_out"] == 1:
                post(model, st["parent"], "current_12", -st["last_current"][0])
            return TS_NEVER
        out = msg(model, name)
        parent = st["parent"]
        t0 = st["clock"]
        load = -get_double(model, parent, "power_in")
        pmax = get_double(model, parent, "rated_battery_power")
        set_double(model, name, "rated_power", pmax)
        set_double(model, name, "battery_load", load)
        state = get_int(model, name, "battery_state")
        eta = get_double(model, name, "round_trip_efficiency")
        if t0 != 0 and load != 0:
            if load < 0 and state != BS_EMPTY:
                if load < -pmax:
                    out.warning("battery_load is greater than rated. Setting to plate rating.")
                    load = -pmax
                state = BS_DISCHARGING
                p_br = pmax/eta**0.5
            elif load > 0 and state != BS_FULL:
                if load > pmax:
                    out.warning("battery_load is greater than rated. Setting to plate rating.")
                    load = pmax
                state = BS_CHARGING
                p_br = pmax*eta**0.5
            else:
                return TS_NEVER
            set_double(model, name, "battery_load", load)
            set_int(model, name, "battery_state", state)
            soc = get_double(model, name, "state_of_charge")
            vmax = get_double(model, name, "nominal_voltage")
            btype = get_int(model, name, "battery_type")
            if btype == LI_ION:
                if 0.1 < soc <= 1:
                    st["v_oc"] = st["n_series"]*(((4.1-3.6)/0.9)*soc + (4.1-((4.1-3.6)/0.9)))
                elif 0 <= soc <= 0.1:
                    st["v_oc"] = st["n_series"]*(((3.6-3.2)/0.1)*soc + 3.2)
            else:
                st["v_oc"] = vmax
            v_oc = st["v_oc"]
            r_in = v_oc*v_oc*abs(p_br-pmax)/(p_br*p_br)
            v_t = (v_oc + (v_oc*v_oc + 4*load*r_in)**0.5)/2
            if isinstance(v_t, complex):
                v_t = math.nan
            st["internal_battery_load"] = v_oc*load/v_t if v_t else math.nan
            reserve = get_double(model, parent, "soc_reserve")
            set_double(model, name, "reserve_state_of_charge", reserve)
            emax = get_double(model, name, "battery_capacity")
            ibl = st["internal_battery_load"]
            if ibl < 0:
                st["state_change_time"] = t + math.ceil((reserve-soc)*emax*3600/ibl)
            elif ibl > 0:
                st["state_change_time"] = t + math.ceil((1-soc)*emax*3600/ibl)
            return st["state_change_time"]
        return TS_NEVER

def _efficiency(voltage:complex, current:complex) -> float:
    """`battery::calculate_efficiency()`"""
    if abs(voltage) == 0 or abs(current) == 0:
        return 1
    if abs(current) < 5:
        return 0.95
    if abs(current) < 10:
        return 0.9
    if abs(current) < 20:
        return 0.8
    return 0.7
