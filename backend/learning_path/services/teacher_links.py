"""A teacher adding, approving, rejecting, moving or undoing links on the review screen."""

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from lessons.models import LearningObjectGroup

from ..models import ConceptPrerequisite, LearningPathStep
from .link_saving import find_path


class LinkError(ValueError):
    """A teacher change that cannot be applied, with a message fit to show them."""


def _group(node, concept_id):
    """The topic's concept with this id, or a LinkError."""
    raise NotImplementedError


def _loop_through(node, prerequisite, dependent, ignore_ids=()):
    """Concept ids forming a loop if prerequisite -> dependent were added, else None."""
    raise NotImplementedError


def _refuse_loop(node, prerequisite, dependent, ignore_ids=()):
    """Raise a LinkError naming the loop the new link would make."""
    raise NotImplementedError


def _snapshot(node, pairs):
    """The state of each pair before a change: what Undo puts back."""
    raise NotImplementedError


def _has_loop(node):
    """True when the topic's path-shaping links contain a cycle."""
    raise NotImplementedError


def add_link(node, prerequisite_id, dependent_id):
    """Add a teacher's link; returns the undo record."""
    raise NotImplementedError


def decide_link(node, link_id, status):
    """Approve or reject a link; returns the undo record."""
    raise NotImplementedError


@transaction.atomic
def move_link(node, prerequisite_id, dependent_id):
    """Make prerequisite the dependent's only prerequisite; returns the undo record."""
    raise NotImplementedError


# "Did a teacher change a link after the path was last published?"
def changed_since_publish(node):
    """True when a teacher changed a link after the path was last saved."""
    # PART 1: the last publish time; never published means nothing changed since.
    step = LearningPathStep.objects.filter(outline_node=node).order_by("-published_at").first()

    if step is None:
        return False

    # PART 2: any link a teacher decided after that time.
    return ConceptPrerequisite.objects.filter(outline_node=node, decided_at__gt=step.published_at).exists()
# RESULT: True or False. Topic 19 -> False (no teacher decisions yet)


_INVALID_UNDO = "That undo is not valid. Refresh the page."


@transaction.atomic
def restore_links(node, records):
    """Put each pair back as an undo record says; refused if the result loops."""
    raise NotImplementedError
