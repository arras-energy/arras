"""@private Merge a module editor's objects into a model and write it

Run as `python -m arras.editor._save` by `arras.editor.save_model()`, in a
separate process so that the model's classes and modules stay out of the
editor's process. Reads one JSON object on stdin: `path` (file to write),
`text` (the editor's GLM), `owns` (the classes it writes), and `source`
(the model whose other objects are kept). Prints one JSON object: `notes`
(list of text), `objects` (count written), and `error` (text, when the
model cannot be read, merged, or written).
"""

import sys
import json

def _key(obj) -> str:
    oclass = obj.oclass
    return f"{oclass.module}.{oclass.name}" if oclass.module else oclass.name

def merge(path:str, text:str, owns:list[str], source:str) -> dict:
    """@private Replace the objects of the classes `owns` in `source` by those of `text`, write `path`"""
    # pylint: disable=import-outside-toplevel
    from arras.model import Model
    from arras.exceptions import ArrasException
    owned = set(owns)
    try:
        model = Model(source)
    except (ArrasException, OSError) as err:
        return {"notes": [], "objects": 0, "error": f"cannot read '{source}': {err}"}
    doomed = [name for name, obj in model.objects.items() if _key(obj) in owned]
    gone = set(doomed)
    refs = [(name, key, value) for name, obj in model.objects.items() if name not in gone
        for key, value in model._refs(obj) if value in gone] # pylint: disable=protected-access
    try:
        model.delete_objects(doomed, children="orphan")
        model.read_glm(text)
    except (ArrasException, OSError) as err:
        return {"notes": [], "objects": 0, "error": f"cannot merge the edited objects into '{source}': {err}"}
    notes = []
    for name, key, value in refs:
        if value in model.objects:
            model.objects[name][key] = value
        else:
            notes.append(f"{name}.{key}: object '{value}' was deleted, so the reference is removed")
    try:
        model.write(path)
    except (ArrasException, OSError) as err:
        return {"notes": notes, "objects": 0, "error": f"cannot write '{path}': {err}"}
    return {"notes": notes, "objects": len(model.objects), "error": None}

if __name__ == "__main__":
    request = json.load(sys.stdin)
    print(json.dumps(merge(request["path"], request["text"], request["owns"], request["source"])))
