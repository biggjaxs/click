"""Exact math, with the steps, worked out by SymPy (a real math engine) on this computer, never guessed by the AI.

Handles what students type: "solve 3x + 5 = 20", "solve x^2 - 5x + 6 = 0", "solve 2x + y = 7 and x - y = 2",
"derivative of x^3 sin(x)", "d/dx e^(2x)", "integrate x^2 from 0 to 3", "integral of 1/x dx",
"limit of sin(x)/x as x approaches 0", "factor x^2 - 9", "expand (x+2)^3", "simplify (x^2-1)/(x-1)",
"what is sqrt(50)", "2/3 + 5/6". Answers are exact (fractions, roots, pi); steps explain how, like a teacher would.
"""
from __future__ import annotations

import re

_TIMEOUT_TERMS = 4000  # refuse giant inputs (they could take very long)

_KIND = [
    ("derivative", r"\b(?:derivative|differentiate|d\s*/\s*d[a-z]|deriv)\b|\bf'\s*\("),
    ("integral", r"\b(?:integral|integrate|antiderivative|anti-derivative)\b|∫"),
    ("limit", r"\blim(?:it)?\b"),
    ("factor", r"^\s*(?:please\s+)?factor(?:ise|ize)?\b"),
    ("expand", r"^\s*(?:please\s+)?(?:expand|multiply\s+out|foil)\b"),
    ("simplify", r"^\s*(?:please\s+)?(?:simplify|reduce)\b"),
    ("solve", r"\bsolve\b|\bfind\s+(?:x|y|the\s+value\s+of)\b|=|\broots?\s+of\b|\bzeros?\s+of\b"),
]


def _sym():
    import sympy
    from sympy.parsing.sympy_parser import (convert_xor, function_exponentiation, implicit_multiplication_application,
                                            parse_expr, standard_transformations)

    return sympy, parse_expr, standard_transformations + (implicit_multiplication_application, convert_xor,
                                                          function_exponentiation)


def _clean(expr: str) -> str:
    e = expr.strip().strip("?.!,:;").strip()
    e = e.replace("×", "*").replace("÷", "/").replace("−", "-").replace("–", "-").replace("·", "*")
    e = e.replace("π", "pi").replace("√", "sqrt").replace("²", "^2").replace("³", "^3")
    e = re.sub(r"\bln\s*\(", "log(", e)
    e = re.sub(r"\be\s*\^\s*", "exp(1)^", e)  # e^x
    e = re.sub(r"\bsqrt\s+(\w+)", r"sqrt(\1)", e)
    e = re.sub(r"\b(sin|cos|tan|sec|csc|cot|log|exp)\s+([a-z0-9]+)\b", r"\1(\2)", e)  # "sin x" -> sin(x)
    e = re.sub(r"\s+d[a-z]\s*$", "", e)  # "... dx"
    e = re.sub(r"\b(?:what\s+is|what's|whats|calculate|compute|evaluate|work\s+out|find)\s+", "", e, flags=re.I)
    return e.strip()


def _parse(expr: str):
    sympy, parse_expr, tf = _sym()
    e = _clean(expr)
    if not e or len(e) > 300 or not re.search(r"[0-9a-z]", e, re.I):
        raise ValueError("nothing to parse")
    if re.search(r"[a-z]{4,}", re.sub(r"\b(?:sqrt|sin|cos|tan|sec|csc|cot|log|exp|asin|acos|atan|sinh|cosh|tanh|pi|abs|"
                                       r"factorial)\b", "", e, flags=re.I), re.I):
        raise ValueError("has words in it")  # "the capital of france" isn't math
    local = {"e": sympy.E, "E": sympy.E, "pi": sympy.pi, "ln": sympy.log}
    return parse_expr(e, transformations=tf, local_dict=local, evaluate=True)


def _var(expr, prefer: str = ""):
    sympy, _, _ = _sym()
    syms = sorted(expr.free_symbols, key=lambda s: s.name) if hasattr(expr, "free_symbols") else []
    if prefer:
        return sympy.Symbol(prefer)
    for name in ("x", "t", "y", "z", "n"):
        for s in syms:
            if s.name == name:
                return s
    return syms[0] if syms else sympy.Symbol("x")


def show(v) -> str:
    """A math object written the way it'd be written on paper (x**2 -> x^2, 2*x -> 2x)."""
    sympy, _, _ = _sym()
    s = sympy.sstr(v)
    s = s.replace("**", "^").replace("sqrt", "√").replace("exp(1)", "e").replace("E", "e")
    s = re.sub(r"exp\(([^()]+)\)", r"e^(\1)", s)
    s = re.sub(r"(\d)\*([a-zA-Z(√])", r"\1\2", s)
    s = re.sub(r"(?<=[\w)])\*(?=[a-zA-Z(√])", "·", s)
    s = re.sub(r"\blog\(", "ln(", s)
    s = re.sub(r"(?<![A-Za-z])I(?![A-Za-z])", "i", s)  # the imaginary unit
    return s.replace("oo", "∞")


def _decimal(v) -> str:
    try:
        f = float(v)
    except Exception:  # noqa: BLE001
        return ""
    if f.is_integer():
        return ""
    return f" ≈ {f:.6g}"


def kind_of(text: str) -> str | None:
    for kind, pat in _KIND:
        if re.search(pat, text or "", re.I):
            return kind
    return None


def solve(text: str) -> dict | None:
    """{"kind", "problem", "answer", "steps": [...]} or None if this isn't math the engine can do."""
    t = (text or "").strip()
    if len(t) > 400:
        return None
    t = re.sub(r"^(?:(?:can|could)\s+(?:you|u)\s+|please\s+|pls\s+|help\s+me\s+|show\s+me\s+(?:how\s+to\s+)?|"
               r"teach\s+me\s+(?:how\s+to\s+)?|explain\s+(?:how\s+to\s+)?|how\s+do\s+(?:i|you)\s+)+", "", t, flags=re.I)
    t = re.sub(r"\s+(?:step\s+by\s+step|with\s+(?:the\s+)?steps|and\s+show\s+(?:me\s+)?(?:the\s+|your\s+)?(?:work|steps)|"
               r"show\s+(?:your\s+)?work)\s*[?.!]*$", "", t, flags=re.I)
    # worksheet wording: "Solve by substitution:", "$64.50", "Round to the nearest cent", "18% of", "4x − 3y"
    t = t.replace("\u2212", "-").replace("\u2013", "-").replace("\u00d7", "*").replace("\u00f7", "/")
    t = re.sub(r"\b(?:by|using)\s+(?:substitution|elimination|graphing|factoring|the\s+quadratic\s+formula|"
               r"completing\s+the\s+square|inverse\s+operations)\s*:?", "", t, flags=re.I)
    t = re.sub(r"[.,]?\s*(?:and\s+)?round(?:ed)?\s+(?:your\s+answer\s+)?to\s+the\s+nearest\s+[a-z]+\.?\s*$", "", t, flags=re.I)
    t = re.sub(r"\$\s*(?=\d)", "", t)
    t = re.sub(r"(\d+(?:\.\d+)?)\s*%\s*of\s+", r"(\1/100)*", t, flags=re.I)
    kind = kind_of(t)
    try:
        if kind == "derivative":
            return _derivative(t)
        if kind == "integral":
            return _integral(t)
        if kind == "limit":
            return _limit(t)
        if kind in ("factor", "expand", "simplify"):
            return _rewrite(t, kind)
        if kind == "solve":
            return _solve(t)
        return _evaluate(t)
    except Exception:  # noqa: BLE001 - not something the engine understood: let the rest of Roxxe answer
        return None


# ---- solving equations --------------------------------------------------------------------------------------------
def _solve(t: str) -> dict | None:
    sympy, _, _ = _sym()
    body = re.sub(r"^.*?\b(?:solve|find\s+(?:x|y)\s+(?:in|if|when|for)|roots?\s+of|zeros?\s+of)\s*(?:for\s+[a-z]\s*:?\s*)?",
                  "", t, flags=re.I).strip(" :")
    want = ""
    m = re.search(r"\s+for\s+([a-z])\s*$", body, re.I)
    if m:
        want, body = m.group(1), body[:m.start()]
    parts = [p for p in re.split(r"\s*(?:,|;|\band\b)\s*", body) if p.strip()]
    eqs = []
    for p in parts:
        if "=" in p:
            left, right = p.split("=", 1)
            eqs.append(sympy.Eq(_parse(left), _parse(right)))
        else:
            eqs.append(sympy.Eq(_parse(p), 0))
    if not eqs:
        return None
    if len(eqs) > 1:  # a system: "2x + y = 7 and x - y = 2"
        syms = sorted(set().union(*[e.free_symbols for e in eqs]), key=lambda s: s.name)
        sol = sympy.solve(eqs, syms, dict=True)
        if not sol:
            return {"kind": "solve", "problem": body, "answer": "No solution (the equations disagree).", "steps": []}
        s0 = sol[0]
        ans = ", ".join(f"{k} = {show(v)}" for k, v in s0.items())
        steps = [f"Write the equations: " + ";  ".join(f"{show(e.lhs)} = {show(e.rhs)}" for e in eqs),
                 "Solve one equation for one letter, put it into the other, and solve (substitution), or add/subtract "
                 "the equations so one letter cancels (elimination).",
                 f"Answer: {ans}.",
                 "Check: put the values back into both equations; both sides match."]
        return {"kind": "solve", "problem": body, "answer": ans, "steps": steps}
    eq = eqs[0]
    x = _var(eq.lhs - eq.rhs, want)
    expr = sympy.expand(eq.lhs - eq.rhs)
    poly = sympy.Poly(expr, x) if expr.is_polynomial(x) else None
    steps = []
    if poly is not None and poly.degree() == 1:
        a, b = poly.all_coeffs()
        steps.append(f"Start: {show(eq.lhs)} = {show(eq.rhs)}")
        steps.append(f"Get the {x} terms on one side and the numbers on the other: {show(a * x)} = {show(-b)}")
        if a != 1:
            steps.append(f"Divide both sides by {show(a)}: {x} = {show(-b)}/{show(a)}")
        sol = sympy.solve(eq, x)
        steps.append(f"{x} = {show(sol[0])}{_decimal(sol[0])}")
        steps.append(f"Check: put {x} = {show(sol[0])} back in: both sides equal {show(eq.rhs.subs(x, sol[0]))}.")
        return {"kind": "solve", "problem": f"{show(eq.lhs)} = {show(eq.rhs)}", "answer": f"{x} = {show(sol[0])}",
                "steps": steps}
    if poly is not None and poly.degree() == 2:
        a, b, c = poly.all_coeffs()
        steps.append(f"Put it in the form a{x}² + b{x} + c = 0: {show(expr)} = 0  (a = {show(a)}, b = {show(b)}, "
                     f"c = {show(c)})")
        fac = sympy.factor(expr)
        sol = sympy.solve(eq, x)
        if fac != expr and len(sympy.factor_list(expr)[1]) > 1:
            steps.append(f"Factor it: {show(fac)} = 0")
            steps.append("If two things multiply to 0, one of them is 0: set each factor to 0 and solve.")
        else:
            d = b ** 2 - 4 * a * c
            steps.append(f"It doesn't factor nicely, so use the quadratic formula {x} = (-b ± √(b² - 4ac)) / 2a.")
            steps.append(f"The discriminant b² - 4ac = {show(b)}² - 4·{show(a)}·{show(c)} = {show(d)}"
                         + ("  (negative, so the answers are complex numbers)" if d < 0 else ""))
            steps.append(f"{x} = (-({show(b)}) ± √{show(d)}) / {show(2 * a)}")
        ans = " or ".join(f"{x} = {show(s)}{_decimal(s)}" for s in sol)
        steps.append(ans)
        return {"kind": "solve", "problem": f"{show(expr)} = 0", "answer": ans, "steps": steps}
    sol = sympy.solve(eq, x)
    if not sol:
        return {"kind": "solve", "problem": f"{show(eq.lhs)} = {show(eq.rhs)}", "answer": "No solution.", "steps": []}
    ans = " or ".join(f"{x} = {show(s)}{_decimal(s)}" for s in sol[:8])
    steps = [f"Start: {show(eq.lhs)} = {show(eq.rhs)}", f"Solve for {x} (rearrange and isolate {x}).", ans]
    return {"kind": "solve", "problem": f"{show(eq.lhs)} = {show(eq.rhs)}", "answer": ans, "steps": steps}


# ---- calculus -----------------------------------------------------------------------------------------------------
def _rules(f, x) -> list[str]:
    """The derivative rules a student would use for f."""
    sympy, _, _ = _sym()
    rules = []
    if f.is_Add:
        rules.append("Sum rule: take the derivative of each term separately.")
    terms = f.args if f.is_Add else (f,)
    for term in terms:
        if term.is_Mul and sum(1 for a in term.args if a.has(x)) >= 2:
            rules.append("Product rule: (uv)' = u'v + uv'.")
        if term.is_Pow and term.base.has(x) and not term.exp.has(x):
            rules.append("Power rule: d/dx xⁿ = n·xⁿ⁻¹" + (" (with the chain rule for the inside)"
                                                         if term.base != x else "") + ".")
        if any(isinstance(term, fn) or term.has(fn) for fn in (sympy.sin, sympy.cos, sympy.tan)):
            rules.append("Trig: d/dx sin u = cos u·u',  d/dx cos u = -sin u·u'.")
        if term.has(sympy.exp) or (term.is_Pow and term.base == sympy.E):
            rules.append("Exponential: d/dx eᵘ = eᵘ·u'.")
        if term.has(sympy.log):
            rules.append("Log: d/dx ln u = u'/u.")
        if term.is_Pow and term.exp.is_negative:
            rules.append("Quotient/negative power: 1/u = u⁻¹, so its derivative is -u'/u².")
    return list(dict.fromkeys(rules))


def _derivative(t: str) -> dict | None:
    sympy, _, _ = _sym()
    m = re.search(r"(?:derivative\s+of|differentiate|deriv(?:ative)?\s+|d\s*/\s*d(?P<v>[a-z])\s*(?:of\s+)?|f'\s*\(\s*x\s*\)"
                  r"\s*(?:if|for|when|of)?\s*(?:f\s*\(\s*x\s*\)\s*=)?)\s*(?P<f>.+?)(?:\s+(?:with\s+respect\s+to|wrt)\s+"
                  r"(?P<w>[a-z]))?(?:\s+at\s+[a-z]\s*=\s*(?P<at>[-\d./]+))?\s*$", t, re.I)
    if not m:
        return None
    body = re.sub(r"^(?:f\s*\(\s*x\s*\)\s*=|y\s*=)\s*", "", m.group("f").strip(), flags=re.I)
    f = _parse(body)
    x = _var(f, m.group("v") or m.group("w") or "")
    d = sympy.diff(f, x)
    ds = sympy.simplify(d)
    if len(sympy.sstr(ds)) > len(sympy.sstr(d)) + 4:
        ds = d
    steps = [f"f({x}) = {show(f)}"] + _rules(f, x)
    if f.is_Add:
        steps.append("Term by term: " + ",  ".join(f"d/d{x}[{show(a)}] = {show(sympy.diff(a, x))}" for a in f.args))
    steps.append(f"f'({x}) = {show(ds)}")
    ans = f"f'({x}) = {show(ds)}"
    if m.group("at"):
        val = ds.subs(x, _parse(m.group("at")))
        steps.append(f"At {x} = {m.group('at')}: f'({m.group('at')}) = {show(sympy.nsimplify(val))}{_decimal(val)}")
        ans = f"f'({m.group('at')}) = {show(sympy.nsimplify(val))}"
    return {"kind": "derivative", "problem": f"d/d{x} of {show(f)}", "answer": ans, "steps": steps}


def _integral(t: str) -> dict | None:
    sympy, _, _ = _sym()
    m = re.search(r"(?:integral\s+of|integrate|antiderivative\s+of|anti-derivative\s+of|∫)\s*(?P<f>.+?)"
                  r"(?:\s+d(?P<v>[a-z]))?(?:\s+(?:from|between)\s+(?P<a>[-\w./^()]+)\s+(?:to|and)\s+(?P<b>[-\w./^()]+))?"
                  r"\s*(?:d(?P<v2>[a-z]))?\s*$", t, re.I)
    if not m:
        return None
    f = _parse(m.group("f"))
    x = _var(f, m.group("v") or m.group("v2") or "")
    F = sympy.integrate(f, x)
    if F.has(sympy.Integral):
        return {"kind": "integral", "problem": f"∫ {show(f)} d{x}",
                "answer": "This one has no answer in ordinary functions (no elementary antiderivative).", "steps": []}
    steps = [f"∫ {show(f)} d{x}"]
    if f.is_Add:
        steps.append("Integrate each term separately: " +
                     ",  ".join(f"∫{show(a)} d{x} = {show(sympy.integrate(a, x))}" for a in f.args))
    elif f.is_Pow and f.base == x and f.exp != -1:
        steps.append(f"Power rule for integrals: ∫ xⁿ dx = xⁿ⁺¹/(n+1)")
    elif f == 1 / x:
        steps.append("∫ 1/x dx = ln|x|")
    else:
        try:
            from sympy.integrals.manualintegrate import integral_steps

            rule = type(integral_steps(f, x)).__name__.replace("Rule", "")
            steps.append(f"Method: {re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', rule).lower()}.")
        except Exception:  # noqa: BLE001
            pass
    if m.group("a") and m.group("b"):
        a, b = _parse(m.group("a")), _parse(m.group("b"))
        val = sympy.simplify(F.subs(x, b) - F.subs(x, a))
        steps.append(f"Antiderivative F({x}) = {show(F)}")
        steps.append(f"F({show(b)}) - F({show(a)}) = {show(sympy.simplify(F.subs(x, b)))} - "
                     f"({show(sympy.simplify(F.subs(x, a)))}) = {show(val)}{_decimal(val)}")
        return {"kind": "integral", "problem": f"∫ from {show(a)} to {show(b)} of {show(f)} d{x}",
                "answer": f"{show(val)}{_decimal(val)}", "steps": steps}
    steps.append(f"= {show(F)} + C   (C is any constant)")
    return {"kind": "integral", "problem": f"∫ {show(f)} d{x}", "answer": f"{show(F)} + C", "steps": steps}


def _limit(t: str) -> dict | None:
    sympy, _, _ = _sym()
    m = re.search(r"lim(?:it)?\s*(?:of\s+)?(?P<f>.+?)\s+as\s+(?P<v>[a-z])\s*(?:approaches|goes\s+to|tends\s+to|->|→)\s*"
                  r"(?P<a>[-+]?[\w./^]+|infinity|∞)(?P<side>\s+from\s+the\s+(?:left|right))?\s*$", t, re.I)
    if not m:
        return None
    f = _parse(m.group("f"))
    x = sympy.Symbol(m.group("v"))
    a = sympy.oo if m.group("a").lower() in ("infinity", "∞", "inf", "oo") else (
        -sympy.oo if m.group("a").lower() in ("-infinity", "-∞") else _parse(m.group("a")))
    side = "-" if m.group("side") and "left" in m.group("side").lower() else "+"
    val = sympy.limit(f, x, a, side) if m.group("side") else sympy.limit(f, x, a)
    steps = [f"lim {x}→{show(a)} of {show(f)}"]
    try:
        direct = f.subs(x, a)
        if direct.has(sympy.nan, sympy.zoo) or direct is sympy.nan:
            steps.append("Plugging in gives 0/0 or ∞/∞ (undefined), so simplify first (factor and cancel) or use "
                         "L'Hôpital's rule (take the derivative of the top and of the bottom).")
        else:
            steps.append(f"Plug in {x} = {show(a)}: the value is defined.")
    except Exception:  # noqa: BLE001
        pass
    steps.append(f"Limit = {show(val)}{_decimal(val)}")
    return {"kind": "limit", "problem": steps[0], "answer": f"{show(val)}{_decimal(val)}", "steps": steps}


def _rewrite(t: str, kind: str) -> dict | None:
    sympy, _, _ = _sym()
    body = re.sub(r"^\s*(?:please\s+)?(?:factor(?:ise|ize)?|expand|multiply\s+out|foil|simplify|reduce)\s*", "", t,
                  flags=re.I)
    f = _parse(body)
    out = {"factor": sympy.factor, "expand": sympy.expand, "simplify": sympy.simplify}[kind](f)
    tips = {"factor": "Look for a common factor first, then patterns like a² - b² = (a - b)(a + b) or two numbers "
                      "that multiply to c and add to b.",
            "expand": "Multiply every term in the first bracket by every term in the second, then combine like terms.",
            "simplify": "Factor the top and bottom, cancel what's the same, and combine like terms."}
    return {"kind": kind, "problem": show(f), "answer": show(out), "steps": [show(f), tips[kind], f"= {show(out)}"]}


def _evaluate(t: str) -> dict | None:
    t = _clean(t)  # (checked before _sym(): loading the math engine takes seconds, and most messages aren't math)
    if not re.search(r"\d", t) or re.search(r"[a-wyz]{2,}", re.sub(r"\b(?:sqrt|sin|cos|tan|log|ln|pi|exp)\b", "", t,
                                                                    flags=re.I)):
        return None
    sympy, _, _ = _sym()
    f = _parse(t)
    if f.free_symbols:
        return None
    exact = sympy.nsimplify(sympy.simplify(f)) if f.is_number else f
    return {"kind": "evaluate", "problem": show(f), "answer": f"{show(exact)}{_decimal(exact)}",
            "steps": [f"{show(f)} = {show(exact)}{_decimal(exact)}"]}


def format_answer(r: dict, teach: bool = False) -> str:
    """For the chat: the answer, and (when they want to learn or it's not a one-liner) the steps."""
    if not r:
        return ""
    if not r.get("steps") or (len(r["steps"]) <= 1 and not teach):
        return f"**{r['answer']}**"
    lines = [f"**{r['answer']}**", "", "**How to solve it:**"] if not teach else ["**Step by step:**"]
    lines += [f"{i}. {s}" for i, s in enumerate(r["steps"], 1)]
    if teach:
        lines += ["", f"**Answer: {r['answer']}**", "",
                  "Want to try one yourself? Give me a problem like it and I'll check your answer."]
    return "\n".join(lines)
