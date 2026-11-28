# pylint: disable=line-too-long
"""Class `rbsa`: a building load from RBSA enduse load shapes

Syntax
------

    object rbsa {
        parent <meter>;
        floor_area <real> sf;
        filename "<csv-file>";
        composition "<enduse>:{<term>:<value>;...}";
        weather <climate>;
        tariff <object>;
    }

Description
-----------

An `rbsa` object computes a three-phase building load from a CSV file of
hourly enduse load shapes per unit floor area (RBSA data): a `Month`,
`Daytype` (`WEEKDAY`, `SATURDAY`, `SUNDAY`, or `HOLIDAY`), and `Hour`
column, then a column for each enduse, with 12 * 4 * 24 records in month,
daytype, and hour order. Each `composition` (given once per component)
names an enduse of the file and its terms: the ZIP parts `Zr`, `Zi`,
`Ir`, `Ii`, `Pr`, `Pi`, the fraction of the floor area (`Area`), and the
heating (`Th`, `Thb`, `Thc`, `Th0`, `Th1`), cooling (`Tc...`), solar
(`S...`), price (`E...`), and occupancy (`O...`) sensitivities (slope,
base, intercept, domain).

At each hour, for every enduse of the file, the load of the hour times
the floor area over 3 (and again over 3 for each component, times its
fraction) plus the components' sensitivities to the `weather` object's
`temperature` and `solar_direct` and the `tariff` object's `energy_price`
scale each component's ZIP parts; the sums are added to the parent
meter's `power_X`, `current_X`, and `shunt_X` on each phase (cleared in
the top-down pass), and `total_power_X` is the load at the meter's
voltage (or the default voltages). The bottom-up pass returns the next
hour as a hard event.

The module globals `residential::default_nominal_voltage_A` to `_C`,
`default_nominal_voltage`, the daytype codes and headings, the names of
the weather, tariff, and occupancy variables, and the sensitivity
defaults are created with the class, as in gridlabd.

Caveats
-------

- gridlabd adds `1/(Zr+jZi)` to the meter's shunts, which is `NaN` when a
  model has no impedance part; `arras` keeps this.
- Every component applies to every enduse of the file, as in gridlabd.
- The data are stored in the order of the file's records.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. The `filename` and `composition` method properties are applied at
   initialization, the file first, rather than as the model is read.
2. `residential::default_nominal_voltage_A` to `_C` are `char256`
   globals holding gridlabd's `complex` values as text.

References
----------

- `arras-energy/gridlabd`: `module/residential/rbsa.cpp`, `rbsa.h`
"""

import math
from datetime import datetime
from typing import Any

from ._base import prop, ResidentialClass
from ._common import (TS_NEVER, TS_INVALID, TRL_PROVEN, MODULE, ResidentialError, module_state, object_state, msg, localtime,
    get_complex, get_double, cdiv, init_failed, sync_failed)
from pypower._common import set_complex, set_double, get_text # pylint: disable=wrong-import-order

DT_WEEKDAY, DT_SATURDAY, DT_SUNDAY, DT_HOLIDAY, DT_SIZE = range(5)
"""Daytypes"""

DATASIZE = 12*DT_SIZE*24
"""Records of a file"""

TERMS = {"zr": ("Zr",), "zi": ("Zi",), "ir": ("Ir",), "ii": ("Ii",), "pr": ("Pr",), "pi": ("Pi",),
    "th": ("heating", "slope"), "thb": ("heating", "base"), "thc": ("heating", "intercept"), "th0": ("heating", "domain_min"), "th1": ("heating", "domain_max"),
    "tc": ("cooling", "slope"), "tcb": ("cooling", "base"), "tcc": ("cooling", "intercept"), "tc0": ("cooling", "domain_min"), "tc1": ("cooling", "domain_max"),
    "s": ("solar", "slope"), "sb": ("solar", "base"), "s0": ("solar", "domain_min"), "s1": ("solar", "domain_max"),
    "e": ("price", "slope"), "eb": ("price", "base"), "e0": ("price", "domain_min"), "e1": ("price", "domain_max"),
    "o": ("occupancy", "slope"), "ob": ("occupancy", "base"), "o0": ("occupancy", "domain_min"), "o1": ("occupancy", "domain_max"),
    "area": ("fraction",)}
"""Composition terms (gridlabd matches them without regard to case, and
its intercepts of the solar, price, and occupancy terms are shadowed by
their bases)"""

GLOBALS: tuple[tuple[str,Any,str,dict[str,Any]],...] = (
    ("default_nominal_voltage_A", "+240+0j", "char256", {}),
    ("default_nominal_voltage_B", "+240-120d", "char256", {}),
    ("default_nominal_voltage_C", "+240+120d", "char256", {}),
    ("default_nominal_voltage", 240.0, "double", {}),
    ("default_weekday_code", "WEEKDAY", "char32", {}),
    ("default_saturday_code", "SATURDAY", "char32", {}),
    ("default_sunday_code", "SUNDAY", "char32", {}),
    ("default_holiday_code", "HOLIDAY", "char32", {}),
    ("default_month_heading", "Month", "char32", {}),
    ("default_daytype_heading", "Daytype", "char32", {}),
    ("default_hour_heading", "Hour", "char32", {}),
    ("default_temperature_heating_balance", 55.0, "double", {}),
    ("default_temperature_cooling_balance", 70.0, "double", {}),
    ("default_temperature_heating_base", 55.0, "double", {}),
    ("default_temperature_cooling_base", 70.0, "double", {}),
    ("default_temperature_heating_design", 0.0, "double", {}),
    ("default_temperature_cooling_design", 100.0, "double", {}),
    ("default_solargain_base", 0.0, "double", {}),
    ("default_price_base", 0.0, "double", {}),
    ("default_occupancy_base", 1.0, "double", {}),
    ("temperature_variable_name", "temperature", "char1024", {}),
    ("solargain_variable_name", "solar_direct", "char1024", {}),
    ("price_variable_name", "energy_price", "char1024", {}),
    ("occupancy_variable_name", "occupancy_fraction", "char1024", {}),
)
"""Globals the class creates (`residential::NAME`)"""

class Sensitivity: # pylint: disable=too-few-public-methods
    """gridlabd's `SENSITIVITY`"""

    def __init__(self) -> None:
        self.base = self.intercept = self.slope = 0.0
        self.domain_min = self.domain_max = 0.0
        self.range_min = self.range_max = 0.0

    def apply(self, variable:float|None) -> float:
        """`rbsa::apply_sensitivity()`"""
        if variable is None or self.slope == 0.0:
            return (self.range_min + self.range_max) / 2.0
        direction = 1.0 if self.slope > 0.0 else -1.0
        x = variable
        if self.domain_min < self.domain_max:
            if x * direction < self.domain_min * direction:
                x = self.domain_min
            elif x * direction > self.domain_max * direction:
                x = self.domain_max
        y = (x - self.base) * self.slope + self.intercept
        if self.range_min < self.range_max:
            if y < self.range_min:
                return self.range_min
            if y > self.range_max:
                return self.range_max
        return y

class Component: # pylint: disable=too-few-public-methods,too-many-instance-attributes
    """gridlabd's `COMPONENT`"""

    def __init__(self, enduse:str):
        self.enduse = enduse
        self.Zr = self.Zi = self.Ir = self.Ii = self.Pr = self.Pi = 0.0 # pylint: disable=invalid-name
        self.fraction = 1.0
        self.heating, self.cooling, self.solar, self.price, self.occupancy = (Sensitivity() for _ in range(5))

    def set(self, term:str, value:float) -> bool:
        """`rbsa::set_component()`"""
        path = TERMS.get(term.lower())
        if path is None:
            return False
        if len(path) == 1:
            setattr(self, path[0], value)
        else:
            setattr(getattr(self, path[0]), path[1], value)
        return True

def _global(model:Any, name:str) -> Any:
    return model.globals.getvalue(f"{MODULE}::{name}")

def _complex_global(model:Any, name:str) -> complex:
    text = str(_global(model, name)).strip()
    if text.endswith("d"):
        mag, ang = text[:-1].replace("+", " +").replace("-", " -").split()
        return complex(float(mag)*math.cos(math.radians(float(ang))), float(mag)*math.sin(math.radians(float(ang))))
    return complex(text.replace(" ", ""))

def load_file(model:Any, name:str, filename:str) -> dict[str,list[float]]|None: # pylint: disable=too-many-locals,too-many-branches,too-many-return-statements
    """`rbsa::filename()`: read a data file once per model; `None` on an
    error (written as gridlabd writes it)"""
    repository = module_state(model).rbsa_repository
    if filename in repository:
        msg(model, name).verbose(f"file '{filename}' already loaded")
        return repository[filename]
    out = msg(model, name)
    try:
        fh = open(filename, encoding="utf-8") # pylint: disable=consider-using-with
    except OSError:
        out.error(f"file '{filename}' not found")
        return None
    with fh:
        data: dict[str,list[float]] = {}
        repository[filename] = data
        header = fh.readline()
        if not header:
            out.error(f"unable to read header in file '{filename}'")
            return None
        columns = [item for item in header.replace("\r", ",").replace("\n", ",").split(",") if item]
        if len(columns) > 32:
            out.error(f"too many columns of data in file '{filename}' (maximum is 32)")
            return None
        month, daytype, hour = (_global(model, h) for h in ("default_month_heading", "default_daytype_heading", "default_hour_heading"))
        kinds = ["i" if c in (month, hour) else "s" if c == daytype else "d" for c in columns]
        daytype_ndx = kinds.index("s") if "s" in kinds else 0
        enduse_ndx = kinds.index("d") if "d" in kinds else -1
        for column, kind in zip(columns, kinds):
            if kind == "d":
                data.setdefault(column, [0.0]*DATASIZE)
        if enduse_ndx == -1:
            out.warning(f"{filename}: no enduse data found")
        codes = [_global(model, c) for c in ("default_weekday_code", "default_saturday_code", "default_sunday_code", "default_holiday_code")]
        count = 0
        for line in fh:
            items = [item for item in line.replace("\r", ",").replace("\n", ",").split(",") if item]
            if len(items) > len(columns):
                out.error(f"too many columns of data in '{filename}' at line {count+1}")
                return None
            values:list[Any] = []
            for n, item in enumerate(items):
                try:
                    values.append(int(float(item.split()[0])) if kinds[n] == "i" else item.split()[0] if kinds[n] == "s" else float(item.split()[0]))
                except (ValueError, IndexError):
                    out.error(f"error parsing data in '{filename}' line {count+1} column {n+1}")
                    return None
            if daytype_ndx >= len(values) or values[daytype_ndx] not in codes:
                code = values[daytype_ndx] if daytype_ndx < len(values) else ""
                out.error(f"{filename}[{count+1},{len(values)+1}] -- '{code}' is not a valid daytype code (must one of rbsa::default_{{weekday,saturday,sunday,holiday}}_code globals)")
                return None
            if count >= DATASIZE:
                out.error(f"ignore extra data in '{filename}' after '{line}'")
                break
            if enduse_ndx >= 0:
                for n in range(enduse_ndx, len(values)):
                    data[columns[n]][count] = values[n]
            count += 1
        if count != DATASIZE:
            out.error(f"missing data in RBSA file '{filename}' (only {count} records found, expected {DATASIZE}")
        else:
            out.verbose(f"{count} records loaded from file '{filename}'")
    return data

def get_index(when:datetime) -> int:
    """`rbsa::get_index()`: the record of a local time"""
    weekday = (when.weekday() + 1) % 7
    daytype = DT_SUNDAY if weekday == 0 else DT_SATURDAY if weekday == 6 else DT_WEEKDAY
    return ((when.month - 1)*DT_SIZE + daytype)*24 + when.hour

def split_methods(text:str) -> list[str]:
    """Values of a method property given more than once (joined with
    commas), split outside braces"""
    items, depth, item = [], 0, ""
    for char in text:
        if char == "," and depth == 0:
            items.append(item)
            item = ""
            continue
        depth += {"{": 1, "}": -1}.get(char, 0)
        item += char
    if item:
        items.append(item)
    return [i.strip() for i in items if i.strip()]

class Rbsa(ResidentialClass):
    """Behavior of class `rbsa`"""

    NAME = "rbsa"
    PASSCONFIG = "PRETOPDOWN|BOTTOMUP|AUTOLOCK|OBSERVER"
    TRL = TRL_PROVEN
    EVENTS = ("init", "presync", "sync")

    PROPERTIES = (
        ("floor_area[sf]", "double", prop("building floor area")),
        ("filename", "method", prop("RBSA data file")),
        ("composition", "method", prop("load composition specification")),
        ("total_real_power[W]", "double", prop("total real power")),
        ("total_reactive_power[W]", "double", prop("total reactive power")),
        ("total_power_A[W]", "complex", prop("total complex power on phase A")),
        ("total_power_B[W]", "complex", prop("total complex power on phase B")),
        ("total_power_C[W]", "complex", prop("total complex power on phase C")),
        ("weather", "object", prop("weather object for temperature and solar gain")),
        ("tariff", "object", prop("tariff object for energy price sensitivity")),
    )

    @classmethod
    def members(cls, model:Any, name:str) -> Any: # pylint: disable=unused-argument
        """Not a residential enduse: no members"""
        return None

    @staticmethod
    def _link(model:Any, name:str, obj:str|None, prop_:str) -> str|None:
        """`link_property()`: the property's name when the object has it
        (a warning otherwise)"""
        if not obj:
            return None
        if obj in model.objects and model.objects[obj].oclass.find_property(prop_) is not None:
            return prop_
        msg(model, name).warning(f"unable to link property '{prop_}' in object '{obj}'")
        return None

    @classmethod
    def init(cls, model:Any, name:str, t:int) -> bool: # pylint: disable=unused-argument
        """`rbsa::init()`, after the file and compositions are applied"""
        try:
            return cls.init_object(model, name)
        except Exception as err: # pylint: disable=broad-exception-caught
            init_failed(model, name, err)
            return False

    @classmethod
    def init_object(cls, model:Any, name:str) -> bool: # pylint: disable=too-many-branches,too-many-locals
        """`rbsa::init()`"""
        st = object_state(model, name)
        obj = model.objects[name]
        out = msg(model, name)
        if not st.get("loaded"):
            st["loaded"] = True
            st["components"] = []
            filename = str(obj.get("filename") or "")
            st["data"] = load_file(model, name, split_methods(filename)[-1]) if filename else None
            for spec in split_methods(str(obj.get("composition") or "")):
                cls.composition(model, name, spec)
        if get_double(model, name, "floor_area") <= 0.0:
            out.warning("zero or negative floor area disables the load composition model")
            set_double(model, name, "floor_area", 0.0)
        parent = obj.get("parent") or None
        links:dict[str,str|None] = {}
        if parent is None:
            out.warning("parent is not specified -- using default voltages")
        else:
            from ._common import isa # pylint: disable=import-outside-toplevel
            if not isa(model, parent, "meter", module="powerflow"):
                out.warning("parent is not a meter -- using default voltages if necessary")
            for prop_ in ("voltage_A", "voltage_B", "voltage_C", "power_A", "power_B", "power_C", "current_A", "current_B",
                    "current_C", "shunt_A", "shunt_B", "shunt_C", "nominal_voltage"):
                links[prop_] = cls._link(model, name, parent, prop_)
        weather = get_text(model, name, "weather") or None
        tariff = get_text(model, name, "tariff") or None
        for key, owner, variable in (("temperature", weather, "temperature_variable_name"), ("solar", weather, "solargain_variable_name"),
                ("price", tariff, "price_variable_name")):
            links[key] = cls._link(model, name, owner, str(_global(model, variable))) if owner else None
        st["links"] = links
        st["parent"] = parent
        st["weather"] = weather
        st["tariff"] = tariff
        if st.get("data") is None:
            raise ResidentialError("filename not specified")
        return True

    @classmethod
    def composition(cls, model:Any, name:str, spec:str) -> bool:
        """`rbsa::composition()` and `add_component()`"""
        out = msg(model, name)
        st = object_state(model, name)
        if ":" not in spec or "{" not in spec:
            out.error(f"composition '{spec}' is not formatted correctly (expected 'enduse:{{component:factor;...}}')")
            return False
        enduse, rest = spec.split(":", 1)
        rest = rest.strip()
        if not rest.startswith("{"):
            out.error(f"composition '{spec}' is not formatted correctly (expected 'enduse:{{component:factor;...}}')")
            return False
        composition = rest[1:].split("}")[0]
        data = st.get("data")
        if data is None or enduse not in data:
            out.warning(f"unable to add composition '{composition}' -- enduse '{enduse}' not found")
            return False
        component = Component(enduse)
        for item in composition.split(";"):
            if not item:
                continue
            term, _, value = item.partition(":")
            try:
                number = float(value.split()[0])
            except (ValueError, IndexError):
                out.error(f"unable to parse term '{item}' of enduse '{enduse}' ")
                return False
            if not component.set(term, number):
                out.error(f"term '{term}' is not recognized")
                out.error(f"unable to set term '{item}' of enduse '{enduse}' ")
                return False
        st["components"].insert(0, component)
        return True

    @classmethod
    def presync(cls, model:Any, name:str, t:int) -> int: # pylint: disable=unused-argument
        """`rbsa::presync()`: clear the parent's loads"""
        st = object_state(model, name)
        for prop_ in ("power_A", "power_B", "power_C", "current_A", "current_B", "current_C", "shunt_A", "shunt_B", "shunt_C"):
            if st["links"].get(prop_):
                set_complex(model, st["parent"], prop_, 0j)
        return TS_NEVER

    @classmethod
    def sync(cls, model:Any, name:str, t:int) -> int:
        """`rbsa::sync()`"""
        try:
            return cls.sync_object(model, name, t)
        except Exception as err: # pylint: disable=broad-exception-caught
            sync_failed(model, name, err)
            return TS_INVALID

    @classmethod
    def sync_object(cls, model:Any, name:str, t:int) -> int: # pylint: disable=too-many-locals
        """`rbsa::sync()`"""
        st = object_state(model, name)
        links, parent = st["links"], st["parent"]
        def variable(owner:str|None, key:str) -> float|None:
            return get_double(model, owner, links[key]) if links.get(key) and owner else None
        temperature = variable(st["weather"], "temperature")
        solar = variable(st["weather"], "solar")
        price = variable(st["tariff"], "price")
        floor_area = get_double(model, name, "floor_area")
        index = get_index(localtime(model, t))
        p = i = z = 0j
        for values in st["data"].values():
            load = values[index]*floor_area/3.0
            for c in st["components"]:
                scalar = load * c.fraction / 3.0
                scalar += c.cooling.apply(temperature)
                scalar += c.heating.apply(temperature)
                scalar += c.solar.apply(solar)
                scalar += c.price.apply(price)
                scalar += c.occupancy.apply(None)
                p += complex(c.Pr, c.Pi) * scalar
                i += complex(c.Ir, c.Ii) * scalar
                z += complex(c.Zr, c.Zi) * scalar
        s = cdiv(1, z)
        for part, value in (("power", p), ("current", i), ("shunt", s)):
            for phase in "ABC":
                prop_ = f"{part}_{phase}"
                if links.get(prop_):
                    set_complex(model, parent, prop_, get_complex(model, parent, prop_) + value)
        vnom = get_double(model, parent, "nominal_voltage") if links.get("nominal_voltage") else float(_global(model, "default_nominal_voltage"))
        total = []
        for phase in "ABC":
            v = get_complex(model, parent, f"voltage_{phase}") if links.get(f"voltage_{phase}") else _complex_global(model, f"default_nominal_voltage_{phase}")
            total.append((v/vnom*s + i)*v/vnom + p)
        for phase, value in zip("ABC", total):
            set_complex(model, name, f"total_power_{phase}", value)
        set_double(model, name, "total_real_power", sum(x.real for x in total))
        set_double(model, name, "total_reactive_power", sum(x.imag for x in total))
        return (t//3600 + 1)*3600

__all__ = ["Rbsa", "GLOBALS"]
