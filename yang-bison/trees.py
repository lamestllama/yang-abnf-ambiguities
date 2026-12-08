#!/usr/bin/env python3
# Copyright (c) 2026 Eric Parsonage
# Released under the MIT licence, whose terms are in the file LICENSE.
#
# Counts the parse trees of a text under the rules of a syntax. It works from the rules as
# rfc_to_bison.py reads them and does not use bison. Nothing here is proved.
#
# A text is ambiguous under a rule when it has two or more parse trees. A repeated item is
# never empty here, so two ways of matching nothing are not counted as two trees. empty.py
# lists the places where that convention hides a fault.

from __future__ import annotations

from typing import NamedTuple

from rfc_to_bison import (Choice, Expr, Literal, Prose, Range, Ref, Repeat, Rules, Sequence,
                          Syntax, Token)


# The number of parse trees of each part of one text. `ends(e, at)` gives, for each place a
# match of `e` from `at` can end, the number of trees of that match.
class Counter:
    def __init__(self, rules: Rules, text: str):
        self.rules, self.text = rules, text
        self.known: dict[tuple[str, int], dict[int, int]] = {}
        self.open: set[tuple[str, int]] = set()

    def rule(self, name: str, at: int) -> dict[int, int]:
        key = (name, at)
        if key in self.known:
            return self.known[key]
        if key in self.open:
            return {}
        self.open.add(key)
        found = self.ends(self.rules[name], at)
        self.open.discard(key)
        self.known[key] = found
        return found

    def ends(self, e: Expr, at: int) -> dict[int, int]:
        text = self.text
        if isinstance(e, Ref):
            return self.rule(e.name, at)
        if isinstance(e, Literal):
            word = text[at:at + len(e.text)]
            same = word == e.text if e.sensitive else word.lower() == e.text.lower()
            return {at + len(e.text): 1} if same and len(word) == len(e.text) else {}
        if isinstance(e, Range):
            return {at + 1: 1} if at < len(text) and e.low <= ord(text[at]) <= e.high else {}
        if isinstance(e, Token):
            return {at + 1: 1} if text[at:at + 1] == e.char else {}
        if isinstance(e, Prose):
            return {}
        if isinstance(e, Choice):
            found: dict[int, int] = {}
            for part in e.parts:
                add(found, self.ends(part, at), 1)
            return found
        if isinstance(e, Sequence):
            reached = {at: 1}
            for part in e.parts:
                further: dict[int, int] = {}
                for middle, trees in reached.items():
                    add(further, self.ends(part, middle), trees)
                reached = further
            return reached
        return self.repeated(e, at)

    def repeated(self, e: Repeat, at: int) -> dict[int, int]:
        found = {at: 1} if e.low == 0 else {}
        reached, times = {at: 1}, 0
        while reached and (e.high is None or times < e.high):
            further: dict[int, int] = {}
            for middle, trees in reached.items():
                longer = {end: n for end, n in self.ends(e.item, middle).items() if end > middle}
                add(further, longer, trees)
            reached, times = further, times + 1
            if times >= e.low:
                add(found, reached, 1)
        return found


def add(total: dict[int, int], more: dict[int, int], times: int) -> None:
    for end, trees in more.items():
        total[end] = total.get(end, 0) + times * trees


def count(syntax: Syntax, text: str) -> int:
    return Counter(syntax.rules, text).rule(syntax.start, 0).get(len(text), 0)


class Ambiguity(NamedTuple):
    trees: int
    rules: tuple[str, ...]
    part: str


# The number of trees of a text and its smallest part that is not empty and has two or more
# trees: the rules it is ambiguous as, and the part itself.
def smallest_ambiguity(syntax: Syntax, text: str) -> Ambiguity:
    counter = Counter(syntax.rules, text)
    trees = counter.rule(syntax.start, 0).get(len(text), 0)
    spans = [(end - at, at, end, name) for (name, at), ends in counter.known.items()
             for end, n in ends.items() if n >= 2 and end > at]
    if not spans:
        return Ambiguity(trees, (), "")
    size, at, end, _ = min(spans)
    names = sorted({name for *span, name in spans if span == [size, at, end]})
    return Ambiguity(trees, tuple(names), text[at:end])
