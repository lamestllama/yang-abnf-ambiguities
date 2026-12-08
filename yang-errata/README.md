# Four errata against the ABNF of RFC 7950, Section 14

Daniel van Vugt reported both RFC 5234 errata, [2968](https://www.rfc-editor.org/errata/eid2968) and [3076](https://www.rfc-editor.org/errata/eid3076), with one short input each and the two parse trees his own parser printed for it. The four reports here take the same form for the faults of RFC 7950 Section 14 found in [the YANG experiment](../yang-bison/README.md): the rule as printed, the corrected rule, the smallest input, and the trees. They are written for the RFC Editor.

| # | Rule | Smallest input | The two trees (or five) | Correction | Text |
|---|---|---|---|---|---|
| 1 | `leaf-list-stmt` | `leaf-list x {type T; }` | `type-stmt` already ends in `stmtsep`, and `leaf-list-stmt` writes another after it. The space belongs to the inner `stmtsep` in one tree and to the outer one in the other. | Drop the `stmtsep` after `type-stmt`, as `leaf-stmt` does. | [erratum-1.txt](erratum-1.txt), [trees](trees-1.txt), [corrected rule](corr-1.abnf) |
| 2 | `unknown-statement` | `a:b;c:d;` read as `stmtsep`, and `a:b{ module m{yang-version 1.1;namespace urn:m;prefix m;}}` | `unknown-statement` ends in `stmtsep`, which holds `unknown-statement`, so the second statement is nested or follows. `module-stmt` begins with its own `optsep`, so the space before `module` belongs to either. Two trees each. | Write the body as `"{" stmtsep *yang-stmt "}"`, with no trailing `stmtsep`, and a module or submodule inside it as the new `nested-module-stmt` and `nested-submodule-stmt`. | [erratum-2.txt](erratum-2.txt), [trees](trees-2a.txt) and [trees](trees-2b.txt), [corrected rules](corr-2.abnf) |
| 3 | `type-body-stmts` | `type T {length 1;}` | A lone `length` matches `string-restrictions` in one tree and `binary-specification` in the other. | Remove `binary-specification` from the choice. | [erratum-3.txt](erratum-3.txt), [trees](trees-3.txt), [corrected rule](corr-3.abnf) |
| 4 | `type-stmt` | `type T {}` | `type-body-stmts` is optional, and four of its alternatives match nothing, so the body is absent in one tree and empty through one of the four alternatives in each of the other four. Five trees. | Make `range-stmt`, `length-stmt` with patterns, `require-instance-stmt` and `length-stmt` mandatory in their rules. | [erratum-4.txt](erratum-4.txt), [trees](trees-4.txt), [corrected rules](corr-4.abnf) |

Each input has one tree under its correction, and each correction accepts the same modules. The same rules are in draft-ietf-netmod-yang2-01, and the trees there are the same with `yang-version 2.0`. The `fix-*.abnf` files are the five trial edits of the experiment, from which the four corrections were written.

## YANG 2.0

The same four corrections were reported and proposed to the working group's draft.

| Where | What |
|---|---|
| [netmod-wg/yang2 issue 12](https://github.com/netmod-wg/yang2/issues/12) | The four ambiguities, as a table of input, trees and correction. Text: [yang2-issue.md](yang2-issue.md). |
| [netmod-wg/yang2 pull request 13](https://github.com/netmod-wg/yang2/pull/13) | The corrected ABNF of the draft. Text: [pr-body.md](yang2/pr-body.md). It closes issue 12. |

The pull request changes only the four rules. [check-edited.py](yang2/check-edited.py) shows that each input of issue 12 has one tree under [edited.abnf](yang2/edited.abnf), that ordinary statements still parse, and that the only differences from [original.abnf](yang2/original.abnf) are the removal of `binary-specification` and the addition of `nested-module-stmt` and `nested-submodule-stmt`.

## Reproduce

```sh
python3 -I compose.py                  # rewrites erratum-1..4.txt from RFC 7950, corr-*.abnf and trees-*.txt
python3 -I print_trees.py RFC 14 START 'TEXT' [--replace corr-N.abnf]   # prints the trees of one input
(cd yang2 && python3 -I check-edited.py)
```

Both scripts read the grammar converter in [../yang-bison](../yang-bison).
