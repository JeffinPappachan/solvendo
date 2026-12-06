#!/usr/bin/env python3
"""
Company-record reconciler for Solvendo Problem A.

Offline, stdlib-only matcher for ~50k x 50k messy company registers.
Designed to finish well under 90 seconds on one CPU core.
"""

from __future__ import annotations

import csv
import re
import sys
import time
from collections import defaultdict
from typing import Dict, List, Optional, Sequence, Set, Tuple


# ---------------------------------------------------------------------------
# Name normalization
# ---------------------------------------------------------------------------

# Apply on the raw lowercased string BEFORE stripping other punctuation,
# so S.A. / L.L.C. / G.m.b.H. collapse to single legal tokens.
_DOTTED_FORMS: Sequence[Tuple[str, str]] = (
    (r"\bs\.?\s*a\.?\s*r\.?\s*l\.?\b", "sarl"),
    (r"\bg\.?\s*m\.?\s*b\.?\s*h\.?\b", "gmbh"),
    (r"\bp\.?\s*l\.?\s*c\.?\b", "plc"),
    (r"\bl\.?\s*l\.?\s*c\.?\b", "llc"),
    (r"\bl\.?\s*l\.?\s*p\.?\b", "llp"),
    (r"\bn\.?\s*v\.?\b", "nv"),
    (r"\bb\.?\s*v\.?\b", "bv"),
    (r"\bk\.?\s*k\.?\b", "kk"),
    (r"\ba\.?\s*g\.?\b", "ag"),
    (r"\bs\.?\s*a\.?\b", "sa"),
    (r"\bpvt\.?\b", "pvt"),
    (r"\bpte\.?\b", "pte"),
    (r"\bltd\.?\b", "ltd"),
    (r"\binc\.?\b", "inc"),
    (r"\bcorp\.?\b", "corp"),
    (r"\bco\.?\b", "co"),
    (r"\bbros\.?\b", "bros"),
    (r"\bintl\.?\b", "intl"),
)

_WORD_REPLACEMENTS: Sequence[Tuple[str, str]] = (
    (r"\bprivate\s+limited\b", "ltd"),
    (r"\bprivate\s+ltd\b", "ltd"),
    (r"\bpvt\s+ltd\b", "ltd"),
    (r"\bpvt\s+limited\b", "ltd"),
    (r"\bpte\s+ltd\b", "pte ltd"),
    (r"\bpublic\s+limited\s+company\b", "plc"),
    (r"\blimited\s+liability\s+company\b", "llc"),
    (r"\blimited\b", "ltd"),
    (r"\bltda\b", "ltda"),
    (r"\bincorporated\b", "inc"),
    (r"\bcorporation\b", "corp"),
    (r"\bcompany\b", "co"),
    (r"\baktiengesellschaft\b", "ag"),
    (r"\bkabushiki\s+kaisha\b", "kk"),
    (r"\binternational\b", "intl"),
    (r"\binternatl\b", "intl"),
    (r"\bbrothers\b", "bros"),
    (r"\bpharmaceuticals\b", "pharma"),
    (r"\bpharmaceutical\b", "pharma"),
    (r"\binfrastruucture\b", "infra"),
    (r"\binfrastructure\b", "infra"),
    (r"\bindustries\b", "inds"),
    (r"\bindustry\b", "inds"),
    (r"\btechnologies\b", "tech"),
    (r"\btechnology\b", "tech"),
    (r"\bsystems\b", "sys"),
    (r"\bsysstems\b", "sys"),  # typo seen in sample
    (r"\bkabushik\s+kaisha\b", "kk"),  # truncated spelling of kabushiki kaisha
    (r"\band\s+sons\b", "sons"),
    (r"\bgroup\b", "grp"),
    (r"\bnational\b", "natl"),
    (r"\bprivate\b", "pvt"),
)

_DOTTED_RE = [(re.compile(p), r) for p, r in _DOTTED_FORMS]
_WORD_RE = [(re.compile(p), r) for p, r in _WORD_REPLACEMENTS]

_LEGAL_TOKENS = frozenset({
    "ltd", "llc", "llp", "inc", "corp", "co", "gmbh", "sarl", "nv", "bv",
    "plc", "sa", "ag", "fze", "kk", "ltda", "pte", "pvt", "the", "of", "and",
})

_CITY_ALIASES = {
    "sin": "singapore", "singapore": "singapore",
    "sha": "sharjah", "sharjah": "sharjah",
    "bel": "belo horizonte", "belo horizonte": "belo horizonte",
    "abu": "abu dhabi", "abu dhabi": "abu dhabi",
    "edi": "edinburgh", "edinburgh": "edinburgh",
    "par": "paris", "paris": "paris",
    "rot": "rotterdam", "rotterdam": "rotterdam",
    "fra": "frankfurt", "frankfurt": "frankfurt",
    "tok": "tokyo", "tokyo": "tokyo",
    "ams": "amsterdam", "amsterdam": "amsterdam",
    "dub": "dubai", "dubai": "dubai",
    "mum": "mumbai", "mumbai": "mumbai",
    "hou": "houston", "houston": "houston",
    "chi": "chicago", "chicago": "chicago",
    "dus": "dusseldorf", "dusseldorf": "dusseldorf",
    "düsseldorf": "dusseldorf",
    "tou": "toulouse", "toulouse": "toulouse",
    "munchen": "munich", "munich": "munich", "mun": "munich",
}


def normalize_name(name: str) -> str:
    """Collapse dotted legal forms, punctuation, and abbreviations."""
    if not name:
        return ""
    n = name.lower().replace("&", " and ")
    # Dotted legal forms first (while dots still present).
    for pat, repl in _DOTTED_RE:
        n = pat.sub(repl, n)
    n = re.sub(r"[^a-z0-9]+", " ", n)
    n = re.sub(r"\s+", " ", n).strip()
    for pat, repl in _WORD_RE:
        n = pat.sub(repl, n)
    return re.sub(r"\s+", " ", n).strip()


def core_name(normalized: str) -> str:
    """Identity tokens only — drop legal fluff for fuzzy comparison."""
    toks = [t for t in normalized.split() if t not in _LEGAL_TOKENS]
    return " ".join(toks) if toks else normalized


def normalize_city(city: str) -> str:
    c = re.sub(r"[^a-z0-9 ]+", " ", city.strip().lower())
    c = re.sub(r"\s+", " ", c).strip()
    return _CITY_ALIASES.get(c, c)


def parse_year(date_str: str) -> Optional[int]:
    if not date_str:
        return None
    m = re.search(r"(19|20)\d{2}", date_str)
    return int(m.group(0)) if m else None


def levenshtein_leq(a: str, b: str, max_dist: int = 2) -> int:
    """Early-exit Levenshtein; returns distance or max_dist+1 if worse."""
    if a == b:
        return 0
    la, lb = len(a), len(b)
    if abs(la - lb) > max_dist:
        return max_dist + 1
    if la > lb:
        a, b = b, a
        la, lb = lb, la
    prev = list(range(la + 1))
    for i, cb in enumerate(b, 1):
        cur = [i] + [0] * la
        row_min = cur[0]
        for j, ca in enumerate(a, 1):
            cur[j] = min(
                cur[j - 1] + 1,
                prev[j] + 1,
                prev[j - 1] + (0 if ca == cb else 1),
            )
            if cur[j] < row_min:
                row_min = cur[j]
        if row_min > max_dist:
            return max_dist + 1
        prev = cur
    return prev[la]


# ---------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------

class Record:
    __slots__ = (
        "rid", "name", "jurisdiction", "city", "year", "address",
        "norm", "core", "tokens", "prefix", "sorted_key",
    )

    def __init__(self, row: Dict[str, str]):
        self.rid = row["record_id"].strip()
        self.name = row.get("name", "")
        self.jurisdiction = row.get("jurisdiction", "").strip().upper()
        self.city = normalize_city(row.get("city", ""))
        self.year = parse_year(row.get("incorporated", ""))
        self.address = row.get("address_line", "").strip().lower()
        self.norm = normalize_name(self.name)
        self.core = core_name(self.norm)
        toks = self.core.split()
        self.tokens = frozenset(toks)
        self.sorted_key = " ".join(sorted(toks)) if toks else ""
        self.prefix = ""
        for t in toks:
            if len(t) >= 3:
                self.prefix = t[:3]
                break
        if not self.prefix and toks:
            self.prefix = toks[0][:3]


def load_register(path: str) -> List[Record]:
    with open(path, newline="", encoding="utf-8") as f:
        return [Record(row) for row in csv.DictReader(f)]


# ---------------------------------------------------------------------------
# Similarity
# ---------------------------------------------------------------------------

def token_jaccard(a: frozenset, b: frozenset) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    if inter == 0:
        return 0.0
    return inter / float(len(a | b))


def name_similarity(a: Record, b: Record) -> float:
    if a.core == b.core and a.core:
        return 1.0
    if a.sorted_key and a.sorted_key == b.sorted_key:
        return 0.99

    jac = token_jaccard(a.tokens, b.tokens)
    if jac == 0.0:
        if a.core and b.core and abs(len(a.core) - len(b.core)) <= 2:
            d = levenshtein_leq(a.core, b.core, 2)
            if d <= 2:
                return 0.88 - 0.04 * d
        return 0.0

    score = jac
    # Skip expensive edit distance when token overlap is already decisive.
    if 0.55 <= jac < 0.92 and a.core and b.core:
        if abs(len(a.core) - len(b.core)) <= 3 and max(len(a.core), len(b.core)) <= 40:
            d = levenshtein_leq(a.core, b.core, 2)
            if d == 0:
                score = max(score, 1.0)
            elif d == 1:
                score = max(score, 0.93)
            elif d == 2:
                score = max(score, 0.88)
    return score


def pair_score(a: Record, b: Record) -> float:
    if a.jurisdiction and b.jurisdiction and a.jurisdiction != b.jurisdiction:
        return 0.0
    s = name_similarity(a, b)
    if s < 0.70:
        return s
    if a.jurisdiction and b.jurisdiction:
        s += 0.03
    # City agreement is a strong disambiguator among duplicate-looking names.
    if a.city and b.city:
        if a.city == b.city:
            s += 0.08
        else:
            s -= 0.02
    if a.year and b.year:
        if a.year == b.year:
            s += 0.03
        else:
            s -= 0.01
    # Light address token overlap when both present.
    if a.address and b.address:
        at = set(re.findall(r"[a-z0-9]{3,}", a.address))
        bt = set(re.findall(r"[a-z0-9]{3,}", b.address))
        if at and bt:
            ov = len(at & bt) / len(at | bt)
            s += 0.05 * ov
    return s


# ---------------------------------------------------------------------------
# Indexes + matching
# ---------------------------------------------------------------------------

def build_indexes(records: List[Record]):
    by_core: Dict[str, List[int]] = defaultdict(list)
    by_sorted: Dict[str, List[int]] = defaultdict(list)
    by_jur_prefix: Dict[Tuple[str, str], List[int]] = defaultdict(list)
    by_token_jur: Dict[Tuple[str, str], List[int]] = defaultdict(list)

    for i, r in enumerate(records):
        if r.core:
            by_core[r.core].append(i)
        if r.sorted_key:
            by_sorted[r.sorted_key].append(i)
        jur = r.jurisdiction or "*"
        if r.prefix:
            by_jur_prefix[(jur, r.prefix)].append(i)
        for t in r.tokens:
            if len(t) >= 4:
                by_token_jur[(jur, t)].append(i)
    return by_core, by_sorted, by_jur_prefix, by_token_jur


def reconcile(
    records_a: List[Record],
    records_b: List[Record],
    threshold: float = 0.76,
) -> List[Tuple[str, str, float]]:
    """
    Match A↔B company rows.

    High-confidence exact-core pairs are many-to-many: the sample key shows
    the same company can appear more than once in either file. Fuzzy pairs
    stay greedily 1-1 to protect precision.
    """
    by_core, by_sorted, by_jur_prefix, by_token_jur = build_indexes(records_b)

    pair_set: Set[Tuple[str, str]] = set()
    matches: List[Tuple[str, str, float]] = []

    # Pass 1 — exact / sorted-token identity (many-to-many).
    for ia, a in enumerate(records_a):
        if not a.core:
            continue
        seen_ib: Set[int] = set()
        for ib in by_core.get(a.core, ()):
            seen_ib.add(ib)
        if a.sorted_key:
            for ib in by_sorted.get(a.sorted_key, ()):
                seen_ib.add(ib)
        for ib in seen_ib:
            br = records_b[ib]
            if a.jurisdiction and br.jurisdiction and a.jurisdiction != br.jurisdiction:
                continue
            score = pair_score(a, br)
            # Many-to-many only for identical cores / token-sorted cores.
            # Soft score>=0.90 pairs are handled in the fuzzy 1-1 pass instead.
            if a.core == br.core or (a.sorted_key and a.sorted_key == br.sorted_key):
                key = (a.rid, br.rid)
                if key not in pair_set:
                    pair_set.add(key)
                    matches.append((a.rid, br.rid, max(score, 1.0)))

    # Pass 2 — blocked fuzzy candidates; greedy 1-1 among leftovers.
    fuzzy: List[Tuple[float, int, int]] = []
    for ia, a in enumerate(records_a):
        if not a.prefix:
            continue

        cand_idxs: Set[int] = set()
        jurs = [a.jurisdiction, "*"] if a.jurisdiction else ["*"]

        for j in jurs:
            for ib in by_jur_prefix.get((j, a.prefix), ()):
                cand_idxs.add(ib)

        for t in a.tokens:
            if len(t) < 4:
                continue
            for j in jurs:
                for ib in by_token_jur.get((j, t), ()):
                    cand_idxs.add(ib)
            for ib in by_token_jur.get(("*", t), ()):
                cand_idxs.add(ib)

        if len(cand_idxs) > 150:
            scored_c = []
            for ib in cand_idxs:
                br = records_b[ib]
                if a.jurisdiction and br.jurisdiction and a.jurisdiction != br.jurisdiction:
                    continue
                jac = token_jaccard(a.tokens, br.tokens)
                if jac >= 0.35:
                    scored_c.append((jac, ib))
            scored_c.sort(reverse=True)
            cand_idxs = {ib for _, ib in scored_c[:100]}

        for ib in cand_idxs:
            br = records_b[ib]
            if a.jurisdiction and br.jurisdiction and a.jurisdiction != br.jurisdiction:
                continue
            if (a.rid, br.rid) in pair_set:
                continue
            s = pair_score(a, br)
            if s >= threshold:
                fuzzy.append((s, ia, ib))

    fuzzy.sort(reverse=True)
    used_a: Set[str] = set()
    used_b: Set[str] = set()
    for score, ia, ib in fuzzy:
        a, br = records_a[ia], records_b[ib]
        # Allow an A/B already exact-matched to also take a fuzzy partner only
        # if that side is still free in the fuzzy 1-1 layer — keeps precision.
        if a.rid in used_a or br.rid in used_b:
            continue
        if (a.rid, br.rid) in pair_set:
            continue
        used_a.add(a.rid)
        used_b.add(br.rid)
        pair_set.add((a.rid, br.rid))
        matches.append((a.rid, br.rid, score))

    return matches


# ---------------------------------------------------------------------------
# Evaluation helpers
# ---------------------------------------------------------------------------

def evaluate_sample(
    matches: List[Tuple[str, str, float]],
    sample_key_path: str,
) -> Dict[str, float]:
    """
    Score against sample_key.csv as a set of pairs.

    One A can have multiple correct B partners in the sample, so we do not
    collapse the key to a single dict entry per A id.
    """
    with open(sample_key_path, newline="", encoding="utf-8") as f:
        key_rows = list(csv.DictReader(f))

    sample_a: Set[str] = set()
    truth_pairs: Set[Tuple[str, str]] = set()
    for row in key_rows:
        aid = row["a_record_id"].strip()
        sample_a.add(aid)
        bid = row.get("b_record_id", "").strip()
        if bid:
            truth_pairs.add((aid, bid))

    pred_pairs = {(aid, bid) for aid, bid, _ in matches if aid in sample_a}

    tp = len(pred_pairs & truth_pairs)
    fp = len(pred_pairs - truth_pairs)
    fn = len(truth_pairs - pred_pairs)

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return {
        "tp": tp, "fp": fp, "fn": fn,
        "precision": precision, "recall": recall, "f1": f1,
        "pred_on_sample": len(pred_pairs),
        "true_matches": len(truth_pairs),
    }


def write_matches(path: str, matches: List[Tuple[str, str, float]]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        for aid, bid, _ in matches:
            w.writerow([aid, bid])


def main(argv: Sequence[str]) -> int:
    if len(argv) != 4:
        print("Usage: reconcile.py register_a.csv register_b.csv matches.csv", file=sys.stderr)
        return 2

    path_a, path_b, path_out = argv[1], argv[2], argv[3]
    t0 = time.perf_counter()

    records_a = load_register(path_a)
    records_b = load_register(path_b)
    print(
        f"Loaded {len(records_a):,} A and {len(records_b):,} B "
        f"in {time.perf_counter() - t0:.2f}s",
        flush=True,
    )

    # Default threshold tuned on sample_key.csv (see tune_threshold.py).
    threshold = 0.76
    matches = reconcile(records_a, records_b, threshold=threshold)
    write_matches(path_out, matches)

    print(
        f"Wrote {len(matches):,} pairs to {path_out} "
        f"in {time.perf_counter() - t0:.2f}s (threshold={threshold})",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
