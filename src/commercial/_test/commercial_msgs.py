"""Event handler of the message tests: writes one of each message"""

from arras.runner import Runner

from commercial._common import msg

def init(name:str, t:int) -> bool: # pylint: disable=unused-argument
    """Write an error, a warning, a verbose and a debug line"""
    out = msg(Runner.current().model, name)
    out.error("error")
    out.warning("warning")
    out.verbose("verbose")
    out.debug("debug")
    return True
