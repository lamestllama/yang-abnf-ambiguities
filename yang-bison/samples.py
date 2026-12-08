#!/usr/bin/env python3
# Copyright (c) 2026 Eric Parsonage
# Released under the MIT licence, whose terms are in the file LICENSE.
#
# Counts the parse trees of a few small modules at every stage. Each module is counted twice:
# by the tree counter of trees.py, which works from the rules and does not use bison, and by the
# generated grammar run as a GLR parser. The two counts are compared.
#
# A module is written with the name of a string rule in angle brackets where a string stands.

from __future__ import annotations

from typing import NamedTuple

import glr
import trees
import yang
from rfc_to_bison import text_of

HEAD = ("module <identifier-arg-str>{yang-version <yang-version-arg-str>;"
        "namespace <uri-str>;prefix <prefix-arg-str>;")
TYPE = "type <identifier-ref-arg-str>"


class Sample(NamedTuple):
    label: str
    body: str


SAMPLES = [
    Sample("a leaf in the usual layout",
           f"\n  leaf <identifier-arg-str> {{\n    {TYPE};\n  }}\n"),
    Sample("a leaf-list in the usual layout",
           f"\n  leaf-list <identifier-arg-str> {{\n    {TYPE};\n  }}\n"),
    Sample("a leaf-list, one space after its type",
           f"leaf-list <identifier-arg-str>{{{TYPE}; }}"),
    Sample("a module inside an extension statement, a space before it",
           "a:b{ " + HEAD + "}}"),
    Sample("one extension statement", "a:b;"),
    Sample("one extension statement and a space", "a:b; "),
    Sample("two extension statements", "a:b;c:d;"),
    Sample("three extension statements", "a:b;c:d;e:f;"),
    Sample("two extension statements, a space after each", "a:b; c:d; "),
    Sample("a type with a length and no pattern",
           f"typedef <identifier-arg-str>{{{TYPE}{{length <length-arg-str>;}}}}"),
    Sample("a type with a length and a pattern",
           f"typedef <identifier-arg-str>{{{TYPE}{{length <length-arg-str>;pattern <string>;}}}}"),
    Sample("a type with an empty body", f"typedef <identifier-arg-str>{{{TYPE}{{}}}}"),
]


if __name__ == "__main__":
    differences = 0
    table: dict[str, list[int]] = {sample.label: [] for sample in SAMPLES}
    for stage in yang.STAGES:
        parser = glr.Parser(yang.syntax(stage), stage, yang.title(stage))
        texts = [text_of(HEAD + sample.body + "}", parser.syntax.rules) for sample in SAMPLES]
        direct = [trees.count(parser.syntax, text) for text in texts]
        differences += sum(a != b for a, b in zip(direct, parser.reported(texts)))
        for sample, found in zip(SAMPLES, direct):
            table[sample.label].append(found)
    print("Parse trees of each module at each stage:", ", ".join(yang.STAGES))
    print("Each module is the head")
    print("   ", HEAD)
    print("then the body shown, then a closing brace.")
    print()
    for sample in SAMPLES:
        print("  ".join(f"{found:>2}" for found in table[sample.label]), " ", sample.label)
        print(" " * 25, sample.body.replace("\n", "\\n"))
    print()
    print(f"{len(SAMPLES) * len(yang.STAGES)} counts made twice, {differences} differences "
          "between the tree counter and the generated grammar")
