"""Template expressions for playbooks: a small, Jinja2-shaped ``{{ expr }}`` language.

Jinja2 is not a dependency and ``eval()`` is never called on playbook input:
expressions are tokenised, parsed into a tuple AST by recursive descent, and
walked. Anything outside the grammar is a hard error at lint time — an
unsupported expression is never degraded into an empty string.
"""

from __future__ import annotations

import re

# A deliberately small, Jinja2-shaped expression language. Jinja2 is NOT a
# dependency and eval() is never called on playbook input: expressions are
# tokenised, parsed into a tuple AST by recursive descent, and walked.
#
#   expr     := ternary
#   ternary  := or [ 'if' or 'else' ternary ]
#   or       := and { 'or' and }
#   and      := not { 'and' not }
#   not      := 'not' not | cmp
#   cmp      := add [ ('=='|'!='|'<'|'<='|'>'|'>=') add ]
#   add      := mul { ('+'|'-') mul }
#   mul      := unary { ('*'|'//'|'%') unary }
#   unary    := '-' unary | postfix
#   postfix  := primary { '.' NAME | '|' NAME [ '(' [expr {',' expr}] ')' ] }
#   primary  := STR | NUMBER | true|false|none | NAME | '(' expr ')'
#
# Filters bind tighter than every operator, matching Jinja, so
# `not auto_approve | default(false)` is `not (auto_approve | default(false))`.
# Anything outside this grammar is a hard error at LINT time — shiftmule never
# degrades an unsupported expression into an empty string.

class TemplateError(Exception):
    pass


class _Undefined:
    """A name that was never supplied. Falsy; explodes if rendered."""

    __slots__ = ("name",)

    def __init__(self, name):
        self.name = name

    def __bool__(self):
        return False

    def __repr__(self):
        return "undefined(%s)" % self.name


_TOKEN_RE = re.compile(r"""
    (?P<ws>\s+)
  | (?P<str>'[^'\\]*(?:\\.[^'\\]*)*'|"[^"\\]*(?:\\.[^"\\]*)*")
  | (?P<num>\d+\.\d+|\d+)
  | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<op>==|!=|<=|>=|//|[|().,+\-*/%<>])
""", re.VERBOSE)

_KEYWORDS = {"and", "or", "not", "if", "else"}
_CONSTANTS = {
    "true": True, "True": True, "false": False, "False": False,
    "none": None, "None": None, "null": None,
}


def _tokenize(src):
    toks, pos = [], 0
    while pos < len(src):
        m = _TOKEN_RE.match(src, pos)
        if not m:
            raise TemplateError("unexpected character %r at offset %d" % (src[pos], pos))
        pos = m.end()
        kind = m.lastgroup
        if kind == "ws":
            continue
        text = m.group()
        if kind == "str":
            toks.append(("str", text[1:-1].replace("\\'", "'").replace('\\"', '"')))
        elif kind == "num":
            toks.append(("num", float(text) if "." in text else int(text)))
        elif kind == "name":
            toks.append(("kw" if text in _KEYWORDS else "name", text))
        else:
            toks.append(("op", text))
    toks.append(("end", None))
    return toks


class _Parser:
    def __init__(self, src):
        self.src = src
        self.toks = _tokenize(src)
        self.i = 0

    def peek(self):
        return self.toks[self.i]

    def next(self):
        t = self.toks[self.i]
        self.i += 1
        return t

    def accept(self, kind, text=None):
        k, v = self.peek()
        if k == kind and (text is None or v == text):
            self.i += 1
            return True
        return False

    def expect(self, kind, text=None):
        if not self.accept(kind, text):
            k, v = self.peek()
            raise TemplateError(
                "expected %s in %r but found %r" % (text or kind, self.src, v if v is not None else "end of expression"))

    def parse(self):
        node = self.ternary()
        if self.peek()[0] != "end":
            raise TemplateError("trailing input %r in %r" % (self.peek()[1], self.src))
        return node

    def ternary(self):
        node = self.or_()
        if self.accept("kw", "if"):
            test = self.or_()
            self.expect("kw", "else")
            return ("cond", test, node, self.ternary())
        return node

    def or_(self):
        node = self.and_()
        while self.accept("kw", "or"):
            node = ("or", node, self.and_())
        return node

    def and_(self):
        node = self.not_()
        while self.accept("kw", "and"):
            node = ("and", node, self.not_())
        return node

    def not_(self):
        if self.accept("kw", "not"):
            return ("not", self.not_())
        return self.cmp_()

    def cmp_(self):
        node = self.add()
        k, v = self.peek()
        if k == "op" and v in ("==", "!=", "<", "<=", ">", ">="):
            self.next()
            return ("bin", v, node, self.add())
        return node

    def add(self):
        node = self.mul()
        while True:
            k, v = self.peek()
            if k == "op" and v in ("+", "-"):
                self.next()
                node = ("bin", v, node, self.mul())
            else:
                return node

    def mul(self):
        node = self.unary()
        while True:
            k, v = self.peek()
            if k == "op" and v in ("*", "//", "%"):
                self.next()
                node = ("bin", v, node, self.unary())
            else:
                return node

    def unary(self):
        if self.accept("op", "-"):
            return ("neg", self.unary())
        return self.postfix()

    def postfix(self):
        node = self.primary()
        while True:
            if self.accept("op", "."):
                k, v = self.next()
                if k != "name":
                    raise TemplateError("expected an attribute name after '.' in %r" % self.src)
                node = ("attr", node, v)
            elif self.accept("op", "|"):
                k, v = self.next()
                if k != "name":
                    raise TemplateError("expected a filter name after '|' in %r" % self.src)
                if v not in FILTERS:
                    raise TemplateError(
                        "unsupported filter %r in %r (supported: %s)" % (v, self.src, ", ".join(sorted(FILTERS))))
                args = []
                if self.accept("op", "("):
                    if not self.accept("op", ")"):
                        args.append(self.ternary())
                        while self.accept("op", ","):
                            args.append(self.ternary())
                        self.expect("op", ")")
                node = ("filter", v, node, args)
            else:
                return node

    def primary(self):
        k, v = self.next()
        if k == "str":
            return ("lit", v)
        if k == "num":
            return ("lit", v)
        if k == "name":
            if v in _CONSTANTS:
                return ("lit", _CONSTANTS[v])
            return ("name", v)
        if k == "op" and v == "(":
            node = self.ternary()
            self.expect("op", ")")
            return node
        raise TemplateError("unexpected %r in %r" % (v if v is not None else "end of expression", self.src))


def parse_expr(src):
    return _Parser(src).parse()


# -------------------------------------------------------------------- filters
def _f_default(value, fallback="", boolean=False):
    if isinstance(value, _Undefined):
        return fallback
    if boolean and not value:
        return fallback
    return value


def _f_require(value, *_):
    if isinstance(value, _Undefined):
        raise TemplateError("variable %r is required but was never set" % value.name)
    return value


FILTERS = {
    "default": _f_default,
    "d": _f_default,
    "bool": lambda v, *_: bool(_f_require(v)),
    "int": lambda v, *_: int(_f_require(v)),
    "string": lambda v, *_: stringify(_f_require(v)),
    "lower": lambda v, *_: stringify(_f_require(v)).lower(),
    "upper": lambda v, *_: stringify(_f_require(v)).upper(),
    "trim": lambda v, *_: stringify(_f_require(v)).strip(),
    "length": lambda v, *_: len(_f_require(v)),
}


def _defined(value, where):
    if isinstance(value, _Undefined):
        raise TemplateError(
            "undefined variable %r used in %s — pass --var %s=... , add it to vars:, "
            "or guard it with | default(...)" % (value.name, where, value.name))
    return value


def eval_expr(node, ctx, where="expression"):
    kind = node[0]
    if kind == "lit":
        return node[1]
    if kind == "name":
        return ctx[node[1]] if node[1] in ctx else _Undefined(node[1])
    if kind == "attr":
        base = _defined(eval_expr(node[1], ctx, where), where)
        if isinstance(base, dict):
            if node[2] not in base:
                raise TemplateError("%r has no attribute %r in %s" % (node[1], node[2], where))
            return base[node[2]]
        raise TemplateError("cannot take .%s of a non-mapping value in %s" % (node[2], where))
    if kind == "filter":
        return FILTERS[node[1]](eval_expr(node[2], ctx, where),
                                *[eval_expr(a, ctx, where) for a in node[3]])
    if kind == "not":
        return not eval_expr(node[1], ctx, where)
    if kind == "neg":
        return -_defined(eval_expr(node[1], ctx, where), where)
    if kind == "and":
        left = eval_expr(node[1], ctx, where)
        return eval_expr(node[2], ctx, where) if left else left
    if kind == "or":
        left = eval_expr(node[1], ctx, where)
        return left if left else eval_expr(node[2], ctx, where)
    if kind == "cond":
        return eval_expr(node[2] if eval_expr(node[1], ctx, where) else node[3], ctx, where)
    if kind == "bin":
        op = node[1]
        left = _defined(eval_expr(node[2], ctx, where), where)
        right = _defined(eval_expr(node[3], ctx, where), where)
        try:
            if op == "==":
                return left == right
            if op == "!=":
                return left != right
            if op == "<":
                return left < right
            if op == "<=":
                return left <= right
            if op == ">":
                return left > right
            if op == ">=":
                return left >= right
            if op == "+":
                return left + right
            if op == "-":
                return left - right
            if op == "*":
                return left * right
            if op == "//":
                return left // right
            if op == "%":
                return left % right
        except TypeError as exc:
            raise TemplateError("cannot compute %r %s %r in %s (%s)" % (left, op, right, where, exc))
    raise TemplateError("internal: unhandled node %r" % (kind,))  # pragma: no cover


# ------------------------------------------------------------------ rendering
_TMPL_RE = re.compile(r"\{\{(.*?)\}\}", re.S)


def stringify(value):
    """Render a value the way a shell command wants to see it."""
    if value is None:
        return ""
    if value is True:
        return "true"
    if value is False:
        return "false"
    return str(value)


def has_template(text):
    return isinstance(text, str) and "{{" in text


def render(text, ctx, where="playbook"):
    """Substitute every {{ expr }}. A string that is nothing but one
    expression keeps its native type (so `when: "{{ flag }}"` stays a bool)."""
    if not isinstance(text, str) or "{{" not in text:
        return text
    # The native-type fast path applies ONLY when the string is exactly one
    # expression. fullmatch() alone is not enough: _TMPL_RE is non-greedy, but
    # fullmatch forces it to span the whole string, so "{{ a }}\n{{ b }}" matched
    # with group(1) = " a }}\n{{ b " and blew up in the expression parser. Require
    # a single match that covers the whole stripped string.
    stripped = text.strip()
    found = list(_TMPL_RE.finditer(stripped))
    if len(found) == 1 and found[0].start() == 0 and found[0].end() == len(stripped):
        return _defined(eval_expr(parse_expr(found[0].group(1).strip()), ctx, where), where)

    def sub(m):
        return stringify(_defined(eval_expr(parse_expr(m.group(1).strip()), ctx, where), where))

    return _TMPL_RE.sub(sub, text)


def render_deep(obj, ctx, where="playbook"):
    if isinstance(obj, str):
        return render(obj, ctx, where)
    if isinstance(obj, list):
        return [render_deep(o, ctx, where) for o in obj]
    if isinstance(obj, dict):
        return {k: render_deep(v, ctx, where) for k, v in obj.items()}
    return obj


def coerce_scalar(text):
    """--var and environment values arrive as strings. Coerce the obvious
    literals so `--var auto_approve=false` is falsy rather than a truthy
    non-empty string."""
    low = text.strip().lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    if low in ("none", "null", ""):
        return None if low != "" else ""
    try:
        return int(text)
    except ValueError:
        return text
