#!/bin/bash
# Copyright (c) 2026 Eric Parsonage
# Released under the MIT licence, whose terms are in the file LICENSE.
#
# Asks AmbiDexter about the grammar of every stage, and about the two grammars of the ABNF
# experiment when that experiment lies beside this one.
#
# AmbiDexter (Bas Basten, CWI, version 0.4 of 2011) is not part of this experiment and is not
# kept here. It reads a grammar in the form bison takes. Its Noncanonical Unambiguity test,
# which is Sylvain Schmitz's, looks for two derivations of one text in an approximation of the
# grammar that leaves no ambiguity out. When the test leaves no production, the grammar is
# unambiguous. When it leaves some, the grammar may be ambiguous or the approximation may be too
# coarse. The precisions are LR(0), SLR(1), LALR(1) and LR(1), from the coarsest.
#
# One line of its source is corrected first. `SymbolBitSet.intersects` casts its argument to
# the wrong class, and without the correction the SLR(1) and LALR(1) precisions stop with an
# error. The sed command below makes it.
#
#     git clone https://github.com/cwi-swat/ambidexter
#     sed -i 's/bitset.intersects((BitSet)set)/bitset.intersects(((SymbolBitSet) set).bitset)/' \
#         ambidexter/src/nl/cwi/sen1/AmbiDexter/grammar/SymbolBitSet.java
#     mkdir ambidexter-build
#     javac -nowarn -d ambidexter-build $(find ambidexter/src -name '*.java' | grep -v /test/)
#     ./ambidexter.sh ambidexter-build
#
# The stages are asked at LR(0) and SLR(1). At LALR(1) the test of a stage passes fifty million
# pairs of states and needs more memory than the 5 GB it was given here.
#
# With a second argument, `inner`, it asks instead about the grammars inside the strings, which
# inner.py writes, at all four precisions:
#
#     ./ambidexter.sh ambidexter-build inner
set -e
classes=$(realpath "${1:?the directory of the compiled classes of AmbiDexter}")
cd "$(dirname "$0")"

# ask NAME GRAMMAR PRECISION...
ask() {
  name=$1 grammar=$2
  shift 2
  for precision in "$@"; do
    out=$(java -Xmx5g -cp "$classes" nl.cwi.sen1.AmbiDexter.Main -nu -$precision "$grammar" 2>&1)
    size=$(echo "$out" | sed -n 's/^Grammar size: \([0-9]* productions\).*/\1/p')
    left=$(echo "$out" | sed -n 's/^Used productions: //p' | tail -1)
    case $left in
      0) verdict="unambiguous by the test" ;;
      "") verdict="no answer" ;;
      *) verdict="possibly ambiguous" ;;
    esac
    echo "$name, $precision: $size, ${left:-none reported} left, $verdict"
  done
}

if [ "$2" = inner ]; then
  for grammar in generated/inner/*.y; do
    ask "$(basename "$grammar" .y)" "$grammar" lr0 slr1 lalr1 lr1
  done | tee evidence/ambidexter-inner.txt
  exit
fi

for stage in $(python3 -c 'import yang; print(*yang.STAGES)'); do
  ask "$stage" generated/$stage.y lr0 slr1
done | tee evidence/ambidexter.txt
abnf=../abnf-bison/generated
if [ -d $abnf ]; then
  for name in published corrected; do
    ask "the grammar of ABNF, $name" $abnf/$name.y lr0 slr1 lalr1 lr1
  done | tee -a evidence/ambidexter.txt
fi
