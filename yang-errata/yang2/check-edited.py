import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "yang-bison")); sys.path.insert(0, str(HERE.parent))
from rfc_to_bison import CORE, define, printed_rules, refs
import print_trees as pt
rules = {}
define(rules, [r.text for r in printed_rules(Path("edited.abnf").read_bytes(), margin=0)], False)
core = {}; define(core, [r.text for r in printed_rules(CORE.encode())], False)
while missing := {n for b in rules.values() for n in refs(b)} - set(rules):
    unknown = sorted(missing - set(core))
    if unknown: raise SystemExit("undefined: " + ", ".join(unknown))
    rules.update({n: core[n] for n in core if n in missing})
unused = sorted(set(rules) - {n for b in rules.values() for n in refs(b)} - {"module-stmt", "submodule-stmt"} - set(core))
print("rules:", len(rules), "| defined but never used:", unused[:12])
M = "module m{yang-version 2.0;namespace urn:m;prefix m;}"
cases = [("leaf-list-stmt", "leaf-list x {type T; }"), ("leaf-list-stmt", "leaf-list x {\n    type T;\n  }"),
         ("stmtsep", "a:b;c:d;"), ("stmtsep", "a:b;c:d;e:f;"), ("unknown-statement", "a:b{ " + M + "}"),
         ("unknown-statement", "a:b{" + M + " c:d;}"), ("unknown-statement", "a:b{leaf x{type T;} }"),
         ("type-stmt", "type T {length 1;}"), ("type-stmt", "type T {}"), ("type-stmt", "type T {length 1;pattern p;}"),
         ("type-stmt", "type T {pattern p;}"), ("type-stmt", "type T {range 1;}"), ("type-stmt", "type T {require-instance true;}"),
         ("type-stmt", "type T;"), ("module-stmt", "module m{yang-version 2.0;namespace urn:m;prefix m;leaf-list x{type T;} a:b;}")]
for start, text in cases:
    n = sum(1 for end, _ in pt.Parser(rules, text).rule(start, 0) if end == len(text))
    print(f"{n} tree(s): {start}: {text!r}")
