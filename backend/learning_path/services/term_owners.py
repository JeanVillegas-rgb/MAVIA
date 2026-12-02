"""Owned words: which concept each shared word of a topic belongs to."""

from collections import Counter

from scipy.stats import chi2_contingency

SIGNIFICANCE_LEVEL = 0.05



# "Does this concept use this word much more than the rest of the topic, beyond luck?"
def log_likelihood(count_inside, total_inside, count_outside, total_outside):
    """(G2, p-value) of SciPy's G-test for "this term is characteristic of the inside text"."""
    table = [
        [count_inside, total_inside - count_inside],
        [count_outside, total_outside - count_outside],
    ]

    statistic, p_value, degrees_of_freedom, expected_counts = chi2_contingency(
        table,
        correction=False,
        lambda_="log-likelihood",
    )

    return statistic, p_value
# RESULT: a tuple (G2, p-value). anther for concept 108: log_likelihood(6, 42, 6, 467) -> (15.03, 0.000106), significant


# "Which concept owns each word?"  ENTRY POINT OF STAGE 3
def find_term_owners(texts):
    """{stem: concept id} for terms significantly over-represented in one concept."""
    # PART 1: count each concept's stems, its size, and the whole topic's size.
    # Will become counts {concept id: Counter {stem: times}}, sizes {concept id: stems}, grand_total, all_terms
    counts = {}
    sizes = {}
    grand_total = 0
    all_terms = []

    for text in texts:
        stem_counts = Counter()
        size = 0

        for passage in text.passages:
            for stem in passage:
                stem_counts[stem] += 1
                size += 1

                if stem not in all_terms:
                    all_terms.append(stem)

        counts[text.id] = stem_counts
        sizes[text.id] = size
        grand_total += size

    # PART 2: for each word, find the concept that uses it significantly more than the rest.
    # Will become owners {stem: concept id}
    owners = {}

    for term in all_terms:
        users = []
        total_use = 0

        for concept_id in counts:
            if counts[concept_id][term] > 0:
                users.append(concept_id)
                total_use += counts[concept_id][term]

        if len(users) < 2:
            continue

        if total_use == grand_total:
            continue

        best_score = None
        best_owner = None

        for concept_id in users:
            inside = counts[concept_id][term]
            outside = total_use - inside
            outside_size = grand_total - sizes[concept_id]

            inside_rate = inside / sizes[concept_id]
            outside_rate = outside / outside_size

            if inside_rate <= outside_rate:
                continue

            score, p_value = log_likelihood(inside, sizes[concept_id], outside, outside_size)

            if p_value >= SIGNIFICANCE_LEVEL:
                continue

            if best_score is None or score >= best_score:
                best_score = score
                best_owner = concept_id

        if best_owner is not None:
            owners[term] = best_owner

    return owners
# RESULT: a dict {stem: concept id} of the owned words. Topic 19 -> 27, e.g. "anther": 108, "made": 108, "femal": 107
