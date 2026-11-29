"""Read a topic's published learning path: the contract for the adaptive engine."""

from collections import defaultdict

from django.conf import settings

from course.models import bundle_segments, standard_bundle_for
from course.services import _generated_versions, _version_from_segments
from course.version_assignment import served_version_bundles
from question_generation.models import GeneratedQuestion

from ..models import ConceptPrerequisite, LearningPathStep
from lessons.services.audio_generator import question_audio_url
from lessons.services.concept_bundles import bundles_for_group
from lessons.services.concept_titles import display_titles

from .concept_units import concepts_for_topic


def _telling(anchor, bundle):
    """Every object one telling of a concept is taught as, in reading order."""
    raise NotImplementedError


def _slot(segments):
    """One version: text, audio_url, parts and segments."""
    raise NotImplementedError


def _versions(parts, group=None):
    """Standard, simplified and elaborated for one telling of a concept."""
    raise NotImplementedError


QUESTIONS_PER_ORDER = {"LOT": settings.LEARNING_PATH_QUESTIONS_LOT, "HOT": settings.LEARNING_PATH_QUESTIONS_HOT}


def _questions(parts, include_answers):
    """Up to QUESTIONS_PER_ORDER questions per thinking order, earliest first, LOT before HOT."""
    raise NotImplementedError


def get_published_path(node, *, include_answers=True):
    """The topic's saved learning path, or None if it was never published."""
    raise NotImplementedError
