# pylint: disable=line-too-long
"""Class `parking`: a parking structure with lighting, ventilation, and EV chargers

Syntax
------

    module commercial {
        nightlight_threshold <real> W/m^2;  // default 0
    }
    object parking {
        parent <load>;                      // optional
        weather <climate>;                  // optional: daylight sensor
        lighting_nightonly {TRUE,FALSE};    // default TRUE
        lighting_capacity <complex> VA;
        ventilation_power <complex> VA;
        charger_installed <integer>;
        charger_active <real>;
        charger_unit_power <complex> VA;
    }

Outputs: `lighting_power`, `charger_power`, `total_power` (VA), and the
parent load's `base_power_A`, `base_power_B`, `base_power_C`.

Description
-----------

A `parking` object is gridlabd's commercial parking structure
(`module/commercial/parking.cpp`, `docs/Module/Commercial/Parking.md`).
When it initializes, it is expected to fail with gridlabd's message when
its parent is not a `load` or its `weather` is not a `climate` object.

At each time step (precommit, before the synchronization passes), it is
expected to:

1. set `charger_power = charger_unit_power * charger_active`;
2. set `lighting_power` to `lighting_capacity` when `lighting_nightonly`
   is false or lighting is needed, else 0: with `weather`, when its
   `solar_global`, converted to the unit of
   `commercial::nightlight_threshold` (W/m^2), is below it; without, from
   6pm to 6am local time (hours 18 to 5);
3. set `total_power` to the sum of the lighting, ventilation, and charger
   powers;
4. with a parent load, set each of its `base_power_A`, `base_power_B`, and
   `base_power_C` to a third of the real part of `total_power`.

Caveats
-------

- The parent's three phases each get a third of the total, whatever the
  load's phases, as in gridlabd.
- The weather's `solar_global` is read at precommit, before the climate
  object updates in its presync, so it is the previous time step's value,
  as in gridlabd.
- `charger_installed` is published but not used, as in gridlabd.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. `solar_global` (W/sf) is converted to W/m^2 before it is compared with
   `nightlight_threshold`, as the documentation describes the comparison;
   gridlabd compares the numbers, so its lights stay on until the
   insolation reaches the threshold's number of W/sf (10.76 times the
   threshold). The two differ only in the hours whose insolation is
   between the threshold and 10.76 times it.
2. Without `weather`, lighting is on from 6pm to 6am (hours 18 to 5), as
   the documentation says; gridlabd's `hour <= 6` keeps it on until 7am.

References
----------

- `arras-energy/gridlabd`: `module/commercial/parking.cpp`, `parking.h`
- `docs/Module/Commercial/Parking.md`
"""

from typing import Any

from arras.oclass import Class

from ._base import CommercialClass, prop
from ._common import (TS_NEVER, TRL_PROVEN, msg, isa, ref, reset_state, object_state, get_int,
    get_double, get_complex, set_double, set_complex, localtime, g_double)

class Parking(CommercialClass):
    """Behavior of class `parking`"""

    NAME = "parking"
    PASSCONFIG = "AUTOLOCK"
    TRL = TRL_PROVEN
    EVENTS = ("init", "precommit")
    PROPERTIES = (
        ("weather", "object", prop("weather object for lighting data")),
        ("lighting_nightonly", "bool", prop("lighting is used only at night (requires weather)", "TRUE")),
        ("lighting_capacity[VA]", "complex", prop("installed capacity for lighting", "0 VA")),
        ("charger_installed", "int16", prop("number of chargers installed", "0")),
        ("charger_active", "double", prop("number of chargers active", "0")),
        ("charger_unit_power[VA]", "complex", prop("power demand for a single charger", "0 VA")),
        ("lighting_power[VA]", "complex", prop("power demand for lighting", "0 VA")),
        ("ventilation_power[VA]", "complex", prop("power demand for ventilation", "0 VA")),
        ("charger_power[VA]", "complex", prop("power demand for active chargers", "0 VA")),
        ("total_power[VA]", "complex", prop("power total demand for parking structure", "0 VA")),
    )

    @classmethod
    def init(cls, model:Any, name:str, t:int) -> bool: # pylint: disable=unused-argument
        """`parking::init()`

        Exceptions
        ----------
        - `Throw`: the parent is not a load, or the weather is not a
          climate object or has no `solar_global`
        """
        st = reset_state(model, name)
        out = msg(model, name)
        parent = ref(model, name, "parent")
        st["load"] = None
        if parent is not None:
            if not isa(model, parent, "load"):
                out.exception("'parent' is not a load object")
            st["load"] = parent
        weather = ref(model, name, "weather")
        if weather is not None:
            if not isa(model, weather, "climate"):
                out.exception("'weather' is not a climate object")
            if model.objects[weather].oclass.find_property("solar_global") is None:
                out.exception(f"{weather} does not publish 'solar_global' property")
        st["weather"] = weather
        return True

    @classmethod
    def lighting_needed(cls, model:Any, name:str, t1:int) -> bool:
        """`parking::lighting_needed()`"""
        weather = object_state(model, name)["weather"]
        if weather is not None:
            unit = model.objects[weather].oclass.find_property("solar_global").unit or "W/sf"
            insolation = Class.get_units().convert(get_double(model, weather, "solar_global"), unit, "W/m^2")
            return insolation < g_double(model, "nightlight_threshold")
        hour = localtime(model, t1).hour
        return hour >= 18 or hour < 6

    @classmethod
    def precommit(cls, model:Any, name:str, t:int) -> int:
        """`parking::precommit()`"""
        charger = get_complex(model, name, "charger_unit_power")*get_double(model, name, "charger_active")
        set_complex(model, name, "charger_power", charger)
        nightonly = get_int(model, name, "lighting_nightonly")
        lighting = get_complex(model, name, "lighting_capacity") if not nightonly or cls.lighting_needed(model, name, t) else 0j
        set_complex(model, name, "lighting_power", lighting)
        total = lighting + get_complex(model, name, "ventilation_power") + charger
        set_complex(model, name, "total_power", total)
        load = object_state(model, name)["load"]
        if load is not None:
            for x in "ABC":
                set_double(model, load, f"base_power_{x}", total.real/3)
        return TS_NEVER

__all__ = ["Parking"]
