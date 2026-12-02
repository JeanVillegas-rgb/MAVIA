"""Prerequisite links inside one topic (criteria v7.0). Writes nothing."""

from . import tracing
from .clue_voting import heading_vote, order_vote, read_clues
from .clues import MIN_SHARED_TERMS, presented_in_parallel, reference_uses, shared_pdf_order
from .concept_text import material_positions, prepare
from .fusion import (
    ACCEPTED, DISAGREE, NONE_SHARED, PENDING, SHARED,
    PairFacts, reference_verdict,
)
from .term_owners import find_term_owners

RULE = "reference-order"
VERSION = "7.0"

_PDF_ORDER = {1: SHARED, -1: SHARED, 0: DISAGREE, None: NONE_SHARED}


def _is_figure(text):
    """True when the concept is an image."""
    raise NotImplementedError


def _facts(first, second, owners, positions):
    """(facts, earlier, later) for a pair, in the topic's document order."""
    raise NotImplementedError


def decide_pairs(concepts):
    """Every pair the text links: accepted, or pending when something contradicts it."""
    raise NotImplementedError
