#!/usr/bin/env python3
# Copyright (c) 2026 Eric Parsonage
# Released under the MIT licence, whose terms are in the file LICENSE.
#
# Lists, for each stage, the places where the rules give two trees to a text by matching nothing
# in two ways. The tree counters do not count these, because they take a repeated or optional
# item to be absent when it is empty. By the plain definition of a parse tree they are
# ambiguities all the same.
#
#   An optional or repeated item that can itself be empty: absent, or present and empty.
#   A choice with two alternatives that can both be empty.

from __future__ import annotations

from typing import Iterator

import yang
from rfc_to_bison import Choice, Expr, Ref, Repeat, Rules, Sequence, parts_of, reachable


def nullable(e: Expr, empty: set[str]) -> bool:
    if isinstance(e, Ref):
        return e.name in empty
    if isinstance(e, Choice):
        return any(nullable(part, empty) for part in e.parts)
    if isinstance(e, Sequence):
        return all(nullable(part, empty) for part in e.parts)
    return isinstance(e, Repeat) and (e.low == 0 or nullable(e.item, empty))


# The rules that can match the empty text.
def empty_rules(rules: Rules) -> set[str]:
    empty: set[str] = set()
    while (now := {name for name, body in rules.items() if nullable(body, empty)}) != empty:
        empty = now
    return empty


def name_of(e: Expr) -> str:
    return e.name if isinstance(e, Ref) else "a group"


def faults_in(e: Expr, empty: set[str]) -> Iterator[str]:
    if isinstance(e, Choice):
        both = [name_of(part) for part in e.parts if nullable(part, empty)]
        if len(both) > 1:
            yield "a choice of " + ", ".join(both) + ", which can all be empty"
    if isinstance(e, Repeat) and nullable(e.item, empty):
        kind = "an optional" if (e.low, e.high) == (0, 1) else "a repeated"
        yield f"{kind} {name_of(e.item)}, which can be empty"
    for part in parts_of(e):
        yield from faults_in(part, empty)


def faults(rules: Rules) -> Iterator[tuple[str, str]]:
    empty = empty_rules(rules)
    for name, body in rules.items():
        for fault in faults_in(body, empty):
            yield name, fault


if __name__ == "__main__":
    for stage in yang.STAGES:
        found = list(faults(reachable(yang.syntax(stage))))
        print(f"{stage}: {len(found)} places")
        for name, fault in found:
            print(f"   {name} holds {fault}")
