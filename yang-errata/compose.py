#!/usr/bin/env python3
# Writes the four errata reports from the text of RFC 7950, the corrections and the trees.
from pathlib import Path

HERE = Path(__file__).resolve().parent
RFC = (HERE.parent / "yang-bison/sources/rfc/rfc7950.txt").read_text().split("\n")
DOTS = " " * 25 + "..."


def rfc(first: int, last: int) -> str:
    return "\n".join(RFC[first - 1:last])


def yang_stmt(module: str, submodule: str) -> str:
    return "\n".join([RFC[11295 - 1], DOTS, " " * 25 + module + " /", DOTS,
                      " " * 25 + submodule + " /", DOTS])


def trees(name: str) -> str:
    return Path(name).read_text().rstrip()


def corr(name: str) -> str:
    return Path(name).read_text().rstrip()


DRAFT = "The same {} in draft-ietf-netmod-yang2-01."

REPORTS = {
    1: (rfc(10831, 10847), corr("corr-1.abnf"), f"""\
type-stmt ends with stmtsep, so the second stmtsep after it in leaf-list-stmt makes the grammar ambiguous. Read as leaf-list-stmt,

    leaf-list x {{type T; }}

has two parse trees:

{trees("trees-1.txt")}

leaf-stmt has no second stmtsep. Without it the same modules are accepted and each has one tree. {DRAFT.format("rule is")}"""),
    2: (rfc(11289, 11293) + "\n\n" + yang_stmt("module-stmt", "submodule-stmt"),
        corr("corr-2.abnf").split("\n\n   yang-stmt")[0] + "\n\n"
        + yang_stmt("nested-module-stmt", "nested-submodule-stmt"), f"""\
The body of an extension statement is ambiguous in two ways.

unknown-statement ends with stmtsep, and stmtsep holds unknown-statement. Read as stmtsep,

    a:b;c:d;

has two parse trees:

{trees("trees-2a.txt")}

module-stmt, one of the alternatives of yang-stmt, begins with its own optsep. Read as unknown-statement,

    a:b{{ module m{{yang-version 1.1;namespace urn:m;prefix m;}}}}

has two parse trees:

{trees("trees-2b.txt")}

The correction writes the body of an extension statement like the body of any other statement, and a module inside it like any other statement. The change to unknown-statement relies on the two new rules. The same modules are accepted and each input has one tree. If a module inside an extension statement is not intended, removing module-stmt and submodule-stmt from yang-stmt can replace the two new rules. {DRAFT.format("rules are")}"""),
    3: (rfc(10512, 10521), corr("corr-3.abnf"), f"""\
A length-stmt alone matches both string-restrictions and binary-specification. Read as type-stmt,

    type T {{length 1;}}

has two parse trees:

{trees("trees-3.txt")}

binary-specification matches nothing that string-restrictions does not, so without it the same modules are accepted and each has one tree. {DRAFT.format("rule is")}"""),
    4: ("\n\n".join([rfc(10535, 10535), rfc(10561, 10563), rfc(10647, 10648), rfc(10655, 10655)]),
        corr("corr-4.abnf"), f"""\
type-body-stmts is optional in type-stmt, and four of its alternatives match nothing. Read as type-stmt,

    type T {{}}

has five parse trees:

{trees("trees-4.txt")}

The correction makes each of the four hold at least one statement, so an empty body is only the absent option. The same modules are accepted and each has one tree. {DRAFT.format("rules are")}"""),
}

for n, (says, should, notes) in REPORTS.items():
    Path(f"erratum-{n}.txt").write_text(
        f"RFC 7950, Section 14, Technical\n\nSection 14 says:\n\n{says}\n\nIt should say:\n\n{should}\n\nNotes:\n\n{notes}\n")
