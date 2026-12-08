#!/usr/bin/env python3
# Copyright (c) 2026 Eric Parsonage
# Released under the MIT licence, whose terms are in the file LICENSE.
#
# Writes a bison grammar for a syntax that an RFC defines in ABNF, from the text of the RFC
# alone. No rule is translated by hand.
#
#     rfc_to_bison.py rfc7950.txt --section 14 --start module-stmt > published.y
#     rfc_to_bison.py rfc7950.txt --section 14 --start module-stmt --replace fix.abnf > fixed.y
#     rfc_to_bison.py rfc5234.txt --section 4 --section B.1 --start rulelist --flat > abnf.y
#
# `--section` chooses the rules, `--start` names the rule the grammar starts from and
# `--replace` names a file of ABNF rules that take the place of the rules of the same names, or
# are added: an erratum or a trial repair. `--counting` writes the same grammar with a driver
# that counts parse trees, and `--positions` prints where each chosen rule is in the RFC.
#
# Which rules. A rule is a line of the form `<indent>name =` or `<indent>name =/`, together
# with the lines after it that are not blank and are indented more deeply. A rule goes on
# across a page break when the first line after the break is indented more deeply. The footer
# of a page is the last line that is not blank before a form feed and the header is the first
# after it. The section of a rule is the last numbered or appendix heading before it. These are
# the definitions of scripts/rfc_to_lean.py of the proof that ABNF is unambiguous, apart from
# the page break.
#
# A rule that is named and not defined is taken from the core rules of RFC 5234 appendix B.1
# when it is one of them, and stops the script otherwise unless `--token` names it.
#
# Prose. A rule that the RFC defines wholly in prose, such as `< a string that matches the rule
# > < identifier-arg >`, is one bison token, PROSE_ and the name of the rule. A prose value
# inside a larger rule is a token of its own. So is a rule that `--token` names.
#
# The translation. It is applied to every rule that the start rule reaches.
#
#   1. Terminals. A terminal of the ABNF is a set of characters: a range, or one character of a
#      string, in both cases of a letter unless the string is case-sensitive. Two characters are
#      in one class when they belong to exactly the same terminal sets, and each class is one
#      bison token. A terminal set that is one class is that token. Any other is a nonterminal
#      that lists its classes.
#   2. A rule name becomes a nonterminal of the same name, with "-" written "_".
#   3. An alternation becomes bison alternatives.
#   4. Repetition. 1*X is a left-recursive list, X_plus: X | X_plus X. *X is X_plus, which may
#      be absent. n*X is n-1 copies of X and then X_plus. n*mX is n copies of X and then m-n
#      nested optional X. [X] is X, which may be absent.
#   5. Nothing derives the empty string. A concatenation is written as a chain: its first item
#      with the rest, its first item alone when the rest may be absent, and the rest alone when
#      the first item may be absent. With `--flat` it is written out once for every choice of
#      absent items, which is the rule of the first ABNF experiment and gives 32,768
#      alternatives for a statement with fifteen optional substatements. A rule that matches
#      only the empty string is not written at all.
#   6. A group or repetition that needs a name takes one from the rule it first appears in, and
#      identical groups share one name.
#
# So an empty item of a repetition and two ways of matching the empty string are not counted as
# two parses. The translation is a program and is not proved correct.

from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, NamedTuple, Sequence as Listed, Union

# A repetition with a large bound, such as *998text in RFC 5322, becomes an item nested that
# deep, and each function here that walks an item calls itself once for every level. Python
# stops at a thousand levels unless told otherwise.
sys.setrecursionlimit(20000)

# ---- where the rules are in the RFC ----

RULE_START = re.compile(r"(?P<indent>[ \t]*)(?P<name>[A-Za-z][A-Za-z0-9-]*)[ \t]*=/?(?=[ \t]|$)")
# "4.  Title", "2.2.  Title", "B.1.  Title", "Appendix B.  Title"
HEADING = re.compile(r"(?:Appendix )?(?P<number>(?:\d+|[A-Z])(?:\.\d+)*)\.[ \t]+\S")


class Line(NamedTuple):
    number: int
    start: int
    text: str
    furniture: bool

    @property
    def blank(self) -> bool:
        return self.furniture or not self.text.strip()

    @property
    def indent(self) -> int:
        return len(self.text) - len(self.text.lstrip(" \t"))


# A rule as printed. Its text is the bytes from `start_byte` up to `end_byte` without the lines
# of a page break, and the fingerprint is of those bytes as they stand in the file.
class Printed(NamedTuple):
    rule: str
    section: Union[str, None]
    start_byte: int
    end_byte: int
    start_line: int
    end_line: int
    text_sha256: str
    text: str


def lines_of(data: bytes) -> list[Line]:
    raw = data.split(b"\n")
    furniture: set[int] = set()
    for at, line in enumerate(raw):
        if b"\f" in line:
            footer = next((n for n in range(at - 1, -1, -1) if raw[n].strip()), at)
            header = next((n for n in range(at + 1, len(raw)) if raw[n].strip()), at)
            furniture |= {footer, at, header}
    lines, start = [], 0
    for at, line in enumerate(raw):
        lines.append(Line(at + 1, start, line.decode("utf-8", "replace").rstrip("\r"),
                          at in furniture))
        start += len(line) + 1
    return lines


# The last line of the rule that begins at `start`.
def last_line(lines: list[Line], start: int) -> int:
    depth, last, at = lines[start].indent, start, start + 1
    while at < len(lines):
        if not lines[at].blank and lines[at].indent > depth:
            last, at = at, at + 1
            continue
        ahead = at
        while ahead < len(lines) and lines[ahead].blank:
            ahead += 1
        crossed = any(line.furniture for line in lines[at:ahead])
        if not (crossed and ahead < len(lines) and lines[ahead].indent > depth):
            break
        at = ahead
    return last


# Every rule of the file in order, with `margin` the least indent a rule may have: one in an
# RFC, where a heading starts in the first column, and none in a file of replacements.
def printed_rules(data: bytes, margin: int = 1) -> Iterator[Printed]:
    lines = lines_of(data)
    section, until = None, -1
    for at, line in enumerate(lines):
        if line.blank or at <= until:
            continue
        if (at == 0 or lines[at - 1].blank) and (heading := HEADING.match(line.text)):
            section = heading["number"]
        rule = RULE_START.match(line.text)
        if rule and len(rule["indent"]) >= margin:
            until = last_line(lines, at)
            start, end = line.start, lines[until].start + len(lines[until].text.encode()) + 1
            text = "\n".join(l.text for l in lines[at:until + 1] if not l.blank) + "\n"
            yield Printed(rule["name"].lower(), section, start, end, line.number,
                          lines[until].number, hashlib.sha256(data[start:end]).hexdigest(), text)


def chosen_rules(data: bytes, sections: Listed[str], names: Listed[str] = ()) -> list[Printed]:
    wanted = {name.lower() for name in names}
    return [rule for rule in printed_rules(data)
            if rule.section in sections and (not wanted or rule.rule in wanted)]


# ---- what a rule is ----

@dataclass(frozen=True)
class Ref:
    name: str


# A quoted string or a numeric value: the characters in turn. A string that is not
# case-sensitive matches a letter in either case.
@dataclass(frozen=True)
class Literal:
    text: str
    sensitive: bool


@dataclass(frozen=True)
class Range:
    low: int
    high: int


@dataclass(frozen=True)
class Prose:
    text: str


# A text that the rules do not take apart: a rule or a value given in prose, or a rule named
# with `--token`. In a text it is one character, from the private-use characters.
@dataclass(frozen=True)
class Token:
    name: str
    char: str


@dataclass(frozen=True)
class Choice:
    parts: tuple[Expr, ...]


@dataclass(frozen=True)
class Sequence:
    parts: tuple[Expr, ...]


# `high` is None when the repetition has no upper bound.
@dataclass(frozen=True)
class Repeat:
    low: int
    high: Union[int, None]
    item: Expr


Expr = Union[Ref, Literal, Range, Prose, Token, Choice, Sequence, Repeat]
Rules = dict[str, Expr]


# A syntax: its rules and the rule it starts from.
class Syntax(NamedTuple):
    rules: Rules
    start: str


def parts_of(e: Expr) -> tuple[Expr, ...]:
    if isinstance(e, (Choice, Sequence)):
        return e.parts
    return (e.item,) if isinstance(e, Repeat) else ()


def refs(e: Expr) -> Iterator[str]:
    if isinstance(e, Ref):
        yield e.name
    for part in parts_of(e):
        yield from refs(part)


# ---- a reader for rule text, written by hand and not the object of study ----

class Symbol(NamedTuple):
    kind: str
    text: str


SYMBOL = re.compile(r"""\s*(?:
    (?P<name>[A-Za-z][A-Za-z0-9-]*) | (?P<defined>=/|=) | (?P<string>(?:%[si])?"[^"]*") |
    (?P<number>%[bdx][0-9A-Fa-f]+(?:(?:\.[0-9A-Fa-f]+)+|-[0-9A-Fa-f]+)?) | (?P<prose><[^>]*>) |
    (?P<repeat>[0-9]*\*[0-9]*|[0-9]+) | (?P<mark>[()\[\]/]))""", re.X)
BASES = {"b": 2, "d": 10, "x": 16}


# A line without its comment. A semicolon inside a quoted string does not begin one.
def without_comment(line: str) -> str:
    quoted = False
    for at, char in enumerate(line):
        if char == '"':
            quoted = not quoted
        elif char == ";" and not quoted:
            return line[:at]
    return line


def symbols(text: str) -> list[Symbol]:
    text = "\n".join(without_comment(line) for line in text.split("\n"))
    found, at = [], 0
    while match := SYMBOL.match(text, at):
        found.append(Symbol(match.lastgroup, match.group(match.lastgroup)))
        at = match.end()
    if text[at:].strip():
        raise ValueError("cannot read: " + repr(text[at:at + 40]))
    return found


class Definition(NamedTuple):
    name: str
    adds: bool
    body: Expr


class Reader:
    def __init__(self, text: str):
        self.symbols, self.at = symbols(text), 0

    def next(self) -> Symbol:
        self.at += 1
        return self.symbols[self.at - 1]

    def ahead(self, mark: str) -> bool:
        return self.at < len(self.symbols) and self.symbols[self.at] == Symbol("mark", mark)

    def expect(self, mark: str) -> None:
        assert self.next() == Symbol("mark", mark), self.symbols[self.at - 1]

    def rule(self) -> Definition:
        name, defined = self.next(), self.next()
        assert name.kind == "name" and defined.kind == "defined", (name, defined)
        body = self.choice()
        assert self.at == len(self.symbols), self.symbols[self.at:]
        return Definition(name.text.lower(), defined.text == "=/", body)

    def choice(self) -> Expr:
        parts = [self.sequence()]
        while self.ahead("/"):
            self.next()
            parts.append(self.sequence())
        return parts[0] if len(parts) == 1 else Choice(tuple(parts))

    def sequence(self) -> Expr:
        parts = []
        while self.at < len(self.symbols) and not any(self.ahead(m) for m in "/)]"):
            parts.append(self.repetition())
        return parts[0] if len(parts) == 1 else Sequence(tuple(parts))

    def repetition(self) -> Expr:
        low, high = 1, 1
        if self.symbols[self.at].kind == "repeat":
            bounds = self.next().text
            if "*" in bounds:
                least, most = bounds.split("*")
                low, high = int(least or 0), (int(most) if most else None)
            else:
                low = high = int(bounds)
        item = self.element()
        return item if (low, high) == (1, 1) else Repeat(low, high, item)

    def element(self) -> Expr:
        kind, text = self.next()
        if kind == "name":
            return Ref(text.lower())
        if kind == "string":
            return Literal(text[text.index('"') + 1:-1], text.startswith("%s"))
        if kind == "number":
            base, body = BASES[text[1]], text[2:]
            if "-" in body:
                low, high = body.split("-")
                return Range(int(low, base), int(high, base))
            return Literal("".join(chr(int(value, base)) for value in body.split(".")), True)
        if kind == "prose":
            return Prose(text)
        if text == "(":
            body = self.choice()
            self.expect(")")
            return body
        if text == "[":
            body = self.choice()
            self.expect("]")
            return Repeat(0, 1, body)
        raise ValueError(text)


def read_rule(text: str) -> Definition:
    return Reader(text).rule()


# ---- a syntax from an RFC ----

# The core rules of RFC 5234 appendix B.1, for an RFC that names them and does not state them.
CORE = """
 ALPHA = %x41-5A / %x61-7A
 BIT = "0" / "1"
 CHAR = %x01-7F
 CR = %x0D
 CRLF = CR LF
 CTL = %x00-1F / %x7F
 DIGIT = %x30-39
 DQUOTE = %x22
 HEXDIG = DIGIT / "A" / "B" / "C" / "D" / "E" / "F"
 HTAB = %x09
 LF = %x0A
 LWSP = *(WSP / CRLF WSP)
 OCTET = %x00-FF
 SP = %x20
 VCHAR = %x21-7E
 WSP = SP / HTAB
"""
FIRST_TOKEN = 0xE000


def define(rules: Rules, texts: Listed[str], replace: bool) -> None:
    for text in texts:
        name, adds, body = read_rule(text)
        if adds:
            old = rules[name]
            rules[name] = Choice((*(old.parts if isinstance(old, Choice) else (old,)), body))
        elif name in rules and not replace:
            raise ValueError(f"the rule {name} is defined twice")
        else:
            rules[name] = body


def wholly_prose(e: Expr) -> bool:
    return isinstance(e, Prose) or (isinstance(e, Sequence)
                                    and all(isinstance(part, Prose) for part in e.parts))


# The rules with each rule that is wholly prose, each prose value inside a rule and each rule
# of `named` made a token.
def with_tokens(rules: Rules, named: Listed[str]) -> Rules:
    made = 0

    def token(name: str) -> Token:
        nonlocal made
        made += 1
        return Token(name, chr(FIRST_TOKEN + made - 1))

    def inside(e: Expr, rule: str, seen: list[int]) -> Expr:
        if isinstance(e, Prose):
            seen.append(1)
            return token(f"{rule}-{len(seen)}")
        if isinstance(e, Choice):
            return Choice(tuple(inside(part, rule, seen) for part in e.parts))
        if isinstance(e, Sequence):
            return Sequence(tuple(inside(part, rule, seen) for part in e.parts))
        if isinstance(e, Repeat):
            return Repeat(e.low, e.high, inside(e.item, rule, seen))
        return e

    found = {}
    for name, body in rules.items():
        whole = name in named or wholly_prose(body)
        found[name] = token(name) if whole else inside(body, name, [])
    return found


# The rules that the start rule reaches, in the order they are stated.
def reachable(syntax: Syntax) -> Rules:
    reached, waiting = set(), [syntax.start]
    while waiting:
        name = waiting.pop()
        if name not in reached:
            reached.add(name)
            waiting.extend(refs(syntax.rules[name]))
    return {name: body for name, body in syntax.rules.items() if name in reached}


def tokens(rules: Rules) -> dict[str, str]:
    found: dict[str, str] = {}

    def collect(e: Expr) -> None:
        if isinstance(e, Token):
            found[e.name] = e.char
        for part in parts_of(e):
            collect(part)

    for body in rules.values():
        collect(body)
    return found


# The syntax that the chosen sections of an RFC define, with the rules of each file of
# `replacements` put in place in turn.
def syntax_of(rfc: Path, sections: Listed[str], start: str, replacements: Listed[Path] = (),
              named_tokens: Listed[str] = (), only: Listed[str] = ()) -> Syntax:
    rules: Rules = {}
    define(rules, [rule.text for rule in chosen_rules(rfc.read_bytes(), sections, only)], False)
    for path in replacements:
        define(rules, [rule.text for rule in printed_rules(path.read_bytes(), margin=0)], True)
    named = [name.lower() for name in named_tokens]
    for name in named:
        rules.setdefault(name, Prose(name))
    core: Rules = {}
    define(core, [rule.text for rule in printed_rules(CORE.encode())], False)
    start = start.lower()
    while missing := {name for body in rules.values() for name in refs(body)} - set(rules):
        unknown = sorted(missing - set(core))
        if unknown:
            raise ValueError("rules named and not defined: " + ", ".join(unknown))
        rules.update({name: core[name] for name in core if name in missing})
    if start not in rules:
        raise ValueError(f"the start rule {start} is not among the chosen rules")
    return Syntax(with_tokens(rules, named), start)


# A text written with the name of a token in angle brackets where the token stands, as
# `module <identifier-arg-str>{...}`, and the same text as the counters read it.
def text_of(source: str, rules: Rules) -> str:
    chars = tokens(rules)
    return re.sub(r"<([a-z0-9-]+)>", lambda match: chars[match.group(1)], source)


def source_of(text: str, rules: Rules) -> str:
    names = {char: f"<{name}>" for name, char in tokens(rules).items()}
    shown = "".join(names.get(char, char) for char in text)
    return shown.replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")


# ---- the rules in the forms that bison has ----

NAMES = {9: "HTAB", 10: "LF", 13: "CR", 32: "SP", 34: "DQUOTE", 37: "PERCENT", 40: "LPAREN",
         41: "RPAREN", 42: "STAR", 43: "PLUS", 45: "DASH", 46: "DOT", 47: "SLASH", 58: "COLON",
         59: "SEMI", 60: "LANGLE", 61: "EQUALS", 62: "RANGLE", 91: "LBRACKET", 93: "RBRACKET",
         95: "UNDERSCORE", 123: "LBRACE", 124: "BAR", 125: "RBRACE"}


# A terminal: a set of character values.
@dataclass(frozen=True)
class Chars:
    values: frozenset[int]


@dataclass(frozen=True)
class Name:
    rule: str


@dataclass(frozen=True)
class Row:
    parts: tuple[Item, ...]


@dataclass(frozen=True)
class Pick:
    parts: tuple[Item, ...]


# One or more of an item.
@dataclass(frozen=True)
class Plus:
    item: Item


# An item that may be absent.
@dataclass(frozen=True)
class Maybe:
    item: Item


Item = Union[Chars, Name, Row, Pick, Plus, Maybe]
Alternative = list[str]


def lower(e: Expr) -> Item:
    if isinstance(e, Ref):
        return Name(e.name)
    if isinstance(e, Range):
        return Chars(frozenset(range(e.low, e.high + 1)))
    if isinstance(e, Token):
        return Chars(frozenset([ord(e.char)]))
    if isinstance(e, Literal):
        sets = [Chars(spellings(char, e.sensitive)) for char in e.text]
        return sets[0] if len(sets) == 1 else Row(tuple(sets))
    if isinstance(e, Choice):
        return Pick(tuple(lower(part) for part in e.parts))
    if isinstance(e, Sequence):
        return Row(tuple(lower(part) for part in e.parts))
    if isinstance(e, Repeat):
        return repeated(e.low, e.high, lower(e.item))
    raise ValueError(f"cannot translate {e!r}")


def spellings(char: str, sensitive: bool) -> frozenset[int]:
    if sensitive or not char.isalpha():
        return frozenset([ord(char)])
    return frozenset([ord(char.lower()), ord(char.upper())])


def repeated(low: int, high: Union[int, None], item: Item) -> Item:
    if high == 0:
        return Row(())
    if high is None:
        items = (Maybe(Plus(item)),) if low == 0 else (item,) * (low - 1) + (Plus(item),)
    else:
        tail = None
        for _ in range(high - low):
            tail = Maybe(item) if tail is None else Maybe(Row((item, tail)))
        items = (item,) * low + ((tail,) if tail else ())
    return items[0] if len(items) == 1 else Row(items)


def items_of(item: Item) -> tuple[Item, ...]:
    if isinstance(item, (Row, Pick)):
        return item.parts
    return (item.item,) if isinstance(item, (Plus, Maybe)) else ()


def terminals(item: Item) -> Iterator[frozenset[int]]:
    if isinstance(item, Chars):
        yield item.values
    for part in items_of(item):
        yield from terminals(part)


# The runs of consecutive values in a sorted list.
def runs(values: list[int]) -> list[tuple[int, int]]:
    found: list[tuple[int, int]] = []
    for value in values:
        if found and found[-1][1] == value - 1:
            found[-1] = (found[-1][0], value)
        else:
            found.append((value, value))
    return found


# The name of a rule in bison. Bison keeps the name `error` for itself, so a rule of that name
# is given a capital letter, which no other rule has: the reader puts every name in lower case.
def nonterminal(rule: str) -> str:
    return "Error" if rule == "error" else rule.replace("-", "_")


class Grammar:
    def __init__(self, syntax: Syntax, flat: bool = False):
        self.start, self.flat = syntax.start, flat
        self.rules = {name: lower(body) for name, body in reachable(syntax).items()}
        self.names = {**NAMES, **{ord(char): "PROSE_" + nonterminal(name)
                                  for name, char in tokens(syntax.rules).items()}}
        self.reach: list[str] = []
        self.visit(self.start)
        self.classify()
        self.find_empty()
        self.out: dict[str, Union[list[Alternative], None]] = {}
        self.helper: dict[Item, str] = {}
        self.order: list[str] = []
        self.numbered: dict[str, int] = {}
        for name in self.reach:
            self.current = name
            self.out[nonterminal(name)] = self.alternatives(self.rules[name])
            self.order.append(nonterminal(name))
        self.remove_empty()

    # The rules in the order that the start rule first reaches them.
    def visit(self, name: str) -> None:
        if name not in self.reach:
            self.reach.append(name)
            self.visit_names(self.rules[name])

    def visit_names(self, item: Item) -> None:
        if isinstance(item, Name):
            self.visit(item.rule)
        for part in items_of(item):
            self.visit_names(part)

    # Rule 1: the classes of characters, and the token of each.
    def classify(self) -> None:
        sets = sorted({s for name in self.reach for s in terminals(self.rules[name])}, key=sorted)
        groups: dict[tuple[bool, ...], list[int]] = {}
        for value in sorted(frozenset().union(*sets)):
            groups.setdefault(tuple(value in s for s in sets), []).append(value)
        self.classes = sorted(groups.values())
        self.token_of: dict[int, str] = {}
        self.tokens: list[str] = []
        for members in self.classes:
            if len(members) == 1:
                token = self.names.get(members[0], f"x{members[0]:02X}")
            else:
                token = "x" + "_".join(f"{a:02X}" if a == b else f"{a:02X}to{b:02X}"
                                       for a, b in runs(members))
            self.tokens.append(token)
            self.token_of.update(dict.fromkeys(members, token))

    def find_empty(self) -> None:
        self.empty = dict.fromkeys(self.reach, False)
        changed = True
        while changed:
            changed = False
            for name in self.reach:
                if self.nullable(self.rules[name]) != self.empty[name]:
                    self.empty[name], changed = not self.empty[name], True

    def nullable(self, item: Item) -> bool:
        if isinstance(item, Chars):
            return False
        if isinstance(item, Name):
            return self.empty[item.rule]
        if isinstance(item, Row):
            return all(self.nullable(part) for part in item.parts)
        if isinstance(item, Pick):
            return any(self.nullable(part) for part in item.parts)
        return isinstance(item, Maybe) or self.nullable(item.item)

    def fresh(self, kind: str) -> str:
        self.numbered[self.current] = self.numbered.get(self.current, 0) + 1
        return f"{nonterminal(self.current)}_{kind}{self.numbered[self.current]}"

    # One bison symbol for the matches of an item that are not empty.
    def symbol(self, item: Item) -> str:
        if isinstance(item, Name):
            return nonterminal(item.rule)
        if isinstance(item, Maybe):
            return self.symbol(item.item)
        classes: list[str] = []
        if isinstance(item, Chars):
            classes = sorted({self.token_of[value] for value in item.values},
                             key=self.tokens.index)
            if len(classes) == 1:
                return classes[0]
        if item in self.helper:
            return self.helper[item]
        if isinstance(item, Chars):
            name = self.fresh("set")
            self.helper[item] = name
            self.out[name] = [[token] for token in classes]
        elif isinstance(item, Plus):
            one = self.symbol(item.item)
            name = one + "_plus" if one + "_plus" not in self.out else self.fresh("plus")
            self.helper[item] = name
            self.out[name] = [[one], [name, one]]
        else:
            name = self.fresh("group")
            self.helper[item] = name
            self.out[name] = None
            self.out[name] = self.alternatives(item)
        self.order.append(name)
        return name

    # The bison alternatives for the matches of an item that are not empty.
    def alternatives(self, item: Item) -> list[Alternative]:
        if isinstance(item, Pick):
            return [found for part in item.parts for found in self.alternatives(part)]
        if isinstance(item, Maybe):
            return self.alternatives(item.item)
        if isinstance(item, Row):
            return self.every_choice(item.parts) if self.flat else self.chain(item.parts)
        return [[self.symbol(item)]]

    # Rule 5: the first item with the rest, the first item alone, the rest alone.
    def chain(self, parts: tuple[Item, ...]) -> list[Alternative]:
        if not parts:
            return []
        if len(parts) == 1:
            return [[self.symbol(parts[0])]]
        first, rest = parts[0], parts[1:]
        head = self.symbol(first)
        tail = self.symbol(rest[0]) if len(rest) == 1 else self.symbol(Row(rest))
        found = [[head, tail]]
        if all(self.nullable(part) for part in rest):
            found.append([head])
        if self.nullable(first):
            found.append([tail])
        return found

    # Rule 5 with `--flat`: one alternative for every choice of absent items.
    def every_choice(self, parts: tuple[Item, ...]) -> list[Alternative]:
        choices = [[self.symbol(part)] + ([None] if self.nullable(part) else [])
                   for part in parts]
        return [[name for name in pick if name]
                for pick in itertools.product(*choices) if any(pick)]

    # A name with no alternative matches only the empty string. It is not written, and every
    # alternative that needs a match of it that is not empty is removed: the alternative without
    # it is there already.
    def remove_empty(self) -> None:
        dead: set[str] = set()
        while new := {name for name, found in self.out.items() if not found} - dead:
            dead |= new
            for name, found in self.out.items():
                self.out[name] = [alternative for alternative in found
                                  if not set(alternative) & dead]
        for name in dead:
            del self.out[name]
        self.order = [name for name in self.order if name not in dead]
        self.reach = [name for name in self.reach if nonterminal(name) not in dead]

    # The grammar alone, or with `counting` the same grammar with a driver that counts parse
    # trees: the value of a rule is the product of the counts of its parts, and the counts of
    # two parses of one stretch of text are added.
    def text(self, title: str, counting: bool = False) -> str:
        lines = [f"/* {title}",
                 "   Generated by rfc_to_bison.py from the pinned RFC text. Do not edit. */"]
        if counting:
            lines += COUNTING_HEAD
        lines += ["%token " + " ".join(self.tokens[at:at + 8])
                  for at in range(0, len(self.tokens), 8)]
        lines += ["%start top" if counting else f"%start {nonterminal(self.start)}", "%%"]
        if counting:
            lines.append(f"top: {nonterminal(self.start)} {{ result = $1; }} ;")
        written: set[str] = set()
        for name in [nonterminal(rule) for rule in self.reach] + self.order:
            if name not in written:
                written.add(name)
                found = [self.written(alternative, counting) for alternative in self.out[name]]
                lines.append(f"{name}:\n    " + "\n  | ".join(found) + "\n  ;")
        lines.append("%%")
        if counting:
            lines += COUNTING_TAIL
        return "\n".join(lines) + "\n"

    @staticmethod
    def written(alternative: Alternative, counting: bool) -> str:
        if not counting:
            return " ".join(alternative)
        product = " * ".join(f"${n}" for n in range(1, len(alternative) + 1))
        return " ".join(alternative) + " { $$ = cap(" + product + "); } %merge <add>"


COUNTING_HEAD = [
    "%glr-parser", "%define api.value.type {long}", "%{", "#include <stdio.h>",
    "int yylex(void); void yyerror(const char *s) { (void)s; }", "static long result;",
    "static long cap(long v) { return v > 1000000 ? 1000000 : v; }",
    "static long add(long a, long b) { return cap(a + b); }", "%}"]
COUNTING_TAIL = [
    "static int buf[1<<16], n, p;",
    "int yylex(void) { yylval = 1; return p < n ? buf[p++] : 0; }",
    "int main(void) { int c, v = 0, have = 0; n = 0;",
    "  while ((c = getchar()) != EOF) {",
    "    if (c >= '0' && c <= '9') { v = v*10 + c - '0'; have = 1; }",
    "    else { if (have) buf[n++] = v; v = 0; have = 0;",
    "      if (c == '\\n') { p = 0; result = 0; "
    "printf(\"%ld\\n\", yyparse() == 0 ? result : 0L); n = 0; } } }",
    "  return 0; }"]


def title_of(rfc: Path, sections: Listed[str], start: str, replacements: Listed[Path]) -> str:
    name = re.sub(r"^rfc(?=\d)", "RFC ", rfc.stem)
    places = " and ".join(("appendix " if section[0].isalpha() else "section ") + section
                          for section in sections)
    title = f"The ABNF rules of {name} {places}, from {start}"
    if not replacements:
        return title + ", as published."
    return f"{title}, with the rules of {', '.join(path.name for path in replacements)}."


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Write a bison grammar for a syntax that an RFC defines in ABNF.")
    parser.add_argument("rfc", type=Path, help="the RFC text file")
    parser.add_argument("--section", action="append", required=True,
                        help="take the rules of this section; may be repeated")
    parser.add_argument("--rule", action="append", default=[],
                        help="take only the rules of this name; may be repeated")
    parser.add_argument("--start", help="the rule the grammar starts from")
    parser.add_argument("--replace", type=Path, action="append", default=[],
                        help="a file of ABNF rules to put in place; may be repeated")
    parser.add_argument("--token", action="append", default=[],
                        help="make this rule one token; may be repeated")
    parser.add_argument("--flat", action="store_true",
                        help="write a concatenation out once for every choice of absent items")
    parser.add_argument("--counting", action="store_true",
                        help="add the driver that counts parse trees")
    parser.add_argument("--positions", action="store_true",
                        help="print where each chosen rule is in the RFC, and no grammar")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    if args.positions:
        writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
        writer.writerow(Printed._fields[:-1])
        writer.writerows(rule[:-1] for rule in
                         chosen_rules(args.rfc.read_bytes(), args.section, args.rule))
    elif not args.start:
        sys.exit("error: --start names the rule the grammar starts from")
    else:
        try:
            syntax = syntax_of(args.rfc, args.section, args.start, args.replace, args.token,
                               args.rule)
        except ValueError as error:
            sys.exit(f"error: {error}")
        title = title_of(args.rfc, args.section, syntax.start, args.replace)
        sys.stdout.write(Grammar(syntax, args.flat).text(title, args.counting))
