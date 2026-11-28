# pylint: disable=line-too-long
"""Class `ceus`: a commercial building load from CEUS end-use loadshapes

Syntax
------

    module commercial {
        default_nominal_voltage 240;            // V, without a parent meter
        default_nominal_voltage_A 240+0d;       // also _B (240-120d), _C (240+120d)
        default_weekday_code WEEKDAY;           // also saturday, sunday, holiday
        default_month_heading Month;            // also daytype (Daytype), hour (Hour)
        temperature_variable_name temperature;  // weather property
        solargain_variable_name solar_direct;   // weather property
        price_variable_name energy_price;       // tariff property
        occupancy_variable_name occupancy_fraction;
    }
    object ceus {
        parent <meter>;
        filename "<file>.csv";
        floor_area <real> sf;
        composition "<enduse>:{<term>:<value>;...}";   // one or more
        weather <object>;
        tariff <object>;
    }

Outputs: `total_power_A`, `total_power_B`, `total_power_C` (VA),
`total_real_power`, `total_reactive_power`, and the parent meter's
`power_X`, `current_X`, and `shunt_X` loads.

Description
-----------

A `ceus` object is a commercial building load driven by California
Commercial End-Use Survey (CEUS) loadshapes, as gridlabd's `ceus`
(`module/commercial/ceus.cpp`, `docs/Module/Commercial/CEUS.md`).

A CEUS file (`filename`) is a CSV file whose header names the month,
day type, and hour columns (the `default_*_heading` globals) and one
column per end use (W/sf), with 1152 rows: 12 months of 4 day types
(weekday, Saturday, Sunday, holiday, named by the `default_*_code`
globals) of 24 hours, in that order. Each file is read once per model and
shared by the objects that name it.

A `composition` gives, for one end use of the file, the fractions of its
load that are constant impedance (`Zr`, `Zi`), current (`Ir`, `Ii`), and
power (`Pr`, `Pi`), real and reactive; the fraction of the floor area it
serves (`Area`, default 1) and of it that is electric (`Electric`,
default 1); and sensitivities to the weather's temperature (heating `Th`
and cooling `Tc`), solar gain (`S`), the tariff's price (`E`), and
occupancy (`O` or `Oh`), each with a slope (`Th`), base (`Thb`),
intercept (`Thc`), and domain (`Th0`, `Th1`). Terms are case-insensitive.
A composition given more than once is one value joined by `,` (decision
6.16), which is how gridlabd's `composition` method splits it.

When it initializes, a `ceus` object is expected to:

1. read its file (or use the copy already read), failing with gridlabd's
   message when the file is missing, has more than 32 columns, a value
   that is not a number, a day type that is not one of the codes, or
   more than 1152 rows, and writing gridlabd's error when it has fewer;
2. read its compositions, failing with gridlabd's messages when one is
   not formatted `enduse:{term:value;...}`, names an end use twice or one
   that is not in the file, or has a term that is not recognized;
3. warn and use 0 when `floor_area` is not positive; warn when it has no
   parent or the parent is not a meter; link the parent's voltages,
   loads, and nominal voltage, the weather's temperature and solar gain,
   and the tariff's price (the `*_variable_name` globals), warning for a
   property that is missing.

At each time step, it is expected to:

1. (presync) clear the parent's `power_X`, `current_X`, and `shunt_X`
   loads, as gridlabd does until nodes clear them themselves;
2. (sync) for each composition, take the end use's loadshape value at the
   local month, day type, and hour (weekday, Saturday, or Sunday) times
   the floor area, a third per phase, times `Area` and `Electric`, plus
   each sensitivity `(x - base) slope + intercept` with `x` held in the
   domain when the domain is valid (min below max); multiply it by the composition's fractions and
   sum them into the per-phase ZIP powers `Sz`, `Si`, and `Sp`;
3. add the ZIP powers to each phase of the parent as the parent's loads
   draw them at its nominal voltage `Vn`: `power_X += Sp`, `current_X +=
   conj(Si/Vn_X)` (with `Vn_X` the nominal voltage at the phase's
   angle), `shunt_X += conj(Sz)/Vn^2`;
4. set `total_power_X = Sz |V_X/Vn|^2 + Si |V_X/Vn| + Sp` with the
   parent's voltage `V_X` (or the default voltages) and the real and
   reactive totals;
5. return the next hour (UTC) as a hard event.

Caveats
-------

- A sensitivity's result is 0 when its slope is 0 or its variable is not
  linked: the result range of gridlabd's code cannot be set.
- Sensitivities are not multiplied by `Area` or `Electric`, as in
  gridlabd; they add power per phase.
- Holidays are never in effect, as in gridlabd.
- The object writes its parent's loads: other loads written to the same
  meter properties are cleared at each presync, as in gridlabd.
- The class `occupants` object of gridlabd's code is not published, so
  the occupancy sensitivity never has a variable, as in gridlabd.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. A composition applies to its own end use, as the documentation says.
   gridlabd's `add_component()` keeps the file in place of the end use,
   so each composition applies to every end use of the file and its
   sensitivities are added once per end use.
2. The per-phase share is a third of the load, so the real fractions
   summing to 1 give the loadshape's power, as the documentation says;
   gridlabd divides by 3 twice.
3. The parent gets loads in its own units (step 3). gridlabd adds the
   current part's power to `current_X` (A) and `1/(Zr+jZi)` of the
   impedance part's power to `shunt_X` (S), which is `nan` for an object
   without an impedance part, and computes the totals with the complex
   ratio `V_X/Vn`, which turns the powers of phases B and C.
4. The variable of a sensitivity is held in its domain whatever the
   slope's sign, as the documentation's domain bounds say. For a negative
   slope, gridlabd's code compares with the signs reversed, so it gives
   the lower bound for values above it and the upper bound for the others.
5. The occupancy sensitivity term `Oh` of the documentation is accepted
   with gridlabd's `O`.
6. Reading `filename` gives the object's own file; gridlabd's gives the
   last file read by any object.
7. Files and compositions are read at initialization, so their errors
   fail the initialization (`INIERR`); gridlabd reads them when the model
   loads. A composition whose end use is not in the file gives gridlabd's
   warning, then fails with `arras`'s message.
8. The `default_nominal_voltage_X` globals are `char256` text (`arras`
   has no `complex` globals; decision 12.8).

References
----------

- `arras-energy/gridlabd`: `module/commercial/ceus.cpp`, `ceus.h`,
  `source/gridlabd.h` (`gld_object` messages, `gld_clock`),
  `source/complex.h` (division)
- `docs/Module/Commercial/CEUS.md`
- [CEUS data](https://github.com/slacgismo/ceus_data)
"""

import os
import re
import math
import cmath
import weakref
from typing import Any

import arras.folders

from ._base import CommercialClass, prop
from ._common import (MODULE, TS_NEVER, TRL_PROVEN, Throw, msg, isa, ref, reset_state, object_state,
    get_double, get_complex, get_text, set_double, set_complex, localtime, weekday, g, g_double, g_complex)

DT_WEEKDAY, DT_SATURDAY, DT_SUNDAY, DT_HOLIDAY = range(4)
"""Day types, in file order"""

DATASIZE = 12*4*24
"""Rows of a CEUS file"""

MAXDATA = 32
"""Columns a CEUS file may have"""

TERMS = {
    "zr": ("Zr", None), "zi": ("Zi", None), "ir": ("Ir", None), "ii": ("Ii", None), "pr": ("Pr", None), "pi": ("Pi", None),
    "th": ("heating", "slope"), "thb": ("heating", "base"), "thc": ("heating", "intercept"), "th0": ("heating", "min"), "th1": ("heating", "max"),
    "tc": ("cooling", "slope"), "tcb": ("cooling", "base"), "tcc": ("cooling", "intercept"), "tc0": ("cooling", "min"), "tc1": ("cooling", "max"),
    "s": ("solar", "slope"), "sb": ("solar", "base"), "sc": ("solar", "intercept"), "s0": ("solar", "min"), "s1": ("solar", "max"),
    "e": ("price", "slope"), "eb": ("price", "base"), "ec": ("price", "intercept"), "e0": ("price", "min"), "e1": ("price", "max"),
    "o": ("occupancy", "slope"), "oh": ("occupancy", "slope"), "ob": ("occupancy", "base"), "oc": ("occupancy", "intercept"), "o0": ("occupancy", "min"), "o1": ("occupancy", "max"),
    "area": ("fraction", None), "electric": ("electric", None),
}
"""Composition terms (lower case): the component field, and the
sensitivity field for sensitivity terms (`oh` is the documentation's name
of gridlabd's `o`)"""

SENSITIVITIES = (("cooling", "temperature"), ("heating", "temperature"), ("solar", "solar"), ("price", "price"), ("occupancy", "occupancy"))
"""Sensitivities of a component, in gridlabd's order, and their variables"""

PHASES = "ABC"
ANGLES = (0.0, -2*math.pi/3, 2*math.pi/3)

class CeusData: # pylint: disable=too-few-public-methods
    """The loadshapes of a CEUS file: end use names in column order and
    their 1152 values"""

    def __init__(self, filename:str):
        self.filename = filename
        self.enduses: dict[str,list[float]] = {}

_FILES: "weakref.WeakKeyDictionary[Any,dict[str,CeusData]]" = weakref.WeakKeyDictionary()

def _findfile(name:str) -> str|None:
    if os.access(name, os.R_OK) and os.path.isfile(name):
        return name
    return arras.folders.findfile(name)

def _scan(text:str, kind:str) -> Any:
    """`sscanf()` of one CSV item with `%d`, `%s`, or `%lg`; `None` when
    it reads nothing"""
    text = text.lstrip()
    if kind == "s":
        match = re.match(r"\S+", text)
        return match.group(0) if match else None
    if kind == "d":
        match = re.match(r"[+-]?\d+", text)
        return int(match.group(0)) if match else None
    match = re.match(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?|[+-]?(inf(inity)?|nan)", text, re.IGNORECASE)
    return float(match.group(0)) if match else None

def load_file(model:Any, name:str, filename:str) -> CeusData: # pylint: disable=too-many-locals,too-many-branches,too-many-statements
    """`ceus::filename()`: the loadshapes of a file, read once per model

    Exceptions
    ----------
    - `Throw`: the file cannot be read or is not valid (gridlabd's
      message, written with the object's name)
    """
    out = msg(model, name)
    files = _FILES.setdefault(model, {})
    if filename in files:
        out.verbose(f"file '{filename}' already loaded")
        return files[filename]
    path = _findfile(filename)
    if path is None:
        raise Throw(f"{name}: file '{filename}' not found")
    with open(path, encoding="utf-8") as fh:
        lines = fh.readlines()
    if not lines:
        raise Throw(f"{name}: unable to read header in file '{filename}'")
    month, daytype, hour = (str(g(model, x)) for x in ("default_month_heading", "default_daytype_heading", "default_hour_heading"))
    data = CeusData(filename)
    columns: list[tuple[str,str]] = []
    daytype_ndx = 0
    for item in (x for x in re.split(r"[,\r\n]", lines[0]) if x):
        if len(columns) >= MAXDATA:
            raise Throw(f"{name}: too many columns of data in file '{filename}' (maximum is {MAXDATA})")
        if item == month:
            columns.append((item, "d"))
        elif item == daytype:
            daytype_ndx = len(columns)
            columns.append((item, "s"))
        elif item == hour:
            columns.append((item, "d"))
        else:
            columns.append((item, "lg"))
            data.enduses.setdefault(item, [0.0]*DATASIZE)
    codes = [str(g(model, x)) for x in ("default_weekday_code", "default_saturday_code", "default_sunday_code", "default_holiday_code")]
    count = 0
    for line in lines[1:]:
        items = [x for x in re.split(r"[,\r\n]", line) if x]
        if not items:
            continue
        if len(items) > len(columns):
            raise Throw(f"{name}: too many columns of data in '{filename}' at line {count+1}")
        values = []
        for column, item in enumerate(items):
            value = _scan(item, columns[column][1])
            if value is None:
                raise Throw(f"{name}: error parsing data in '{filename}' line {count+1} column {column+1}")
            values.append(value)
        if values[daytype_ndx] not in codes:
            raise Throw(f"{name}: {filename}[{count+1},{len(items)+1}] -- '{values[daytype_ndx]}' is not a valid daytype code (must one of ceus::default_{{weekday,saturday,sunday,holiday}}_code globals)")
        if count >= DATASIZE:
            raise Throw(f"{name}: ignore extra data in '{filename}' after '{line.rstrip()}'")
        for (column, kind), value in zip(columns, values):
            if kind == "lg":
                data.enduses[column][count] = value
        count += 1
    if count != DATASIZE:
        out.error(f"missing data in CEUS file '{filename}' (only {count} records found, expected {DATASIZE}")
    else:
        out.verbose(f"{count} records loaded from file '{filename}'")
    files[filename] = data
    return data

def new_component(enduse:str) -> dict[str,Any]:
    """A component with gridlabd's defaults (`Area` and `Electric` 1)"""
    component: dict[str,Any] = {"enduse": enduse, "Zr": 0.0, "Zi": 0.0, "Ir": 0.0, "Ii": 0.0, "Pr": 0.0, "Pi": 0.0,
        "fraction": 1.0, "electric": 1.0}
    for sensitivity, _ in SENSITIVITIES:
        component[sensitivity] = {"slope": 0.0, "base": 0.0, "intercept": 0.0, "min": 0.0, "max": 0.0}
    return component

def parse_composition(model:Any, name:str, data:CeusData, text:str) -> list[dict[str,Any]]: # pylint: disable=too-many-locals
    """`ceus::composition()`: the components of a composition value

    Exceptions
    ----------
    - `Throw`: an item is not valid (gridlabd's message)
    """
    out = msg(model, name)
    components: list[dict[str,Any]] = []
    for item in (x for x in text.split(",") if x):
        item = item.lstrip()
        match = re.match(r"([^:]+):\{([^}]+)\}", item)
        if not match:
            raise Throw(f"{name}: composition '{item}' is not formatted correctly (expected 'enduse:{{component:factor;...}}')")
        enduse, terms = match.groups()
        if any(c["enduse"] == enduse for c in components):
            raise Throw(f"{name}: composition '{enduse}' has already been specified")
        if enduse not in data.enduses:
            out.warning(f"unable to add composition '{terms}' -- enduse '{enduse}' not found")
            raise Throw(f"{name}: composition '{enduse}' was not added")
        component = new_component(enduse)
        for term in (x for x in re.split(r"[;}]", terms) if x):
            parts = re.match(r"([^:]{1,63}):\s*([+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?)", term)
            if not parts:
                raise Throw(f"{name}: unable to parse term '{term}' of enduse '{enduse}' ")
            key, value = parts.group(1), float(parts.group(2))
            field = TERMS.get(key.lower())
            if field is None:
                out.error(f"term '{key}' is not recognized")
                raise Throw(f"{name}: unable to set term '{term}' of enduse '{enduse}' ")
            out.debug(f"{enduse}.{key} <- {value:g}")
            if field[1] is None:
                component[field[0]] = value
            else:
                component[field[0]][field[1]] = value
        components.append(component)
    return components

def apply_sensitivity(sensitivity:dict[str,float], variable:float|None) -> float:
    """`ceus::apply_sensitivity()`"""
    if variable is None or sensitivity["slope"] == 0.0:
        return 0.0
    x = variable
    if sensitivity["min"] < sensitivity["max"]:
        x = min(max(x, sensitivity["min"]), sensitivity["max"])
    return (x - sensitivity["base"])*sensitivity["slope"] + sensitivity["intercept"]

def get_index(model:Any, t:int) -> int:
    """`ceus::get_index()`: the row of a time (local month, day type, and
    hour)"""
    when = localtime(model, t)
    day = weekday(when)
    daytype = DT_SUNDAY if day == 0 else (DT_SATURDAY if day == 6 else DT_WEEKDAY)
    return ((when.month - 1)*4 + daytype)*24 + when.hour

class Ceus(CommercialClass):
    """Behavior of class `ceus`"""

    NAME = "ceus"
    PASSCONFIG = "PRETOPDOWN|BOTTOMUP|AUTOLOCK|OBSERVER"
    TRL = TRL_PROVEN
    EVENTS = ("init", "presync", "sync")
    PROPERTIES = (
        ("floor_area[sf]", "double", prop("building floor area", flags="REQUIRED")),
        ("filename", "method", prop("CEUS data file", flags="REQUIRED")),
        ("composition", "method", prop("load composition specification", flags="REQUIRED")),
        ("total_real_power[W]", "double", prop("total real power", flags="OUTPUT")),
        ("total_reactive_power[W]", "double", prop("total reactive power", flags="OUTPUT")),
        ("total_power_A[W]", "complex", prop("total complex power on phase A", flags="OUTPUT")),
        ("total_power_B[W]", "complex", prop("total complex power on phase B", flags="OUTPUT")),
        ("total_power_C[W]", "complex", prop("total complex power on phase C", flags="OUTPUT")),
        ("weather", "object", prop("weather object for temperature and solar gain")),
        ("tariff", "object", prop("tariff object for energy price sensitivity")),
    )

    @classmethod
    def _link(cls, model:Any, name:str, obj:str|None, prop_:str) -> tuple[str,str]|None:
        """gridlabd `link_property()`: the property of an object, with a
        warning when it does not exist"""
        if obj is None:
            return None
        if model.objects[obj].oclass.find_property(prop_) is None:
            msg(model, name).warning(f"unable to link property '{prop_}' in object '{obj}'")
            return None
        return obj, prop_

    @classmethod
    def init(cls, model:Any, name:str, t:int) -> bool: # pylint: disable=unused-argument
        """`ceus::filename()`, `ceus::composition()`, and `ceus::init()`

        Exceptions
        ----------
        - `Throw`: see the module description
        """
        st = reset_state(model, name)
        out = msg(model, name)
        filename = get_text(model, name, "filename")
        if filename:
            st["data"] = load_file(model, name, filename)
            st["components"] = parse_composition(model, name, st["data"], get_text(model, name, "composition"))
        if get_double(model, name, "floor_area") <= 0:
            out.warning("zero or negative floor area disables the load composition model")
            set_double(model, name, "floor_area", 0.0)
        parent = ref(model, name, "parent")
        links: dict[str,Any] = {}
        if parent is None:
            out.warning("parent is not specified -- using default voltages")
        else:
            if not isa(model, parent, "meter"):
                out.warning("parent is not a meter -- using default voltages if necessary")
            for kind in ("voltage", "power", "current", "shunt"):
                for x in PHASES:
                    links[f"{kind}_{x}"] = cls._link(model, name, parent, f"{kind}_{x}")
            links["nominal_voltage"] = cls._link(model, name, parent, "nominal_voltage")
        weather, tariff = ref(model, name, "weather"), ref(model, name, "tariff")
        links["temperature"] = cls._link(model, name, weather, str(g(model, "temperature_variable_name")))
        links["solar"] = cls._link(model, name, weather, str(g(model, "solargain_variable_name")))
        links["price"] = cls._link(model, name, tariff, str(g(model, "price_variable_name")))
        links["occupancy"] = None
        st["links"] = links
        if "data" not in st:
            out.exception("filename not specified")
        return True

    @classmethod
    def presync(cls, model:Any, name:str, t:int) -> int: # pylint: disable=unused-argument
        """`ceus::presync()`: clear the parent's loads"""
        links = object_state(model, name)["links"]
        for kind in ("power", "current", "shunt"):
            for x in PHASES:
                link = links.get(f"{kind}_{x}")
                if link is not None:
                    set_complex(model, link[0], link[1], 0j)
        return TS_NEVER

    @classmethod
    def _value(cls, model:Any, link:tuple[str,str]|None) -> float|None:
        if link is None:
            return None
        return get_double(model, link[0], link[1])

    @classmethod
    def zip_powers(cls, model:Any, name:str, t:int) -> tuple[complex,complex,complex]: # pylint: disable=too-many-locals
        """The per-phase impedance, current, and power parts (VA at the
        nominal voltage) at time `t`"""
        st = object_state(model, name)
        data, links = st["data"], st["links"]
        index = get_index(model, t)
        area = get_double(model, name, "floor_area")
        variables = {key: cls._value(model, links.get(key)) for key in ("temperature", "solar", "price", "occupancy")}
        z = i = p = 0j
        for c in st["components"]:
            scalar = data.enduses[c["enduse"]][index]*area/3*c["fraction"]*c["electric"]
            for sensitivity, variable in SENSITIVITIES:
                scalar += apply_sensitivity(c[sensitivity], variables[variable])
            z += complex(c["Zr"], c["Zi"])*scalar
            i += complex(c["Ir"], c["Ii"])*scalar
            p += complex(c["Pr"], c["Pi"])*scalar
        return z, i, p

    @classmethod
    def sync(cls, model:Any, name:str, t:int) -> int: # pylint: disable=too-many-locals
        """`ceus::sync()`"""
        links = object_state(model, name)["links"]
        z, i, p = cls.zip_powers(model, name, t)
        link = links.get("nominal_voltage")
        vn = get_double(model, *link) if link is not None else g_double(model, "default_nominal_voltage")
        total = 0j
        for k, x in enumerate(PHASES):
            if vn != 0:
                vnom = cmath.rect(vn, ANGLES[k])
                for kind, value in (("power", p), ("current", (i/vnom).conjugate()), ("shunt", z.conjugate()/vn**2)):
                    target = links.get(f"{kind}_{x}")
                    if target is not None:
                        set_complex(model, target[0], target[1], get_complex(model, *target) + value)
            target = links.get(f"voltage_{x}")
            voltage = get_complex(model, *target) if target is not None else g_complex(model, f"default_nominal_voltage_{x}")
            ratio = abs(voltage)/vn if vn != 0 else 0.0
            power = z*ratio**2 + i*ratio + p
            set_complex(model, name, f"total_power_{x}", power)
            total += power
        set_double(model, name, "total_real_power", total.real)
        set_double(model, name, "total_reactive_power", total.imag)
        return (t//3600 + 1)*3600

GLOBALS: tuple[tuple[str,Any,str],...] = (
    ("default_nominal_voltage_A", "+240+0d", "char256"),
    ("default_nominal_voltage_B", "+240-120d", "char256"),
    ("default_nominal_voltage_C", "+240+120d", "char256"),
    ("default_nominal_voltage", 240.0, "double"),
    ("default_weekday_code", "WEEKDAY", "char32"),
    ("default_saturday_code", "SATURDAY", "char32"),
    ("default_sunday_code", "SUNDAY", "char32"),
    ("default_holiday_code", "HOLIDAY", "char32"),
    ("default_month_heading", "Month", "char32"),
    ("default_daytype_heading", "Daytype", "char32"),
    ("default_hour_heading", "Hour", "char32"),
    ("default_temperature_heating_balance", 55.0, "double"),
    ("default_temperature_cooling_balance", 70.0, "double"),
    ("default_temperature_heating_base", 55.0, "double"),
    ("default_temperature_cooling_base", 70.0, "double"),
    ("default_temperature_heating_design", 0.0, "double"),
    ("default_temperature_cooling_design", 100.0, "double"),
    ("default_solargain_base", 0.0, "double"),
    ("default_price_base", 0.0, "double"),
    ("default_occupancy_base", 1.0, "double"),
    ("temperature_variable_name", "temperature", "char1024"),
    ("solargain_variable_name", "solar_direct", "char1024"),
    ("price_variable_name", "energy_price", "char1024"),
    ("occupancy_variable_name", "occupancy_fraction", "char1024"),
)
"""Globals the `ceus` class creates, in gridlabd's order: name, default,
type (the `complex` globals are `char256` text, since `arras.globals` has
no `complex` type, as for `powerflow`, decision 12.8)"""

__all__ = ["Ceus", "CeusData", "load_file", "parse_composition", "apply_sensitivity", "get_index", "GLOBALS", "MODULE"]
