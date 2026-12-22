"""Local lexical leakage screen; no model, network or reviewer-label inference."""
from collections import defaultdict, Counter
from quality_lab.core_duplicate_review import canonical

# Fixed conservative lexical screening rule; not a semantic independence proof.
MIN_PERCENT = 85
MATCH_FIELDS = ("case_id", "side", "other_partition", "other_case_id",
                "other_side", "jaccard_percent")

def trigrams(text):
    value = canonical(text)
    return frozenset(value[i:i+3] for i in range(len(value)-2))

def lexical_matches(batch, exclusions):
    """Yield suspicious cross-partition and cross-case matches, never within a pair.

    An inverted index avoids comparing every pair of texts. No text or reviewer
    label is included in a finding; IDs remain private steward-only metadata.
    Exact normalized matches are already rejected by the manifest contract.
    """
    entries = []
    postings = defaultdict(list)
    def add(partition, case_id, side, grams):
        idx = len(entries)
        entries.append((partition, case_id, side, len(grams)))
        for gram in grams:
            postings[gram].append(idx)
    for ex in exclusions:
        add(ex.partition, ex.case_id, "", trigrams(ex.text))
    for case in batch.cases:
        pending = []
        for side, text in (("left", case.left), ("right", case.right)):
            grams = trigrams(text)
            overlap = Counter(idx for gram in grams for idx in postings[gram])
            for idx, intersection in sorted(overlap.items()):
                partition, other, other_side, length = entries[idx]
                union = len(grams) + length - intersection
                if union and intersection * 100 >= MIN_PERCENT * union:
                    yield dict(case_id=case.case_id, side=side,
                               other_partition=partition, other_case_id=other,
                               other_side=other_side,
                               jaccard_percent=str(round(100*intersection/union, 2)))
            pending.append((side, grams))
        # Add both after screening so paraphrases within one candidate pair
        # are not rejected just for resembling each other.
        for side, grams in pending:
            add("candidate", case.case_id, side, grams)
