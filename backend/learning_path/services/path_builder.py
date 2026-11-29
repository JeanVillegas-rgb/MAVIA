"""The topic's learning path as the review screen previews it."""

from course.models import standard_bundle_for
from lessons.models import OutlineNode
from lessons.services.concept_bundles import bundle_text

from ..models import ConceptPrerequisite
from .concept_units import concepts_for_topic
from .publishing import order_with_links, path_links, redundant_links
from .reasons import link_reason
from .teacher_links import changed_since_publish


def build_topic_path(node_id):
    """The preview, ordered by the stored accepted and approved links."""
    raise NotImplementedError
