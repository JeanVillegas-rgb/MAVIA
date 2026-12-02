"""The clues: each looks at one pair and votes +1, -1 or 0."""

from collections import Counter

from django.conf import settings
from scipy.stats import chi2_contingency

SIGNIFICANCE_LEVEL = 0.05
MIN_SHARED_TERMS = settings.LEARNING_PATH_MIN_SHARED_TERMS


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


def _sign(difference):
    """+1 when positive, -1 when negative, 0 when zero."""
    raise NotImplementedError


def _usable_part_names(holder, target):
    """The target's part names, only when the holder shares a file with it."""
    raise NotImplementedError


def name_use(holder, target):
    """Share of the holder's sentences naming the target or one of its parts."""
    raise NotImplementedError


def named_parts(holder, target):
    """Titles of the target's parts that the holder names."""
    raise NotImplementedError


def name_vote(prerequisite, dependent):
    """+1 when the dependent names the prerequisite more than the reverse, with the numbers behind it."""
    raise NotImplementedError


def term_use(holder, target, term_owners, min_terms=1):
    """Share of the holder's passages using at least min_terms of the target's owned terms."""
    raise NotImplementedError


def owned_words(holder, owner, term_owners):
    """The owner's owned words that the holder uses, as real words."""
    raise NotImplementedError


def term_vote(prerequisite, dependent, term_owners, min_terms=1):
    """+1 when the dependent uses the prerequisite's owned words more than the reverse, with the numbers."""
    raise NotImplementedError


def _count_pdf_orders(first, second, positions):
    """(PDFs teaching both concepts, how many of them teach first before second)."""
    raise NotImplementedError


def order_vote(prerequisite, dependent, positions):
    """PDF order, only when two or more PDFs teach both and all agree."""
    raise NotImplementedError


def shared_pdf_order(first, second, positions):
    """(direction, pdfs) from every PDF that teaches both concepts."""
    raise NotImplementedError


def reference_uses(earlier, later, term_owners, min_terms=1):
    """How much each concept refers to the other, by name and by owned terms."""
    raise NotImplementedError


def heading_stems(text):
    """The stems of every heading the concept's members sit under."""
    raise NotImplementedError


def _named_by(text, heading):
    """True when the heading contains every stem of the concept's name."""
    raise NotImplementedError


def heading_vote(prerequisite, dependent):
    """+1 when the dependent sits under a heading naming the prerequisite."""
    raise NotImplementedError


def presented_in_parallel(first, second):
    """Both sit under one heading that names neither."""
    raise NotImplementedError


def read_clues(prerequisite, dependent, term_owners, positions, min_terms=1):
    """(votes, records): each clue's vote and the numbers behind it, each clue read once."""
    raise NotImplementedError
