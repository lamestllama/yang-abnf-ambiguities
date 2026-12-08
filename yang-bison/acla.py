#!/usr/bin/env python3
# Copyright (c) 2026 Eric Parsonage
# Released under the MIT licence, whose terms are in the file LICENSE.
#
# Asks the ambiguity analyser of dk.brics.grammar about the grammar of every stage, and about
# the two grammars of the ABNF experiment when that experiment lies beside this one.
#
#     python3 acla.py grammar-all.jar
#     python3 acla.py grammar-all.jar inner
#
# With `inner` it asks instead about the grammars inside the strings, which inner.py writes.
#
# The analyser is the tool of Brabrand, Giegerich and Møller, "Analyzing Ambiguity of
# Context-Free Grammars". It is not part of this experiment and is not kept here: it is fetched
# from https://www.brics.dk/grammar/ as grammar-all.jar, version 2.0-4. It looks at each
# production for two kinds of ambiguity. A vertical one is a text that two alternatives of a
# rule both match. A horizontal one is a text that a production divides between two neighbouring
# items in two ways. It works on approximations of the rules that leave no ambiguity out, so a
# grammar with no warning is unambiguous. A warning is "potential" unless the analyser finds a
# text, and then the ambiguity is certain.
#
# The analyser reads a grammar in a notation of its own. Each generated grammar is written in
# that notation with every token as one character, and the texts it finds are written back with
# the names of the tokens.

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

import yang

WORK = yang.HERE / "work"
ABNF = yang.HERE.parent / "abnf-bison" / "generated"
INNER = yang.HERE / "generated" / "inner"
READABLE = {"SP": "SP", "HTAB": "HTAB", "CR": "CR", "LF": "LF", "COLON": ":", "SEMI": ";",
            "DOT": ".",
            "LBRACE": "{", "RBRACE": "}", "LPAREN": "(", "RPAREN": ")", "LBRACKET": "[",
            "RBRACKET": "]", "SLASH": "/", "EQUALS": "=", "DQUOTE": '"', "UNDERSCORE": "_"}


class Converted(NamedTuple):
    text: str
    tokens: dict[str, str]


# A grammar as rfc_to_bison.py writes it, in the notation of dk.brics.grammar. The start rule
# comes first, as that notation requires.
def converted(grammar: str) -> Converted:
    head, body = grammar.split("%%")[:2]
    names = re.findall(r"\w+", " ".join(re.findall(r"^%token (.*)$", head, re.M)))
    start = re.search(r"^%start (\w+)", head, re.M).group(1)
    char = {name: f"\\u{0x0100 + number:04x}" for number, name in enumerate(names)}
    rules = re.findall(r"^(\w+):\n(.*?)\n  ;", body, re.M | re.S)
    rules.sort(key=lambda rule: rule[0] != start)
    lines = []
    for name, alternatives in rules:
        written = [" ".join(f'"{char[symbol]}"' if symbol in char else symbol
                            for symbol in alternative.strip().lstrip("|").split())
                   for alternative in alternatives.split("\n")]
        lines.append(f"{name} : " + "\n  | ".join(written))
    return Converted("\n".join(lines) + "\n", {char[name]: name for name in names})


# A text the analyser prints, with the names of the tokens: a character that is a token of its
# own as itself, a string rule in angle brackets and any other class of characters in square
# brackets.
def readable(text: str, tokens: dict[str, str]) -> str:
    def name(match: re.Match) -> str:
        token = tokens[match.group(0)]
        if token in READABLE:
            return READABLE[token]
        if re.fullmatch(r"x[0-9A-F]{2}", token):
            return chr(int(token[1:], 16))
        if token.startswith("PROSE_"):
            return f"<{token[6:].replace('_', '-')}>"
        return f"[{token}]"
    return " ".join(name(match) for match in re.finditer(r"\\u[0-9a-f]{4}", text))


def ask(jar: Path, name: str, grammar: Path) -> None:
    WORK.mkdir(exist_ok=True)
    made = converted(grammar.read_text())
    source = WORK / f"{name}.cfg"
    source.write_text(made.text)
    out = subprocess.run(["java", "-Xmx5g", "-Djava.awt.headless=true", "-jar", str(jar), "-a",
                          str(source)], capture_output=True, text=True).stdout
    certain = re.findall(r'^\*\*\* (vertical|horizontal) ambiguity: (.*)\n\s+ambiguous string: '
                         r'"(.*)"', out, re.M)
    potential = len(re.findall(r"^\*\*\* potential", out, re.M))
    verdict = out.strip().split("\n")[-1]
    print(f"{name}: {len(certain)} certain, {potential} potential. The analyser says: {verdict}")
    for kind, where, text in certain:
        print(f"   {kind}, {where}")
        print(f"      {readable(text, made.tokens)}")


if __name__ == "__main__":
    jar = Path(sys.argv[1]).resolve()
    if sys.argv[2:] == ["inner"]:
        for grammar in sorted(INNER.glob("*.y")):
            ask(jar, grammar.stem, grammar)
        sys.exit()
    for stage in yang.STAGES:
        ask(jar, stage, yang.HERE / "generated" / f"{stage}.y")
    if ABNF.is_dir():
        for name in ("published", "corrected"):
            ask(jar, f"the grammar of ABNF, {name}", ABNF / f"{name}.y")
