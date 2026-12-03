"""Order a topic's concepts by their saved links and save the order as the learning path's steps."""

import heapq

from django.db import transaction
from django.utils import timezone

from ..models import ConceptPrerequisite, LearningPathStep
from . import tracing
from .concept_units import concepts_for_topic
from .link_saving import refresh_prerequisites


class LoopError(ValueError):
    """The links form a loop, which saving and approving links never allow."""


def publish_learning_path(node):
    """Derive the links, then save the path. The publish pipeline's single entry."""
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


def redundant_links(links):
    """Links a longer chain already implies: A->C when A->B->C exists."""
    raise NotImplementedError
