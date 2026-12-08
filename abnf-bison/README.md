# Asking bison whether ABNF is ambiguous

RFC 5234 defines ABNF, the notation most IETF standards use for their syntax, and section 4 of that RFC gives the grammar of ABNF in ABNF. This experiment turns that grammar into a bison grammar by fixed rules, with no hand translation, and records what bison says about it, before and after the two verified errata (2968 and 3076).

## What bison found

| Grammar | Conflicts (LALR and IELR) | Conflicts (canonical LR(1)) | Conflicts where bison shows one input with two parse trees | Conflict reports where bison gave up |
| --- | --- | --- | --- | --- |
| As published | 24 | 56 | 8 | 22 |
| With errata 2968 and 3076 | 16 | 48 | 0 | 20 |

**The published grammar is ambiguous, and bison shows where.** Its eight ambiguous inputs are the two errata, each in several forms:

- **Erratum 3076.** `c_nl • SP c_nl`: after a line end, a space and another line end can be one blank line (`*c-wsp c-nl`, with the first line end and the space read as continuation white space) or two blank lines.
- **Erratum 2968.** `rulename defined_as alternation • CR lf wsp c_nl`: after the last element of a rule, a line end and a space can be trailing white space of the rule (`elements = alternation *c-wsp`) or the end of the rule followed by a blank line.

The full derivations are in [evidence/published.counterexamples.txt](evidence/published.counterexamples.txt).

**The corrected grammar is left undecided.** With both errata applied bison finds no ambiguous input, but 16 conflicts remain and it gives up on every one of them. A conflict is not an ambiguity: it means only that a parser reading one token ahead cannot choose. Here the choice between "this white space continues the rule" and "this white space ends it" depends on what follows a run of white space and comments of any length, so no fixed amount of lookahead settles it.

So bison locates the problem in the published grammar and cannot say whether the corrections remove all of it. That question needs a proof, which was written separately in Lean and is not part of this repository.

## How the grammar is translated

[gen.py](gen.py) applies six fixed rules to every ABNF rule reachable from `rulelist`. They are stated in full at the top of that file. In short:

1. Bytes that the grammar never tells apart become one token.
2. A rule name becomes a nonterminal of the same name.
3. Alternation and concatenation become bison alternatives and right-hand sides.
4. `1*X` becomes a left-recursive list; other repetitions are built from that and from optional items.
5. Nothing derives the empty string: a concatenation with an optional item is written once with it and once without.
6. A group that needs a name gets one, and identical groups share it.

The rule text is cut from the RFC at the byte positions in [sources/rules.tsv](sources/rules.tsv), and each piece is checked against its SHA-256 fingerprint before use. The two errata are the two lines at the end of [abnf.py](abnf.py).

## How the translation is checked

The translation is a program and is not proved correct. Two checks stand behind it.

- **Each rule is read twice.** [crosscheck.py](crosscheck.py) reads all 39 rule texts with a second, unrelated ABNF parser (the Python package `abnf` by Charles Yeomans) and compares the result with the reader used by the generator: 0 differences ([evidence/crosscheck.log](evidence/crosscheck.log)).
- **The generated grammar is compared with a direct count of parse trees.** [check.py](check.py) runs each generated grammar as a GLR parser that counts parse trees, and compares it with the tree counter in [abnf.py](abnf.py), which works from the ABNF rules without bison. Over every string of up to five symbols from a 20-symbol alphabet followed by a line end, and every string of up to four symbols without one (3,536,840 strings):

  | Grammar | Rejected | One tree | Two or more trees | Disagreements between the two counters |
  | --- | --- | --- | --- | --- |
  | As published | 3,359,755 | 174,501 | 2,584 | 0 |
  | With errata | 3,359,755 | 177,085 | 0 | 0 |

  Both grammars accept the same strings in this set, and every string that was ambiguous has one tree after the errata.

A test on strings of bounded length shows agreement on those strings and nothing beyond them.

## Files

| File | Holds |
| --- | --- |
| [sources/](sources/) | RFC 5234 as fetched from rfc-editor.org, its fingerprint, and the position of each grammar rule |
| [abnf.py](abnf.py) | Reads the rule text; counts parse trees directly |
| [gen.py](gen.py) | The translation to bison |
| [generated/](generated/) | The four generated grammars: published and corrected, plain and tree-counting |
| [check.py](check.py), [crosscheck.py](crosscheck.py) | The two checks above |
| [run.sh](run.sh) | Regenerates the grammars and bison's reports |
| [evidence/](evidence/) | Bison's output and the check results |

## Running it

Needs Python 3, bison 3.8 and gcc.

```sh
./run.sh                 # about four minutes, nearly all of it bison searching for ambiguous inputs
python3 check.py 5       # the string comparison
python3 crosscheck.py    # needs: pip install abnf==2.9.1
```

## Licence

Original code is under the MIT licence. `sources/rfc/rfc5234.txt` is an unmodified copy and keeps its own terms and notices.
