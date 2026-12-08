#!/usr/bin/env python3
# Copyright (c) 2026 Eric Parsonage
# Released under the MIT licence, whose terms are in the file LICENSE.
#
# Searches each stage for a module with two or more parse trees, and tests whether a stage
# accepts the same modules as the published grammar.
#
#     python3 search.py COUNT [STAGE ...]
#
# Random modules are written from the rules of a stage, so the stage accepts every one, and the
# trees of each are counted by the generated grammar of the stage run as a GLR parser. A module
# with two or more trees is given to the tree counter of trees.py, which names its smallest
# ambiguous part.
#
# A search that finds no such module shows that none was found among the modules written. It
# does not show that the grammar has none.

from __future__ import annotations

import collections
import random
import sys

import glr
import trees
import yang
from rfc_to_bison import (Choice, Expr, Literal, Range, Ref, Repeat, Rules, Sequence, Syntax,
                          Token, reachable, source_of)

sys.setrecursionlimit(20000)
SEED = 1
EXAMINED = 300


# The least number of characters each rule can match.
class Sizes:
    def __init__(self, rules: Rules):
        self.least = dict.fromkeys(rules, float("inf"))
        changed = True
        while changed:
            changed = False
            for name, body in rules.items():
                if (now := self.of(body)) < self.least[name]:
                    self.least[name], changed = now, True

    def of(self, e: Expr) -> float:
        if isinstance(e, Ref):
            return self.least[e.name]
        if isinstance(e, Literal):
            return len(e.text)
        if isinstance(e, Choice):
            return min(self.of(part) for part in e.parts)
        if isinstance(e, Sequence):
            return sum(self.of(part) for part in e.parts)
        if isinstance(e, Repeat):
            return e.low * self.of(e.item) if e.low else 0
        return 1


# Writes random texts of the start rule. While characters are left to spend, every alternative
# is as likely as any other and a repetition takes up to three items more than it must. When
# they are spent, each choice takes the shortest way to the end.
class Writer:
    def __init__(self, syntax: Syntax, seed: int = SEED):
        self.syntax, self.sizes, self.random = syntax, Sizes(syntax.rules), random.Random(seed)
        self.used: collections.Counter[str] = collections.Counter()
        self.left = 0

    def modules(self, count: int) -> list[str]:
        return [self.module(self.random.randint(20, 320)) for _ in range(count)]

    def module(self, length: int) -> str:
        self.left = length
        return self.text(Ref(self.syntax.start))

    def text(self, e: Expr) -> str:
        if isinstance(e, Ref):
            self.used[e.name] += 1
            return self.text(self.syntax.rules[e.name])
        if isinstance(e, Literal):
            self.left -= len(e.text)
            return e.text
        if isinstance(e, Range):
            self.left -= 1
            return chr(self.random.choice([e.low, e.high, (e.low + e.high) // 2]))
        if isinstance(e, Token):
            self.left -= 1
            return e.char
        if isinstance(e, Choice):
            if self.left > 0:
                return self.text(self.random.choice(e.parts))
            return self.text(min(e.parts, key=self.sizes.of))
        if isinstance(e, Sequence):
            return "".join(self.text(part) for part in e.parts)
        return "".join(self.text(e.item) for _ in range(self.times(e)))

    def times(self, e: Repeat) -> int:
        times = e.low
        while (self.left > 0 and times < e.low + 3 and (e.high is None or times < e.high)
               and self.random.random() < 0.45):
            times += 1
        return times


# The smallest ambiguous part of the shortest ambiguous modules: for each set of rules a part is
# ambiguous as, the shortest part found.
def kinds(syntax: Syntax, ambiguous: list[str]) -> dict[tuple[str, ...], str]:
    found: dict[tuple[str, ...], str] = {}
    for text in sorted(ambiguous, key=len)[:EXAMINED]:
        ambiguity = trees.smallest_ambiguity(syntax, text)
        if len(ambiguity.part) < len(found.get(ambiguity.rules, ambiguity.part + " ")):
            found[ambiguity.rules] = ambiguity.part
    return found


def parser_of(stage: str) -> glr.Parser:
    return glr.Parser(yang.syntax(stage), stage, yang.title(stage))


def report(stage: str, count: int, published: glr.Parser, published_modules: list[str]) -> None:
    parser = published if stage == "published" else parser_of(stage)
    writer = Writer(parser.syntax)
    modules = published_modules if stage == "published" else writer.modules(count)
    found = parser.counts(modules)
    one, more = found.count(1), sum(n > 1 for n in found)
    print(f"{stage}: {count} random modules, {sum(map(len, modules))} characters")
    print(f"   one tree {one}, two or more {more}, rejected {count - one - more}")
    ambiguous = [module for module, n in zip(modules, found) if n > 1]
    for names, part in sorted(kinds(parser.syntax, ambiguous).items()):
        print(f"   ambiguous as {', '.join(names)}: {source_of(part, parser.syntax.rules)}")
    if stage != "published":
        forward = sum(n > 0 for n in parser.counts(published_modules))
        back = sum(n > 0 for n in published.counts(modules))
        print(f"   accepts {forward} of the {len(published_modules)} modules of the published "
              f"grammar, and the published grammar accepts {back} of these {count}")


if __name__ == "__main__":
    count = int(sys.argv[1])
    stages = sys.argv[2:] or yang.STAGES
    published = parser_of("published")
    writer = Writer(published.syntax)
    published_modules = writer.modules(count)
    unused = sorted(set(reachable(published.syntax)) - set(writer.used))
    print(f"Random modules, seed {SEED}. The modules of the published grammar use every rule "
          f"that the start rule reaches at least {min(writer.used.values())} times"
          + (f", but never {', '.join(unused)}" if unused else "") + ".")
    print()
    for stage in stages:
        report(stage, count, published, published_modules)
