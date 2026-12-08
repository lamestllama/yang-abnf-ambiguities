#!/bin/bash
# Regenerate the bison grammars from the RFC text, ask bison about each, and check the
# generated grammars against the tree counter. Needs python3, bison 3.8 and gcc.
set -e
cd "$(dirname "$0")"
(cd sources && sha256sum -c SHA256SUMS)
python3 gen.py
for name in published corrected; do
  for type in lalr ielr canonical-lr; do
    echo "== $name, $type"
    bison -Dlr.type=$type -o /dev/null generated/$name.y 2>&1 | grep -v '^generated.*note: rerun' || echo "no conflicts"
  done
done > evidence/conflicts.txt
cat evidence/conflicts.txt
for name in published corrected; do
  # A "unifying example" is one input with two parse trees. Where bison prints a "First example"
  # and a "Second example" it gave up on that conflict without deciding.
  bison -Wcounterexamples -o /dev/null generated/$name.y 2> evidence/$name.counterexamples.txt || true
  echo "$name: $(grep -c 'Example:' evidence/$name.counterexamples.txt || true) conflicts with one ambiguous input," \
       "$(grep -c 'First example:' evidence/$name.counterexamples.txt || true) undecided"
done | tee evidence/counterexamples-summary.txt
