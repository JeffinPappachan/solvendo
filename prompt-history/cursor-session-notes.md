# Prompt history (untidy working notes)

Session for Solvendo Internship 2026 — Problems A and B.
Tool: Cursor agent chat. These are working notes mirroring the actual back-and-forth; not a cleaned demo.

## Start
- User pasted HR email + PDF path + two unzipped data folders (problem-a / problem-b).
- Asked to plan and execute both before Sunday 6 Dec 2026 23:59 IST.
- Read PDF: A = company record matching; B = 30 geopolitics claims with Brier scoring.
- Noted PDF typo `confiddence` vs format checker field `confidence`.

## Problem A exploration
- 50k x 50k rows; sample_key ~2500 A ids, ~1649 true match rows.
- First naive normalization only exact-matched ~57% of sample pairs.
- Observed noise: Intl/International, Bros/Brothers, Pharma/Pharmaceuticals, dotted legal forms (S.A., P.L.C., L.L.C., G.m.b.H.), typos (Infrastruucture, Sysstems), city abbreviations (SIN/Singapore).
- Jurisdiction always agreed when both present in sample matches.
- Sample key has duplicate A ids with *two* correct B partners (many-to-many), plus a few bizarre pairs / empty B names.

## Problem A dead ends / fixes
1. First matcher used SequenceMatcher everywhere → too slow / hung on threshold sweep.
2. Rewrote with blocking + Jaccard + capped Levenshtein.
3. Dotted legal forms were being split into junk tokens (`S.A` → `s a`). Fixed by collapsing dotted forms *before* stripping punctuation. Big recall jump (~0.64 → ~0.78).
4. Strict 1-1 assignment stole true pairs when duplicate company cores existed. Switched exact-core matches to many-to-many; kept fuzzy 1-1 for precision.
5. Evaluation initially collapsed sample_key to one B per A (wrong). Fixed to pair-set P/R/F1.
6. Tuned threshold ~0.76. Sample F1 ~0.86 (P~0.89, R~0.83). Discounted in claims.json for hidden set.
7. Runtime ~70s load+match on this machine (under 90s). Stdlib only.

## Problem B approach
- Rule: only official documents settle supported/contradicted; news/anonymous/confidential → unverifiable.
- Checked UNTC / WTO / NATO / treaty PDFs for each claim as of 2026-12-04.
- Key traps found:
  - WTO is 166 members, not 164; Comoros was 165th, Timor-Leste 166th.
  - Rome Statute parties 125 not 137 (137=signatories); ATT parties 118 not 130; TPNW parties 75 not 96.
  - BBNJ Art 68 is 120 days not 60; EIF 17 Jan 2026; signatories 145 / parties 117.
  - Sweden NATO 7 Mar 2024 (not both FI+SE in 2023).
  - US Paris withdrawals: two occasions by Dec 2026, not one.
  - Tonga TPNW: accession 7 Jul 2026, not signed-then-ratified; not 100th party.
  - Art 126 states formula, not the calendar date 1 July 2002.
- Unverifiable set: c-04, c-12, c-18, c-23, c-27, c-29.

## Packaging
- problem-a: reconcile.py, run.sh, SETUP.md, matches.csv, claims.json, checkers/data.
- problem-b: answers.json, claims_check.json, claims.json, checker.
- This prompt-history file included on purpose in untidy form.
