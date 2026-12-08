#!/usr/bin/env python3
# Copyright (c) 2026 Eric Parsonage
# Released under the MIT licence, whose terms are in the file LICENSE.
#
# The grammars inside the strings. RFC 7950 defines 33 rules of section 14 in prose, each as a
# string that matches a rule it names, and the stages of yang.py take each as one token. The
# rules those strings must match are therefore reached from no statement and are in no stage.
# Here each is a grammar of its own, started from the rule the prose names. So is each rule of
# section 14 that nothing reaches at all.
#
#     python3 inner.py COUNT
#
# It writes the bison grammar of each into generated/inner/ and prints, for each, the call of
# rfc_to_bison.py that writes the same file, the conflicts bison reports, the places where the
# rules match nothing in two ways, and the parse trees of COUNT random texts written from its
# rules. Each text is counted twice: by the tree counter of trees.py, and by the generated
# grammar run as a GLR parser.
#
# One prose rule names a rule of another RFC, a URI of RFC 3986. That grammar is taken from
# appendix A of that RFC, as published and with one trial repair.
#
# A search that finds no text with two trees shows that none was found among the texts written.
# It does not show that the grammar has none.

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

import empty
import glr
import rfc_to_bison
import search
import trees
import yang
from rfc_to_bison import Rules, Sequence, Syntax, reachable, refs, source_of

GENERATED = yang.HERE / "generated" / "inner"
RFC3986 = yang.HERE / "sources/rfc/rfc3986.txt"
HOST = yang.HERE / "repairs/rfc3986/host.abnf"


# One grammar: the RFC and the sections that hold its rules, the rule it starts from, the prose
# rules of RFC 7950 that name that rule, and the trial repairs put in place. `name` names its
# files.
class Inner(NamedTuple):
    name: str
    rfc: Path
    sections: tuple[str, ...]
    start: str
    named_by: tuple[str, ...] = ()
    repairs: tuple[Path, ...] = ()


# What the prose of RFC 7950 names and another RFC defines. A name that is neither a rule of
# section 14 nor listed here stops the script.
OUTSIDE = {"uri in rfc 3986": [Inner("uri", RFC3986, ("A",), "uri"),
                               Inner("uri-repaired", RFC3986, ("A",), "uri", repairs=(HOST,))]}


# What each prose rule of section 14 says its string matches, which is the last of its prose
# values: for each such name, the prose rules that give it.
def named() -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for printed in rfc_to_bison.chosen_rules(yang.RFC.read_bytes(), yang.SECTIONS):
        name, _, body = rfc_to_bison.read_rule(printed.text)
        if rfc_to_bison.wholly_prose(body):
            last = body.parts[-1] if isinstance(body, Sequence) else body
            found.setdefault(last.text.strip("<> ").lower(), []).append(name)
    return found


def reached_from(rules: Rules, starts: list[str]) -> set[str]:
    return {name for start in starts for name in reachable(Syntax(rules, start))}


# The rules of section 14 that neither the statements nor the strings reach and that no other
# such rule names. Each starts a grammar that nothing uses.
def unused(rules: Rules, starts: list[str]) -> list[str]:
    left = [name for name in rules if name not in reached_from(rules, [yang.START, *starts])]
    inside = {ref for name in left for ref in refs(rules[name])}
    return [name for name in left if name not in inside]


def inners() -> list[Inner]:
    rules = yang.syntax().rules
    sections = tuple(yang.SECTIONS)
    found: list[Inner] = []
    for rule, prose in named().items():
        if rule in rules:
            found.append(Inner(rule, yang.RFC, sections, rule, tuple(prose)))
        else:
            found.extend(inner._replace(named_by=tuple(prose)) for inner in OUTSIDE[rule])
    starts = [inner.start for inner in found if inner.rfc == yang.RFC]
    found.extend(Inner(rule, yang.RFC, sections, rule) for rule in unused(rules, starts))
    return found


def syntax(inner: Inner) -> Syntax:
    return rfc_to_bison.syntax_of(inner.rfc, inner.sections, inner.start, inner.repairs)


def title(inner: Inner) -> str:
    return rfc_to_bison.title_of(inner.rfc, inner.sections, inner.start, inner.repairs)


def command(inner: Inner) -> str:
    places = "".join(f" --section {section}" for section in inner.sections)
    replaced = "".join(f" --replace {path.relative_to(yang.HERE)}" for path in inner.repairs)
    return (f"./rfc_to_bison.py sources/rfc/{inner.rfc.name}{places} --start {inner.start}"
            f"{replaced} > generated/inner/{inner.name}.y")


def described(inner: Inner) -> str:
    source = "" if inner.rfc == yang.RFC else f" of RFC {inner.rfc.stem[3:]}"
    repaired = "".join(f" with {path.relative_to(yang.HERE)}" for path in inner.repairs)
    names = ", ".join(inner.named_by) or "no prose rule"
    return f"{inner.name}: the rule {inner.start}{source}{repaired}, named by {names}"


# The conflicts bison reports for a grammar, for one way of building its tables.
def conflicts(grammar: Path, kind: str) -> str:
    report = subprocess.run(["bison", f"-Dlr.type={kind}", "-o", os.devnull, str(grammar)],
                            capture_output=True, text=True).stderr
    return ", ".join(re.findall(r"warning: (\d+ [a-z/]+ conflicts?) \[", report)) or "none"


# The different texts among `count` random texts of a syntax, and the parse trees of each. The
# empty text is left out, because no generated grammar derives it.
class Counted(NamedTuple):
    syntax: Syntax
    texts: list[str]
    trees: list[int]


def counted(made: Syntax, count: int) -> Counted:
    texts = sorted(set(search.Writer(made).modules(count)) - {""})
    return Counted(made, texts, [trees.count(made, text) for text in texts])


def accepted(by: Syntax, texts: list[str]) -> int:
    return sum(trees.count(by, text) > 0 for text in texts)


def report(inner: Inner, count: int, published: dict[str, Counted]) -> Counted:
    made = syntax(inner)
    grammar = rfc_to_bison.Grammar(made)
    path = GENERATED / f"{inner.name}.y"
    path.write_text(grammar.text(title(inner)))
    productions = sum(len(found) for found in grammar.out.values())
    places = list(empty.faults(reachable(made)))
    found = counted(made, count)
    one, more = found.trees.count(1), sum(n > 1 for n in found.trees)
    parser = glr.Parser(made, f"inner-{inner.name}", title(inner))
    differences = sum(a != b for a, b in zip(found.trees, parser.reported(found.texts)))
    print(described(inner))
    print(f"   {command(inner)}")
    print(f"   {len(reachable(made))} rules reached, {productions} productions")
    print(f"   conflicts: LALR {conflicts(path, 'lalr')}; canonical LR(1) "
          f"{conflicts(path, 'canonical-lr')}")
    print(f"   places where nothing is matched in two ways: {len(places)}")
    for name, fault in places:
        print(f"      {name} holds {fault}")
    print(f"   {count} random texts, {len(found.texts)} of them different: one tree {one}, two "
          f"or more {more}, rejected {len(found.texts) - one - more}")
    ambiguous = [text for text, n in zip(found.texts, found.trees) if n > 1]
    for names, part in sorted(search.kinds(made, ambiguous).items()):
        print(f"      ambiguous as {', '.join(names)}: {source_of(part, made.rules)}")
    print(f"   {differences} differences between the tree counter and the generated grammar")
    if inner.repairs:
        before = published[inner.start]
        print(f"   accepts {accepted(made, before.texts)} of the {len(before.texts)} texts of "
              f"the published grammar, and the published grammar accepts "
              f"{accepted(before.syntax, found.texts)} of these {len(found.texts)}")
    return found


if __name__ == "__main__":
    count = int(sys.argv[1])
    GENERATED.mkdir(parents=True, exist_ok=True)
    rules = yang.syntax().rules
    all_inners = inners()
    stages = reached_from(rules, [yang.START])
    here = reached_from(rules, [inner.start for inner in all_inners if inner.rfc == yang.RFC])
    assert stages | here == set(rules), sorted(set(rules) - stages - here)
    print(f"Section 14 of RFC 7950 has {len(rules)} rules. The stages reach {len(stages)} of "
          f"them from {yang.START}, and the grammars here reach the other "
          f"{len(here - stages)}. Random texts, seed {search.SEED}.")
    print()
    published: dict[str, Counted] = {}
    faulty: list[str] = []
    for inner in all_inners:
        found = report(inner, count, published)
        if not inner.repairs:
            published[inner.start] = found
        if any(n > 1 for n in found.trees):
            faulty.append(inner.name)
    print()
    print(f"{len(all_inners)} grammars. A text with two or more trees was found in "
          f"{len(faulty)}" + (f": {', '.join(faulty)}." if faulty else "."))
