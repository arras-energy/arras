# pylint: disable=line-too-long
"""@private Players of the time series of a PYPOWER case for QSTS runs

Arras PyPower keeps time series of case values in a PYPOWER `.py` case
(`ppc["series"]`, its multistep OPF input): each series has `name`,
`index` (one label per step), `timed` (whether the labels are times),
`delta` (hours per step), `columns` (`table.column.key`: `bus.Pd.BUS_I`,
`bus.Qd.BUS_I`, `gen.Pmin.ROW`, `gen.Pmax.ROW`, `dcline.Pmin.ROW`,
`dcline.Pmax.ROW`, rows counted from 1), and `values` (one row per step,
MW or MVAr). `arras.model` does not read them, so a model converted from
the case (`arras.editor._qsts.convert()`) has none.

When a QSTS run starts (decision 16.35), `attach()` turns them into
players: the series are combined as Arras PyPower combines them for
multistep OPF (`combine()`), and each object that the combined series
changes (a `pypower.bus` by `bus_i`, a `pypower.gen` or `pypower.dcline`
by its row, in object order) gets a `tape` `multiplayer` child whose file,
`FOLDER/OBJECT.csv`, holds its values at the step times. A bus resets
`Pd` and `Qd` to its base load `S` before each solve, so a bus's player
writes `S[MVA]` (`Pd+Qdj`, with the bus's own `Pd` or `Qd` for a part
the series does not give); a generator's or DC line's writes
`Pmin[MW]` and `Pmax[MW]` as the series give them. The players are added to the model that the run
reads, not to the GLM file, and the files are written again at each run.

Step times: a series with time labels plays at those times (labels
without a time zone are in the model's time zone); a series without them
plays from `starttime`, one step every `delta` hours. A *Realtime* run
plays every series from now, one step every `delta` hours. When the
series have time labels and the user has not set `starttime` or
`stoptime` for the model (Settings), the run starts at the first step and
stops at the last; without time labels, `stoptime` is set to the last
step unless the user set it.
"""

import os
import csv
import json
import shutil
import datetime
import importlib.util

UNITS = {"Pd": "MW", "Qd": "MVAr", "Pmin": "MW", "Pmax": "MW"}
"""Unit of each series column, as Arras PyPower stores it"""

TABLES = {"bus": "bus", "gen": "gen", "dcline": "dcline"}
"""`pypower` class of each series table"""

class SeriesError(Exception):
    """@private The series cannot be played"""

def case_series(path:str) -> list[dict]:
    """@private The series of the PYPOWER case file `path`, or `[]`: the
    file is loaded as Python, as PYPOWER cases are, and its function named
    for the file returns the case"""
    stem = os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(f"_arras_case_{stem}", path)
    if spec is None or spec.loader is None:
        return []
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    func = getattr(module, stem, None)
    ppc = func() if callable(func) else getattr(module, "ppc", None)
    series = ppc.get("series") if isinstance(ppc, dict) else None
    return [x for x in series or [] if isinstance(x, dict) and x.get("columns") and x.get("values")]

def _parse(label:str):
    try:
        return datetime.datetime.fromisoformat(str(label).strip())
    except ValueError:
        return None

def combine(series:list[dict]) -> dict|None:
    """@private One series from several, as Arras PyPower's
    `Case.combined_series()` makes it: a column given by several series is
    their sum; series with time labels are lined up by time (the times of
    the first series that every series has), series without them by step
    number (they must have the same number of steps); all must have the
    same `delta`. Returns `index`, `timed`, `delta`, `columns`, `values`,
    or `None` without series. Raises `SeriesError`."""
    if not series:
        return None
    deltas = {float(x.get("delta", 1.0)) for x in series}
    if len(deltas) > 1:
        raise SeriesError("the series have different step lengths (" + ", ".join(f"{x.get('name')}: {float(x.get('delta', 1.0)):g} h" for x in series) + ")")
    columns: list[str] = []
    for ser in series:
        columns += [c for c in ser["columns"] if c not in columns]
    slot = {c: j for j, c in enumerate(columns)}
    def merge(parts):
        row = [0.0] * len(columns)
        for ser, values in parts:
            for c, v in zip(ser["columns"], values):
                row[slot[c]] += float(v)
        return row
    first = series[0]
    timed = [bool(x.get("timed")) for x in series]
    if any(timed) and not all(timed):
        raise SeriesError("some series have time labels and others do not")
    if not any(timed):
        counts = {len(x["values"]) for x in series}
        if len(counts) > 1:
            raise SeriesError("series without time labels need the same number of steps")
        values = [merge((ser, ser["values"][t]) for ser in series) for t in range(len(first["values"]))]
        return {"index": [str(x) for x in first.get("index") or range(1, len(values) + 1)], "timed": False,
            "delta": deltas.pop(), "columns": columns, "values": values}
    parsed = [[_parse(x) for x in ser["index"]] for ser in series]
    if not all(x is not None for p in parsed for x in p):
        raise SeriesError("the time labels of the series are not all dates and times")
    where = [{k: t for t, k in enumerate(p)} for p in parsed]
    common = [t for t, k in enumerate(parsed[0]) if all(k in w for w in where[1:])]
    if not common:
        raise SeriesError("the series have no time in common")
    values = [merge((ser, ser["values"][w[parsed[0][t]]]) for ser, w in zip(series, where)) for t in common]
    return {"index": [first["index"][t] for t in common], "timed": True, "delta": deltas.pop(),
        "columns": columns, "values": values}

def _targets(model, columns:list[str]) -> dict[str, list[tuple[int, str]]]:
    """Object name -> [(column number, property)] of the series columns"""
    by_class: dict[str, list[str]] = {}
    for name, obj in sorted(model.objects.items(), key=lambda item: item[1].id):
        if obj.oclass.module == "pypower" and obj.oclass.name in TABLES.values():
            by_class.setdefault(obj.oclass.name, []).append(name)
    buses = {}
    for name in by_class.get("bus", []):
        try:
            buses[int(float(model.get_property(name, "bus_i").split()[0]))] = name
        except (TypeError, ValueError, AttributeError):
            continue
    found: dict[str, list[tuple[int, str]]] = {}
    for j, col in enumerate(columns):
        try:
            table, prop, key = col.split(".")
            number = int(key)
        except ValueError as err:
            raise SeriesError(f"series column '{col}' is not table.column.key") from err
        if table not in TABLES or prop not in UNITS:
            raise SeriesError(f"series column '{col}' is not one of bus.Pd, bus.Qd, gen.Pmin, gen.Pmax, dcline.Pmin, dcline.Pmax")
        if table == "bus":
            name = buses.get(number)
        else:
            rows = by_class.get(TABLES[table], [])
            name = rows[number - 1] if 0 < number <= len(rows) else None
        if name is None:
            raise SeriesError(f"series column '{col}': the model has no {table} " + ("with bus_i " if table == "bus" else "row ") + str(number))
        found.setdefault(name, []).append((j, prop))
    return found

def _number(text) -> float:
    try:
        return float(str(text).split()[0])
    except (ValueError, IndexError):
        return 0.0

def _base_load(model, name:str) -> complex:
    """The base load of bus `name` (MVA): its `S`, or `Pd+Qdj` when `S` is 0,
    as the bus takes it at initialization"""
    text = str(model.get_property(name, "S") or "0").split()[0].replace("i", "j")
    try:
        base = complex(text)
    except ValueError:
        base = 0j
    if base == 0:
        base = complex(_number(model.get_property(name, "Pd")), _number(model.get_property(name, "Qd")))
    return base

def _stamp(when:datetime.datetime) -> str:
    if when.tzinfo is None:
        return when.strftime("%Y-%m-%d %H:%M:%S")  # in the model's time zone
    return when.astimezone(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

def attach(model, series:list[dict], folder:str, mode:str, kept:dict|None=None, now:float|None=None) -> dict|None: # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals,too-many-branches
    """@private Write the players of `series` into `folder` (emptied first)
    and add them to `model` (see the module documentation); `kept` holds
    the globals the user set (`{module: {name: value}}`); `now` is the start
    of a realtime run (default: the current second). Returns `{"steps",
    "objects", "files", "first", "last"}`, or `None` without series.
    Raises `SeriesError`."""
    combined = combine(series)
    if combined is None:
        return None
    targets = _targets(model, combined["columns"])
    steps = len(combined["values"])
    delta = datetime.timedelta(hours=combined["delta"])
    user = (kept or {}).get("arras") or {}
    globs = model.globals
    if mode == "realtime":
        start = datetime.datetime.fromtimestamp(int(now if now is not None else datetime.datetime.now().timestamp()), datetime.timezone.utc)
        times = [start + t * delta for t in range(steps)]
    elif combined["timed"]:
        times = [_parse(x) for x in combined["index"]]
        if "starttime" not in user:
            globs.set("starttime", _stamp(times[0]))
        if "stoptime" not in user:
            globs.set("stoptime", _stamp(times[-1]))
    else:
        start = datetime.datetime.fromtimestamp(globs.getvalue("starttime"), datetime.timezone.utc)
        times = [start + t * delta for t in range(steps)]
        if "stoptime" not in user:
            globs.set("stoptime", _stamp(times[-1]))
    if os.path.isdir(folder):
        shutil.rmtree(folder)
    os.makedirs(folder)
    if "tape" not in model.modules:
        model.load_module("tape")
    files = []
    for name, cols in targets.items():
        path = os.path.join(folder, f"{name}.csv")
        with open(path, "w", newline="", encoding="utf-8") as fh:
            out = csv.writer(fh)
            if model.objects[name].oclass.name == TABLES["bus"]:
                given = {prop: j for j, prop in cols}
                base = _base_load(model, name)
                out.writerow(["timestamp", "S[MVA]"])
                for when, row in zip(times, combined["values"]):
                    p = row[given["Pd"]] if "Pd" in given else base.real
                    q = row[given["Qd"]] if "Qd" in given else base.imag
                    out.writerow([_stamp(when), f"{p!r}{'+' if q >= 0 else '-'}{abs(q)!r}j"])
            else:
                out.writerow(["timestamp"] + [f"{prop}[{UNITS[prop]}]" for _, prop in cols])
                for when, row in zip(times, combined["values"]):
                    out.writerow([_stamp(when)] + [repr(row[j]) for j, _ in cols])
        model.add_object("multiplayer", None, {"parent": name, "file": path})
        files.append(path)
    return {"steps": steps, "objects": len(targets), "files": len(files),
        "first": _stamp(times[0]), "last": _stamp(times[-1])}

if __name__ == "__main__":
    import sys
    print(json.dumps(combine(case_series(sys.argv[1])), indent=1)[:2000])
