# pylint: disable=line-too-long
"""@private Helpers shared by the commercial classes

Constants, runner access and messages (gridlabd `gl_error()`,
`gld_object::error()`, the catchall messages), the state that each object
keeps between handler calls in C++ members that are not published, and
local time. Property values are read and written with the helpers of
`pypower._common`, which are not specific to the `pypower` module.
"""

import re
import math
import weakref
from typing import Any

from arras.exceptions import ArrasException
from arras import exitcodes

# pylint: disable=unused-import
from pypower._common import (get_double, get_complex, get_int, get_text, set_double,
    set_complex, set_int, set_text, fmt, fmt_complex, text_to_complex, text_to_double)

MODULE = "commercial"
"""Module name"""

TS_NEVER = (1 << 63) - 1
"""Timestamp that means no event"""

TS_INVALID = -1
"""Timestamp that reports a failure"""

NAN = float("nan")
"""gridlabd `NaN`"""

#
# Technology readiness levels (gridlabd class.h)
#
TRL_INTEGRATED = 5
TRL_DEMONSTRATED = 6
TRL_PROVEN = 9

#
# Message flags
#
OF_QUIET = 0x00010000
OF_WARNING = 0x00020000
OF_DEBUG = 0x00040000
OF_VERBOSE = 0x00080000

MESSAGE_FLAGS = {"QUIET": OF_QUIET, "WARNING": OF_WARNING, "DEBUG": OF_DEBUG, "VERBOSE": OF_VERBOSE}
"""Keywords of the `commercial::message_flags` global (gridlabd `INIT_MMF()`)"""

OBJECT_FLAGS = {"NONE": 0, "HASPLC": 0x1, "LOCKED": 0x2, "RERANKED": 0x4000, "RECALC": 0x8,
    "DELTAMODE": 0x40, **MESSAGE_FLAGS}
"""Keywords of the object `flags` header (gridlabd `oflags[]`)"""

class CommercialError(ArrasException):
    """Commercial module error"""

class Throw(Exception):
    """A C++ `throw "message"` (or `gld_object::exception()`), caught by
    the handler as gridlabd's catchall macros catch it"""

#
# Runner and messages
#
def runner() -> Any:
    """Runner of the calling thread

    Exceptions
    ----------
    - `CommercialError`: no simulation is running in the calling thread
    """
    from arras.runner import Runner # pylint: disable=import-outside-toplevel
    current = Runner.current()
    if current is None:
        raise CommercialError("commercial handlers run only during an arras.runner.Runner simulation")
    return current

def gl_error(message:str) -> None:
    """`gl_error()`: an error line; the run goes on but ends with exit code
    `RUNERR`, as gridlabd's `output_error()` sets it"""
    current = runner()
    current.error(message)
    current.setexitcode(exitcodes.RUNERR)

def gl_warning(message:str) -> None:
    """`gl_warning()`: a warning line"""
    runner().warning(message)

def gl_verbose(message:str) -> None:
    """`gl_verbose()`: a verbose line"""
    runner().verbose(message)

def _parse_flags(text:Any, keywords:dict[str,int]) -> int:
    if text in (None, ""):
        return 0
    if isinstance(text, (set, frozenset)):
        return sum(keywords.get(x, 0) for x in text)
    text = str(text).strip()
    if re.fullmatch(r"0[xX][0-9a-fA-F]+|\d+", text):
        return int(text, 0)
    bits = 0
    for key in text.split("|"):
        bits |= keywords.get(key.strip(), 0)
    return bits

def object_flags(model:Any, name:str) -> int:
    """Flag bits of an object: its `flags` header ORed with the
    `commercial::message_flags` global"""
    flags = _parse_flags(model.objects[name].get("flags"), OBJECT_FLAGS)
    if model.globals.isdefined(f"{MODULE}::message_flags"):
        flags |= _parse_flags(model.globals.get(f"{MODULE}::message_flags"), MESSAGE_FLAGS)
    return flags

class Messages:
    """`gld_object` messages of one object: `error()`, `warning()`,
    `verbose()`, `debug()` write `NAME: message` as gridlabd does,
    following the object's flags; `exception()` raises `Throw` with that
    text"""

    def __init__(self, model:Any, name:str):
        self.model = model
        self.name = name

    def error(self, message:str) -> None:
        """`gld_object::error()`: unless the object is `QUIET`"""
        if not object_flags(self.model, self.name) & OF_QUIET:
            gl_error(f"{self.name}: {message}")

    def warning(self, message:str) -> None:
        """`gld_object::warning()`: unless the object has the `WARNING`
        flag"""
        if not object_flags(self.model, self.name) & OF_WARNING:
            gl_warning(f"{self.name}: {message}")

    def verbose(self, message:str) -> None:
        """`gld_object::verbose()`: only for `VERBOSE` objects"""
        if object_flags(self.model, self.name) & OF_VERBOSE:
            gl_verbose(f"{self.name}: {message}")

    def debug(self, message:str) -> None:
        """`gld_object::debug()`: only for `DEBUG` objects"""
        if object_flags(self.model, self.name) & OF_DEBUG:
            runner()._debug(f"{self.name}: {message}") # pylint: disable=protected-access

    def exception(self, message:str) -> None:
        """`gld_object::exception()`: throw `NAME: message`"""
        raise Throw(f"{self.name}: {message}")

def msg(model:Any, name:str) -> Messages:
    """Messages of an object"""
    return Messages(model, name)

def label(model:Any, name:str) -> tuple[int,str]:
    """Object id and the name the catchall macros write (`unnamed` for an
    object without a name)"""
    obj = model.objects[name]
    return obj.id, ("unnamed" if name == f"{obj.oclass.name}:{obj.id}" else name)

def catchall(model:Any, name:str, kind:str, err:Exception) -> None:
    """gridlabd's `INIT_CATCHALL()`, `SYNC_CATCHALL()`, and `T_CATCHALL()`
    message for a thrown exception: `KIND_CLASS(obj=ID;NAME): message`"""
    oid, text = label(model, name)
    gl_error(f"{kind}_{model.objects[name].oclass.name}(obj={oid};{text}): {err}")

#
# Object state
#
_STATE: "weakref.WeakKeyDictionary[Any,dict[str,dict[str,Any]]]" = weakref.WeakKeyDictionary()

def object_state(model:Any, name:str) -> dict[str,Any]:
    """State of an object (a `dict` of its C++ members that are not
    published), created on first use and dropped with the model"""
    objects = _STATE.get(model)
    if objects is None:
        objects = {}
        _STATE[model] = objects
    if name not in objects:
        objects[name] = {}
    return objects[name]

def reset_state(model:Any, name:str) -> dict[str,Any]:
    """A new, empty state for an object (at its initialization)"""
    objects = _STATE.get(model)
    if objects is None:
        objects = {}
        _STATE[model] = objects
    objects[name] = {}
    return objects[name]

#
# Classes and objects
#
def ref(model:Any, name:str, prop:str) -> str|None:
    """Name of the object an `object` property (or the `parent` header)
    refers to, or `None`"""
    value = model.objects[name].get(prop) if prop == "parent" else model.get_property(name, prop)
    if value in (None, "", "NULL"):
        return None
    value = str(value).strip().strip('"')
    return value if value in model.objects else None

def isa(model:Any, name:str|None, cname:str) -> bool:
    """`True` when the object's class is `cname` or inherits from it, in
    any module (gridlabd `gl_object_isa(obj, cname)`)"""
    if name is None or name not in model.objects:
        return False
    oclass = model.objects[name].oclass
    while oclass is not None:
        if oclass.name == cname:
            return True
        oclass = getattr(oclass, "parent", None)
    if model.objects[name].oclass.module == "powerflow":
        try:
            from powerflow._common import isa as pf_isa # pylint: disable=import-outside-toplevel
            return pf_isa(model, name, cname)
        except ImportError: # pragma: no cover
            return False
    return False

def g(model:Any, name:str) -> Any:
    """Value of global `commercial::NAME`: numbers for `double` and
    `bool`, text for the others"""
    gname = f"{MODULE}::{name}"
    if model.globals.find(gname) is None:
        return None
    return model.globals.getvalue(gname)

def g_double(model:Any, name:str) -> float:
    """Value of a `double` global `commercial::NAME`"""
    value = g(model, name)
    try:
        return float(value)
    except (TypeError, ValueError):
        return text_to_double(value)

def g_complex(model:Any, name:str) -> complex:
    """Value of a `complex` global `commercial::NAME`"""
    value = g(model, name)
    if isinstance(value, complex):
        return value
    return text_to_complex(value)

#
# Local time
#
def localtime(model:Any, t:int) -> Any:
    """Local date and time (`datetime`) of a timestamp, in the model's time
    zone"""
    from tape._common import localtime as _localtime # pylint: disable=import-outside-toplevel
    return _localtime(model, t)

def weekday(when:Any) -> int:
    """gridlabd's day of the week (Sunday 0 ... Saturday 6)"""
    return (when.weekday() + 1) % 7

def isfinite(x:float) -> bool:
    """C `isfinite()`"""
    return math.isfinite(x)
