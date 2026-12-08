# Asking bison whether the grammar of YANG is ambiguous

RFC 7950 defines YANG 1.1, and section 14 of that RFC gives the grammar of YANG in ABNF. This experiment turns that grammar into a bison grammar by fixed rules, with no hand translation, and records what bison says about it. The grammar as published is ambiguous. The experiment then puts five trial repairs in place, one at a time, and records at each stage what bison says, what a count of parse trees finds and what two tools made for the question say.

It follows the experiment on the grammar of ABNF itself, RFC 5234 section 4, and is made by one general script. [rfc_to_bison.py](rfc_to_bison.py) takes an RFC, the sections that hold the rules and the rule to start from, and writes the bison grammar. With the settings of the first experiment it writes that experiment's grammars again, character for character.

The statements of YANG take strings as arguments, and the grammar of the statements treats each string as one piece. What the strings hold has grammars of its own. Those are tested apart, in [The grammars inside the strings](#the-grammars-inside-the-strings).

## What was found

The grammar of RFC 7950 section 14 gives some modules two or more parse trees, in five ways.

| Fault | Smallest module body with the fault | Parse trees |
| --- | --- | --- |
| A leaf-list has two separators in a row after its type: `leaf-list-stmt` writes `type-stmt stmtsep`, and a `type-stmt` already ends with a separator | `leaf-list x {type T; }` | 2 |
| A module inside an extension statement has white space of its own, next to the white space of the body | `a:b{ module m{...}}` | 2 |
| An extension statement ends with a separator, and a separator may hold extension statements | `a:b;c:d;` | 2 |
| A type body with a length and no pattern is a `string-restrictions` and also a `binary-specification` | `type T {length L;}` | 2 |
| An empty type body is absent, or is any of four restrictions that can be empty | `type T {}` | 5 |

The first is the one an ordinary module meets. A leaf-list written in the usual layout, with a line end and two spaces after its type, has four parse trees. A leaf, whose rule has no second separator, has one. The third grows with the text: three extension statements in a row have five trees.

Four of the five change no meaning. They are about which rule owns a space or an extension statement, as the two errata of RFC 5234 were. The fourth is different: only the type that `T` names says whether the length restricts a string or a binary value.

## What each tool says at each stage

Each stage adds one repair to the stage before it.

| Stage | Repair added | Conflicts (LALR and IELR) | Conflicts (canonical LR(1)) | Conflicts where bison shows one input with two parse trees | Conflict reports where bison gave up | Random modules with two or more trees, of 20,000 | AmbiDexter | Ambiguities the analyser of dk.brics.grammar shows a text for |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| published | | 1,035 | 2,487 | 4 | 1,003 | 15,409 | possibly ambiguous | 5 |
| repair-1 | leaf-list | 1,035 | 2,494 | 4 | 1,003 | 15,389 | possibly ambiguous | 5 |
| repair-2 | nested-module | 957 | 2,416 | 4 | 989 | 15,395 | possibly ambiguous | 5 |
| repair-3 | extension | 650 | 2,045 | 0 | 686 | 32 | possibly ambiguous | 1 |
| repair-4 | lone-length | 649 | 2,044 | 0 | 685 | 0 | unambiguous | 0 |
| repair-5 | empty-body | 649 | 2,044 | 0 | 685 | 0 | unambiguous | 0 |

**Bison finds one of the five.** Its four ambiguous inputs are the extension statement fault in four forms: after an extension statement and its separator, a space, a tab, a line feed or a carriage return and line feed continues that separator or begins the one around it. The derivations are in [evidence/published.ambiguous-inputs.txt](evidence/published.ambiguous-inputs.txt).

**Bison's silence shows nothing.** At repair-3 it shows no ambiguous input, and 32 of 20,000 random modules have two trees there. A conflict is not an ambiguity, and the absence of a shown ambiguity is not its absence. With every repair in place 649 conflicts remain. Each is on a lower-case letter: an extension statement and the keyword of the next statement both begin with a letter, and a parser that reads one character ahead cannot tell `acme:thing` from `action`.

**Counting parse trees finds four of the five.** [samples.py](samples.py) counts the trees of twelve small modules at every stage, and each repair removes its own fault and no other ([evidence/samples.txt](evidence/samples.txt)). [search.py](search.py) writes random modules from the rules of a stage and counts the trees of each. Two of the faults were found this way, after repairs for the first two that were known: the leaf-list and the module inside an extension statement.

**The fifth is not counted by any of the tools.** The translation writes no rule that matches the empty text, and the tree counters take an optional item to be absent when it is empty. [empty.py](empty.py) lists the places where that hides a fault: two until the last repair, and none after it ([evidence/empty.txt](evidence/empty.txt)). The bison grammars of repair-4 and repair-5 are the same file apart from the title.

**AmbiDexter passes the repaired grammar.** AmbiDexter is a tool of Bas Basten at CWI. Its test, which is Sylvain Schmitz's, looks for two derivations of one text in an approximation of the grammar that leaves no ambiguity out. A grammar that passes is unambiguous, and a grammar that fails may be ambiguous or may only be too hard for the approximation. It fails every stage that is known to be ambiguous and passes the last two, at both of the precisions it was run at ([evidence/ambidexter.txt](evidence/ambidexter.txt)). It also passes the grammar of ABNF with errata 2968 and 3076, which a separate Lean proof shows to be unambiguous, and fails that grammar as published.

**The analyser of dk.brics.grammar shows faults and passes nothing.** It is the tool of Brabrand, Giegerich and Møller. It looks at each production for a text that two alternatives both match, and for a text that the production divides between two neighbouring items in two ways. It works on approximations that leave no ambiguity out, and where it can it gives a text. In the published grammar it gives texts for two of the five faults: `length L;` as a type body, and extension statements such as `A:A;A:A;`. Bison shows no input for the first of these. With the repairs in place it gives no text, and 294 warnings remain that it cannot decide, so it does not pass the repaired grammar ([evidence/acla.txt](evidence/acla.txt)). It does not pass the grammar of ABNF with the errata either, which is known to be unambiguous.

## What this shows and what it does not

The five faults are certain. Each comes with a text that has two trees, and for four of them two programs that share no code after the rules are read count the same trees.

That the repaired grammar has no further fault is not shown. It is supported by evidence of three kinds, and none is a proof. The analyser of dk.brics.grammar adds none: it neither passes the repaired grammar nor shows a fault in it.

- **The search.** 200,000 random modules of the repaired grammar, about 34 million characters, have one tree each ([evidence/search-repair-5.txt](evidence/search-repair-5.txt)). Random modules are not all modules.
- **AmbiDexter.** Its method is sound: Schmitz proves that a grammar which passes the test is unambiguous. The program is not proved to follow its method. It is version 0.4 of 2011, and one line of its source had to be corrected before two of its four precisions would run. The pass recorded here is at the LR(0) and SLR(1) precisions, the two coarsest. At the finer two the test of this grammar needs more memory than it was given.
- **Bison.** It shows no ambiguous input and gives up on every conflict.

The repairs are this experiment's and not the RFC's. In the search every stage accepts each module written from the published grammar, and the published grammar accepts each module written from the stage, so on those modules a repair changes no accepted text ([evidence/search.txt](evidence/search.txt)).

Three choices limit what is tested.

- **Strings are tokens.** RFC 7950 defines 33 of its rules in prose, as `< a string that matches the rule > < identifier-arg >`. Each is one token here: a string as the scanner returns it. What a string holds is tested apart, in the next section. The scanner is not examined: where a string begins and ends in the text of a module, its quoting, and the joining of quoted pieces. RFC 7950 states those in prose.
- **Only the order the grammar states.** The RFC says in comments that the substatements of a statement can appear in any order. The ABNF states one order, and that is what is translated.
- **Only modules.** The grammars start from `module-stmt`.

## The grammars inside the strings

Each of the 33 rules that RFC 7950 defines in prose says that a string matches a rule it names: a `range-arg-str` is a string that matches `range-arg`. Because the stages take each string as one token, their start rule reaches 210 of the 290 rules of section 14. The other 80 say what the strings hold, and no stage tests them.

[inner.py](inner.py) finds those grammars from the text of the RFC and writes each as a grammar of its own. There is one for each rule that the prose names, and one for each of the two rules that nothing reaches at all, `instance-identifier` and `schema-nodeid`. With the stages they reach every rule of section 14. One of the 33 names a rule of another RFC, a URI of RFC 3986, and the same script writes that grammar from appendix A of that RFC.

| Grammars | Number | With no conflict in bison | Passed by AmbiDexter | Passed by the analyser of dk.brics.grammar | With a random text of two or more trees |
| --- | --- | --- | --- | --- | --- |
| Of RFC 7950 section 14 | 34 | 30 | 34 | 33 | 0 |
| The URI of RFC 3986, as published | 1 | 0 | 0 | 0 | 1 |
| The URI of RFC 3986, with a trial repair | 1 | 0 | 0 | 1 | 0 |

**No ambiguity was found in the 34 grammars of RFC 7950.** For 30 of them bison reports no conflict. A grammar with no conflict has a parser that never has a choice to make, so it is unambiguous, and here that comes from a program in wide use and not from research code. The four with conflicts are `if-feature-expr`, `range-arg`, `length-arg` and `path-arg`. AmbiDexter passes all four at each of its four precisions. The analyser of dk.brics.grammar passes three of them and is not sure of `if-feature-expr`, which therefore rests on AmbiDexter alone. No grammar has a place where nothing is matched in two ways, and of 20,000 random texts of each grammar none has two trees ([evidence/inner.txt](evidence/inner.txt), [evidence/ambidexter-inner.txt](evidence/ambidexter-inner.txt), [evidence/acla-inner.txt](evidence/acla-inner.txt)).

**The URI grammar is ambiguous as published, and RFC 3986 says so.** Every `IPv4address` is also a `reg-name`, so a host such as `192.0.2.1` has two parse trees. Section 3.2.2 of that RFC states this and settles it in prose: a host that matches `IPv4address` is an address. Of 15,380 random URIs 1,673 have two trees, in each of those examined because of such a host, and the analyser of dk.brics.grammar shows the host `0.0.0.0`.

**With that fault repaired, each tool decides a grammar the other cannot.** [repairs/rfc3986/host.abnf](repairs/rfc3986/host.abnf) takes `IPv4address` out of the choice of hosts, only to ask whether the grammar has another ambiguity. No random URI then has two trees, and the analyser of dk.brics.grammar passes the grammar. AmbiDexter does not: 35 productions are left at its finest precision. For `if-feature-expr` it is the other way about. Of these 36 grammars every one that is not known to be ambiguous is passed by at least one of the two, and neither passes them all.

As for the stages, a pass is the verdict of a program on the translation of the rules, and the translation is not proved correct.

## The repairs

Each repair is a file of ABNF rules that take the place of the RFC's, with the fault and the change stated at its head.

| File | Rules | Change |
| --- | --- | --- |
| [repairs/1-leaf-list.abnf](repairs/1-leaf-list.abnf) | `leaf-list-stmt` | `type-stmt stmtsep` becomes `type-stmt`, as `leaf-stmt` has it |
| [repairs/2-nested-module.abnf](repairs/2-nested-module.abnf) | `yang-stmt`, and two new rules | Inside an extension statement a module and a submodule are written like every other statement: no white space in front and a separator behind |
| [repairs/3-extension.abnf](repairs/3-extension.abnf) | `unknown-statement` | It no longer ends with a separator, and its body is written like the body of every other statement |
| [repairs/4-lone-length.abnf](repairs/4-lone-length.abnf) | `type-body-stmts` | `binary-specification`, which accepts nothing that `string-restrictions` does not, is removed from the choice |
| [repairs/5-empty-body.abnf](repairs/5-empty-body.abnf) | `numerical-restrictions`, `string-restrictions`, `instance-identifier-specification` | Each holds at least one statement, and the empty body is left to the option in `type-stmt` |

The third repair relies on the second. A sixth file, [repairs/rfc3986/host.abnf](repairs/rfc3986/host.abnf), is the trial repair of the URI grammar and is no part of the stages.

## The general script

```sh
./rfc_to_bison.py sources/rfc/rfc7950.txt --section 14 --start module-stmt
./rfc_to_bison.py sources/rfc/rfc7950.txt --section 14 --start module-stmt --replace repairs/1-leaf-list.abnf
./rfc_to_bison.py rfc5234.txt --section 4 --section B.1 --start rulelist --flat
```

`--section` chooses the rules, `--start` names the rule the grammar starts from and `--replace` names a file of ABNF rules to put in place: an erratum or a trial repair. `--counting` writes the same grammar with a driver that counts parse trees, and `--positions` prints where each chosen rule is in the RFC. Nothing in the script is about YANG.

**Which text is a rule.** A rule is a line of the form `name =`, indented, together with the lines after it that are not blank and are indented more deeply. Its section is the last numbered or appendix heading before it. These are the definitions of the script that writes the Lean grammar for the proof that ABNF is unambiguous. For 289 of the 290 rules of section 14 that script gives the same position and fingerprint as [sources/rules.tsv](sources/rules.tsv). It leaves out `yang-stmt`, which runs over a page. Here a rule goes on across a page break when the first line after the break is indented more deeply.

**Prose.** A rule that the RFC defines wholly in prose is one bison token. A rule that is named and not defined is taken from the core rules of RFC 5234 appendix B.1 when it is one of them, and stops the script otherwise.

**The translation.** The six rules are stated in full at the head of the script. They are those of the first experiment with one change. That experiment writes a concatenation out once for every choice of absent items, which for a YANG statement with fifteen optional substatements is 32,768 alternatives. Here a concatenation is a chain: its first item with the rest, its first item alone when the rest may be absent, and the rest alone when the first item may be absent. `--flat` gives the rule of the first experiment.

## How the translation is checked

The translation is a program and is not proved correct. These checks stand behind it.

- **The first experiment comes out the same.** With `--flat` the script writes, from RFC 5234 section 4 and appendix B.1, the four grammars of the ABNF experiment, the same after the title ([evidence/abnf-experiment.txt](evidence/abnf-experiment.txt)).
- **Two counts of parse trees agree.** [trees.py](trees.py) counts the trees of a text from the rules, without bison. [glr.py](glr.py) runs the generated grammar as a GLR parser that counts trees. Over twelve modules at six stages there are 72 counts made twice and no difference ([evidence/samples.txt](evidence/samples.txt)).
- **The second reading has not been run.** [crosscheck.py](crosscheck.py) reads every rule a second time with the Python package `abnf` of Charles Yeomans and compares. It needs that package, and no result is recorded here.

A test on some texts shows agreement on those texts and nothing beyond them.

## Files

| File | Holds |
| --- | --- |
| [sources/](sources/) | RFC 7950 and RFC 3986 as fetched from rfc-editor.org, their fingerprints, and the position of each grammar rule |
| [rfc_to_bison.py](rfc_to_bison.py) | The general script: finds the rules of an RFC, reads them and writes the bison grammar |
| [repairs/](repairs/) | The five trial repairs, and in `rfc3986/` the one of the URI grammar |
| [yang.py](yang.py) | The experiment: which RFC, section and start rule, and the stages. It writes the grammars |
| [inner.py](inner.py) | The grammars inside the strings: finds them, writes them and runs the checks on each |
| [generated/](generated/) | The grammar of each stage, and in `inner/` the grammars inside the strings |
| [trees.py](trees.py), [glr.py](glr.py) | The two counters of parse trees |
| [samples.py](samples.py), [search.py](search.py), [empty.py](empty.py), [crosscheck.py](crosscheck.py) | The checks |
| [run.sh](run.sh) | Writes the grammars again, asks bison about each and runs the checks |
| [ambidexter.sh](ambidexter.sh) | Asks AmbiDexter about each stage, or about the grammars inside the strings |
| [acla.py](acla.py) | Asks the analyser of dk.brics.grammar about each stage, or about the grammars inside the strings |
| [evidence/](evidence/) | The output of bison, of the checks and of the two tools |

## Running it

Needs Python 3.10 or later, bison 3.8 and gcc.

```sh
./run.sh                 # about forty minutes, most of them bison searching for ambiguous inputs
python3 crosscheck.py    # needs: pip install abnf==2.9.1
```

AmbiDexter needs Java and is fetched, corrected in one line and compiled apart from this experiment:

```sh
git clone https://github.com/cwi-swat/ambidexter
sed -i 's/bitset.intersects((BitSet)set)/bitset.intersects(((SymbolBitSet) set).bitset)/' \
    ambidexter/src/nl/cwi/sen1/AmbiDexter/grammar/SymbolBitSet.java
mkdir ambidexter-build
javac -nowarn -d ambidexter-build $(find ambidexter/src -name '*.java' | grep -v /test/)
./ambidexter.sh ambidexter-build
./ambidexter.sh ambidexter-build inner    # the grammars inside the strings, a few minutes
```

The analyser of dk.brics.grammar is published as a compiled program, and its source is given on request. It takes about two minutes for each stage:

```sh
curl -LO https://www.brics.dk/grammar/dist/grammar-all.jar
python3 acla.py grammar-all.jar > evidence/acla.txt
python3 acla.py grammar-all.jar inner > evidence/acla-inner.txt
```

`run.sh`, `ambidexter.sh` and `acla.py` compare with the ABNF experiment when it lies beside this one as `../abnf-bison`.

## Licence

Original code is under the MIT licence. `sources/rfc/rfc7950.txt` is an unmodified copy and keeps its own terms and notices.
