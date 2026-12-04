"""Prerequisite links inside one topic (criteria v7.0). Writes nothing."""

from . import tracing
from .clue_voting import heading_vote, order_vote, read_clues
from .clues import MIN_SHARED_TERMS, presented_in_parallel, reference_uses, shared_pdf_order
from .concept_text import material_positions, prepare
from .link_decision import (
    ACCEPTED, DISAGREE, NONE_SHARED, PENDING, SHARED,
    PairFacts, reference_verdict,
)
from .term_owners import find_term_owners

RULE = "reference-order"
VERSION = "7.0"

_PDF_ORDER = {1: SHARED, -1: SHARED, 0: DISAGREE, None: NONE_SHARED}


# "Is this concept an image?"
def _is_figure(text):
    """True when the concept is an image."""
    return text.concept.kind == "image"
# RESULT: True for an image concept. Topic 19: 107 "Parts of a Flower (diagram)" -> True, 108 -> False


# "What are all the facts about this pair that the decision needs?"
def _facts(first, second, owners, positions):
    """(facts, earlier, later) for a pair, in the topic's document order."""
    # PART 1: which of the two is earlier: the PDFs decide when all that teach both agree.
    pdf_direction, pdfs_teaching_both = shared_pdf_order(first, second, positions)

    if pdf_direction == -1:
        earlier = second
        later = first
    else:
        earlier = first
        later = second

    # PART 2: the measurements, earlier -> later.
    uses = reference_uses(earlier, later, owners, MIN_SHARED_TERMS)
    heading, heading_record = heading_vote(earlier, later)
    pdf_agreement, order_record = order_vote(earlier, later, positions)

    # PART 3: all twelve facts in one PairFacts.
    facts = PairFacts(
        later_names_earlier=uses["later_names_earlier"],
        earlier_names_later=uses["earlier_names_later"],
        later_uses_earlier_terms=uses["later_uses_earlier_terms"],
        earlier_uses_later_terms=uses["earlier_uses_later_terms"],
        later_uses_earlier_word=uses["later_uses_earlier_word"],
        earlier_uses_later_word=uses["earlier_uses_later_word"],
        heading=heading,
        pdf_agreement=pdf_agreement,
        parallel=presented_in_parallel(first, second),
        earlier_is_figure=_is_figure(earlier),
        later_is_figure=_is_figure(later),
        pdf_order=_PDF_ORDER[pdf_direction],
    )

    return facts, earlier, later
# RESULT: (PairFacts, earlier, later). Topic 19: 108, 109 -> earlier 108, later 109, later_uses_earlier_terms 1.0, pdf_agreement 1, pdf_order "shared"


# "Which pairs of this topic's concepts should be linked, which way, and with what evidence?"  ENTRY POINT OF STAGE 5
def decide_pairs(concepts):
    """Every pair the text links: accepted, or pending when something contradicts it."""
    # PART 1: prepare everything once for the whole topic.
    texts = prepare(concepts)
    owners = find_term_owners(texts)
    tracing.log_concepts(texts, owners)
    positions = material_positions(concepts)

    # PART 2: judge every pair once, in topic order.
    # Will become decisions, a list of dicts (one per accepted or pending link)
    decisions = []

    for index, first in enumerate(texts):
        for second in texts[index + 1:]:
            if not first.sentences or not second.sentences:
                continue

            facts, earlier, later = _facts(first, second, owners, positions)
            decision = reference_verdict(facts)
            tracing.log_pair(earlier, later, facts, decision, owners)

            if decision.verdict != ACCEPTED and decision.verdict != PENDING:
                continue

            # PART 3: the link's direction, then each clue's vote in that direction.
            if decision.direction > 0:
                prerequisite = earlier
                dependent = later
            else:
                prerequisite = later
                dependent = earlier

            votes, records = read_clues(prerequisite, dependent, owners, positions, min_terms=MIN_SHARED_TERMS)

            # PART 4: one decision with its evidence.
            decisions.append({
                "prerequisite": prerequisite.concept,
                "dependent": dependent.concept,
                "verdict": decision.verdict,
                "evidence": {
                    "rule": RULE,
                    "direction_from": decision.direction_from,
                    "contradictions": list(decision.contradictions),
                    "votes": votes,
                    "records": records,
                    "version": VERSION,
                },
            })

    return decisions
# RESULT: a list of decision dicts, one per accepted or pending link. Topic 19: 21 links (4 accepted, 17 pending), e.g. 108 -> 109 accepted
