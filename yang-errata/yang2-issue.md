Title: Four ambiguities in the ABNF of Section 14

Under the rules of Section 14 of draft-ietf-netmod-yang2-01, these inputs have more than one parse tree. RFC 7950 has the same rules, and errata giving the trees and the corrected rules have been submitted against it.

| Rule | Input | Trees | Correction |
|---|---|---|---|
| leaf-list-stmt | `leaf-list x {type T; }` | 2 | `type-stmt` without the `stmtsep` after it, as in leaf-stmt |
| unknown-statement | `a:b;c:d;` as stmtsep, and `a:b{ module m{yang-version 2.0;namespace urn:m;prefix m;}}` | 2 and 2 | the body `"{" stmtsep *yang-stmt "}"` with no `stmtsep` after it, and a module or submodule inside it written as a statement ending in `stmtsep` |
| type-body-stmts | `type T {length 1;}` | 2 | binary-specification removed from the choice |
| type-stmt | `type T {}` | 5 | numerical-restrictions, string-restrictions, instance-identifier-specification and binary-specification each hold at least one statement |

Each correction accepts the same modules and leaves each input one tree.
