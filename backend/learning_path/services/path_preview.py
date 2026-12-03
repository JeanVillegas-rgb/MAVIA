"""The topic's learning path as the review screen previews it."""

from course.models import standard_bundle_for
from lessons.models import OutlineNode
from lessons.services.concept_bundles import bundle_text

from ..models import ConceptPrerequisite
from .concept_units import concepts_for_topic
from .link_saving import find_path
from .path_order import order_with_links, path_links
from .reasons import link_reason
from .teacher_links import changed_since_publish


# "What does the topic's path look like right now, on the teacher's review screen?"  ENTRY POINT FOR THE REVIEW SCREEN
def build_topic_path(node_id):
    """The preview, ordered by the stored accepted and approved links."""
    # PART 1: the concepts, the links that shape the order, the order itself, and the links the drawing hides.
    node = OutlineNode.objects.get(pk=node_id)
    concepts = concepts_for_topic(node)
    concept_ids = set()

    for concept in concepts:
        concept_ids.add(concept.id)

    links = path_links(node, concept_ids)
    ordered, depth = order_with_links(concepts, links)
    redundant = redundant_links(links)

    # PART 2: every saved link between live concepts, under its dependent, prerequisites in path order:
    # accepted and approved ones as prerequisites, pending ones as suggestions, rejected ones not shown.
    # Will become titles {id: title}, shown / suggested {dependent id: [link entries]}
    titles = {}
    shown = {}
    suggested = {}

    for concept in concepts:
        titles[concept.id] = concept.title
        shown[concept.id] = []
        suggested[concept.id] = []

    link_rows = list(ConceptPrerequisite.objects.filter(
        outline_node=node, prerequisite_id__in=concept_ids, dependent_id__in=concept_ids,
    ))

    for concept in ordered:
        for row in link_rows:
            if row.prerequisite_id != concept.id:
                continue

            entry = {
                "link_id": row.id,
                "concept_id": row.prerequisite_id,
                "title": titles[row.prerequisite_id],
                "status": row.status,
                "reason": link_reason(row.evidence, titles[row.prerequisite_id], titles[row.dependent_id]),
                "redundant": (row.prerequisite_id, row.dependent_id) in redundant,
            }

            if row.status in ConceptPrerequisite.SHAPES_PATH:
                shown[row.dependent_id].append(entry)
            elif row.status == ConceptPrerequisite.Status.PENDING:
                suggested[row.dependent_id].append(entry)

    # PART 3: one step per concept in path order: its Standard PDF text, its PDFs, its level and its links.
    steps = []

    for position, concept in enumerate(ordered, start=1):
        standard = []
        parts = []

        for item in standard_bundle_for(concept.representative):
            if item.content.strip():
                standard.append(item)
                parts.append({"id": item.id, "title": item.title, "text": item.content.strip()})

        pdf_titles = {}

        for member in concept.members:
            pdf_titles[member.material_id] = member.material.title

        source_materials = []

        for material_id in sorted(pdf_titles):
            source_materials.append({"id": material_id, "title": pdf_titles[material_id]})

        steps.append({
            "prerequisites": shown[concept.id],
            "suggestions": suggested[concept.id],
            "position": position,
            "concept_id": concept.id,
            "title": concept.title,
            "kind": concept.kind,
            "content": bundle_text(standard),
            "parts": parts,
            "source_materials": source_materials,
            "dag_depth": depth[concept.id],
        })

    # PART 4: the counts the screen shows, and whether a teacher changed a link since the last publish.
    material_ids = set()

    for concept in concepts:
        for material_id in concept.source_material_ids:
            material_ids.add(material_id)

    return {
        "topic_id": node.id,
        "topic_title": node.title,
        "steps": steps,
        "diagnostics": {
            "concept_count": len(concepts),
            "material_count": len(material_ids),
            "changed_since_publish": changed_since_publish(node),
        },
    }
# RESULT: the preview dict. Topic 19 -> 7 steps; 111: depth 2, prerequisites 108 (redundant) and 109, suggestions 106, 107, 110


# "Which links does a longer chain already say?"
def redundant_links(links):
    """Links a longer chain already implies: A->C when A->B->C exists."""
    # PART 1: the link map {concept id: [the concept ids it links to]}.
    successors = {}

    for before, after in links:
        if before not in successors:
            successors[before] = []

        successors[before].append(after)

    # PART 2: A -> C is redundant when another link out of A (A -> B) still leads on to C.
    redundant = set()

    for before, after in links:
        for following in successors[before]:
            if following != after and find_path(successors, following, after) is not None:
                redundant.add((before, after))
                break

    return redundant
# RESULT: a set of the redundant links. Topic 19 -> {(108, 111)}; topic 2 -> 12 of its 25 links
