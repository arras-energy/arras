"""@private Read and change the modules of a model in a separate process

Run as `python -m arras.editor._modules` by `arras.editor.module_info()`,
`set_globals()`, and `remove_module()`, in a separate process so that the
model's classes and modules stay out of the page server's process (as
`arras.editor._save` does, decision 16.13). Reads one JSON object on stdin
with `action` (`info`, `globals`, `remove`, or `convert`), `path`, and
`module` (`convert`: `target` and `globals`), and
prints one JSON object (with `error` set when the model cannot be read,
changed, or written). The module name `arras` (`CORE`) means the globals
that are not a module's (`clock`, `starttime`, ...), which every model has.
"""

import sys
import json

CORE = "arras"
"""@private Module name of the globals that belong to no module"""

def _model(path:str|None, module:str):
    # pylint: disable=import-outside-toplevel
    from arras.model import Model
    model = Model(path) if path else Model()
    if module != CORE and module not in model.modules:
        model.load_module(module)
    return model

def info(path:str|None, module:str) -> dict:
    """@private The globals of `module` in the model at `path` and the units of its classes"""
    # pylint: disable=import-outside-toplevel
    from arras.module import Module
    from arras.exceptions import ArrasException
    warning = None
    try:
        model = _model(path, module)
    except (ArrasException, OSError) as err:
        if not path:
            return {"error": f"cannot read module '{module}': {err}"}
        # the model cannot be read: show the defaults, which cannot be applied to it
        warning = f"arras.model cannot read the model, so these are the default values and cannot be changed here: {err}"
        try:
            model = _model(None, module)
        except (ArrasException, OSError) as err2:
            return {"error": f"cannot read module '{module}': {err2}"}
    prefix = "" if module == CORE else f"{module}::"
    found = []
    for name in model.globals:
        var = model.globals.find(name)
        if var is None or var.name != name or ("::" in name if module == CORE else not name.startswith(prefix)):
            continue
        value = model.globals.get(name)
        found.append({"name": name[len(prefix):], "type": var.ptype, "unit": var.unit,
            "value": value[1:-1] if value and value.startswith('"') and value.endswith('"') else value,
            "keywords": list(var.keywords), "description": var.description or "", "access": var.access})
    if module == CORE:
        return {"globals": found, "units": [], "classes": [], "warning": warning, "error": None}
    mod = Module.find(module)
    classes = list(mod.classes) if mod else [x for x in model.classes.values() if x.module == module]
    if not classes and not found:
        return {"error": f"no installed distribution provides module '{module}'"}
    units = sorted({str(p.unit) for c in classes for p in c.properties() if p.unit}, key=str.lower)
    return {"globals": found, "units": units, "classes": [c.name for c in classes], "warning": warning, "error": None}

def apply_values(model, module:str, values:dict) -> str|None:
    """@private Set globals `MODULE::NAME` of `model` (loading `module` when
    the model does not use it); returns an error message, or `None`"""
    # pylint: disable=import-outside-toplevel
    from arras.exceptions import ArrasException
    if module != CORE and module not in model.modules:
        try:
            model.load_module(module)
        except (ArrasException, OSError) as err:
            return f"cannot load module '{module}': {err}"
    for name, value in values.items():
        full = name if module == CORE else f"{module}::{name}"
        var = model.globals.find(full) if "::" not in name else None
        if var is None or var.name != full:
            return f"'{name}' is not a global of " + ("arras" if module == CORE else f"module '{module}'")
        if var.access not in ("PUBLIC", "REFERENCE"):
            return f"global '{full}' cannot be changed ({var.access.lower()})"
        try:
            model.globals.set(full, value)
        except (ArrasException, ValueError, TypeError) as err:
            return f"'{full}' cannot be set to '{value}': {err}"
    return None

def set_globals(path:str, module:str, values:dict) -> dict:
    """@private Set globals `MODULE::NAME` of the model at `path` and write it"""
    # pylint: disable=import-outside-toplevel
    from arras.exceptions import ArrasException
    try:
        model = _model(path, module)
    except (ArrasException, OSError) as err:
        return {"error": f"cannot read '{path}': {err}"}
    error = apply_values(model, module, values)
    if error:
        return {"error": error}
    try:
        model.write(path)
    except (ArrasException, OSError) as err:
        return {"error": f"cannot write '{path}': {err}"}
    return {"error": None}

def _key(obj) -> str|None:
    return obj.oclass.module

def dependents(model, module:str) -> list[str]:
    """@private The objects of `model` that need `module`: those of its
    classes, their children, and the objects that refer to any of them,
    until no more are found (in model order)"""
    doomed = {name for name, obj in model.objects.items() if _key(obj) == module}
    grown = bool(doomed)
    while grown:
        grown = False
        for name, obj in model.objects.items():
            if name in doomed:
                continue
            if obj.get("parent") in doomed or any(value in doomed for _, value in model._refs(obj)): # pylint: disable=protected-access
                doomed.add(name)
                grown = True
    return [name for name in model.objects if name in doomed]

def remove(path:str, module:str, confirm:bool) -> dict:
    """@private List, or delete, the objects of the model at `path` that need `module`"""
    # pylint: disable=import-outside-toplevel
    from arras.model import Model
    from arras.exceptions import ArrasException
    try:
        model = Model(path)
    except (ArrasException, OSError) as err:
        return {"error": f"cannot read '{path}': {err}"}
    uses = module in model.modules
    doomed = dependents(model, module)
    if not confirm or (not doomed and not uses):
        return {"objects": doomed, "uses": uses, "removed": False, "error": None}
    try:
        model.delete_objects(doomed, children="orphan")
    except (ArrasException, OSError) as err:
        return {"error": f"cannot delete the objects of module '{module}' in '{path}': {err}"}
    model.modules.pop(module, None)
    for name in [name for name, oclass in model.classes.items() if oclass.module == module]:
        del model.classes[name]
    # Globals has no removal: drop the module's globals so that JSON does not keep them either
    # pylint: disable=protected-access
    prefix = f"{module}::"
    for name in [x for x in model.globals if x.startswith(prefix)]:
        model.globals._vars.pop(name, None)
        model.globals._names.remove(name)
    try:
        model.write(path)
    except (ArrasException, OSError) as err:
        return {"error": f"cannot write '{path}': {err}"}
    return {"objects": doomed, "uses": uses, "removed": True, "error": None}

def convert(path:str, target:str, overrides:dict) -> dict:
    """@private Write the model at `path` (any format `arras.model` reads) to
    the GLM file `target`, with the globals `overrides` (`{module: {name:
    value}}`) set"""
    # pylint: disable=import-outside-toplevel
    import os
    from arras.model import Model
    from arras.exceptions import ArrasException
    try:
        model = Model(path)
    except (ArrasException, OSError) as err:
        return {"error": f"cannot read '{os.path.basename(path)}': {err}"}
    for module, values in (overrides or {}).items():
        error = apply_values(model, module, values or {})
        if error:
            return {"error": error}
    temp = target + ".tmp.glm"
    try:
        model.write(temp)
        os.replace(temp, target)
    except (ArrasException, OSError) as err:
        return {"error": f"cannot write '{os.path.basename(target)}': {err}"}
    finally:
        if os.path.exists(temp):
            os.remove(temp)
    return {"objects": len(model.objects), "error": None}

def main(request:dict) -> dict:
    """@private Do the request's action"""
    action = request.get("action")
    if action == "info":
        return info(request.get("path"), request["module"])
    if action == "globals":
        return set_globals(request["path"], request["module"], request.get("values") or {})
    if action == "remove":
        return remove(request["path"], request["module"], bool(request.get("confirm")))
    if action == "convert":
        return convert(request["path"], request["target"], request.get("globals") or {})
    return {"error": f"unknown action '{action}'"}

if __name__ == "__main__":
    print(json.dumps(main(json.load(sys.stdin))))
