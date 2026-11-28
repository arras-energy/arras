"""Solver `e2solve()`"""

import math

import pytest

from commercial.solvers import e2solve, _eval, _div, _log, _exp

def check(a, n, b, m, c):
    """The solution satisfies the equation"""
    t = e2solve(a, n, b, m, c)
    assert t > 0
    assert abs(_eval(t, a, n, b, m, c)) <= 1e-8
    return t

def test_degenerate_a():
    """`b` negligible: the solution of `a e^(n t) + c = 0`"""
    assert e2solve(1.0, -1.0, 0.0, -2.0, -0.5) == pytest.approx(math.log(2))
    assert math.isnan(e2solve(1.0, -1.0, 0.0, -2.0, 0.5))
    assert math.isnan(e2solve(1.0, -1.0, 0.0, -2.0, -2.0))

def test_degenerate_b():
    """`a` negligible: the solution of `b e^(m t) + c = 0`"""
    assert e2solve(0.0, -1.0, 1.0, -2.0, -0.5) == pytest.approx(math.log(2)/2)

def test_same_signs():
    """`a b >= 0` and `f(0)` and `c` of the same sign: no solution"""
    assert math.isnan(e2solve(1.0, -1.0, 1.0, -2.0, 1.0))

def test_newton_same_signs():
    """`a b > 0` with a root: Newton's method finds it"""
    check(2.0, -1.0, 1.0, -3.0, -0.5)
    check(-2.0, -1.0, -1.0, -3.0, 0.5)

@pytest.mark.parametrize("a,n,b,m,c", [
    (2.0, -1.0, -1.0, -3.0, -0.5),
    (1.0, -0.5, -2.0, -1.0, 0.5),
    (5.0, -1.0, -4.0, -2.0, -0.2),
])
def test_opposite_signs(a, n, b, m, c):
    """`a b < 0`: the extremum and inflexion decide the start of Newton's
    method, which finds the solution"""
    check(a, n, b, m, c)

def test_opposite_signs_unreachable():
    """`a b < 0` with the extremum and `c` of the same sign: no solution"""
    assert math.isnan(e2solve(1.0, -1.0, -2.0, -3.0, 5.0))
    assert math.isnan(e2solve(-1.0, -1.0, 2.0, -3.0, -5.0))

def test_negative_solution():
    """Growing terms whose root is at negative time give `nan`"""
    assert math.isnan(e2solve(1.0, 1.0, 1.0, 2.0, -1.0))

def test_c_arithmetic():
    """Divisions, logarithms, and exponentials follow C"""
    assert math.isinf(_div(1.0, 0.0)) and _div(-1.0, 0.0) < 0
    assert math.isnan(_div(0.0, 0.0))
    assert _log(0.0) == -math.inf and math.isnan(_log(-1.0))
    assert _exp(1e6) == math.inf

@pytest.mark.parametrize("a,n,b,m,c", [
    (2.0, -1.0, -0.5, -3.0, -1.0),      # extremum before 0, inflexion after
    (10.0, -1.0, -0.1, -3.0, -1.0),     # extremum and inflexion before 0
    (-2.0, -1.0, 0.5, -3.0, 1.0),
])
def test_extremum_before_start(a, n, b, m, c):
    """An extremum at negative time: Newton's method from the inflexion"""
    check(a, n, b, m, c)

@pytest.mark.parametrize("a,n,b,m,c", [(2.0, -1.0, -0.5, -3.0, 1.0), (10.0, -1.0, -0.1, -3.0, 1.0)])
def test_extremum_before_start_unreachable(a, n, b, m, c):
    """An extremum at negative time with `c` on its side: no solution"""
    assert math.isnan(e2solve(a, n, b, m, c))

def test_convergence_count(monkeypatch):
    """gridlabd's message comes when Newton's method converges at its 100th
    iteration, and the last time is the result when it runs out"""
    import commercial.solvers as solvers # pylint: disable=import-outside-toplevel
    messages = []
    monkeypatch.setattr(solvers, "gl_error", messages.append)
    calls = {"n": 0}
    def slow(t, a, n, b, m, c): # pylint: disable=too-many-arguments,too-many-positional-arguments
        calls["n"] += 1
        if c == 0.0:
            return 1.0                  # derivative
        return 0.0 if calls["n"] >= 2*100 + 1 else 1.0
    monkeypatch.setattr(solvers, "_eval", slow)
    assert math.isnan(solvers.e2solve(1.0, -1.0, 1.0, -2.0, -1.0))
    assert len(messages) == 1 and "failed to converge" in messages[0]
    calls["n"] = -10**6
    messages.clear()
    assert math.isnan(solvers.e2solve(1.0, -1.0, 1.0, -2.0, -1.0))   # t = -100 after 100 iterations
    assert messages == []
