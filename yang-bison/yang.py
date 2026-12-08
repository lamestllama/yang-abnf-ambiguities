#!/usr/bin/env python3
# Copyright (c) 2026 Eric Parsonage
# Released under the MIT licence, whose terms are in the file LICENSE.
#
# The experiment: the syntax of YANG 1.1 as RFC 7950 section 14 defines it, at each stage. The
# first stage is the grammar as published. Each later stage puts one more file of repairs/ in
# place, in the order of their names, on top of those before it.
#
# Run as a script it writes the bison grammar of every stage into generated/ and prints, for
# each, the call of rfc_to_bison.py that writes the same file.

from __future__ import annotations

from pathlib import Path

import rfc_to_bison

HERE = Path(__file__).resolve().parent
RFC = HERE / "sources/rfc/rfc7950.txt"
SECTIONS = ["14"]
START = "module-stmt"
REPAIRS = sorted((HERE / "repairs").glob("*.abnf"))
STAGES = ["published"] + [f"repair-{n}" for n in range(1, len(REPAIRS) + 1)]


def repairs(stage: str) -> list[Path]:
    return REPAIRS[:STAGES.index(stage)]


def syntax(stage: str = "published") -> rfc_to_bison.Syntax:
    return rfc_to_bison.syntax_of(RFC, SECTIONS, START, repairs(stage))


def title(stage: str) -> str:
    return rfc_to_bison.title_of(RFC, SECTIONS, START, repairs(stage))


def command(stage: str) -> str:
    places = "".join(f" --section {section}" for section in SECTIONS)
    replaced = "".join(f" --replace repairs/{path.name}" for path in repairs(stage))
    return f"./rfc_to_bison.py sources/rfc/{RFC.name}{places} --start {START}{replaced}"


if __name__ == "__main__":
    for stage in STAGES:
        grammar = rfc_to_bison.Grammar(syntax(stage))
        (HERE / "generated" / f"{stage}.y").write_text(grammar.text(title(stage)))
        productions = sum(len(found) for found in grammar.out.values())
        print(f"{stage}: {len(grammar.reach)} rules reached, {len(grammar.tokens)} tokens, "
              f"{len(grammar.order) - len(grammar.reach)} helpers, {productions} productions")
        print(f"   {command(stage)} > generated/{stage}.y")
