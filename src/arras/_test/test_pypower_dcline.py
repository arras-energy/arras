"""Tests of the PYPOWER DC line modules vendored in `arras._pypower` (#113)

The editor of `arras-pypower` (`pypower.editor`) solves DC lines with
these modules; its own tests check the solved values. These tests check
that the modules import under numpy 2 and that the user functions are
registered and removed as PYPOWER does.
"""

import numpy as np

from arras._pypower import idx_dcline
from arras._pypower.add_userfcn import add_userfcn
from arras._pypower.remove_userfcn import remove_userfcn
from arras._pypower.toggle_dcline import toggle_dcline, userfcn_dcline_formulation

def test_idx_dcline():
    """The column indexes of a `dcline` row"""
    assert idx_dcline.c["F_BUS"] == 0
    assert idx_dcline.c["LOSS1"] == 16

def test_add_remove_userfcn():
    """`add_userfcn()` registers a function for a stage; `remove_userfcn()` removes it"""
    ppc = add_userfcn({},"formulation",userfcn_dcline_formulation)
    assert [x["fcn"] for x in ppc["userfcn"]["formulation"]] == [userfcn_dcline_formulation]
    ppc = remove_userfcn(ppc,"formulation",userfcn_dcline_formulation)
    assert not ppc["userfcn"]["formulation"]

def test_toggle_dcline():
    """`toggle_dcline(ppc,"on")` registers the five DC line callbacks"""
    ppc = {"dcline":np.array([[1,2,1,10,9.9,0,0,1.01,1,1,100,-10,10,-10,10,0,0]],dtype=float)}
    ppc = toggle_dcline(ppc,"on")
    assert sorted(ppc["userfcn"]) == ["ext2int","formulation","int2ext","printpf","savecase"]
    ppc = toggle_dcline(ppc,"off")
    assert all(not x for x in ppc["userfcn"].values())
