"""@private Check a model file with `arras.model.Model` and print the result as JSON

Run as `python -m arras.editor._check FILE` by the text editor's check
(`POST /api/text/check`), in a separate process so that the model's
classes and modules stay out of the page server and a model that hangs
can be stopped. Prints one JSON object: `ok` (bool), `objects` (count),
`modules` (names), `problems` (list of text), and `error` (text, when the
file cannot be read).
"""

import sys
import json

def check(path:str) -> dict:
    """@private Read and check `path`"""
    # pylint: disable=import-outside-toplevel
    from arras.model import Model
    from arras.exceptions import ArrasException
    try:
        model = Model(path)
    except (ArrasException, OSError) as err:
        return {"ok": False, "objects": 0, "modules": [], "problems": [], "error": str(err)}
    problems = model.check()
    return {"ok": not problems, "objects": len(model.objects), "modules": list(model.modules),
        "problems": problems, "error": None}

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Syntax: python -m arras.editor._check FILE", file=sys.stderr)
        sys.exit(2)
    print(json.dumps(check(sys.argv[1])))
