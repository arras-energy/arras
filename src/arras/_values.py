# pylint: disable=line-too-long
"""@private Property values read and written as numbers, shared by the
module packages

Values of object properties read as numbers in their own units
(`get_double()`, `get_complex()`, `get_int()`, `get_text()`) and written
as text that reads back exactly (`set_double()`, `set_complex()`,
`set_int()`, `set_text()`), the conversions of property text
(`text_to_double()`, `text_to_complex()`, `fmt()`, `fmt_complex()`,
`notation()`), and C arithmetic on doubles (`fdiv()`, `csqrt()`)
(decision 1.18).

`powerflow` (`arras-powerflow`) uses them, `commercial`
(`arras-commercial`), `generators` (`arras-generators`), and `residential`
(`arras-residential`) import them into `commercial._common`,
`generators._common`, and `residential._common`, and
`pypower` (`arras-pypower`) imports them into `pypower._common`. They were
in `pypower._common` until `pypower` moved to its own distribution (#95),
and moved unchanged, so that those packages do not depend on another
distribution. The module stays private (not in the documentation), as
`arras._core` (1.16): its names and signatures are not promised to users,
only to the module packages.
"""

import re
import math
import functools
import cmath
from typing import Any

#
# C arithmetic
#
def fdiv(a:float, b:float) -> float:
    """C division of doubles: an infinity or `nan` when `b` is 0"""
    if b == 0:
        if a == 0 or math.isnan(a):
            return math.nan
        return math.copysign(math.inf, a) * math.copysign(1.0, b)
    return a / b

def csqrt(a:float) -> float:
    """C `sqrt()`: `nan` for a negative value"""
    return math.sqrt(a) if a >= 0 else math.nan

#
# Values
#
_LG = r"[-+]?(?:(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?|inf(?:inity)?|nan)"
_DOUBLE = re.compile(rf"\s*({_LG})\s*(\S*)", re.IGNORECASE)
_COMPLEX = re.compile(rf"\s*\(?\s*({_LG})(?:\s*({_LG})\s*([ijdr]))?\s*\)?\s*(\S*)", re.IGNORECASE)

def _units() -> Any:
    from arras.oclass import Class # pylint: disable=import-outside-toplevel
    return Class.get_units()

_UNITS: dict[tuple[int,str],tuple[Any,str|None]] = {}

def _unit_of(model:Any, name:str, prop:str) -> str|None:
    """Unit of an object's property (cached by class)"""
    oclass = model.objects[name].oclass
    key = (id(oclass), prop)
    cached = _UNITS.get(key)
    if cached is None or cached[0] is not oclass:
        spec = oclass.find_property(prop)
        cached = (oclass, spec.unit if spec is not None else None)
        _UNITS[key] = cached
    return cached[1]

def text_to_double(text:Any, unit:str|None=None) -> float:
    """A double from property text (a number, optionally with a unit that
    is converted to `unit`)"""
    if text in (None, ""):
        return 0.0
    return _text_to_double(str(text), unit)

@functools.lru_cache(maxsize=65536)
def _text_to_double(text:str, unit:str|None) -> float:
    match = _DOUBLE.match(text)
    if match is None:
        return 0.0
    value = float(match.group(1))
    if match.group(2) and unit and match.group(2) != unit:
        value = _units().convert(value, match.group(2), unit)
    return value

def text_to_complex(text:Any, unit:str|None=None) -> complex:
    """A complex number from property text (`a+bj`, `a+bd`, `a+br`, `a`,
    Python's `(a+bj)`, optionally with a unit converted to `unit`)"""
    if text in (None, ""):
        return complex(0, 0)
    match = _COMPLEX.match(str(text))
    if match is None:
        return complex(0, 0)
    real = float(match.group(1))
    if match.group(2) is None:
        value = complex(real, 0)
    elif match.group(3).lower() == "d":
        value = cmath.rect(real, float(match.group(2))*math.pi/180)
    elif match.group(3).lower() == "r":
        value = cmath.rect(real, float(match.group(2)))
    else:
        value = complex(real, float(match.group(2)))
    unit_text = match.group(4)
    if unit_text and unit and unit_text != unit:
        units = _units()
        scale = units.convert(1.0, unit_text, unit) - units.convert(0.0, unit_text, unit)
        value *= scale
    return value

def get_double(model:Any, name:str, prop:str) -> float:
    """Value of a `double` property in its own unit"""
    return text_to_double(model.get_property(name, prop), _unit_of(model, name, prop))

def get_complex(model:Any, name:str, prop:str) -> complex:
    """Value of a `complex` property in its own unit"""
    return text_to_complex(model.get_property(name, prop), _unit_of(model, name, prop))

def get_int(model:Any, name:str, prop:str) -> int: # pylint: disable=too-many-return-statements
    """Value of an integer, `bool`, `enumeration`, or `set` property"""
    text = model.get_property(name, prop)
    if text in (None, ""):
        return 0
    text = str(text).strip()
    try:
        return int(text, 0)
    except ValueError:
        pass
    spec = model.objects[name].oclass.find_property(prop)
    if spec is not None and spec.ptype == "bool":
        return 1 if text.upper() == "TRUE" else 0
    keywords = spec.keywords if spec is not None else {}
    if text in keywords:
        return keywords[text]
    if spec is not None and spec.ptype == "set":
        return sum(keywords.get(x.strip(), 0) for x in text.split("|"))
    try:
        return int(float(text))
    except ValueError:
        return 0

def get_text(model:Any, name:str, prop:str) -> str:
    """Value of a property as text (strings without quotes)"""
    text = model.get_property(name, prop)
    if text is None:
        return ""
    text = str(text)
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1]
    return text

def fmt(value:float) -> str:
    """Text of a float with 17 significant digits (exact for doubles)"""
    value = float(value)
    if math.isnan(value):
        return "nan"
    if math.isinf(value):
        return "inf" if value > 0 else "-inf"
    return repr(value + 0.0)

def fmt_complex(value:complex, form:str="j") -> str:
    """Text of a complex value in a notation: `i` or `j` (rectangular), `d`
    (polar, degrees), `r` (polar, radians)"""
    if form in "dr":
        mag, arg = abs(value), cmath.phase(value)
        real, imag = fmt(mag), fmt(math.degrees(arg) if form == "d" else arg)
    else:
        real, imag = fmt(value.real), fmt(value.imag)
    return f"{real}{imag if imag.startswith('-') else '+' + imag}{form}"

_NOTATION = re.compile(rf"\s*\(?\s*{_LG}\s*{_LG}\s*([ijdr])", re.IGNORECASE)

def notation(model:Any, name:str, prop:str) -> str:
    """Notation of a complex property's value (gridlabd keeps one per
    value): the letter of its text, else `i` (the notation of a value that
    was never given one, which gridlabd prints as `i`)"""
    match = _NOTATION.match(str(model.get_property(name, prop) or ""))
    return match.group(1).lower() if match else "i"

def set_double(model:Any, name:str, prop:str, value:float) -> None:
    """Set a `double` property (in its own unit)"""
    model.objects[name][prop] = fmt(value)

def set_complex(model:Any, name:str, prop:str, value:complex, notation_:str="j") -> None:
    """Set a `complex` property (in its own unit); the notation defaults to
    gridlabd's `CNOTATION_DEFAULT` (`j`), the notation of a new `complex`;
    gridlabd's arithmetic keeps the notation of the left operand, and
    `SetPolar()` gives `d`"""
    model.objects[name][prop] = fmt_complex(complex(value), notation_)

def set_int(model:Any, name:str, prop:str, value:int) -> None:
    """Set an integer or `enumeration` property; an enumeration value is
    written as the first keyword gridlabd finds for it"""
    spec = model.objects[name].oclass.find_property(prop)
    if spec is not None and spec.ptype == "enumeration":
        for key, item in spec.keywords.items():
            if item == value:
                model.objects[name][prop] = key
                return
    if spec is not None and spec.ptype == "bool":
        model.objects[name][prop] = "TRUE" if value else "FALSE"
        return
    model.objects[name][prop] = str(int(value))

def set_text(model:Any, name:str, prop:str, value:str) -> None:
    """Set a text property"""
    model.objects[name][prop] = value
