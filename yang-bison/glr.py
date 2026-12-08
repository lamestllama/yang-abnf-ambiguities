#!/usr/bin/env python3
# Copyright (c) 2026 Eric Parsonage
# Released under the MIT licence, whose terms are in the file LICENSE.
#
# Counts parse trees with the generated grammar of a stage, run as a GLR parser. A GLR parser
# follows every conflict, so it finds every parse, and the grammar it is built from adds up the
# parses of each stretch of text.
#
# The parser gives no count when it rejects a text, and also when it runs out of room, which it
# does on a text with very many trees. `counts` asks the tree counter of trees.py about each such
# text, so every count it returns is a number of trees.

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import rfc_to_bison
import trees

WORK = Path(__file__).resolve().parent / "work"
BATCH = 20000


# The parser of one syntax. `name` names its files in work/ and `title` heads its grammar.
class Parser:
    def __init__(self, syntax: rfc_to_bison.Syntax, name: str, title: str):
        self.syntax = syntax
        grammar = rfc_to_bison.Grammar(syntax)
        WORK.mkdir(exist_ok=True)
        source = WORK / f"{name}-glr.y"
        source.write_text(grammar.text(title, counting=True))
        self.program = WORK / f"{name}-glr"
        header = WORK / f"{name}-glr.h"
        subprocess.run(["bison", "-Wnone", f"--defines={header}", "-o", f"{self.program}.c",
                        str(source)], check=True)
        subprocess.run(["gcc", "-O1", "-w", "-o", str(self.program), f"{self.program}.c"],
                       check=True)
        number = dict(re.findall(r"^\s+(\w+) = (\d+)", header.read_text(), re.M))
        self.code = {value: number[token] for value, token in grammar.token_of.items()}

    # What the parser alone reports for each text: a number of trees, or 0 for no count.
    def reported(self, texts: list[str]) -> list[int]:
        found: list[int] = []
        for at in range(0, len(texts), BATCH):
            lines = "\n".join(" ".join(self.code.get(ord(char), "999") for char in text)
                              for text in texts[at:at + BATCH]) + "\n"
            out = subprocess.run([str(self.program)], input=lines, capture_output=True,
                                 text=True, check=True).stdout.split()
            found.extend(int(n) for n in out)
        assert len(found) == len(texts)
        return found

    def counts(self, texts: list[str]) -> list[int]:
        return [n or trees.count(self.syntax, text)
                for text, n in zip(texts, self.reported(texts))]
