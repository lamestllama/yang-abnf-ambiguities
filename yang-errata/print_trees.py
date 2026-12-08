#!/usr/bin/env python3
# Prints every parse tree of a text under one rule of the ABNF in an RFC, in the layout of the
# reports of RFC 5234 errata 2968 and 3076: one line for each rule, with the offset where its
# match begins and its length.
#
# The rules are read by rfc_to_bison.py of the YANG grammar experiment, from the text of the
# RFC, with no hand translation. A rule that the RFC defines in prose as "a string that
# matches the rule" R matches an unquoted string, as the scanner of RFC 7950 section 6.1.3
# returns it, that R matches whole. When R is not a rule of the chosen sections (the URI of
# RFC 3986), any unquoted string is accepted.
#
# An optional item, [X], is absent or present, and present even when X matches nothing, as
# ABNF defines it. A repetition with no upper bound never repeats an item that matches nothing,
# since that would give an endless number of trees.
#
# Keywords, argument strings, core rules, line breaks, prefixes and identifiers are shown as
# leaves with their text, and so is any part that is the same in every tree.
#
# Usage: print_trees.py RFC SECTION START TEXT [--replace FILE]...
# In TEXT, \n, \r and \t stand for a line feed, a carriage return and a tab.

from __future__ import annotations

import sys
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "yang-bison"))
from rfc_to_bison import (CORE, Choice, Literal, Prose, Range, Ref, Repeat, Sequence,  # noqa: E402
                          chosen_rules, define, printed_rules, refs, wholly_prose)

STOP = set(" \t\r\n;{}\"'")
CORE_NAMES = {"ALPHA", "BIT", "CHAR", "CR", "CRLF", "CTL", "DIGIT", "DQUOTE", "HEXDIG",
              "HTAB", "LF", "LWSP", "OCTET", "SP", "VCHAR", "WSP"}
LEAVES = {name.lower() for name in CORE_NAMES} | {"line-break", "prefix", "identifier"}


def rules_of(rfc: Path, sections: list[str], replacements: list[Path]) -> dict:
    rules: dict = {}
    define(rules, [rule.text for rule in chosen_rules(rfc.read_bytes(), sections)], False)
    for path in replacements:
        define(rules, [rule.text for rule in printed_rules(path.read_bytes(), margin=0)], True)
    core: dict = {}
    define(core, [rule.text for rule in printed_rules(CORE.encode())], False)
    while missing := {name for body in rules.values() for name in refs(body)} - set(rules):
        unknown = sorted(missing - set(core))
        if unknown:
            raise ValueError("rules named and not defined: " + ", ".join(unknown))
        rules.update({name: core[name] for name in core if name in missing})
    return rules


class Node(NamedTuple):
    name: str
    at: int
    end: int
    children: tuple


class Parser:
    def __init__(self, rules: dict, text: str):
        self.rules, self.text = rules, text
        self.known: dict = {}
        self.open: set = set()

    def rule(self, name: str, at: int) -> list:
        key = (name, at)
        if key in self.known:
            return self.known[key]
        if key in self.open:
            return []
        self.open.add(key)
        body = self.rules[name]
        if wholly_prose(body):
            found = [(end, Node(name, at, end, ())) for end in self.string(body, at)]
        else:
            found = [(end, Node(name, at, end, kids)) for end, kids in self.parts(body, at)]
        self.open.discard(key)
        self.known[key] = found
        return found

    # The end of the unquoted string at `at`, when the rule the prose names matches it whole.
    def string(self, body, at: int) -> list:
        end = at
        while end < len(self.text) and self.text[end] not in STOP:
            end += 1
        if end == at:
            return []
        parts = body.parts if isinstance(body, Sequence) else (body,)
        named = parts[-1].text.strip("<> ").lower()
        if named in self.rules and not any(e == end for e, _ in
                                           Parser(self.rules, self.text[:end]).rule(named, at)):
            return []
        return [end]

    def parts(self, e, at: int) -> list:
        text = self.text
        if isinstance(e, Ref):
            return [(end, (node,)) for end, node in self.rule(e.name, at)]
        if isinstance(e, Literal):
            word = text[at:at + len(e.text)]
            same = word == e.text if e.sensitive else word.lower() == e.text.lower()
            return [(at + len(e.text), ())] if same and len(word) == len(e.text) else []
        if isinstance(e, Range):
            return [(at + 1, ())] if at < len(text) and e.low <= ord(text[at]) <= e.high else []
        if isinstance(e, Prose):
            raise ValueError(f"prose inside a rule: {e.text}")
        if isinstance(e, Choice):
            return [found for part in e.parts for found in self.parts(part, at)]
        if isinstance(e, Sequence):
            reached = [(at, ())]
            for part in e.parts:
                reached = [(end, kids + more) for middle, kids in reached
                           for end, more in self.parts(part, middle)]
            return reached
        assert isinstance(e, Repeat)
        found = [(at, ())] if e.low == 0 else []
        reached, times = [(at, ())], 0
        while reached and (e.high is None or times < e.high):
            reached = [(end, kids + more) for middle, kids in reached
                       for end, more in self.parts(e.item, middle)
                       if end > middle or e.high == 1]
            times += 1
            if times >= e.low:
                found += reached
        return found


def shown(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace("\r", "\\r").replace("\n", "\\n") \
        .replace("\t", "\\t") + '"'


def every(node: Node):
    yield node
    for child in node.children:
        yield from every(child)


def lines(node: Node, text: str, common: set, depth: int = 0) -> list[str]:
    name = node.name.upper() if node.name.upper() in CORE_NAMES else node.name
    head = "    " * depth + f"{name} @ {node.at} len {node.end - node.at}"
    leaf = node.name in LEAVES or node.name.endswith(("-keyword", "-str")) or node in common
    if leaf:
        return [head + (f"  {shown(text[node.at:node.end])}" if node.end > node.at else "")]
    return [head] + [line for child in node.children
                     for line in lines(child, text, common, depth + 1)]


def main(argv: list[str]) -> int:
    replacements = []
    while "--replace" in argv:
        i = argv.index("--replace")
        replacements.append(Path(argv[i + 1]))
        del argv[i:i + 2]
    rfc, section, start, source = argv
    text = source.encode().decode("unicode_escape")
    rules = rules_of(Path(rfc), [section], replacements)
    trees = [node for end, node in Parser(rules, text).rule(start.lower(), 0) if end == len(text)]
    sets = [set(every(tree)) for tree in trees]
    common = set.intersection(*sets) if sets else set()
    printed = ["\n".join(lines(tree, text, common)) for tree in trees]
    print(f"{len(trees)} parse trees of {shown(text)} ({len(text)} characters) as {start}"
          + (f", {len(set(printed))} different when printed" if len(set(printed)) != len(trees)
             else ""))
    for n, tree in enumerate(printed, 1):
        print(f"\nTREE {n}:\n\n{tree}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
