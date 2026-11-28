# pylint: disable=line-too-long,too-many-lines
"""Class `diesel_dg`: a diesel engine generator

Syntax
------

    object diesel_dg {
        parent <meter>|<node>|<load>;   // three-phase powerflow object
        Gen_type SYNCHRONOUS|INDUCTION;
        Gen_mode CONSTANTPQ|CONSTANTE;
        Gen_status ONLINE|OFFLINE;
        Rated_VA <real> VA; Rated_V <real> V;
        pf <real>;
        speed <real> 1/min; cylinders <real>; stroke <real>; torque <real> N*m;
        pressure <real> N/m^2; time_operation <real> min; fuel <real> kg;
        w_coolingwater <real> kg; inlet_temperature <real> degC; outlet_temperature <real> degC;
        air_fuel <real> kg; room_temperature <real> degC; exhaust_temperature <real> degC;
        cylinder_length <real> m; cylinder_radius <real> m; calotific_fuel <real> kJ/kg;
        steam_exhaust <real> kg; specific_heat_steam <real> kJ/kg/K; specific_heat_dry <real> kJ/kg/K;
    }

Arguments
---------

See the published properties (`DieselDg.PROPERTIES`). Most of them belong
to the dynamic generator (`DYN_SYNCHRONOUS`, governors, exciters), which
needs deltamode and is not ported yet.

Description
-----------

Given a `diesel_dg` object whose parent is a three-phase powerflow node,
load, or meter, the class is expected to satisfy:

1. At init, `Gen_mode` must be set (`CONSTANTP` is not implemented, as in
   gridlabd); an unset `Rated_VA` is 12 kVA and an unset `Rated_V` 480 V,
   with gridlabd's warnings. A synchronous generator's impedances are per
   unit on `Rated_VA/3` and `Rated_V/sqrt(3)`.
2. Each bottom-up pass, the engine values follow from the inputs:
   `indicated_hp = (100000/60)*pressure*cylinder_length*(pi/4)*
   cylinder_radius^2*speed*cylinders`, `brake_hp =
   2*pi*(speed/stroke)*(torque/cylinders)/60`, `thermal_efficiency =
   brake_hp/indicated_hp*100`, and the energy balance (energy supplied,
   cooling water, exhaust gas, steam, unaccounted losses), with gridlabd's
   3.1416 for pi. `Pconv` is `brake_hp`.
3. A synchronous generator in `CONSTANTPQ` splits `Pconv` among the
   phases by voltage magnitude (each limited to `Max_P/3`, 11 kW by
   default) and iterates its stator losses 100 times to the output
   currents at `pf`; in `CONSTANTE` it computes the currents from the
   induced voltages `EfA` ... `EfC`.
4. The output currents replace the parent's `current_A` ... `current_C`
   (they are not added, and they are not removed after the pass, as in
   gridlabd).

Examples
--------

    >>> from arras import Model, Runner, Class
    >>> Class.reset()
    >>> m = Model()
    >>> m.read_glm('''
    ... clock { starttime "2020-06-01 12:00:00 UTC"; stoptime "2020-06-01 12:00:00 UTC"; }
    ... module generators;
    ... object diesel_dg {
    ...     name dg; Gen_mode CONSTANTPQ; Gen_type SYNCHRONOUS;
    ...     cylinders 1; stroke 2; speed 360 1/min; torque 680 N*m;
    ... }
    ... ''')
    >>> Runner(model=m).returncode
    0
    >>> m.get_property("dg", "brake_hp")
    '12817.728'
    >>> Class.reset()

Caveats
-------

- Not ported: `DYN_SYNCHRONOUS` and everything it uses (governors,
  exciters, CVR control, fuel and emission accounting, frequency
  deviation), and deltamode. A dynamic generator, or one with the
  `DELTAMODE` flag, fails at init with a message that names it.
  `generators::enable_subsecond_models` makes every diesel generator fail
  at init, as in gridlabd.
- `TotalRealPow` and `TotalReacPow` are the parts of `TotalOutputPow`
  (gridlabd publishes the parts of the member); the class writes all
  three.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

None known. gridlabd's quirks are kept: the currents overwrite the
parent's current loads; the admittance matrix of a synchronous generator
has only one off-diagonal term and the impedance matrix's off-diagonal
terms are overwritten with it; `EfB` and `EfC` use phase A's current;
`Pconv` (kW) holds watts; an induction generator outputs nothing; without
a parent the default voltages are computed from `Rated_V` before its
default is set, so they are 0 unless `Rated_V` is given; `CVR_Kd2` is set
to 1 whenever `CVR_Kd1` is 0.

References
----------

- `arras-energy/gridlabd`: `module/generators/diesel_dg.cpp`,
  `diesel_dg.h`, and the autotests in `module/generators/autotest/`
"""

import math
from typing import Any

from ._common import (register, MODULE, TS_NEVER, OF_DELTAMODE, PI, Throw,
    keywords, prop, msg, object_state, object_flags, isa, ref, label, object_id,
    get_double, get_complex, get_int, set_complex, set_double, cacos, fdiv, cdiv, arg)

INDUCTION, SYNCHRONOUS, DYNAMIC = 1, 2, 3
"""`Gen_type` values"""

UNKNOWN, CONSTANTE, CONSTANTP, CONSTANTPQ = 0, 1, 2, 3
"""`Gen_mode` values"""

ENGINE = ("indicated_hp", "brake_hp", "thermal_efficiency", "energy_supplied", "heat_equivalent_ip",
    "energy_coolingwater", "mass_exhaustgas", "energy_exhaustgas", "energy_steam", "total_energy_exhaustgas",
    "unaccounted_energyloss", "Pconv")
"""Engine outputs"""

class DieselDg:
    """Class `diesel_dg`; see the module documentation"""

    NAME = "diesel_dg"
    """gridlabd class name"""

    PASSCONFIG = "BOTTOMUP|POSTTOPDOWN|AUTOLOCK"
    """Pass configuration"""

    EVENTS = ("init", "sync", "postsync")
    """Event handlers of the class"""

    PROPERTIES: tuple[tuple[str,str,dict[str,Any]],...] = (
        ('Gen_mode', 'enumeration', prop(keywords=keywords(('UNKNOWN', 0), ('CONSTANTE', 1), ('CONSTANTPQ', 3), ('CONSTANTP', 2)))),
        ('Gen_status', 'enumeration', prop(keywords=keywords(('UNKNOWN', 0), ('OFFLINE', 1), ('ONLINE', 2)))),
        ('Gen_type', 'enumeration', prop(keywords=keywords(('INDUCTION', 1), ('SYNCHRONOUS', 2), ('DYN_SYNCHRONOUS', 3)))),
        ('pf', 'double', prop(description='desired power factor', default='0')),
        ('GenElecEff', 'double', prop(description='calculated electrical efficiency of generator', default='0')),
        ('TotalOutputPow[VA]', 'complex', prop(description='total complex power generated', default='0+0j')),
        ('TotalRealPow[W]', 'double', prop(description='total real power generated')),
        ('TotalReacPow[VAr]', 'double', prop(description='total reactive power generated')),
        ('speed[1/min]', 'double', prop(description='speed of an engine', default='0 1/min')),
        ('cylinders', 'double', prop(description='Total number of cylinders in a diesel engine', default='0')),
        ('stroke', 'double', prop(description='category of internal combustion engines', default='0')),
        ('torque[N*m]', 'double', prop(description='Net brake load', default='0 N*m')),
        ('pressure[N/m^2]', 'double', prop(default='0 N/m^2')),
        ('time_operation[min]', 'double', prop(default='0 min')),
        ('fuel[kg]', 'double', prop(description='fuel consumption', default='0 kg')),
        ('w_coolingwater[kg]', 'double', prop(description='weight of cooling water supplied per minute', default='0 kg')),
        ('inlet_temperature[degC]', 'double', prop(description='Inlet temperature of cooling water in degC', default='0 degC')),
        ('outlet_temperature[degC]', 'double', prop(description='outlet temperature of cooling water in degC', default='0 degC')),
        ('air_fuel[kg]', 'double', prop(description='Air used per kg fuel', default='0 kg')),
        ('room_temperature[degC]', 'double', prop(description='Room temperature in degC', default='0 degC')),
        ('exhaust_temperature[degC]', 'double', prop(description='exhaust gas temperature in degC', default='0 degC')),
        ('cylinder_length[m]', 'double', prop(description='length of the cylinder, used in efficiency calculations', default='0 m')),
        ('cylinder_radius[m]', 'double', prop(description='inner radius of cylinder, used in efficiency calculations', default='0 m')),
        ('brake_diameter[m]', 'double', prop(description='diameter of brake, used in efficiency calculations', default='0 m')),
        ('calotific_fuel[kJ/kg]', 'double', prop(description='calorific value of fuel', default='0 kJ/kg')),
        ('steam_exhaust[kg]', 'double', prop(description='steam formed per kg of fuel in the exhaust', default='0 kg')),
        ('specific_heat_steam[kJ/kg/K]', 'double', prop(description='specific heat of steam in exhaust', default='0 kJ/kg/K')),
        ('specific_heat_dry[kJ/kg/K]', 'double', prop(description='specific heat of dry exhaust gases', default='0 kJ/kg/K')),
        ('indicated_hp[W]', 'double', prop(description='Indicated horse power is the power developed inside the cylinder', default='0 W')),
        ('brake_hp[W]', 'double', prop(description='brake horse power is the output of the engine at the shaft measured by a dynamometer', default='0 W')),
        ('thermal_efficiency', 'double', prop(description='thermal efficiency or mechanical efiiciency of the engine is efined as bp/ip', default='0')),
        ('energy_supplied[kJ]', 'double', prop(description='energy supplied during the trail', default='0 kJ')),
        ('heat_equivalent_ip[kJ]', 'double', prop(description='heat equivalent of IP in a given time of operation', default='0 kJ')),
        ('energy_coolingwater[kJ]', 'double', prop(description='energy carried away by cooling water', default='0 kJ')),
        ('mass_exhaustgas[kg]', 'double', prop(description='mass of dry exhaust gas', default='0 kg')),
        ('energy_exhaustgas[kJ]', 'double', prop(description='energy carried away by dry exhaust gases', default='0 kJ')),
        ('energy_steam[kJ]', 'double', prop(description='energy carried away by steam', default='0 kJ')),
        ('total_energy_exhaustgas[kJ]', 'double', prop(description='total energy carried away by dry exhaust gases is the sum of energy carried away bt steam and energy carried away by dry exhaust gases', default='0 kJ')),
        ('unaccounted_energyloss[kJ]', 'double', prop(description='unaccounted for energy loss', default='0 kJ')),
        ('Pconv[kW]', 'double', prop(description='Converted power = Mechanical input - (F & W loasses + Stray losses + Core losses)', default='0 kW')),
        ('Rated_V[V]', 'double', prop(description='nominal line-line voltage in Volts', default='0 V')),
        ('Rated_VA[VA]', 'double', prop(description='nominal capacity in VA', default='0 VA')),
        ('power_out_A[VA]', 'complex', prop(description='Output power of phase A', default='0+0j')),
        ('power_out_B[VA]', 'complex', prop(description='Output power of phase B', default='0+0j')),
        ('power_out_C[VA]', 'complex', prop(description='Output power of phase C', default='0+0j')),
        ('Rs', 'double', prop(description='internal transient resistance in p.u.', default='0.025')),
        ('Xs', 'double', prop(description='internal transient impedance in p.u.', default='0.2')),
        ('Rg', 'double', prop(description='grounding resistance in p.u.', default='0')),
        ('Xg', 'double', prop(description='grounding impedance in p.u.', default='0')),
        ('voltage_A[V]', 'complex', prop(description='voltage at generator terminal, phase A', default='0+0j')),
        ('voltage_B[V]', 'complex', prop(description='voltage at generator terminal, phase B', default='0+0j')),
        ('voltage_C[V]', 'complex', prop(description='voltage at generator terminal, phase C', default='0+0j')),
        ('current_A[A]', 'complex', prop(description='current generated at generator terminal, phase A', default='0+0j')),
        ('current_B[A]', 'complex', prop(description='current generated at generator terminal, phase B', default='0+0j')),
        ('current_C[A]', 'complex', prop(description='current generated at generator terminal, phase C', default='0+0j')),
        ('EfA[V]', 'complex', prop(description='induced voltage on phase A', default='0+0j')),
        ('EfB[V]', 'complex', prop(description='induced voltage on phase B', default='0+0j')),
        ('EfC[V]', 'complex', prop(description='induced voltage on phase C', default='0+0j')),
        ('omega_ref[rad/s]', 'double', prop(description='Reference frequency of generator (rad/s)', default='376.99111843077515 rad/s')),
        ('inertia', 'double', prop(description='Inertial constant (H) of generator', default='0.7')),
        ('damping', 'double', prop(description='Damping constant (D) of generator', default='0')),
        ('number_poles', 'double', prop(description='Number of poles in the generator', default='2')),
        ('Ra[pu]', 'double', prop(description='Stator resistance (p.u.)', default='0.00625 pu')),
        ('Xd[pu]', 'double', prop(description='d-axis reactance (p.u.)', default='2.06 pu')),
        ('Xq[pu]', 'double', prop(description='q-axis reactance (p.u.)', default='2.5 pu')),
        ('Xdp[pu]', 'double', prop(description='d-axis transient reactance (p.u.)', default='0.398 pu')),
        ('Xqp[pu]', 'double', prop(description='q-axis transient reactance (p.u.)', default='0.3 pu')),
        ('Xdpp[pu]', 'double', prop(description='d-axis subtransient reactance (p.u.)', default='0.254 pu')),
        ('Xqpp[pu]', 'double', prop(description='q-axis subtransient reactance (p.u.)', default='0.254 pu')),
        ('Xl[pu]', 'double', prop(description='Leakage reactance (p.u.)', default='0.1 pu')),
        ('Tdp[s]', 'double', prop(description='d-axis short circuit time constant (s)', default='0.31737 s')),
        ('Tdop[s]', 'double', prop(description='d-axis open circuit time constant (s)', default='4.45075 s')),
        ('Tqop[s]', 'double', prop(description='q-axis open circuit time constant (s)', default='3 s')),
        ('Tdopp[s]', 'double', prop(description='d-axis open circuit subtransient time constant (s)', default='0.066 s')),
        ('Tqopp[s]', 'double', prop(description='q-axis open circuit subtransient time constant (s)', default='0.075 s')),
        ('Ta[s]', 'double', prop(description='Armature short-circuit time constant (s)', default='0.03202 s')),
        ('X0[pu]', 'complex', prop(description='Zero sequence impedance (p.u.)', default='0.005+0.05j')),
        ('X2[pu]', 'complex', prop(description='Negative sequence impedance (p.u.)', default='0.0072+0.254j')),
        ('rotor_speed_convergence[rad]', 'double', prop(description='Convergence criterion on rotor speed used to determine when to exit deltamode', default='0.1 rad')),
        ('voltage_convergence[V]', 'double', prop(description='Convergence criterion for voltage changes (if exciter present) to determine when to exit deltamode', default='0.5 V')),
        ('rotor_speed_convergence_enabled', 'bool', prop(description='Uses rotor_speed_convergence to determine if an exit of deltamode is needed', default='TRUE')),
        ('voltage_magnitude_convergence_enabled', 'bool', prop(description='Uses voltage_convergence to determine if an exit of deltamode is needed - only works if an exciter is present', default='FALSE')),
        ('rotor_angle[rad]', 'double', prop(description='rotor angle state variable')),
        ('rotor_speed[rad/s]', 'double', prop(description='machine speed state variable', default='376.99111843077515 rad/s')),
        ('field_voltage[pu]', 'double', prop(description='machine field voltage state variable')),
        ('flux1d[pu]', 'double', prop(description='machine transient flux on d-axis state variable')),
        ('flux2q[pu]', 'double', prop(description='machine subtransient flux on q-axis state variable')),
        ('EpRotated[pu]', 'complex', prop(description='d-q rotated E-prime internal voltage state variable')),
        ('VintRotated[pu]', 'complex', prop(description='d-q rotated Vint voltage state variable')),
        ('Eint_A[V]', 'complex', prop(description='Unrotated, unsequenced phase A internal voltage')),
        ('Eint_B[V]', 'complex', prop(description='Unrotated, unsequenced phase B internal voltage')),
        ('Eint_C[V]', 'complex', prop(description='Unrotated, unsequenced phase C internal voltage')),
        ('Irotated[pu]', 'complex', prop(description='d-q rotated sequence current state variable')),
        ('pwr_electric[VA]', 'complex', prop(description='Current electrical output of machine')),
        ('pwr_mech[W]', 'double', prop(description='Current mechanical output of machine')),
        ('torque_mech[N*m]', 'double', prop(description='Current mechanical torque of machine')),
        ('torque_elec[N*m]', 'double', prop(description='Current electrical torque output of machine')),
        ('wref[pu]', 'double', prop(description='wref input to governor controls (per-unit)', default='-99 pu')),
        ('vset[pu]', 'double', prop(description='vset input to AVR controls (per-unit)', default='-99 pu')),
        ('Pref[pu]', 'double', prop(description='Pref input to governor controls (per-unit), if supported', default='-99 pu')),
        ('Qref[pu]', 'double', prop(description='Qref input to govornor or AVR controls (per-unit), if supported', default='-99 pu')),
        ('Exciter_type', 'enumeration', prop(description='Exciter model for dynamics-capable implementation', default='NO_EXC', keywords=keywords(('NO_EXC', 1), ('SEXS', 2)))),
        ('KA[pu]', 'double', prop(description='Exciter gain (p.u.)', default='50 pu')),
        ('TA[s]', 'double', prop(description='Exciter time constant (seconds)', default='0.01 s')),
        ('TB[s]', 'double', prop(description='Exciter transient gain reduction time constant (seconds)', default='2 s')),
        ('TC[s]', 'double', prop(description='Exciter transient gain reduction time constant (seconds)', default='10 s')),
        ('EMAX[pu]', 'double', prop(description='Exciter upper limit (p.u.)', default='3 pu')),
        ('EMIN[pu]', 'double', prop(description='Exciter lower limit (p.u.)', default='-3 pu')),
        ('Vterm_max[pu]', 'double', prop(description='Upper voltage limit for super-second (p.u.)', default='1.05 pu')),
        ('Vterm_min[pu]', 'double', prop(description='Lower voltage limit for super-second (p.u.)', default='0.95 pu')),
        ('bias', 'double', prop(description='Exciter bias state variable')),
        ('xe', 'double', prop(description='Exciter state variable')),
        ('xb', 'double', prop(description='Exciter state variable')),
        ('x_cvr1', 'double', prop(description='Exciter state variable')),
        ('x_cvr2', 'double', prop(description='Exciter state variable')),
        ('Vref', 'double', prop(description='Exciter CVR control voltage reference value')),
        ('CVR_mode', 'enumeration', prop(description='CVR mode in Exciter model', keywords=keywords(('HighOrder', 1), ('Feedback', 2)))),
        ('P_CONSTANT_ki', 'double', prop(description='parameter of the integration control for constant P mode', default='1')),
        ('P_CONSTANT_kp', 'double', prop(description='parameter of the proportional control for constant P mode', default='0')),
        ('Exciter_Q_constant_mode', 'bool', prop(description='True if the generator is operating under constant Q mode', default='FALSE')),
        ('Exciter_Q_constant_ki', 'double', prop(description='parameter of the integration control for constant Q mode', default='1')),
        ('Exciter_Q_constant_kp', 'double', prop(description='parameter of the propotional control for constant Q mode', default='0')),
        ('P_CONSTANT_Pref[pu]', 'double', prop(description='Pref input to governor controls (per-unit), if supported', default='-99 pu')),
        ('Exciter_Q_constant_Qref[pu]', 'double', prop(description='Qref input to govornor or AVR controls (per-unit), if supported', default='-99 pu')),
        ('CVR_enabled', 'bool', prop(description='True if the CVR control is enabled in the exciter', default='FALSE')),
        ('CVR_ki_cvr', 'double', prop(description='parameter of the integration control for CVR control', default='0')),
        ('CVR_kp_cvr', 'double', prop(description='parameter of the proportional control for CVR control', default='0')),
        ('CVR_kd_cvr', 'double', prop(description='parameter of the deviation control for CVR control', default='0')),
        ('CVR_kt_cvr', 'double', prop(description='parameter of the gain in feedback loop for CVR control')),
        ('CVR_kw_cvr', 'double', prop(description='parameter of the gain in feedback loop for CVR control')),
        ('CVR_PI', 'bool', prop(description='True if the PI controller is implemented in CVR control', default='FALSE')),
        ('CVR_PID', 'bool', prop(description='True if the PID controller is implemented in CVR control', default='FALSE')),
        ('vset_EMAX', 'double', prop(description='Maximum Vset limit', default='1.05')),
        ('vset_EMIN', 'double', prop(description='Minimum Vset limit', default='0.95')),
        ('CVR_Kd1', 'double', prop(description='parameter of the second order transfer function for CVR control', default='1')),
        ('CVR_Kd2', 'double', prop(description='parameter of the second order transfer function for CVR control', default='1')),
        ('CVR_Kd3', 'double', prop(description='parameter of the second order transfer function for CVR control', default='1')),
        ('CVR_Kn1', 'double', prop(description='parameter of the second order transfer function for CVR control', default='0')),
        ('CVR_Kn2', 'double', prop(description='parameter of the second order transfer function for CVR control', default='0')),
        ('vset_delta_MAX', 'double', prop(description='Maximum delta Vset limit', default='99')),
        ('vset_delta_MIN', 'double', prop(description='Minimum delta Vset limit', default='-99')),
        ('vadd', 'double', prop(description='Delta Vset')),
        ('vadd_a', 'double', prop(description='Delta Vset before going into bound check')),
        ('Governor_type', 'enumeration', prop(description='Governor model for dynamics-capable implementation', default='NO_GOV', keywords=keywords(('NO_GOV', 1), ('DEGOV1', 2), ('GAST', 3), ('GGOV1_OLD', 4), ('GGOV1', 5), ('P_CONSTANT', 6)))),
        ('DEGOV1_R[pu]', 'double', prop(description='Governor droop constant (p.u.)', default='0.05 pu')),
        ('DEGOV1_T1[s]', 'double', prop(description='Governor electric control box time constant (s)', default='0.2 s')),
        ('DEGOV1_T2[s]', 'double', prop(description='Governor electric control box time constant (s)', default='0.3 s')),
        ('DEGOV1_T3[s]', 'double', prop(description='Governor electric control box time constant (s)', default='0.5 s')),
        ('DEGOV1_T4[s]', 'double', prop(description='Governor actuator time constant (s)', default='1 s')),
        ('DEGOV1_T5[s]', 'double', prop(description='Governor actuator time constant (s)', default='0.1 s')),
        ('DEGOV1_T6[s]', 'double', prop(description='Governor actuator time constant (s)', default='0.2 s')),
        ('DEGOV1_K[pu]', 'double', prop(description='Governor actuator gain', default='0.8 pu')),
        ('DEGOV1_TMAX[pu]', 'double', prop(description='Governor actuator upper limit (p.u.)', default='1 pu')),
        ('DEGOV1_TMIN[pu]', 'double', prop(description='Governor actuator lower limit (p.u.)', default='0 pu')),
        ('DEGOV1_TD[s]', 'double', prop(description='Governor combustion delay (s)', default='0.01 s')),
        ('DEGOV1_x1', 'double', prop(description='Governor electric box state variable')),
        ('DEGOV1_x2', 'double', prop(description='Governor electric box state variable')),
        ('DEGOV1_x4', 'double', prop(description='Governor electric box state variable')),
        ('DEGOV1_x5', 'double', prop(description='Governor electric box state variable')),
        ('DEGOV1_x6', 'double', prop(description='Governor electric box state variable')),
        ('DEGOV1_throttle', 'double', prop(description='Governor electric box state variable')),
        ('GAST_R[pu]', 'double', prop(description='Governor droop constant (p.u.)', default='0.05 pu')),
        ('GAST_T1[s]', 'double', prop(description='Governor electric control box time constant (s)', default='0.4 s')),
        ('GAST_T2[s]', 'double', prop(description='Governor electric control box time constant (s)', default='0.1 s')),
        ('GAST_T3[s]', 'double', prop(description='Governor temperature limiter time constant (s)', default='3 s')),
        ('GAST_AT[s]', 'double', prop(description='Governor Ambient Temperature load limit (units)', default='1 s')),
        ('GAST_KT[pu]', 'double', prop(description='Governor temperature control loop gain', default='2 pu')),
        ('GAST_VMAX[pu]', 'double', prop(description='Governor actuator upper limit (p.u.)', default='1.05 pu')),
        ('GAST_VMIN[pu]', 'double', prop(description='Governor actuator lower limit (p.u.)', default='-0.05 pu')),
        ('GAST_x1', 'double', prop(description='Governor electric box state variable')),
        ('GAST_x2', 'double', prop(description='Governor electric box state variable')),
        ('GAST_x3', 'double', prop(description='Governor electric box state variable')),
        ('GAST_throttle', 'double', prop(description='Governor electric box state variable')),
        ('GGOV1_R[pu]', 'double', prop(description='Permanent droop, p.u.', default='0.04 pu')),
        ('GGOV1_Rselect', 'int32', prop(description='Feedback signal for droop, = 1 selected electrical power, = 0 none (isochronous governor), = -1 fuel valve stroke ( true stroke),= -2 governor output ( requested stroke)', default='1')),
        ('GGOV1_Tpelec[s]', 'double', prop(description='Electrical power transducer time constant, sec. (>0.)', default='1 s')),
        ('GGOV1_maxerr', 'double', prop(description='Maximum value for speed error signal', default='0.05')),
        ('GGOV1_minerr', 'double', prop(description='Minimum value for speed error signal', default='-0.05')),
        ('GGOV1_Kpgov', 'double', prop(description='Governor proportional gain', default='0.8')),
        ('GGOV1_Kigov', 'double', prop(description='Governor integral gain', default='0.2')),
        ('GGOV1_Kdgov', 'double', prop(description='Governor derivative gain', default='0')),
        ('GGOV1_Tdgov[s]', 'double', prop(description='Governor derivative controller time constant, sec.', default='1 s')),
        ('GGOV1_vmax', 'double', prop(description='Maximum valve position limit', default='1')),
        ('GGOV1_vmin', 'double', prop(description='Minimum valve position limit', default='0.15')),
        ('GGOV1_Tact', 'double', prop(description='Actuator time constant', default='0.5')),
        ('GGOV1_Kturb', 'double', prop(description='Turbine gain (>0.)', default='1.5')),
        ('GGOV1_wfnl[pu]', 'double', prop(description='No load fuel flow, p.u', default='0.2 pu')),
        ('GGOV1_Tb[s]', 'double', prop(description='Turbine lag time constant, sec. (>0.)', default='0.1 s')),
        ('GGOV1_Tc[s]', 'double', prop(description='Turbine lead time constant, sec.', default='0 s')),
        ('GGOV1_Fuel_lag', 'int32', prop(description='Switch for fuel source characteristic, = 0 for fuel flow independent of speed, = 1 fuel flow proportional to speed', default='1')),
        ('GGOV1_Teng', 'double', prop(description='Transport lag time constant for diesel engine', default='0')),
        ('GGOV1_Tfload', 'double', prop(description='Load Limiter time constant, sec. (>0.)', default='3')),
        ('GGOV1_Kpload', 'double', prop(description='Load limiter proportional gain for PI controller', default='2')),
        ('GGOV1_Kiload', 'double', prop(description='Load limiter integral gain for PI controller', default='0.67')),
        ('GGOV1_Ldref[pu]', 'double', prop(description='Load limiter reference value p.u.', default='1 pu')),
        ('GGOV1_Dm[pu]', 'double', prop(description='Speed sensitivity coefficient, p.u.', default='0 pu')),
        ('GGOV1_ropen[pu/s]', 'double', prop(description='Maximum valve opening rate, p.u./sec.', default='0.1 pu/s')),
        ('GGOV1_rclose[pu/s]', 'double', prop(description='Minimum valve closing rate, p.u./sec.', default='-0.1 pu/s')),
        ('GGOV1_Kimw', 'double', prop(description='Power controller (reset) gain', default='0.002')),
        ('GGOV1_Pmwset[MW]', 'double', prop(description='Power controller setpoint, MW', default='-1 MW')),
        ('GGOV1_aset[pu/s]', 'double', prop(description='Acceleration limiter setpoint, p.u. / sec.', default='0.01 pu/s')),
        ('GGOV1_Ka', 'double', prop(description='Acceleration limiter Gain', default='10')),
        ('GGOV1_Ta[s]', 'double', prop(description='Acceleration limiter time constant, sec. (>0.)', default='0.1 s')),
        ('GGOV1_db', 'double', prop(description='Speed governor dead band', default='0')),
        ('GGOV1_Tsa[s]', 'double', prop(description='Temperature detection lead time constant, sec.', default='4 s')),
        ('GGOV1_Tsb[s]', 'double', prop(description='Temperature detection lag time constant, sec.', default='5 s')),
        ('GGOV1_Load_Limit_enable', 'bool', prop(description='Enables/disables load limiter (fsrt) of low-value-select', default='TRUE')),
        ('GGOV1_Acceleration_Limit_enable', 'bool', prop(description='Enables/disables acceleration limiter (fsra) of low-value-select', default='TRUE')),
        ('GGOV1_PID_enable', 'bool', prop(description='Enables/disables PID controller (fsrn) of low-value-select', default='TRUE')),
        ('GGOV1_fsrt', 'double', prop(description='Load limiter block input to low-value-select')),
        ('GGOV1_fsra', 'double', prop(description='Acceleration limiter block input to low-value-select')),
        ('GGOV1_fsrn', 'double', prop(description='PID block input to low-value-select')),
        ('GGOV1_speed_error[pu]', 'double', prop(description='Speed difference in per-unit for input to PID controller')),
        ('GGOV1_x1', 'double', prop()),
        ('GGOV1_x2', 'double', prop()),
        ('GGOV1_x2a', 'double', prop()),
        ('GGOV1_x3', 'double', prop()),
        ('GGOV1_x3a', 'double', prop()),
        ('GGOV1_x4', 'double', prop()),
        ('GGOV1_x4a', 'double', prop()),
        ('GGOV1_x4b', 'double', prop()),
        ('GGOV1_x5', 'double', prop()),
        ('GGOV1_x5a', 'double', prop()),
        ('GGOV1_x5b', 'double', prop()),
        ('GGOV1_x6', 'double', prop()),
        ('GGOV1_x7', 'double', prop()),
        ('GGOV1_x7a', 'double', prop()),
        ('GGOV1_x8', 'double', prop()),
        ('GGOV1_x8a', 'double', prop()),
        ('GGOV1_x9', 'double', prop()),
        ('GGOV1_x9a', 'double', prop()),
        ('GGOV1_x10', 'double', prop()),
        ('GGOV1_x10a', 'double', prop()),
        ('GGOV1_x10b', 'double', prop()),
        ('GGOV1_ValveStroke', 'double', prop()),
        ('GGOV1_FuelFlow', 'double', prop()),
        ('GGOV1_GovOutPut', 'double', prop()),
        ('GGOV1_RselectValue', 'double', prop()),
        ('GGOV1_fsrtNoLim', 'double', prop()),
        ('GGOV1_err2', 'double', prop()),
        ('GGOV1_err2a', 'double', prop()),
        ('GGOV1_err3', 'double', prop()),
        ('GGOV1_err4', 'double', prop()),
        ('GGOV1_err7', 'double', prop()),
        ('GGOV1_LowValSelect1', 'double', prop()),
        ('GGOV1_LowValSelect', 'double', prop()),
        ('P_CONSTANT_Tpelec[s]', 'double', prop(description='Electrical power transducer time constant, sec. (>0.)', default='1 s')),
        ('P_CONSTANT_Tact', 'double', prop(description='Actuator time constant', default='0.5')),
        ('P_CONSTANT_Kturb', 'double', prop(description='Turbine gain (>0.)', default='1.5')),
        ('P_CONSTANT_wfnl[pu]', 'double', prop(description='No load fuel flow, p.u', default='0.2 pu')),
        ('P_CONSTANT_Tb[s]', 'double', prop(description='Turbine lag time constant, sec. (>0.)', default='0.1 s')),
        ('P_CONSTANT_Tc[s]', 'double', prop(description='Turbine lead time constant, sec.', default='0 s')),
        ('P_CONSTANT_Teng', 'double', prop(description='Transport lag time constant for diesel engine', default='0')),
        ('P_CONSTANT_ropen[pu/s]', 'double', prop(description='Maximum valve opening rate, p.u./sec.', default='0.1 pu/s')),
        ('P_CONSTANT_rclose[pu/s]', 'double', prop(description='Minimum valve closing rate, p.u./sec.', default='-0.1 pu/s')),
        ('P_CONSTANT_Kimw', 'double', prop(description='Power controller (reset) gain', default='0.002')),
        ('P_CONSTANT_x1', 'double', prop()),
        ('P_CONSTANT_x4', 'double', prop()),
        ('P_CONSTANT_x4a', 'double', prop()),
        ('P_CONSTANT_x4b', 'double', prop()),
        ('P_CONSTANT_x5', 'double', prop()),
        ('P_CONSTANT_x5a', 'double', prop()),
        ('P_CONSTANT_x5b', 'double', prop()),
        ('P_CONSTANT_x_Pconstant', 'double', prop()),
        ('P_CONSTANT_err4', 'double', prop()),
        ('P_CONSTANT_ValveStroke', 'double', prop()),
        ('P_CONSTANT_FuelFlow', 'double', prop()),
        ('P_CONSTANT_GovOutPut', 'double', prop()),
        ('fuelEmissionCal', 'bool', prop(description='Boolean value indicating whether fuel and emission calculations are used or not', default='FALSE')),
        ('outputEnergy', 'double', prop(description='Total energy(kWh) output from the generator', default='0')),
        ('FuelUse', 'double', prop(description='Total fuel usage (gal) based on kW power output', default='0')),
        ('efficiency', 'double', prop(description='Total energy output per fuel usage (kWh/gal)', default='0')),
        ('CO2_emission', 'double', prop(description='Total CO2 emissions (lbs) based on fule usage', default='0')),
        ('SOx_emission', 'double', prop(description='Total SOx emissions (lbs) based on fule usage', default='0')),
        ('NOx_emission', 'double', prop(description='Total NOx emissions (lbs) based on fule usage', default='0')),
        ('PM10_emission', 'double', prop(description='Total PM-10 emissions (lbs) based on fule usage', default='0')),
        ('frequency_deviation', 'double', prop(description='Frequency deviation of diesel_dg')),
        ('frequency_deviation_energy', 'double', prop(description='Frequency deviation accumulation of diesel_dg', default='0')),
        ('frequency_deviation_max', 'double', prop(description='Frequency deviation of diesel_dg', default='0')),
        ('realPowerChange', 'double', prop(description='Real power output change of diesel_dg')),
        ('ratio_f_p', 'double', prop(description='Ratio of frequency deviation to real power output change of diesel_dg')),
        ('phases', 'set', prop(description='Specifies which phases to connect to - currently not supported and assumes three-phase connection', keywords=keywords(('A', 1), ('B', 2), ('C', 4), ('N', 8), ('S', 112)))),
    )
    """Published properties as `(name, type, Class.publish() options)`, in
    gridlabd's publication order, with the defaults of
    `diesel_dg::create()`"""

    @classmethod
    def register(cls, module:Any) -> Any:
        """Register the class for `module` with its properties and event
        handlers"""
        return register(cls, module)

    @classmethod
    def init(cls, model:Any, name:str, t:int) -> bool|int: # pylint: disable=too-many-branches,too-many-statements,too-many-locals,unused-argument
        """`diesel_dg::init()`"""
        out = msg(model, name)
        lbl = label(model, name)
        for x in "ABC":
            set_complex(model, name, f"current_{x}", 0j)
        st = object_state(model, name)
        st.update({"Max_P": 11000.0, "Max_Q": 6633.25})
        deltamode = bool(object_flags(model, name) & OF_DELTAMODE)
        parent = ref(model, name, "parent")
        if parent is not None:
            if not any(isa(model, parent, x, "powerflow") for x in ("meter", "node", "load", "elec_frequency")):
                raise Throw(f"diesel_dg:{lbl} only supports a powerflow node/load/meter or no object as its parent at this time")
            pspec = model.objects[parent].oclass.find_property("phases")
            if pspec is None or pspec.ptype != "set":
                raise Throw("Unable to map phases property - ensure the parent is a meter or a node or a load")
            if get_int(model, parent, "phases") & 0x0007 != 0x0007:
                raise Throw("The diesel_dg object must be connected to all three phases. Please make sure the parent object has all three phases.")
            st["parent"] = parent
        else:
            out.warning(f"diesel_dg:{object_id(model, name)} has no parent meter defined")
            rated_v = get_double(model, name, "Rated_V")
            base = rated_v/math.sqrt(3.0)
            st["parent"] = None
            st["volts"] = [complex(base, 0), complex(base*math.cos(2*PI/3), base*math.sin(2*PI/3)),
                complex(base*math.cos(-2*PI/3), base*math.sin(-2*PI/3))]
            st["line"] = [0j, 0j, 0j]
        gen_type = get_int(model, name, "Gen_type")
        if deltamode or gen_type == DYNAMIC:
            raise Throw(f"diesel_dg:{lbl} - DYN_SYNCHRONOUS generators (deltamode) are not supported yet")
        mode = get_int(model, name, "Gen_mode")
        if mode == UNKNOWN:
            raise Throw("Generator control mode is not specified")
        if mode == CONSTANTP:
            raise Throw("Generator control mode, CONSTANTP is not implemented yet.")
        rated_va = get_double(model, name, "Rated_VA")
        if rated_va == 0.0:
            rated_va = 12000.0
            set_double(model, name, "Rated_VA", rated_va)
            out.warning("Generator power not specified, defaulting to 12 KVA")
        sb = rated_va/3
        rated_v = get_double(model, name, "Rated_V")
        if rated_v == 0.0:
            rated_v = 480.0
            set_double(model, name, "Rated_V", rated_v)
            out.warning("Generator voltage not specified, defaulting to 480 V")
        eb = rated_v/math.sqrt(3.0)
        if sb == 0.0:
            raise Throw("Generator power capacity not specified!")
        zb = eb*eb/sb
        if gen_type == SYNCHRONOUS:
            tst = complex(get_double(model, name, "Rg")*zb, get_double(model, name, "Xg")*zb)
            tst2 = complex(get_double(model, name, "Rs")*zb, get_double(model, name, "Xs")*zb)
            tst3 = (complex(1, 0) + complex(2, 0)*cdiv(tst, tst2))/(tst2 + complex(3, 0)*tst)
            tst4 = cdiv(-tst, tst2)/(tst2 + tst)
            st["AMx"] = [[tst2 + tst if j == k else tst4 for k in range(3)] for j in range(3)]
            invamx = [[tst3 if j == k else 0j for k in range(3)] for j in range(3)]
            invamx[0][1] = tst4
            st["invAMx"] = invamx
        enabled = model.globals.isdefined(f"{MODULE}::enable_subsecond_models") and \
            str(model.globals.get(f"{MODULE}::enable_subsecond_models")).upper() in ("TRUE", "1")
        if enabled:
            raise Throw(f"diesel_dg:{object_id(model, name)} {label(model, name, 'Unnamed')} - Deltamode is enabled for the module, but not this generator!")
        if get_double(model, name, "CVR_Kd1") == 0:
            if get_double(model, name, "CVR_Kd2") == 0:
                out.warning(f"diesel_dg:{object_id(model, name)} {label(model, name, 'Unnamed')} - cannot set both Kd1 and Kd2 as 0 for the CVR conntrol! Have changed Kd2 to be 1")
            set_double(model, name, "CVR_Kd2", 1)
        return True

    @classmethod
    def sync(cls, model:Any, name:str, t:int) -> int: # pylint: disable=too-many-locals,unused-argument
        """`diesel_dg::sync()`: the engine values and output currents"""
        st = object_state(model, name)
        v = {x: get_double(model, name, x) for x in ("pressure", "cylinder_length", "cylinder_radius", "speed", "cylinders",
            "stroke", "torque", "fuel", "calotific_fuel", "time_operation", "w_coolingwater", "outlet_temperature",
            "inlet_temperature", "air_fuel", "steam_exhaust", "specific_heat_dry", "exhaust_temperature",
            "room_temperature", "specific_heat_steam")}
        indicated = (100000/60)*(v["pressure"]*v["cylinder_length"]*(3.1416/4)*v["cylinder_radius"]*v["cylinder_radius"]*v["speed"]*v["cylinders"])
        brake = 2*3.1416*fdiv(v["speed"], v["stroke"])*fdiv(v["torque"], v["cylinders"])/60
        thermal = fdiv(brake, indicated)*100
        supplied = v["fuel"] * v["calotific_fuel"]
        heat_ip = indicated * v["time_operation"] * 60/1000
        cooling = v["w_coolingwater"] * 4.187 * (v["outlet_temperature"] - v["inlet_temperature"])
        mass = (v["fuel"] * v["air_fuel"]) - (v["steam_exhaust"] * v["fuel"])
        exhaust = mass * v["specific_heat_dry"] * (v["exhaust_temperature"] - v["room_temperature"])
        steam = (v["steam_exhaust"] * v["fuel"]) * (4.187 * (100 - v["room_temperature"]) + 2257.9 + v["specific_heat_steam"] * (v["exhaust_temperature"] - 100))
        total_exhaust = exhaust + steam
        unaccounted = supplied - heat_ip - cooling - total_exhaust
        pconv = 1 * brake
        for prop_, value in zip(ENGINE, (indicated, brake, thermal, supplied, heat_ip, cooling, mass, exhaust, steam,
                total_exhaust, unaccounted, pconv)):
            set_double(model, name, prop_, value)
        parent = st["parent"]
        volts = [get_complex(model, parent, f"voltage_{x}") for x in "ABC"] if parent else list(st["volts"])
        for k, x in enumerate("ABC"):
            set_complex(model, name, f"voltage_{x}", volts[k])
        vsum = sum(abs(x) for x in volts)
        shares = [fdiv(abs(x), vsum)*pconv for x in volts]
        currents = [get_complex(model, name, f"current_{x}") for x in "ABC"]
        if get_int(model, name, "Gen_type") == SYNCHRONOUS:
            currents = cls._synchronous(model, name, st, volts, shares, currents)
        powers = [-abs(vv)*abs(i)*complex(math.cos(arg(vv) - arg(i)), math.sin(arg(vv) - arg(i))) for vv, i in zip(volts, currents)]
        total = complex(sum(p.real for p in powers), sum(p.imag for p in powers))
        set_complex(model, name, "TotalOutputPow", total)
        set_double(model, name, "TotalRealPow", total.real)
        set_double(model, name, "TotalReacPow", total.imag)
        set_double(model, name, "GenElecEff", fdiv(total.real, pconv) * 100)
        for k, x in enumerate("ABC"):
            set_complex(model, name, f"current_{x}", currents[k])
            if parent:
                set_complex(model, parent, f"current_{x}", currents[k])
            else:
                st["line"][k] = currents[k]
        return TS_NEVER

    @classmethod
    def _synchronous(cls, model:Any, name:str, st:dict[str,Any], volts:list[complex], shares:list[float], currents:list[complex]) -> list[complex]: # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals
        """Synchronous generator in `CONSTANTE` or `CONSTANTPQ`"""
        amx, invamx = st["AMx"], st["invAMx"]
        mode = get_int(model, name, "Gen_mode")
        if mode == CONSTANTE:
            ef = [get_complex(model, name, f"Ef{x}") for x in "ABC"]
            return [sum(invamx[j][k]*(volts[k] - ef[k]) for k in range(3)) for j in range(3)]
        if mode != CONSTANTPQ:
            return currents
        limit = 1*st["Max_P"]/3
        p = [limit if x > limit else x for x in shares]
        pf = get_double(model, name, "pf")
        sin_pf = math.sin(cacos(pf))
        cur = [-(cdiv(complex(p[k], fdiv(p[k], pf)*sin_pf), volts[k]).conjugate()) for k in range(3)]
        ratio = fdiv(pf, abs(pf))
        for _ in range(100):
            pout = [p[0] - abs(cur[0])**2*(amx[0][0] - amx[0][1]).real,
                p[1] - abs(cur[1])**2*(amx[1][1] - amx[0][1]).real,
                p[2] - abs(cur[2])**2*(amx[2][2] - amx[0][1]).real]
            cur = [-(cdiv(complex(pout[k], ratio*pout[k]*sin_pf), volts[k]).conjugate()) for k in range(3)]
        ia = cur[0]
        total = cur[0] + cur[1] + cur[2]
        va, vb, vc = volts
        set_complex(model, name, "EfA", va - (amx[0][0] - amx[0][1])*ia - amx[0][2]*total)
        set_complex(model, name, "EfB", vb - (amx[1][1] - amx[1][0])*ia - amx[1][2]*total)
        set_complex(model, name, "EfC", vc - (amx[2][2] - amx[2][0])*ia - amx[2][1]*total)
        return cur

    @classmethod
    def postsync(cls, model:Any, name:str, t:int) -> int: # pylint: disable=unused-argument
        """`diesel_dg::postsync()`: nothing for the non-dynamic generator"""
        return TS_NEVER
