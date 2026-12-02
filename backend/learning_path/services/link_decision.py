"""Deciding a link: the text says whether, the lesson's order says which way."""

from dataclasses import dataclass

ACCEPTED = "accepted"
PENDING = "pending"
PARALLEL = "parallel"

SHARED = "shared"
NONE_SHARED = "none_shared"
DISAGREE = "disagree"


@dataclass(frozen=True)
class PairFacts:
    """One pair of concepts, earlier then later in the lesson's order."""

    later_names_earlier: float = 0.0
    earlier_names_later: float = 0.0
    later_uses_earlier_terms: float = 0.0
    earlier_uses_later_terms: float = 0.0
    later_uses_earlier_word: float = 0.0
    earlier_uses_later_word: float = 0.0
    heading: int = 0
    pdf_agreement: int = 0
    parallel: bool = False
    earlier_is_figure: bool = False
    later_is_figure: bool = False
    pdf_order: str = SHARED


@dataclass(frozen=True)
class Decision:
    verdict: str
    direction: int
    direction_from: str = ""
    contradictions: tuple = ()


NO_LINK = Decision(PARALLEL, 0)

# "Does the later concept refer to the earlier one?"
def _later_refers(facts):
    """The later concept names the earlier one or uses its owned words."""
    return facts.later_names_earlier > 0 or facts.later_uses_earlier_terms > 0
# RESULT: True when the later one names the earlier one or uses 2+ of its owned words. 108 -> 109: True


# "Does the earlier concept refer to the later one?"
def _earlier_refers(facts):
    """The earlier concept names the later one or uses its owned words."""
    return facts.earlier_names_later > 0 or facts.earlier_uses_later_terms > 0
# RESULT: True when the earlier one names the later one or uses 2+ of its owned words. 106 -> 107: True


# "Where does the earlier-before-later order come from?"
def _order_source(facts):
    """Where the earlier-before-later order comes from."""
    if facts.pdf_order == SHARED:
        return "pdf_order"

    return "merged_order"
# RESULT: "pdf_order" when the PDFs teaching both agree, else "merged_order". 108, 109 -> "pdf_order"; 106, 107 -> "merged_order"


# "Which way should a contradicted link go?"
def _suggested_direction(facts):
    """(direction, source) for a contradicted link."""
    if facts.later_is_figure and not facts.earlier_is_figure:
        if _later_refers(facts):
            return 1, "figure"

    if facts.earlier_is_figure and not facts.later_is_figure:
        if _earlier_refers(facts):
            return -1, "figure"

    return 1, _order_source(facts)
# RESULT: (direction, source). A figure that refers goes second; otherwise keep the topic's order. 106 -> 107: (1, "merged_order")


# "Given the 12 facts, is there a link, which way, and is anything against it?"
def reference_verdict(facts):
    """The decision for one pair; direction +1 means earlier before later."""
    if facts.parallel:
        return NO_LINK

    later_refers = _later_refers(facts)
    earlier_refers = _earlier_refers(facts)

    if not later_refers and not earlier_refers and not facts.heading:
        if facts.later_uses_earlier_word > 0 or facts.earlier_uses_later_word > 0:
            return Decision(PENDING, 1, _order_source(facts), ("weak_terms",))

        if facts.pdf_agreement != 0:
            return Decision(PENDING, facts.pdf_agreement, "pdf_agreement")

        return NO_LINK

    if facts.heading != 0:
        return Decision(ACCEPTED, facts.heading, "heading")

    contradictions = []

    if facts.earlier_names_later > facts.later_names_earlier:
        contradictions.append("reverse_name")

    if facts.pdf_order == DISAGREE:
        contradictions.append("pdfs_disagree")

    if earlier_refers and not later_refers:
        contradictions.append("backward_only")

    if not contradictions:
        return Decision(ACCEPTED, 1, _order_source(facts))

    direction, source = _suggested_direction(facts)

    return Decision(PENDING, direction, source, tuple(contradictions))
# RESULT: a Decision. Topic 19: 108, 109 -> accepted, 1, "pdf_order"; 106, 107 -> pending, 1, "merged_order", ("pdfs_disagree", "backward_only")
