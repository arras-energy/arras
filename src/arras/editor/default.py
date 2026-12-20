# pylint: disable=line-too-long
"""Default module editor

The page uses this editor for every installed module whose distribution
provides no editor of its own (`arras.editor.DefaultEditor`, decision
16.37, `UIDESIGN.md` item 19). It is a module editor like the others
(decision 16.6): a separate process that serves one model file on the host
and port it is given, requires its token, writes only to its file, and runs
in a frame of the Arras Energy page with the page protocol (16.16).

Syntax
------

    python -m arras.editor.default MODULE FILE --host HOST --port PORT --token=TOKEN

Description
-----------

Given a module and a `.glm` or `.json` model file, the editor is expected
to satisfy:

  1. The model is read with `arras.model.Model` with `strict` off, so a
     file holding values that the editor saved although they were invalid
     can be read again; the module is loaded when the model does not load
     it. A missing file starts an empty model.

  2. The page exports one tab for each class that the module publishes,
     in the order the module registered them (`ui`). Each tab lists the
     objects of that class (not of the classes derived from it). A module
     with more than five classes gets one tab, named for the class shown,
     and a *Class* dropdown at the start of the top row chooses the class.

  3. The properties offered are the header properties (`HEADER`, without
     `id` and `class`) and the class properties whose access lets them be
     read (`PUBLIC`, `REFERENCE`, `PROTECTED`), the class's own and its
     parents'. A property is editable when its access is `PUBLIC` or
     `REFERENCE`, and an *input* when it is editable and not flagged
     `OUTPUT`. By default a tab shows `name` and the input properties.

  4. Accepting a row (`Session.update()`) validates every value of the row
     and stores every value, valid or not, except a name that cannot be
     used (empty, not valid, or taken), which leaves the object's name
     unchanged. Each value gets a status:

     | Status | When |
     | ------ | ---- |
     | `invalid` (light red) | `Model.validate()` refuses it, an `object` or `parent` value names no object of the model or makes a parent loop, a `REQUIRED` property is empty, or a name cannot be used |
     | `unverifiable` (light yellow) | it is accepted but its meaning is known only when the model runs: a value of a type `arras.model` does not check (`UNCHECKED`), a `double` or `complex` that is an expression (a schedule or `object.property` transform, a filter, a random distribution), or an `enumeration` or `set` given as a number |

     An empty value removes the value, so the class default applies.
     *Check* (`Session.check()`) gives the same statuses for every set
     value of the objects chosen and lists the problems on the *Issues* page.

  5. Edits change the model in the editor's process only; the model is
     written to its file when the Arras Energy page saves (the protocol's
     `save`), with `Model.write()`, which writes `arras.model`'s GLM or
     JSON (decision 16.13: comments, macros, and `#include` structure are
     not kept, so the first save of a file that has any asks first).
     *Undo* and *Redo* go back and forth over the last `UNDO_DEPTH`
     changes.

  6. *Import* reads CSV (a header row of property names, with a `name`
     column) or JSON (a list of objects, an object keyed on name, or
     gridlabd JSON, of which the objects of the class are read). A row
     whose name is an object of the class changes it; a new name adds an
     object; a name of an object of another class is refused. Values are
     stored as accepting a row stores them. *Export* writes CSV with the
     `name` column and the properties shown, holding the values set (an
     empty cell keeps the class default).

What is not promised
--------------------

  - The editor edits the objects of its module's classes only. The
    objects of other modules are kept as `arras.model` reads and writes
    them.

  - Invalid values are written to the file as they were typed. `arras`
    may refuse to run the model until they are corrected.

  - A value is checked against the model as it is in the editor; an
    `object.property` transform is not checked against the object's class.

  - One page per editor process: two pages editing the same file do not
    see each other's changes.

  - Only `.glm` and `.json` models are edited. For an active model of
    another format the Arras Energy page offers to convert it to
    `models/STEM.glm` (`POST /api/projects/<name>/models/convert`).

HTTP routes
-----------

Every `/api/` request needs the header `X-Arras-Token` with the token; the
page (`GET /`) needs the `token` query parameter. JSON in, JSON out.

| Route | Does |
| ----- | ---- |
| `GET /api/meta` | module, file, classes with their properties (`Session.classes()`) |
| `GET /api/objects?class=C` | the objects of class `C` with their values and statuses |
| `GET /api/state` | `name`, `path`, `dirty`, `can_undo`, `can_redo` |
| `POST /api/update` | `{class, name, values}`: accept a row |
| `POST /api/new` | `{class}`: add an object |
| `POST /api/delete` | `{names}`: delete objects (references to them are removed) |
| `POST /api/check` | `{class?, names?}`: check objects (all when none) |
| `POST /api/import` | `{class, format, text}`: import objects |
| `POST /api/export` | `{class, names?, properties}`: CSV text |
| `POST /api/undo`, `/api/redo` | undo or redo the last change |
| `POST /api/save` | `{force?}`: write the model to its file |

Examples
--------

    >>> import os, tempfile
    >>> from arras.oclass import Class
    >>> from arras.model import Model
    >>> from arras.editor.default import Session
    >>> Class.reset(); Model.module_installer = None
    >>> demo = Class("meter", module="demo")
    >>> _ = demo.publish("voltage[V]", "double")
    >>> _ = demo.publish("phases", "set", keywords={"A": 1, "B": 2, "C": 4})
    >>> s = Session(os.path.join(tempfile.mkdtemp(), "m.glm"), "demo")
    >>> [c["name"] for c in s.classes()]
    ['meter']
    >>> name = s.new("meter")
    >>> s.update("meter", name, {"voltage": "abc", "phases": "A|B"})["status"]
    {'voltage': {'level': 'invalid', 'message': "meter.voltage: 'abc' is not a valid double"}}
    >>> s.objects("meter")[0]["values"]["voltage"]
    'abc'
    >>> s.update("meter", name, {"voltage": "schedule1*2"})["status"]["voltage"]["level"]
    'invalid'
    >>> s.update("meter", name, {"voltage": "random.normal(120,1)"})["status"]["voltage"]["level"]
    'unverifiable'
"""

import os
import io
import re
import csv
import sys
import json
import copy
import hmac
import logging
import argparse
import threading
from typing import Any

_logger = logging.getLogger(__file__)

STATIC = os.path.join(os.path.dirname(__file__), "static")
"""Folder of the page files (`default.html`, `default.js`, `default.css`)"""

UNDO_DEPTH = 100
"""Number of changes that *Undo* can take back"""

UNCHECKED = ("loadshape", "enduse", "randomvar", "method", "delegated", "python", "double_array", "complex_array")
"""Property types whose values `arras.model` stores without checking them"""

HIDDEN_HEADER = ("id", "class")
"""Header properties not offered (read-only, shown by the tab and the row)"""

READABLE = ("PUBLIC", "REFERENCE", "PROTECTED")
"""Property access codes whose properties are shown"""

EDITABLE = ("PUBLIC", "REFERENCE")
"""Property access codes whose properties can be changed"""

MAX_IMPORT = 64 * 1024 * 1024
"""Largest request accepted (bytes), for imports"""

_PLAIN_NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?(?:\s*\S+)?$|[-+]?(?:nan|inf(?:inity)?)$", re.IGNORECASE)
_PLAIN_COMPLEX = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+|nan|inf(?:inity)?)(?:[eE][-+]?\d+)?(?:\s*[-+]\s*(?:\d+\.?\d*|\.\d+|nan|inf(?:inity)?)(?:[eE][-+]?\d+)?\s*[ijdr])?(?:\s+\S+)?$", re.IGNORECASE)
_INTEGER = re.compile(r"[-+]?(?:0[xX][0-9a-fA-F]+|\d+)$")

class Session: # pylint: disable=too-many-instance-attributes,too-many-public-methods
    """The model that the default editor edits, for one module

    Arguments
    ---------
    - `path`: `.glm` or `.json` model file (need not exist)
    - `module`: module whose classes are edited

    Exceptions
    ----------
    - `arras.model.ModelError`: the model or the module cannot be read
    """

    def __init__(self, path:str, module:str):
        # pylint: disable=import-outside-toplevel
        from arras.model import Model
        from arras.oclass import Class
        self.path = os.path.abspath(path)
        """Model file"""
        self.module = module
        """Module whose classes are edited"""
        self.model = Model(self.path, strict=False) if os.path.exists(self.path) else Model(strict=False)
        """The model (`arras.model.Model`)"""
        if module not in self.model.modules:
            self.model.load_module(module)
        self._classes = [c for c in Class.registry if c.module == module]
        for oclass in self._classes:
            self.model.use_class(oclass)
        self.status: dict[str, dict[str, dict[str, str]]] = {}
        """Statuses of values by object name and property: `{level, message}`"""
        self.dirty = False
        """Whether the model has changes that are not saved"""
        self._undo: list[tuple] = []
        self._redo: list[tuple] = []
        self.confirmed = False
        """Whether the user agreed to rewrite the file (comments and macros are lost)"""
        self.lock = threading.Lock()
        """Lock that the HTTP routes hold while they use the session"""

    #
    # Classes and properties
    #
    def _oclass(self, name:str):
        for oclass in self._classes:
            if oclass.name == name:
                return oclass
        raise ValueError(f"'{name}' is not a class of module '{self.module}'")

    @staticmethod
    def _props(oclass) -> list:
        seen, result = set(), []
        for prop in oclass.properties(inherit=True):
            if prop.name not in seen and prop.access in READABLE:
                seen.add(prop.name)
                result.append(prop)
        return result

    def classes(self) -> list[dict[str, Any]]:
        """The module's classes: `name`, `parent`, `count` (objects),
        `header` and `properties`, each a list of `{name, type, unit,
        keywords, editable, input, required, description, default}`; class
        properties are sorted by name"""
        # pylint: disable=import-outside-toplevel
        from arras.model import HEADER
        from arras.oclass import PROPERTY_TYPES
        header = [{"name": key, "type": ptype, "unit": None, "keywords": [], "editable": True,
            "input": key == "name", "required": False, "description": "", "default": None}
            for key, ptype in sorted(HEADER.items(), key=lambda x: x[0] != "name") if key not in HIDDEN_HEADER]
        result = []
        for oclass in self._classes:
            props = [{"name": p.name, "type": p.ptype, "unit": p.unit, "keywords": list(p.keywords),
                "editable": p.access in EDITABLE, "input": p.access in EDITABLE and not p.has_flag("OUTPUT"),
                "required": p.has_flag("REQUIRED"), "description": p.description or "",
                "default": _default_text(p, PROPERTY_TYPES)}
                for p in self._props(oclass)]
            props.sort(key=lambda x: x["name"].lower())
            result.append({"name": oclass.name, "parent": oclass.parent.name if oclass.parent else None,
                "count": sum(1 for o in self.model.objects.values() if o.oclass is oclass),
                "header": header, "properties": props})
        return result

    def _ptype(self, obj, key:str) -> str|None:
        return self.model.property_type(obj.oclass, key)

    #
    # Objects
    #
    def objects(self, cname:str) -> list[dict[str, Any]]:
        """The objects of class `cname`: `name`, `id`, `values` (the values
        set, by property), and `status` (by property)"""
        oclass = self._oclass(cname)
        return [{"name": name, "id": obj.id, "values": {k: v for k, v in obj.items() if k not in HIDDEN_HEADER},
                "status": self.status.get(name, {})}
            for name, obj in self.model.objects.items() if obj.oclass is oclass]

    def names(self) -> list[str]:
        """Names of every object of the model (for `object` properties)"""
        return list(self.model.objects)

    def _object(self, cname:str, name:str):
        oclass = self._oclass(cname)
        obj = self.model.objects.get(name)
        if obj is None or obj.oclass is not oclass:
            raise ValueError(f"no object '{name}' of class '{cname}'")
        return obj

    def verify(self, obj, key:str, value:str|None) -> tuple[str|None, dict[str, str]|None]:
        """Check one value of an object

        Returns
        -------
        - `tuple`: the text to store (`None` removes the value) and the
          status (`None` when the value is valid)
        """
        # pylint: disable=import-outside-toplevel,too-many-return-statements
        from arras.model import ModelError, DOUBLE_TYPES
        label = f"{obj.oclass.name}.{key}"
        text = None if value is None else str(value).strip()
        prop = None if key in self._header() else obj.oclass.find_property(key)
        if not text:
            if prop is not None and prop.has_flag("REQUIRED"):
                return None, {"level": "invalid", "message": f"{label}: required property is not set"}
            return None, None
        ptype = self._ptype(obj, key)
        if ptype is None:
            return text, {"level": "invalid", "message": f"class '{obj.oclass.name}' has no property '{key}'"}
        strict = self.model.strict
        self.model.strict = True
        try:
            _, stored = self.model.validate(obj, key, text)
        except ModelError as err:
            return text, {"level": "invalid", "message": str(err)}
        finally:
            self.model.strict = strict
        if ptype == "object":
            if stored not in self.model.objects:
                return stored, {"level": "invalid", "message": f"{label}: object '{stored}' is not found"}
            if key == "parent" and self._loop(obj, stored):
                return stored, {"level": "invalid", "message": f"{label}: '{stored}' makes a parent loop"}
        if ptype in UNCHECKED:
            return stored, {"level": "unverifiable", "message": f"{label}: {ptype} values are not checked until the model runs"}
        if ptype in DOUBLE_TYPES and not _PLAIN_NUMBER.match(stored) and key not in ("latitude", "longitude"):
            return stored, {"level": "unverifiable", "message": f"{label}: '{stored}' is computed when the model runs"}
        if ptype == "complex" and not _PLAIN_COMPLEX.match(stored):
            return stored, {"level": "unverifiable", "message": f"{label}: '{stored}' is computed when the model runs"}
        if ptype in ("enumeration", "set") and _INTEGER.match(stored) and prop is not None and prop.keywords:
            return stored, {"level": "unverifiable", "message": f"{label}: {stored} is a number, not a keyword"}
        return stored, None

    @staticmethod
    def _header() -> dict:
        from arras.model import HEADER # pylint: disable=import-outside-toplevel
        return HEADER

    def _loop(self, obj, parent:str) -> bool:
        me = next((n for n, o in self.model.objects.items() if o is obj), None)
        seen = {me}
        while parent:
            if parent in seen:
                return True
            seen.add(parent)
            other = self.model.objects.get(parent)
            parent = other.get("parent") if other is not None else None
        return False

    def _set(self, name:str, obj, values:dict[str, Any]) -> tuple[str, dict]:
        """Store `values` in `obj` (named `name`); returns the name (changed
        when `name` is renamed) and the statuses of the values"""
        # pylint: disable=import-outside-toplevel
        from arras.model import ModelError
        found = {}
        values = dict(values)
        if "name" in values:
            new = str(values.pop("name") or "").strip()
            if new != name:
                try:
                    self.model.rename(name, new)
                    self.status[new] = self.status.pop(name, {})
                    name = new
                    self.status[name].pop("name", None)
                except ModelError as err:
                    found["name"] = {"level": "invalid", "message": f"{err} (the name is unchanged)"}
        for key, value in values.items():
            if key in HIDDEN_HEADER:
                continue
            stored, status = self.verify(obj, key, value)
            if stored is None:
                obj.pop(key, None)
            else:
                obj[key] = stored
            if status:
                found[key] = status
        current = self.status.setdefault(name, {})
        for key in list(values) + (["name"] if "name" in found else []):
            current.pop(key, None)
        current.update(found)
        if not current:
            self.status.pop(name, None)
        return name, found

    def update(self, cname:str, name:str, values:dict[str, Any]) -> dict[str, Any]:
        """Accept the edits of one row: check and store every value

        Arguments
        ---------
        - `cname`: class name
        - `name`: object name before the edits
        - `values`: new values by property (`name` renames; empty or `None`
          removes a value)

        Returns
        -------
        - `dict`: `name` (the object's name now), `values` (set), and
          `status` (the statuses found, by property)
        """
        obj = self._object(cname, name)
        self._remember()
        name, found = self._set(name, obj, values)
        return {"name": name, "values": {k: v for k, v in obj.items() if k not in HIDDEN_HEADER}, "status": found}

    def new(self, cname:str, values:dict[str, Any]|None=None) -> str:
        """Add an object of class `cname` named `CLASS_N` (the first free
        `N`), or `values["name"]`; returns its name"""
        oclass = self._oclass(cname)
        values = dict(values or {})
        name = str(values.pop("name", "") or "").strip()
        if not name:
            n = sum(1 for o in self.model.objects.values() if o.oclass is oclass) + 1
            while f"{cname}_{n}" in self.model.objects:
                n += 1
            name = f"{cname}_{n}"
        self._remember()
        self.model.add_object(oclass, name)
        if values:
            self._set(name, self.model.objects[name], values)
        return name

    def delete(self, names:list[str]) -> list[str]:
        """Delete objects; references to them are removed (`orphan`)"""
        self._remember()
        done = self.model.delete_objects(list(names), children="orphan")
        for name in done:
            self.status.pop(name, None)
        return done

    def check(self, cname:str|None=None, names:list[str]|None=None) -> list[dict[str, Any]]:
        """Check the values set (and the required properties) of objects

        Arguments
        ---------
        - `cname`: class (default: every class of the module)
        - `names`: objects to check (default: every object of `cname`)

        Returns
        -------
        - `list[dict]`: the problems, as the *Issues* page lists them
          (`level` `error` for invalid and `warning` for unverifiable
          values; `goto` is `{class, name, property}`)
        """
        classes = [self._oclass(cname)] if cname else list(self._classes)
        for name, obj in list(self.model.objects.items()):
            if obj.oclass not in classes or (names is not None and name not in names):
                continue
            found = {}
            keys = [k for k in obj if k not in HIDDEN_HEADER]
            keys += [p.name for p in obj.oclass.properties(inherit=True) if p.has_flag("REQUIRED") and p.name not in obj]
            for key in keys:
                _, status = self.verify(obj, key, obj.get(key))
                if status:
                    found[key] = status
            if found:
                self.status[name] = found
            else:
                self.status.pop(name, None)
        return self.issues()

    def issues(self) -> list[dict[str, Any]]:
        """The statuses found so far, as the *Issues* page lists them"""
        result = []
        for name, found in self.status.items():
            obj = self.model.objects.get(name)
            if obj is None:
                continue
            for key, status in found.items():
                result.append({"level": "error" if status["level"] == "invalid" else "warning",
                    "where": f"{obj.oclass.name} {name}.{key}", "message": status["message"],
                    "goto": {"class": obj.oclass.name, "name": name, "property": key}})
        return result

    #
    # Import and export
    #
    def import_text(self, cname:str, fmt:str, text:str) -> dict[str, Any]: # pylint: disable=too-many-locals
        """Import objects of class `cname` from CSV or JSON text

        Returns
        -------
        - `dict`: `added` and `changed` (names), `refused` (messages), and
          `status` (statuses by object name)
        """
        oclass = self._oclass(cname)
        rows = _rows(fmt, text, cname)
        added, changed, refused, found = [], [], [], {}
        self._remember()
        for row in rows:
            name = str(row.pop("name", "") or "").strip()
            for key in ("id", "class"):
                row.pop(key, None)
            row = {k: v for k, v in row.items() if v is not None and str(v) != ""}
            obj = self.model.objects.get(name) if name else None
            if obj is not None and obj.oclass is not oclass:
                refused.append(f"'{name}' is an object of class '{obj.oclass.name}'")
                continue
            if obj is None:
                try:
                    name = self._add(oclass, name)
                except ValueError as err:
                    refused.append(str(err))
                    continue
                added.append(name)
            else:
                changed.append(name)
            _, status = self._set(name, self.model.objects[name], row)
            if status:
                found[name] = status
        if not added and not changed:
            self._undo.pop()
        return {"added": added, "changed": changed, "refused": refused, "status": found}

    def _add(self, oclass, name:str) -> str:
        from arras.model import ModelError # pylint: disable=import-outside-toplevel
        if not name:
            n = sum(1 for o in self.model.objects.values() if o.oclass is oclass) + 1
            while f"{oclass.name}_{n}" in self.model.objects:
                n += 1
            name = f"{oclass.name}_{n}"
        try:
            self.model.add_object(oclass, name)
        except ModelError as err:
            raise ValueError(str(err)) from err
        return name

    def export_csv(self, cname:str, properties:list[str], names:list[str]|None=None) -> str:
        """CSV of the objects of class `cname` (`names`, or all): a `name`
        column, then `properties`; cells hold the values set"""
        props = [p for p in properties if p != "name"]
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["name"] + props)
        for item in self.objects(cname):
            if names is None or item["name"] in names:
                writer.writerow([item["name"]] + [item["values"].get(p, "") for p in props])
        return out.getvalue()

    #
    # Undo, redo, save
    #
    def _snapshot(self) -> tuple:
        return ([(name, obj.oclass, dict(obj)) for name, obj in self.model.objects.items()], copy.deepcopy(self.status))

    def _restore(self, snap:tuple) -> None:
        from arras.model import Object # pylint: disable=import-outside-toplevel
        objects, status = snap
        counts = {}
        self.model.objects.clear()
        for name, oclass, values in objects:
            obj = Object(oclass, int(values["id"]))
            obj.update(values)
            self.model.objects[name] = obj
            counts[oclass] = counts.get(oclass, 0) + 1
        for oclass in self.model.classes.values():
            oclass.numobjs = counts.get(oclass, 0)
        self.status = status
        self.dirty = True

    def _remember(self) -> None:
        self._undo.append(self._snapshot())
        del self._undo[:-UNDO_DEPTH]
        self._redo.clear()
        self.dirty = True

    def undo(self) -> bool:
        """Take back the last change; `False` when there is none"""
        if not self._undo:
            return False
        self._redo.append(self._snapshot())
        self._restore(self._undo.pop())
        return True

    def redo(self) -> bool:
        """Make again the last change taken back; `False` when there is none"""
        if not self._redo:
            return False
        self._undo.append(self._snapshot())
        self._restore(self._redo.pop())
        return True

    def needs_confirm(self) -> str|None:
        """Why saving needs the user's agreement (the file has comments or
        macros that `Model.write()` drops), or `None`"""
        if self.confirmed or not os.path.exists(self.path) or not self.path.lower().endswith(".glm"):
            return None
        try:
            with open(self.path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            return None
        if re.search(r"^\s*#", text, re.MULTILINE):
            return "saving rewrites the file without its macros (#include, #define, #set, ...) and comments"
        if "//" in re.sub(r'"(?:\\.|[^"\\])*"', "", text):
            return "saving rewrites the file without its comments"
        return None

    def save(self) -> None:
        """Write the model to its file with `Model.write()`

        Exceptions
        ----------
        - `arras.model.ModelError`: the file cannot be written
        """
        self.model.write(self.path)
        self.dirty = False
        self.confirmed = True

    def state(self) -> dict[str, Any]:
        """`name`, `path`, `dirty`, `can_undo`, `can_redo` (the protocol's `state`)"""
        return {"name": os.path.basename(self.path), "path": self.path, "dirty": self.dirty,
            "can_undo": bool(self._undo), "can_redo": bool(self._redo)}

def _default_text(prop, types:dict) -> str|None:
    """The default of a property as the page shows it: an `enumeration`
    default is its keyword, and a `set` default its keywords"""
    value = prop.default if prop.default is not None else types[prop.ptype][1]
    if prop.ptype == "bool" and value is not None and _INTEGER.match(str(value)):
        return "TRUE" if int(str(value), 0) else "FALSE"
    if prop.ptype in ("enumeration", "set") and value is not None and _INTEGER.match(str(value)) and prop.keywords:
        number = int(str(value), 0)
        if prop.ptype == "enumeration":
            return next((k for k, v in prop.keywords.items() if v == number), value)
        return "|".join(k for k, v in prop.keywords.items() if v and number & v == v) if number else ""
    return value

def _rows(fmt:str, text:str, cname:str) -> list[dict[str, Any]]:
    """Rows of an import: CSV with a header row, or JSON"""
    fmt = (fmt or "").lower().lstrip(".")
    if fmt == "csv":
        reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
        if not reader.fieldnames:
            raise ValueError("the CSV file has no header row")
        return [{(k or "").strip(): v for k, v in row.items() if k} for row in reader]
    if fmt != "json":
        raise ValueError(f"'{fmt}' files cannot be imported (use .csv or .json)")
    try:
        data = json.loads(text)
    except ValueError as err:
        raise ValueError(f"the JSON file is not valid: {err}") from err
    if isinstance(data, dict) and data.get("application") == "gridlabd":
        objects = data.get("objects") or {}
        return [dict(v, name=k) for k, v in objects.items()
            if isinstance(v, dict) and str(v.get("class", "")).rsplit(".", maxsplit=1)[-1] == cname]
    if isinstance(data, dict):
        return [dict(v, name=k) for k, v in data.items() if isinstance(v, dict)]
    if isinstance(data, list) and all(isinstance(x, dict) for x in data):
        return [dict(x) for x in data]
    raise ValueError("the JSON file holds no objects (use a list of objects or an object keyed on name)")

def create_app(path:str, module:str, token:str|None):
    """The editor's Flask application for model file `path` and `module`

    Arguments
    ---------
    - `path`: model file
    - `module`: module name
    - `token`: token every `/api/` request must carry in the header
      `X-Arras-Token` (and the page its `token` parameter), or `None` for
      none (tests)
    """
    # pylint: disable=import-outside-toplevel,too-many-locals,too-many-statements
    from flask import Flask, Response, jsonify, request, send_from_directory, abort
    from arras.exceptions import ArrasException
    session = Session(path, module)
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = MAX_IMPORT
    app.config["SESSION"] = session
    app.json.sort_keys = False

    def allowed(given:str|None) -> bool:
        return token is None or (given is not None and hmac.compare_digest(given, token))

    @app.before_request
    def _guard():
        if request.path.startswith("/api/"):
            if not allowed(request.headers.get("X-Arras-Token")):
                abort(403)
            if request.method == "POST" and not request.is_json:
                abort(400)

    @app.errorhandler(ValueError)
    def _value_error(err):
        return jsonify(error=str(err)), 400

    @app.errorhandler(ArrasException)
    def _arras_error(err):
        return jsonify(error=str(err)), 400

    def body() -> dict:
        return request.get_json(silent=True) or {}

    def reply(**data):
        return jsonify(state=session.state(), **data)

    @app.get("/")
    def index():
        if not allowed(request.args.get("token")):
            abort(403)
        with open(os.path.join(STATIC, "default.html"), encoding="utf-8") as fh:
            text = fh.read()
        return Response(text, mimetype="text/html", headers={"Cache-Control": "no-store"})

    @app.get("/static/<path:name>")
    def static_file(name):
        if not name.startswith("default."):
            abort(404)
        return send_from_directory(STATIC, name)

    @app.get("/api/meta")
    def meta():
        with session.lock:
            return reply(module=module, file=os.path.basename(session.path), classes=session.classes(),
                issues=session.issues())

    @app.get("/api/objects")
    def objects():
        with session.lock:
            return reply(objects=session.objects(request.args.get("class", "")), names=session.names())

    @app.get("/api/state")
    def state():
        return jsonify(session.state())

    @app.post("/api/update")
    def update():
        data = body()
        with session.lock:
            return reply(**session.update(str(data.get("class")), str(data.get("name")), data.get("values") or {}),
                issues=session.issues())

    @app.post("/api/new")
    def new():
        data = body()
        with session.lock:
            return reply(name=session.new(str(data.get("class")), data.get("values")))

    @app.post("/api/delete")
    def delete():
        with session.lock:
            return reply(deleted=session.delete([str(x) for x in body().get("names") or []]), issues=session.issues())

    @app.post("/api/check")
    def check():
        data = body()
        names = data.get("names")
        with session.lock:
            return reply(issues=session.check(data.get("class") or None, [str(x) for x in names] if names else None))

    @app.post("/api/import")
    def import_objects():
        data = body()
        with session.lock:
            return reply(**session.import_text(str(data.get("class")), str(data.get("format")), str(data.get("text") or "")),
                issues=session.issues())

    @app.post("/api/export")
    def export():
        data = body()
        names = data.get("names")
        with session.lock:
            return reply(text=session.export_csv(str(data.get("class")), [str(x) for x in data.get("properties") or []],
                [str(x) for x in names] if names else None))

    @app.post("/api/undo")
    def undo():
        with session.lock:
            return reply(done=session.undo(), issues=session.issues())

    @app.post("/api/redo")
    def redo():
        with session.lock:
            return reply(done=session.redo(), issues=session.issues())

    @app.post("/api/save")
    def save():
        data = body()
        with session.lock:
            if data.get("force"):
                session.confirmed = True
            why = session.needs_confirm()
            if why:
                return jsonify(error=why, confirm=True, retry={"force": True}, state=session.state()), 409
            session.save()
            return reply(saved=True)

    return app

def main(argv:list[str]|None=None) -> int:
    """Run the editor server (`python -m arras.editor.default`)"""
    parser = argparse.ArgumentParser(prog="python -m arras.editor.default", description="Default module editor")
    parser.add_argument("module", help="module whose classes are edited")
    parser.add_argument("file", help="model file (.glm or .json)")
    parser.add_argument("--host", default="127.0.0.1", help="interface to listen on")
    parser.add_argument("--port", type=int, default=8050, help="port to listen on")
    parser.add_argument("--token", default=None, help="token every request must carry (pass as --token=TOKEN)")
    parser.add_argument("--debug", action="store_true", help="debug messages")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.debug else logging.WARNING)
    if not args.token:
        print("error: --token is required", file=sys.stderr)
        return 2
    try:
        app = create_app(args.file, args.module, args.token)
    except Exception as err: # pylint: disable=broad-exception-caught
        print(f"error: {type(err).__name__}: {err}", file=sys.stderr)
        return 1
    import signal # pylint: disable=import-outside-toplevel
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    from werkzeug.serving import make_server # pylint: disable=import-outside-toplevel
    server = make_server(args.host, args.port, app, threaded=True)
    try:
        server.serve_forever()
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        server.server_close()
    return 0

if __name__ == "__main__":
    sys.exit(main())
