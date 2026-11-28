# pylint: disable=line-too-long
"""Solver of the commercial module: `e2solve()`

`e2solve(a, n, b, m, c)` gives the time `t > 0` at which
`a e^(n t) + b e^(m t) + c = 0`, as gridlabd's `e2solve()`
(`module/commercial/solvers.cpp`) gives it. `office` uses it to find when
its air temperature reaches the next thermostat event.

Examples
--------

    >>> from commercial.solvers import e2solve
    >>> round(e2solve(1.0, -1.0, 0.0, -2.0, -0.5), 6)
    0.693147
    >>> e2solve(1.0, -1.0, 1.0, -2.0, 1.0)
    nan

Description
-----------

Given the parameters, `e2solve()` is expected to satisfy:

1. When one exponential term dominates (`|a/b|` or `|b/a|` below the
   precision `p`), the solution of that term alone, or `nan` when `c` and
   the term have the same sign or `|c|` is not less than the term's
   coefficient.
2. When `a b < 0`, the extremum and inflexion times decide whether a
   solution is reachable from `t = 0`; when `a b >= 0`, there is none when
   `f(0)` and `c` have the same sign.
3. Otherwise Newton's method from `t = 0` (or the inflexion time), up to
   100 iterations, until `|f(t)| <= p`. gridlabd's error message (and
   `nan`) comes only when the 100th iteration converges, as its
   `iter-->0` test gives it; when the iterations run out, the last `t` is
   the result.
4. The result is `t` when positive, else `nan`.

Caveats
-------

- The degenerate case (rule 1) uses the other term's exponent, as
  gridlabd's code does: when `a` dominates it returns `log(-c/b)/m`.
- The convergence message of rule 3 is reproduced as gridlabd's counter
  gives it, so it reports a converged solution and not a failure.
- Divisions follow IEEE arithmetic as in C: by zero they give infinities
  or `nan` instead of raising.

References
----------

- `arras-energy/gridlabd`: `module/commercial/solvers.cpp`, `solvers.h`
"""

import math

from ._common import NAN, gl_error

def _div(x:float, y:float) -> float:
    """C division of doubles"""
    try:
        return x / y
    except ZeroDivisionError:
        if x == 0 or math.isnan(x):
            return NAN
        return math.copysign(math.inf, x) * math.copysign(1.0, y)

def _log(x:float) -> float:
    """C `log()`: `-inf` at 0, `nan` below 0"""
    if math.isnan(x) or x < 0:
        return NAN
    if x == 0:
        return -math.inf
    return math.log(x)

def _exp(x:float) -> float:
    """C `exp()`: `inf` on overflow"""
    try:
        return math.exp(x)
    except OverflowError:
        return math.inf

def _eval(t:float, a:float, n:float, b:float, m:float, c:float) -> float: # pylint: disable=too-many-arguments,too-many-positional-arguments
    """gridlabd `EVAL(t,a,n,b,m,c)`"""
    return a*_exp(n*t) + b*_exp(m*t) + c

def e2solve(a:float, n:float, b:float, m:float, c:float, p:float=1e-8) -> float: # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-return-statements,too-many-branches
    """Time `t > 0` at which `a e^(n t) + b e^(m t) + c = 0`, or `nan`

    Arguments
    ---------
    - `a`, `n`: the first term's coefficient and exponent (`n` should be
      negative)
    - `b`, `m`: the second term's coefficient and exponent (`m` should be
      negative)
    - `c`: the constant
    - `p`: the precision

    Returns
    -------
    - the time, or `nan` when there is no solution
    """
    t = 0.0
    f = _eval(t, a, n, b, m, c)

    # degenerate cases: one exponential term dominates
    if abs(_div(a, b)) < p:
        return _div(_log(_div(-c, b)), m) if c*b < 0 and abs(c) < abs(b) else NAN
    if abs(_div(b, a)) < p:
        return _div(_log(_div(-c, a)), n) if c*a < 0 and abs(c) < abs(a) else NAN

    if a*b < 0:
        # extremum and inflexion
        an_bm = _div(-a*n, b*m)
        tm = _div(_log(an_bm), m - n)
        fm = _eval(tm, a, n, b, m, c)
        ti = _div(_log(_div(an_bm*n, m)), m - n)
        fi = _eval(ti, a, n, b, m, c)
        if tm > 0:
            if f*fm < 0:
                t = 0.0
            elif c*fm < 0:
                t = ti
            else:
                return NAN
        elif tm < 0 < ti:
            if fm*c < 0:
                t = ti
            else:
                return NAN
        elif ti < 0:
            if fi*c < 0:
                t = ti
            else:
                return NAN
        else:
            return NAN
    elif f*c > 0:
        return NAN

    # Newton's method (C's `while (... && iter-->0)`: the count is
    # decremented only when the other conditions hold, and ends at -1 when
    # the iterations run out)
    count = 100
    if t != 0:
        f = _eval(t, a, n, b, m, c)
    dfdt = _eval(t, a*n, n, b*m, m, 0.0)
    while abs(f) > p and math.isfinite(t):
        count -= 1
        if count < 0:
            break
        t -= _div(f, dfdt)
        f = _eval(t, a, n, b, m, c)
        dfdt = _eval(t, a*n, n, b*m, m, 0.0)
    if count == 0:
        gl_error(f"etp::solve(a={a:.4f},n={n:.4f},b={b:.4f},m={m:.4f},c={c:.4f},prec={p:g}) failed to converge")
        return NAN
    return t if t > 0 else NAN
