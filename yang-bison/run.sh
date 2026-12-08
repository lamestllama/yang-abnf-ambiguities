#!/bin/bash
# Copyright (c) 2026 Eric Parsonage
# Released under the MIT licence, whose terms are in the file LICENSE.
#
# Writes the bison grammar of every stage from the RFC text, asks bison about each and runs the
# checks. Needs python3, bison 3.8 and gcc. It takes about forty minutes, most of them bison
# searching for ambiguous inputs.
set -e
cd "$(dirname "$0")"
mkdir -p generated evidence work
(cd sources && sha256sum -c SHA256SUMS)

# Where each rule is in the RFC, and the grammar of every stage.
./rfc_to_bison.py sources/rfc/rfc7950.txt --section 14 --positions > sources/rules.tsv
./rfc_to_bison.py sources/rfc/rfc3986.txt --section A --positions > sources/rules-rfc3986.tsv
python3 yang.py | tee evidence/generated.txt
stages=$(python3 -c 'import yang; print(*yang.STAGES)')

for stage in $stages; do
  for type in lalr ielr canonical-lr; do
    found=$(bison -Dlr.type=$type -o /dev/null generated/$stage.y 2>&1 |
            sed -n 's/.*warning: \([0-9]* [a-z/]* conflicts\?\) \[.*/\1/p' |
            paste -sd, - | sed 's/,/, /g')
    echo "$stage, $type: ${found:-no conflicts}"
  done
done | tee evidence/conflicts.txt

# A "unifying example" is one input with two parse trees, which bison prints as "Example:".
# Where bison prints a "First example" and a "Second example" it gave up on that conflict
# without deciding. The full reports are large and stay in work/. The conflicts with one
# ambiguous input are kept.
for stage in $stages; do
  report=work/$stage.counterexamples.txt
  bison -Wcounterexamples -o /dev/null generated/$stage.y 2> $report || true
  awk '/warning: .* conflict on token/ { if (keep) printf "%s", block; block = ""; keep = 0 }
       { block = block $0 "\n" }
       /^  Example:/ { keep = 1 }
       END { if (keep) printf "%s", block }' $report |
    sed 's/ *$//' > work/$stage.ambiguous.txt
  rm -f evidence/$stage.ambiguous-inputs.txt
  if [ -s work/$stage.ambiguous.txt ]; then
    cp work/$stage.ambiguous.txt evidence/$stage.ambiguous-inputs.txt
  fi
  echo "$stage: $(grep -c '^  Example:' $report || true) conflicts with one ambiguous input," \
       "$(grep -c 'First example:' $report || true) undecided"
done | tee evidence/counterexamples-summary.txt

python3 samples.py | tee evidence/samples.txt
python3 empty.py | tee evidence/empty.txt
python3 search.py 20000 | tee evidence/search.txt
last=${stages##* }
python3 search.py 200000 $last | tee evidence/search-$last.txt

# The grammars inside the strings, which the stages take as tokens.
python3 inner.py 20000 | tee evidence/inner.txt

# With --flat the same script writes, for the grammar of ABNF in RFC 5234, the grammars of the
# first experiment. This is checked when that experiment lies beside this one.
abnf=../abnf-bison
if [ -d $abnf/generated ]; then
  printf 'elements = alternation *WSP\nrulelist = 1*( rule / (*WSP c-nl) )\n' > work/errata.abnf
  rules=($abnf/sources/rfc/rfc5234.txt --section 4 --section B.1 --start rulelist --flat)
  same() {
    diff -q <(tail -n +3 "$1") <(tail -n +3 "$2") > /dev/null && echo same || echo DIFFERENT
  }
  ./rfc_to_bison.py "${rules[@]}" > work/abnf-published.y
  ./rfc_to_bison.py "${rules[@]}" --counting > work/abnf-published-glr.y
  ./rfc_to_bison.py "${rules[@]}" --replace work/errata.abnf > work/abnf-corrected.y
  ./rfc_to_bison.py "${rules[@]}" --replace work/errata.abnf --counting > work/abnf-corrected-glr.y
  for name in published published-glr corrected corrected-glr; do
    echo "$name.y of the ABNF experiment, after the title:" \
         "$(same work/abnf-$name.y $abnf/generated/$name.y)"
  done | tee evidence/abnf-experiment.txt
fi
