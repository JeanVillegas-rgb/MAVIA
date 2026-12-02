"""Save a topic's learning path: its prerequisite links and its step order."""

import heapq
from collections import Counter, defaultdict

from django.db import transaction
from django.utils import timezone

from ..models import ConceptPrerequisite, LearningPathStep
from . import criteria, tracing
from .concept_units import concepts_for_topic
from .link_decision import ACCEPTED, PENDING


class LoopError(ValueError):
    """The links form a loop, which saving and approving links never allow."""


def publish_learning_path(node):
    """Derive the links, then save the path. The publish pipeline's single entry."""
    raise NotImplementedError


def refresh_prerequisites(node, concepts=None):
    """Re-derive this topic's links, keeping every teacher decision."""
    raise NotImplementedError


@transaction.atomic
def save_learning_path(node, concepts=None):
    """Replace the topic's saved steps with the current order."""
    raise NotImplementedError


def path_links(node, concept_ids):
    """The links that shape the order: accepted or approved, between live concepts."""
    raise NotImplementedError


def order_with_links(concepts, links):
    """Kahn's sort over the links; returns (learning path, depth by id)."""
    raise NotImplementedError


def _stored_links(node):
    """{(prerequisite id, dependent id): row} for the topic's stored links, locked."""
    raise NotImplementedError


def hold_loop_links(decisions, fixed_links=()):
    """Make each accepted link that would close a loop pending; links against the document order are held first."""
    raise NotImplementedError


def find_path(successors, start, goal):
    """The concept ids from start to goal following the links, or None when goal cannot be reached."""
    raise NotImplementedError


def redundant_links(links):
    """Links a longer chain already implies: A->C when A->B->C exists."""
    raise NotImplementedError
