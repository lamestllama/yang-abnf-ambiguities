#!/usr/bin/env python3
# Copyright (c) 2026 Eric Parsonage
# Released under the MIT licence, whose terms are in the file LICENSE.
#
# Reads every rule a second time with an independent ABNF parser and compares.
#
# rfc_to_bison.py reads the rule text of the RFC with a small reader of its own. This script
# reads the same text with the Python package `abnf` (Charles Yeomans,
# https://github.com/declaresub/abnf), which parses ABNF with the grammar of RFC 5234 itself,
# and checks that both give the same rule. It needs a Python that has the package:
#
#     pip install abnf==2.9.1

from __future__ import annotations

import sys

from abnf.parser import ABNFGrammarRule, Node

import yang
from rfc_to_bison import (BASES, Choice, Definition, Expr, Literal, Prose, Range, Ref, Repeat,
                          Sequence, chosen_rules, printed_rules, read_rule)


def children(node: Node, name: str) -> list[Node]:
    return [child for child in node.children if child.name == name]


def alternation(node: Node) -> Expr:
    parts = [concatenation(child) for child in children(node, "concatenation")]
    return parts[0] if len(parts) == 1 else Choice(tuple(parts))


def concatenation(node: Node) -> Expr:
    parts = [repetition(child) for child in children(node, "repetition")]
    return parts[0] if len(parts) == 1 else Sequence(tuple(parts))


def repetition(node: Node) -> Expr:
    low, high = 1, 1
    for bounds in children(node, "repeat"):
        if "*" in bounds.value:
            least, most = bounds.value.split("*")
            low, high = int(least or 0), (int(most) if most else None)
        else:
            low = high = int(bounds.value)
    item = element(children(node, "element")[0])
    return item if (low, high) == (1, 1) else Repeat(low, high, item)


def element(node: Node) -> Expr:
    child = node.children[0]
    text = child.value
    if child.name == "rulename":
        return Ref(text.lower())
    if child.name == "group":
        return alternation(children(child, "alternation")[0])
    if child.name == "option":
        return Repeat(0, 1, alternation(children(child, "alternation")[0]))
    if child.name == "char-val":
        return Literal(text[text.index('"') + 1:-1], text.startswith("%s"))
    if child.name == "prose-val":
        return Prose(text)
    if child.name == "num-val":
        base, body = BASES[text[1].lower()], text[2:]
        if "-" in body:
            low, high = body.split("-")
            return Range(int(low, base), int(high, base))
        return Literal("".join(chr(int(value, base)) for value in body.split(".")), True)
    raise ValueError(child.name)


# The rule as the package reads it. The indentation of the RFC is removed and lines end with
# CRLF, as the grammar of ABNF requires.
def second_reading(text: str) -> Definition:
    lines = text.rstrip("\n").split("\n")
    indent = min(len(line) - len(line.lstrip(" ")) for line in lines if line.strip())
    source = "".join(line[indent:] + "\r\n" for line in lines)
    rules = children(ABNFGrammarRule("rulelist").parse_all(source), "rule")
    assert len(rules) == 1, source
    rule = rules[0]
    defined = children(rule, "defined-as")[0].value.strip()
    body = alternation(children(children(rule, "elements")[0], "alternation")[0])
    return Definition(children(rule, "rulename")[0].value.lower(), defined == "=/", body)


if __name__ == "__main__":
    texts = [rule.text for rule in chosen_rules(yang.RFC.read_bytes(), yang.SECTIONS)]
    for path in yang.REPAIRS:
        texts += [rule.text for rule in printed_rules(path.read_bytes(), margin=0)]
    differences = 0
    for text in texts:
        first, second = read_rule(text), second_reading(text)
        print("AGREES " if first == second else "DIFFERS", first.name)
        if first != second:
            differences += 1
            print("  first reader: ", first, "\n  second reader:", second)
    print(f"{len(texts)} rules read twice, {differences} differences")
    sys.exit(1 if differences else 0)
