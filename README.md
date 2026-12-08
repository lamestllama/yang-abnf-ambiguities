# Ambiguities in the ABNF of YANG

Section 14 of RFC 7950 gives the grammar of YANG in ABNF. Under that grammar some modules have more than one parse tree, and the same rules are in draft-ietf-netmod-yang2. This repository holds the working behind that finding, so that it can be checked and run again.

- [yang-bison](yang-bison/README.md) turns the grammar of Section 14 into a bison grammar by fixed rules, with no hand translation. It then asks bison, two parse-tree counters, a random search, AmbiDexter and the analyser of dk.brics.grammar about it, before and after each of five trial repairs. Five faults are found.
- [yang-errata](yang-errata/README.md) holds the four errata written from those repairs (two of the faults share one correction). Each gives the rule as printed, the corrected rule, the smallest input and its parse trees. The folder also holds the same change to the draft's ABNF and a script that checks it.
- [abnf-bison](abnf-bison/README.md) applies the same method to the grammar of ABNF itself, Section 4 of RFC 5234, where it finds the faults of the two verified errata 2968 and 3076. The YANG experiment compares its tools against this one.

Each folder says what it needs and how to run it. The RFC texts are included with their checksums, so every result is computed from the same input. Everything here is under the MIT licence; the terms are in each folder's LICENSE file.
