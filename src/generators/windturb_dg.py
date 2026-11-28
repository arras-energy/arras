# pylint: disable=line-too-long
"""Class `windturb_dg`: a wind turbine generator

Syntax
------

    object windturb_dg {
        parent <meter>;                 // a three-phase powerflow meter
        Turbine_Model GENERIC_SYNCH_SMALL|GENERIC_SYNCH_MID|GENERIC_SYNCH_LARGE|GENERIC_IND_SMALL|GENERIC_IND_MID|GENERIC_IND_LARGE|VESTAS_V82|GE_25MW|BERGEY_10kW;
        Gen_mode CONSTANTP|CONSTANTE|CONSTANTPQ;
        Gen_status ONLINE|OFFLINE;
        roughness_length_factor <real>;
    }

Arguments
---------

See the published properties (`WindturbDg.PROPERTIES`). The turbine model
sets the rotor, generator, and rating parameters; the user values of those
parameters are replaced, as in gridlabd.

Description
-----------

Given a `windturb_dg` object whose parent is a three-phase powerflow
`meter`, the class is expected to satisfy:

1. At init, the turbine model sets the blade diameter, hub height,
   gearbox stages, ratings, power factor, coefficient of performance data,
   cut-in, cut-out, rated, and maximum-Cp wind speeds, and the generator
   type and impedances (per unit on `Rated_VA/3` and `Rated_V/sqrt(3)`).
   The weather comes from the first `climate` object (`wind_speed` in m/s,
   `pressure` in mbar, `temperature` in degF), or from gridlabd's static
   values.
2. Each bottom-up pass, the air density is `pressure*100 * 0.0289644 /
   (8.31447 * (T_C + 273.15))`, the hub wind speed `WSadj = wind_speed *
   ln(turbine_height/roughness)/ln(10/roughness)`, the wind power
   `0.5*air_density*pi*(blade_diameter/2)^2*WSadj^3`, the coefficient of
   performance from the model's curve (zero below cut-in and above
   cut-out), and the converted power `Pconv` that wind power times Cp
   times the gearbox efficiency `1 - q*0.01*Rated_VA/Pmech` (at least 0.1)
   gives.
3. An online synchronous generator in `CONSTANTP` splits `Pconv` among
   the phases by voltage magnitude (each limited to 1.025 Max_P/3) and
   iterates its stator losses to the output currents at `pf`; in
   `CONSTANTE` it computes the currents from the induced voltages `EfA`
   ... `EfC`. An induction generator in `CONSTANTE` or `CONSTANTPQ` solves
   its two-port equivalent in per unit.
4. The currents are added to the parent's `prerotated_current_A` ...
   `prerotated_current_C` in the bottom-up pass and removed in the
   post-top-down pass.
   When the sum of the current magnitudes changes by more than 0.5% the
   pass asks for another iteration.

Examples
--------

    >>> from arras import Model, Runner, Class
    >>> Class.reset()
    >>> m = Model()
    >>> m.read_glm('''
    ... clock { starttime "2020-06-01 12:00:00 UTC"; stoptime "2020-06-01 12:00:00 UTC"; }
    ... module powerflow;
    ... module generators;
    ... object node { name n1; phases ABCN; nominal_voltage 346.41; bustype SWING; }
    ... object link { name l1; from n1; to m1; phases ABCN; }
    ... object meter { name m1; phases ABCN; nominal_voltage 346.41; }
    ... object windturb_dg { name wt; parent m1; Turbine_Model GENERIC_SYNCH_LARGE; }
    ... ''')
    >>> Runner(model=m).returncode
    0
    >>> round(float(m.get_property("wt", "WSadj")), 3)
    11.378
    >>> Class.reset()

Caveats
-------

- A `rectifier` parent is not ported (the class is not); `USER_DEFINED`
  fails at init as in gridlabd, whose `USER_TYPE` generator is unknown.
- gridlabd publishes some members under two names (`blade_diam` and
  `blade_diameter`, `Pconv` and `P_converted`, `GenElecEff` and
  `generator_efficiency`, `TotalRealPow` and `total_real_power`,
  `TotalReacPow` and `total_reactive_power`, `WSadj` and
  `wind_speed_adjusted`, `Wind_Speed` and `wind_speed`, `pf` and
  `power_factor`). `arras` keeps two properties: at init the last name of
  a pair that the model sets wins, and the class writes both.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. The currents always go to `prerotated_current_X`. gridlabd uses them
   with the NR solver and `current_X` with the others, whose FBS solver
   does not turn current loads with the voltage angle; `arras` solves
   every method with PYPOWER (DESIGN.md 12.4, FBS with NR), where
   `current_X` turns, so `prerotated_current_X` gives gridlabd's FBS
   results too (the FBS autotest passes within its 5 W).

gridlabd's quirks are kept: the admittance matrix of a
synchronous generator has only one off-diagonal term (`invAMx[0][1]`) and
the impedance matrix's off-diagonal terms are overwritten with it; phase
C's output current is computed when phase B's voltage is nonzero; `EfB`
and `EfC` use phase A's current; an induction generator in `CONSTANTP`
keeps the per-unit currents of its last `CONSTANTE` or `CONSTANTPQ` pass
(0 at first); without a climate object the static pressure (100000 Pa) is
taken as mbar and the static temperature (0) as degF.

References
----------

- `arras-energy/gridlabd`: `module/generators/windturb_dg.cpp`,
  `windturb_dg.h`, and the autotests in `module/generators/autotest/`
- Malinga, B., Sneckenberger, J., and Feliachi, A.; "Modeling and Control
  of a Wind Turbine as a Distributed Resource", Proceedings of the 35th
  Southeastern Symposium on System Theory, 2003, pp. 108-112.
- Cotrell, J. R., "A preliminary evaluation of a multiple-generator
  drivetrain configuration for wind turbines", Proc. 21st ASME Wind Energy
  Symposium, 2002, pp. 345-352.
"""

import math
from typing import Any

from ._common import (register, TS_NEVER, INIT_DEFER, PI, ONLINE, OFFLINE, Throw,
    keywords, prop, msg, object_state, isa, ref, label, object_id,
    get_double, get_complex, get_int, set_complex, set_double, post, cacos, fdiv,
    cdiv, clog, cpow, arg, alias_init, put)

INDUCTION, SYNCHRONOUS, USER_TYPE = 1, 2, 3
"""`Gen_type` values"""

CONSTANTE, CONSTANTP, CONSTANTPQ = 1, 2, 3
"""`Gen_mode` values"""

# pylint: disable-next=invalid-name
GENERIC_SYNCH_SMALL, GENERIC_SYNCH_MID, GENERIC_SYNCH_LARGE, GENERIC_IND_SMALL, GENERIC_IND_MID, GENERIC_IND_LARGE, USER_DEFINED, VESTAS_V82, GE_25MW, BERGEY_10kW = range(10)
"""`Turbine_Model` values"""

GENERAL_LARGE, GENERAL_MID, GENERAL_SMALL, MANUF_TABLE, CALCULATED, USER_SPECIFY = range(6)
"""Coefficient of performance data"""

ALIASES = (("blade_diam", "blade_diameter"), ("Pconv", "P_converted"), ("GenElecEff", "generator_efficiency"),
    ("TotalRealPow", "total_real_power"), ("TotalReacPow", "total_reactive_power"), ("WSadj", "wind_speed_adjusted"),
    ("Wind_Speed", "wind_speed"), ("pf", "power_factor"))
"""Names gridlabd publishes for the same member"""

IND = {"R_stator": 0.12, "X_stator": 0.17, "R_rotor": 0.12, "X_rotor": 0.15, "R_core": 999999, "X_magnetic": 9.0}
SYN = {"Rs": 0.05, "Xs": 0.200, "Rg": 0.000, "Xg": 0.000}

def _generic(diam, height, q, va, p, qmax, volts, pf, cp_data, cut_in, ws_rated): # pylint: disable=too-many-arguments,too-many-positional-arguments
    return {"blade_diam": diam, "turbine_height": height, "q": q, "Rated_VA": va, "Max_P": p, "Max_Q": qmax, "Rated_V": volts,
        "pf": pf, "CP_Data": cp_data, "cut_in_ws": cut_in, "cut_out_ws": 25, "Cp_max": 0.302, "ws_maxcp": 7,
        "Cp_rated": 0.302-.05, "ws_rated": ws_rated}

PRESETS: dict[int,dict[str,Any]] = {
    GENERIC_IND_LARGE: {**_generic(82.5, 90, 3, 1635000, 1500000, 650000, 600, 0.95, GENERAL_LARGE, 4, 12.5), "Gen_type": INDUCTION, **IND},
    GENERIC_SYNCH_LARGE: {**_generic(82.5, 90, 3, 1635000, 1500000, 650000, 600, 0.95, GENERAL_LARGE, 4, 12.5), "Gen_type": SYNCHRONOUS, **SYN},
    GENERIC_IND_MID: {**_generic(23.2, 30, 0, 156604, 150000, 45000, 480, 0.9, GENERAL_MID, 3.5, 14.5), "Gen_type": INDUCTION, **IND},
    GENERIC_SYNCH_MID: {**_generic(23.2, 30, 0, 156604, 150000, 45000, 480, 0.9, GENERAL_MID, 3.5, 14.5), "Gen_type": SYNCHRONOUS, **SYN},
    GENERIC_IND_SMALL: {**_generic(5, 16, 0, 6315, 5800, 2500, 600, 0.95, GENERAL_SMALL, 2.5, 17), "Gen_type": INDUCTION, **IND},
    GENERIC_SYNCH_SMALL: {**_generic(5, 16, 0, 6315, 5800, 2500, 600, 0.95, GENERAL_SMALL, 2.5, 17), "Gen_type": SYNCHRONOUS, **SYN},
    VESTAS_V82: {"turbine_height": 78, "blade_diam": 82, "Rated_VA": 1808000, "Rated_V": 600, "Max_P": 1650000, "Max_Q": 740000,
        "pf": 0.91, "CP_Data": MANUF_TABLE, "cut_in_ws": 3.5, "cut_out_ws": 20, "q": 2, "Gen_type": SYNCHRONOUS,
        "Rs": 0.025, "Xs": 0.200, "Rg": 0.000, "Xg": 0.000},
    GE_25MW: {"turbine_height": 100, "blade_diam": 100, "Rated_VA": 2727000, "Rated_V": 690, "Max_P": 2500000, "Max_Q": 1090000,
        "pf": 0.95, "q": 3, "CP_Data": GENERAL_LARGE, "cut_in_ws": 3.5, "cut_out_ws": 25, "Cp_max": 0.28, "Cp_rated": 0.275,
        "ws_maxcp": 8.2, "ws_rated": 12.5, "Gen_type": SYNCHRONOUS, "Rs": 0.035, "Xs": 0.200, "Rg": 0.000, "Xg": 0.000},
    BERGEY_10kW: {"turbine_height": 24, "blade_diam": 7, "Rated_VA": 10000, "Rated_V": 360, "Max_P": 15000, "Max_Q": 4000,
        "pf": 0.95, "q": 0, "CP_Data": GENERAL_SMALL, "cut_in_ws": 2, "cut_out_ws": 20, "Cp_max": 0.28, "Cp_rated": 0.275,
        "ws_maxcp": 8.2, "ws_rated": 12.5, "Gen_type": SYNCHRONOUS, "Rs": 0.05, "Xs": 0.200, "Rg": 0.000, "Xg": 0.000},
}
"""Parameters that each turbine model sets (gridlabd `windturb_dg::init()`)"""

UNPUBLISHED = ("q", "Max_P", "Max_Q", "CP_Data")
"""Preset parameters kept in the object state"""

class WindturbDg:
    """Class `windturb_dg`; see the module documentation"""

    NAME = "windturb_dg"
    """gridlabd class name"""

    PASSCONFIG = "PRETOPDOWN|BOTTOMUP|POSTTOPDOWN|AUTOLOCK"
    """Pass configuration"""

    EVENTS = ("init", "presync", "sync", "postsync")
    """Event handlers of the class"""

    PROPERTIES: tuple[tuple[str,str,dict[str,Any]],...] = (
        ('Gen_status', 'enumeration', prop(description='Describes whether the generator is currently online or offline', default='ONLINE', keywords=keywords(('OFFLINE', 1), ('ONLINE', 2)))),
        ('Gen_type', 'enumeration', prop(description='Type of generator', keywords=keywords(('INDUCTION', 1), ('SYNCHRONOUS', 2)))),
        ('Gen_mode', 'enumeration', prop(description='Control mode that is used for the generator output', default='CONSTANTP', keywords=keywords(('CONSTANTE', 1), ('CONSTANTP', 2), ('CONSTANTPQ', 3)))),
        ('Turbine_Model', 'enumeration', prop(description='Type of turbine being represented; using any of these except USER_DEFINED also specifies a large number of defaults', default='GENERIC_SYNCH_LARGE', keywords=keywords(('GENERIC_SYNCH_SMALL', 0), ('GENERIC_SYNCH_MID', 1), ('GENERIC_SYNCH_LARGE', 2), ('GENERIC_IND_SMALL', 3), ('GENERIC_IND_MID', 4), ('GENERIC_IND_LARGE', 5), ('USER_DEFINED', 6), ('VESTAS_V82', 7), ('GE_25MW', 8), ('BERGEY_10kW', 9)))),
        ('turbine_height[m]', 'double', prop(description='Describes the height of the wind turbine hub above the ground', default='-9999 m')),
        ('roughness_length_factor', 'double', prop(description='European Wind Atlas unitless correction factor for adjusting wind speed at various heights above ground and terrain types, default=0.055', default='0.055')),
        ('blade_diam[m]', 'double', prop(description='Diameter of blades', default='-9999 m')),
        ('blade_diameter[m]', 'double', prop(description='Diameter of blades', default='-9999 m')),
        ('cut_in_ws[m/s]', 'double', prop(description='Minimum wind speed for generator operation', default='-9999 m/s')),
        ('cut_out_ws[m/s]', 'double', prop(description='Maximum wind speed for generator operation', default='-9999 m/s')),
        ('ws_rated[m/s]', 'double', prop(description='Rated wind speed for generator operation', default='-9999 m/s')),
        ('ws_maxcp[m/s]', 'double', prop(description='Wind speed at which generator reaches maximum Cp', default='-9999 m/s')),
        ('Cp_max[pu]', 'double', prop(description='Maximum coefficient of performance', default='-9999 pu')),
        ('Cp_rated[pu]', 'double', prop(description='Rated coefficient of performance', default='-9999 pu')),
        ('Cp[pu]', 'double', prop(description='Calculated coefficient of performance')),
        ('Rated_VA[VA]', 'double', prop(description='Rated generator power output')),
        ('Rated_V[V]', 'double', prop(description='Rated generator terminal voltage')),
        ('Pconv[W]', 'double', prop(description='Amount of electrical power converted from mechanical power delivered')),
        ('P_converted[W]', 'double', prop(description='Amount of electrical power converted from mechanical power delivered')),
        ('GenElecEff[%]', 'double', prop(description='Calculated generator electrical efficiency')),
        ('generator_efficiency[%]', 'double', prop(description='Calculated generator electrical efficiency')),
        ('TotalRealPow[W]', 'double', prop(description='Total real power output')),
        ('total_real_power[W]', 'double', prop(description='Total real power output')),
        ('TotalReacPow[VA]', 'double', prop(description='Total reactive power output')),
        ('total_reactive_power[VA]', 'double', prop(description='Total reactive power output')),
        ('power_A[VA]', 'complex', prop(description='Total complex power injected on phase A')),
        ('power_B[VA]', 'complex', prop(description='Total complex power injected on phase B')),
        ('power_C[VA]', 'complex', prop(description='Total complex power injected on phase C')),
        ('WSadj[m/s]', 'double', prop(description='Speed of wind at hub height')),
        ('wind_speed_adjusted[m/s]', 'double', prop(description='Speed of wind at hub height')),
        ('Wind_Speed[m/s]', 'double', prop(description='Wind speed at 5-15m level (typical measurement height)')),
        ('wind_speed[m/s]', 'double', prop(description='Wind speed at 5-15m level (typical measurement height)')),
        ('air_density[kg/m^3]', 'double', prop(description='Estimated air density')),
        ('R_stator[pu.Ohm]', 'double', prop(description='Induction generator primary stator resistance in p.u.')),
        ('X_stator[pu.Ohm]', 'double', prop(description='Induction generator primary stator reactance in p.u.')),
        ('R_rotor[pu.Ohm]', 'double', prop(description='Induction generator primary rotor resistance in p.u.')),
        ('X_rotor[pu.Ohm]', 'double', prop(description='Induction generator primary rotor reactance in p.u.')),
        ('R_core[pu.Ohm]', 'double', prop(description='Induction generator primary core resistance in p.u.')),
        ('X_magnetic[pu.Ohm]', 'double', prop(description='Induction generator primary core reactance in p.u.')),
        ('Max_Vrotor[pu.V]', 'double', prop(description='Induction generator maximum induced rotor voltage in p.u., e.g. 1.2', default='1.2 pu.V')),
        ('Min_Vrotor[pu.V]', 'double', prop(description='Induction generator minimum induced rotor voltage in p.u., e.g. 0.8', default='0.8 pu.V')),
        ('Rs[pu.Ohm]', 'double', prop(description='Synchronous generator primary stator resistance in p.u.')),
        ('Xs[pu.Ohm]', 'double', prop(description='Synchronous generator primary stator reactance in p.u.')),
        ('Rg[pu.Ohm]', 'double', prop(description='Synchronous generator grounding resistance in p.u.')),
        ('Xg[pu.Ohm]', 'double', prop(description='Synchronous generator grounding reactance in p.u.')),
        ('Max_Ef[pu.V]', 'double', prop(description='Synchronous generator maximum induced rotor voltage in p.u., e.g. 0.8', default='1.2 pu.V')),
        ('Min_Ef[pu.V]', 'double', prop(description='Synchronous generator minimum induced rotor voltage in p.u., e.g. 0.8', default='0.8 pu.V')),
        ('pf[pu]', 'double', prop(description='Desired power factor in CONSTANTP mode (can be modified over time)')),
        ('power_factor[pu]', 'double', prop(description='Desired power factor in CONSTANTP mode (can be modified over time)')),
        ('voltage_A[V]', 'complex', prop(description='Terminal voltage on phase A')),
        ('voltage_B[V]', 'complex', prop(description='Terminal voltage on phase B')),
        ('voltage_C[V]', 'complex', prop(description='Terminal voltage on phase C')),
        ('current_A[A]', 'complex', prop(description='Calculated terminal current on phase A')),
        ('current_B[A]', 'complex', prop(description='Calculated terminal current on phase B')),
        ('current_C[A]', 'complex', prop(description='Calculated terminal current on phase C')),
        ('EfA[V]', 'complex', prop(description='Synchronous generator induced voltage on phase A')),
        ('EfB[V]', 'complex', prop(description='Synchronous generator induced voltage on phase B')),
        ('EfC[V]', 'complex', prop(description='Synchronous generator induced voltage on phase C')),
        ('Vrotor_A[V]', 'complex', prop(description='Induction generator induced voltage on phase A in p.u.')),
        ('Vrotor_B[V]', 'complex', prop(description='Induction generator induced voltage on phase B in p.u.')),
        ('Vrotor_C[V]', 'complex', prop(description='Induction generator induced voltage on phase C in p.u.')),
        ('Irotor_A[V]', 'complex', prop(description='Induction generator induced current on phase A in p.u.')),
        ('Irotor_B[V]', 'complex', prop(description='Induction generator induced current on phase B in p.u.')),
        ('Irotor_C[V]', 'complex', prop(description='Induction generator induced current on phase C in p.u.')),
        ('phases', 'set', prop(description='Specifies which phases to connect to - currently not supported and assumes three-phase connection', keywords=keywords(('A', 1), ('B', 2), ('C', 4), ('N', 8), ('S', 112)))),
    )
    """Published properties as `(name, type, Class.publish() options)`, in
    gridlabd's publication order, with the defaults of
    `windturb_dg::create()`"""

    @classmethod
    def register(cls, module:Any) -> Any:
        """Register the class for `module` with its properties and event
        handlers"""
        return register(cls, module)

    #
    # Initialization
    #
    @classmethod
    def init(cls, model:Any, name:str, t:int) -> bool|int: # pylint: disable=too-many-branches,too-many-statements,too-many-locals,unused-argument
        """`windturb_dg::init()`: `False` fails, 2 defers"""
        out = msg(model, name)
        alias_init(model, name, ALIASES)
        st = object_state(model, name)
        st.update({"ref_height": 10.0, "avg_ws": 8.0, "Ipu": [0j, 0j, 0j], "q": 0.0, "Max_P": 0.0, "Max_Q": 0.0,
            "CP_Data": CALCULATED})
        turbine = get_int(model, name, "Turbine_Model")
        if turbine in PRESETS:
            for key, value in PRESETS[turbine].items():
                if key in UNPUBLISHED:
                    st[key] = value
                elif key == "Gen_type":
                    model.set_property(name, "Gen_type", {INDUCTION: "INDUCTION", SYNCHRONOUS: "SYNCHRONOUS"}[value])
                else:
                    put(model, name, key, float(value), ALIASES)
        elif turbine == USER_DEFINED:
            st["CP_Data"] = USER_SPECIFY
            st["Gen_type"] = USER_TYPE
            for key, value in (("Rs", 0.2), ("Xs", 0.2), ("Rg", 0.1), ("Xg", 0.0)):
                set_double(model, name, key, value)
            for key, text in (("turbine_height", "turbine height"), ("blade_diam", "blade diameter"),
                    ("cut_in_ws", "cut in wind speed"), ("cut_out_ws", "cut out wind speed"),
                    ("ws_rated", "rated wind speed"), ("ws_maxcp", "max cp")):
                if get_double(model, name, key) <= 0:
                    raise Throw(f"{text} cannot have a negative or zero value.")
        else:
            raise Throw("Unknown turbine model was specified")
        parent = ref(model, name, "parent")
        pspec = model.objects[parent].oclass.find_property("phases") if parent is not None else None
        if pspec is None or pspec.ptype != "set":
            raise Throw("Unable to map phases property - ensure the parent is a powerflow:meter")
        phases = get_int(model, parent, "phases")
        if sum(1 for bit in (1, 2, 4) if phases & bit) < 3:
            raise Throw("The wind turbine model currently only supports a 3-phase connection, please check meter connection")
        from .solar import initialized # pylint: disable=import-outside-toplevel
        if not initialized(model, parent):
            out.verbose(f"windturb_dg::init(): deferring initialization on {parent}")
            return INIT_DEFER
        rated_v = get_double(model, name, "Rated_V")
        if isa(model, parent, "meter", "powerflow"):
            nominal = get_double(model, parent, "nominal_voltage")
            if abs(1 - (nominal * math.sqrt(3.0) / rated_v if rated_v else math.inf)) > 0.1:
                out.warning(f"windturb_dg (id:{object_id(model, name)}, name:{label(model, name, '(null)')}): Rated generator voltage (LL: {rated_v:.1f}) and nominal voltage (LL: {nominal*math.sqrt(3.0):.1f}) of meter parent are different by greater than 10 percent. Odd behavior may occur.")
            if not model.globals.isdefined("powerflow::solver_method"):
                raise Throw(f"windturb_dg:{object_id(model, name)} {label(model, name, 'Unnamed')} failed to map the nominal_frequency property")
            st["current"] = "prerotated_current_" # difference 1
        elif isa(model, parent, "triplex_meter", "powerflow"):
            raise Throw("The wind turbine model does currently support direct connection to single phase or triplex meters. Connect through a rectifier-inverter combination.")
        else:
            raise Throw(f"windturb_dg (id:{object_id(model, name)}): Invalid parent object")
        st["parent"] = parent
        if get_int(model, name, "Gen_status") == OFFLINE:
            out.warning(f"init_windturb_dg (id:{object_id(model, name)},name:{label(model, name, '(null)')}): Generator is out of service!")
        gen_type = st.get("Gen_type", get_int(model, name, "Gen_type"))
        if gen_type in (SYNCHRONOUS, INDUCTION) and get_int(model, name, "Gen_mode") == CONSTANTE:
            out.warning(f"init_windturb_dg (id:{object_id(model, name)},name:{label(model, name, '(null)')}): Synchronous and induction generators in constant voltage mode has not been fully tested and my not work properly.")
        rated_va = get_double(model, name, "Rated_VA")
        sb = rated_va/3 if rated_va != 0.0 else 0.0
        eb = rated_v/math.sqrt(3.0) if rated_v != 0.0 else 0.0
        if sb == 0.0:
            raise Throw("Generator power capacity not specified!")
        zb = eb*eb/sb
        if gen_type == INDUCTION:
            rr, xr, rc, xm = (get_double(model, name, x) for x in ("R_rotor", "X_rotor", "R_core", "X_magnetic"))
            zrotor = complex(rr, xr)
            zmag = complex(rc*xm*xm/(rc*rc + xm*xm), rc*rc*xm/(rc*rc + xm*xm))
            zstator = complex(get_double(model, name, "R_stator"), get_double(model, name, "X_stator"))
            st["IndTPMat"] = [[(zmag + zstator)/zmag, zrotor + zstator + zrotor*zstator/zmag],
                [complex(1, 0)/zmag, (zmag + zrotor)/zmag]]
        elif gen_type == SYNCHRONOUS:
            tst = complex(get_double(model, name, "Rg")*zb, get_double(model, name, "Xg")*zb)
            tst2 = complex(get_double(model, name, "Rs")*zb, get_double(model, name, "Xs")*zb)
            tst3 = (complex(1, 0) + complex(2, 0)*cdiv(tst, tst2))/(tst2 + complex(3, 0)*tst)
            tst4 = cdiv(-tst, tst2)/(tst2 + tst)
            amx = [[tst2 + tst if j == k else tst4 for k in range(3)] for j in range(3)]
            invamx = [[tst3 if j == k else 0j for k in range(3)] for j in range(3)]
            invamx[0][1] = tst4
            st["AMx"], st["invAMx"] = amx, invamx
        else:
            raise Throw("Unknown generator type specified")
        st["gen_type"] = gen_type
        cls._init_climate(model, name, st)
        return True

    @classmethod
    def _init_climate(cls, model:Any, name:str, st:dict[str,Any]) -> None:
        """`windturb_dg::init_climate()`"""
        out = msg(model, name)
        climates = [x for x in model.objects if model.objects[x].oclass.name == "climate"]
        if not climates:
            out.warning(f"windturb_dg (id:{object_id(model, name)})::init_climate(): no climate data found, using static data")
            st["climate"] = None
            return
        if len(climates) > 1:
            out.verbose(f"windturb_dg: {len(climates)} climates found, using first one defined")
        st["climate"] = climates[0]

    #
    # Synchronization
    #
    @classmethod
    def presync(cls, model:Any, name:str, t:int) -> int: # pylint: disable=unused-argument
        """`windturb_dg::presync()`"""
        return TS_NEVER

    @classmethod
    def _cp(cls, model:Any, name:str, st:dict[str,Any], wsadj:float) -> float: # pylint: disable=too-many-locals,too-many-return-statements
        """Coefficient of performance at the hub wind speed"""
        v = {x: get_double(model, name, x) for x in ("cut_in_ws", "cut_out_ws", "ws_rated", "ws_maxcp", "Cp_max", "Cp_rated")}
        data = st["CP_Data"]

        def curve() -> float:
            m00 = cpow(fdiv(v["ws_maxcp"], v["cut_in_ws"]) - 1, 2)
            m01 = cpow(fdiv(v["ws_maxcp"], v["cut_in_ws"]) - 1, 3)
            m02 = 1
            m10 = cpow(fdiv(v["ws_maxcp"], v["ws_rated"]) - 1, 2)
            m11 = cpow(fdiv(v["ws_maxcp"], v["ws_rated"]) - 1, 3)
            m12 = 1 - fdiv(v["Cp_rated"], v["Cp_max"])
            det = m00*m11 - m01*m10
            f = fdiv(m02*m11 - m01*m12, det)
            g = fdiv(m00*m12 - m02*m10, det)
            x = fdiv(v["ws_maxcp"], wsadj) - 1
            return v["Cp_max"]*(1 - f*cpow(x, 2) - g*cpow(x, 3))

        if data in (GENERAL_LARGE, GENERAL_MID, GENERAL_SMALL):
            if wsadj <= v["cut_in_ws"] or wsadj > v["cut_out_ws"]:
                return 0.0
            if wsadj > v["ws_rated"]:
                return v["Cp_rated"] * cpow(v["ws_rated"], 3) / cpow(wsadj, 3)
            if wsadj == 0 or wsadj <= v["cut_in_ws"] or wsadj >= v["cut_out_ws"]:
                return 0.0
            return curve()
        if data == MANUF_TABLE:
            if get_int(model, name, "Turbine_Model") != VESTAS_V82:
                raise Throw("Coefficient of Performance model not determined.")
            if wsadj <= v["cut_in_ws"] or wsadj >= v["cut_out_ws"]:
                return 0.0
            z = (wsadj - 10.5)/5.9161
            return (-0.08609*z**10 + 0.078599*z**9 + 0.50509*z**8 - 0.45466*z**7 - 0.94154*z**6 + 0.77922*z**5
                + 0.59082*z**4 - 0.23196*z**3 - 0.25009*z**2 - 0.24282*z + 0.37502)
        if data == CALCULATED:
            return curve()
        raise Throw("CP_Data not defined.")

    @classmethod
    def sync(cls, model:Any, name:str, t:int) -> int: # pylint: disable=too-many-locals,too-many-branches,too-many-statements
        """`windturb_dg::sync()`: the converted power and output currents"""
        st = object_state(model, name)
        currents = [get_complex(model, name, f"current_{x}") for x in "ABC"]
        store_last = sum(abs(c) for c in currents)
        weather = st["climate"]
        if weather is None:
            ws, press, temp = st["avg_ws"], 100000.0, 0.0
        else:
            ws = get_double(model, weather, "wind_speed")
            press = get_double(model, weather, "pressure")
            temp = get_double(model, weather, "temperature")
        air = (press*100) * 0.0289644 / (8.31447 * ((temp - 32)*5/9 + 273.15))
        set_double(model, name, "air_density", air)
        roughness = get_double(model, name, "roughness_length_factor")
        if st["ref_height"] == roughness:
            st["ref_height"] = roughness + 0.001
        wsadj = ws * fdiv(clog(fdiv(get_double(model, name, "turbine_height"), roughness)), clog(fdiv(st["ref_height"], roughness)))
        put(model, name, "WSadj", wsadj, ALIASES)
        pwind = 0.5 * air * PI * cpow(get_double(model, name, "blade_diam")/2, 2) * cpow(wsadj, 3)
        cp = cls._cp(model, name, st, wsadj)
        set_double(model, name, "Cp", cp)
        pmech = pwind * cp
        rated_va = get_double(model, name, "Rated_VA")
        rated_v = get_double(model, name, "Rated_V")
        if pmech != 0:
            gearbox = 1 - fdiv(st["q"]*.01*rated_va, pmech)
            gearbox = max(gearbox, .1)
            pmech = pwind * cp * gearbox
        pconv = 1 * pmech
        put(model, name, "Pconv", pconv, ALIASES)
        if get_int(model, name, "Gen_status") == ONLINE:
            volts = [get_complex(model, st["parent"], f"voltage_{x}") for x in "ABC"]
            for k, x in enumerate("ABC"):
                set_complex(model, name, f"voltage_{x}", volts[k])
            vsum = sum(abs(v) for v in volts)
            shares = [abs(v)/vsum*pconv for v in volts] if vsum > 1e-9 else [0.0, 0.0, 0.0]
            if st["gen_type"] == INDUCTION:
                currents = cls._induction(model, name, st, volts, shares, pconv, rated_va, rated_v)
            else:
                currents = cls._synchronous(model, name, st, volts, shares, pconv)
            powers = [-abs(v)*abs(i)*complex(math.cos(arg(v) - arg(i)), math.sin(arg(v) - arg(i))) for v, i in zip(volts, currents)]
            for k, x in enumerate("ABC"):
                set_complex(model, name, f"power_{x}", powers[k])
                set_complex(model, name, f"current_{x}", currents[k])
            total_p = sum(p.real for p in powers)
            total_q = sum(p.imag for p in powers)
            put(model, name, "TotalRealPow", total_p, ALIASES)
            put(model, name, "TotalReacPow", total_q, ALIASES)
            put(model, name, "GenElecEff", fdiv(total_p, pconv) * 100, ALIASES)
            put(model, name, "Wind_Speed", wsadj, ALIASES)
            for k, x in enumerate("ABC"):
                post(model, st["parent"], f"{st['current']}{x}", currents[k])
            st["posted"] = currents
        else:
            currents = [0j, 0j, 0j]
            for x in "ABC":
                set_complex(model, name, f"current_{x}", 0j)
                set_complex(model, name, f"power_{x}", 0j)
            st["posted"] = currents
        now = sum(abs(c) for c in currents)
        change = fdiv(now - store_last, store_last)
        if abs(change) > 0.005:
            return t
        return TS_NEVER

    @classmethod
    def _induction(cls, model:Any, name:str, st:dict[str,Any], volts:list[complex], shares:list[float], pconv:float, rated_va:float, rated_v:float) -> list[complex]: # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals
        """Induction generator, solved in per unit"""
        out = msg(model, name)
        p = [x/rated_va for x in shares]
        base = rated_v/math.sqrt(3.0)
        vpu = [v/base for v in volts]
        vrotor = list(vpu)
        tp = st["IndTPMat"]
        det = tp[1][1]*tp[0][0] - tp[1][0]*tp[0][1]
        ipu = st["Ipu"]
        irotor = [get_complex(model, name, f"Irotor_{x}") for x in "ABC"]
        mode = get_int(model, name, "Gen_mode")
        if pconv > 0:
            if mode == CONSTANTE:
                vmax = get_double(model, name, "Max_Vrotor")
                for _ in range(6):
                    irotor = [cdiv(complex(p[k], 0), vrotor[k]).conjugate() for k in range(3)]
                    ipu = [tp[1][0]*vrotor[k] + tp[1][1]*irotor[k] for k in range(3)]
                    vrotor = [complex(1, 0)/det * (tp[1][1]*vpu[k] - tp[0][1]*ipu[k]) for k in range(3)]
                    vrotor = [vrotor[k] * vmax / abs(vrotor[k]) if abs(vrotor[k]) else complex(math.nan, math.nan) for k in range(3)]
            elif mode == CONSTANTPQ:
                last, current = 0.0, 1.0
                count = 1
                while abs(fdiv(last - current, current)) > 0.005:
                    last = current
                    irotor = [-(complex(-p[k]/abs(vrotor[k])*math.cos(arg(vrotor[k])), p[k]/abs(vrotor[k])*math.sin(arg(vrotor[k]))).conjugate())
                        if abs(vrotor[k]) else complex(math.nan, math.nan) for k in range(3)]
                    ipu = [tp[1][0]*vrotor[k] - tp[1][1]*irotor[k] for k in range(3)]
                    vrotor = [complex(1, 0)/det * (tp[1][1]*vpu[k] - tp[0][1]*ipu[k]) for k in range(3)]
                    current = sum(abs(x) for x in ipu)
                    count += 1
                    if count > 100:
                        out.warning(f"windturb_dg (id:{object_id(model, name)},name:{label(model, name, '(null)')}): internal iteration limit reached, breaking out of loop.  Injected current may not be solved sufficiently.")
                        break
            st["Ipu"] = ipu
            for k, x in enumerate("ABC"):
                set_complex(model, name, f"Vrotor_{x}", vrotor[k])
                set_complex(model, name, f"Irotor_{x}", irotor[k])
            return [x * rated_va/base for x in ipu]
        for k, x in enumerate("ABC"):
            set_complex(model, name, f"Vrotor_{x}", vrotor[k])
        return [0j, 0j, 0j]

    @classmethod
    def _synchronous(cls, model:Any, name:str, st:dict[str,Any], volts:list[complex], shares:list[float], pconv:float) -> list[complex]: # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals,too-many-branches
        """Synchronous generator (not in per unit)"""
        out = msg(model, name)
        amx, invamx = st["AMx"], st["invAMx"]
        mode = get_int(model, name, "Gen_mode")
        va, vb, vc = volts
        if mode == CONSTANTE:
            ef = [get_complex(model, name, f"Ef{x}") for x in "ABC"]
            return [sum(invamx[j][k]*(volts[k] - ef[k]) for k in range(3)) for j in range(3)]
        if mode != CONSTANTP:
            raise Throw("Unknown generator mode")
        limit = 1.025*st["Max_P"]/3
        p = [min(x, limit) if x > limit else x for x in shares]
        pf = get_double(model, name, "pf")
        tanpf = math.tan(cacos(pf))

        def current(power:complex, v:complex) -> complex:
            return -(cdiv(power, v).conjugate())

        ia = current(complex(p[0], p[0]*tanpf), va) if abs(va) > 0.0 else 0j
        ib = current(complex(p[1], p[1]*tanpf), vb) if abs(vb) > 0.0 else 0j
        ic = current(complex(p[2], p[2]*tanpf), vc) if abs(vb) > 0.0 else 0j
        if pconv > 0:
            last = 0.0
            now = abs(ia) + abs(ib) + abs(ic)
            count = 1
            sinpf = fdiv(pf, abs(pf))*math.sin(cacos(pf))
            while abs(fdiv(last - now, now)) > 0.005:
                last = now
                pa = p[0] - abs(ia)*abs(ia)*(amx[0][0] - amx[0][1]).real
                pb = p[1] - abs(ib)*abs(ib)*(amx[1][1] - amx[0][1]).real
                pc = p[2] - abs(ic)*abs(ic)*(amx[2][2] - amx[0][1]).real
                ia = current(complex(pa, sinpf*pa), va) if abs(va) > 0.0 else 0j
                ib = current(complex(pb, sinpf*pb), vb) if abs(vb) > 0.0 else 0j
                ic = current(complex(pc, sinpf*pc), vc) if abs(vc) > 0.0 else 0j
                now = abs(ia) + abs(ib) + abs(ic)
                count += 1
                if count > 100:
                    out.warning(f"windturb_dg (id:{object_id(model, name)},name:{label(model, name, '(null)')}): internal iteration limit reached, breaking out of loop.  Injected current may not be solved sufficiently.")
                    break
        else:
            ia = ib = ic = 0j
        total = ia + ib + ic
        set_complex(model, name, "EfA", va - (amx[0][0] - amx[0][1])*ia - amx[0][2]*total)
        set_complex(model, name, "EfB", vb - (amx[1][1] - amx[1][0])*ia - amx[1][2]*total)
        set_complex(model, name, "EfC", vc - (amx[2][2] - amx[2][0])*ia - amx[2][1]*total)
        return [ia, ib, ic]

    @classmethod
    def postsync(cls, model:Any, name:str, t:int) -> int: # pylint: disable=unused-argument
        """`windturb_dg::postsync()`: remove the posted currents"""
        st = object_state(model, name)
        for x in "ABC":
            post(model, st["parent"], f"{st['current']}{x}", -get_complex(model, name, f"current_{x}"))
        return TS_NEVER
