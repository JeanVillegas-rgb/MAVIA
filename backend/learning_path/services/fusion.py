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


def _suggested_direction(facts):
    """(direction, source) for a contradicted link."""
    raise NotImplementedError


def reference_verdict(facts):
    """The decision for one pair; direction +1 means earlier before later."""
    raise NotImplementedError
