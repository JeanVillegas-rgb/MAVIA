"""Order a topic's concepts by their saved links and save the order as the learning path's steps."""

from django.db import transaction
from django.utils import timezone

from ..models import ConceptPrerequisite, LearningPathStep
from . import tracing
from .concept_units import concepts_for_topic
from .link_saving import find_path, refresh_prerequisites


class LoopError(ValueError):
    """The links form a loop, which saving and approving links never allow."""


# "Publish this topic's learning path: links first, then the steps?"  ENTRY POINT WHEN A TOPIC IS PUBLISHED
def publish_learning_path(node):
    """Derive the links, then save the path. The publish pipeline's single entry."""
    # PART 1: load the concepts once; bring the links up to date (stage 6); save the order (stage 7).
    concepts = concepts_for_topic(node)
    link_counts = refresh_prerequisites(node, concepts)
    saved = save_learning_path(node, concepts)

    print(
        f"[Publish] topic {node.id}  learning path saved: {saved['steps']} steps, {saved['links']} prerequisite links "
        f"({link_counts['accepted']} accepted automatically, {link_counts['teacher_decided']} set by the teacher, "
        f"{link_counts['pending']} suggestions waiting), {saved['moved']} concept(s) reordered by links"
    )

    # PART 2: one summary: the save's numbers, then the link counts.
    return {
        "steps": saved["steps"],
        "links": saved["links"],
        "moved": saved["moved"],
        "published_at": saved["published_at"],
        "accepted": link_counts["accepted"],
        "pending": link_counts["pending"],
        "teacher_decided": link_counts["teacher_decided"],
    }
# RESULT: one summary dict. Topic 19 -> {"steps": 7, "links": 4, "moved": 0, "published_at": "...", "accepted": 4, "pending": 17, "teacher_decided": 0}


# "Save this order as the steps the students follow?"
@transaction.atomic
def save_learning_path(node, concepts):
    """Replace the topic's saved steps with the current order."""
    # PART 1: the order, from the saved links that shape it.
    concept_ids = set()

    for concept in concepts:
        concept_ids.add(concept.id)

    links = path_links(node, concept_ids)
    ordered, depth = order_with_links(concepts, links)

    # PART 2: replace the old steps with one step per concept, numbered from 1.
    now = timezone.now()
    LearningPathStep.objects.filter(outline_node=node).delete()
    steps = []

    for position, concept in enumerate(ordered, start=1):
        steps.append(
            LearningPathStep(
                outline_node=node,
                concept_id=concept.id,
                position=position,
                depth=depth[concept.id],
                published_at=now,
            )
        )

    LearningPathStep.objects.bulk_create(steps)

    # PART 3: how many places hold a different concept than the PDFs' order, for the publish message.
    moved = 0

    for index, concept in enumerate(ordered):
        if concepts[index].id != concept.id:
            moved += 1

    return {
        "steps": len(ordered),
        "links": len(links),
        "moved": moved,
        "published_at": now.isoformat(),
    }
# RESULT: {"steps", "links", "moved", "published_at"}; the topic's steps replaced. Topic 19 -> {"steps": 7, "links": 4, "moved": 0}


# "Which saved links decide the order?"
def path_links(node, concept_ids):
    """The links that shape the order: accepted or approved, between live concepts."""
    links = []
    rows = ConceptPrerequisite.objects.filter(
        outline_node=node,
        status__in=ConceptPrerequisite.SHAPES_PATH,
    )

    for row in rows:
        if row.prerequisite_id in concept_ids and row.dependent_id in concept_ids:
            links.append((row.prerequisite_id, row.dependent_id))

    return links
# RESULT: a list of (prerequisite id, dependent id). Topic 19 -> [(106, 112), (108, 109), (108, 111), (109, 111)]


# "In what order can the concepts be learned, so every prerequisite comes first?"  KAHN'S SORT
def order_with_links(concepts, links):
    """Kahn's sort over the links; returns (learning path, depth by id)."""
    # PART 1: each concept's place in the PDFs' order, the concepts it leads to, and how many it waits for.
    # Will become position, by_id, successors {id: [ids]}, waiting_for {id: count}
    position = {}
    by_id = {}
    successors = {}
    waiting_for = {}

    for index, concept in enumerate(concepts):
        position[concept.id] = index
        by_id[concept.id] = concept
        successors[concept.id] = []
        waiting_for[concept.id] = 0

    for before, after in links:
        successors[before].append(after)
        waiting_for[after] += 1

    # PART 2: the ready list starts with every concept that waits for nothing. Items are (place, id).
    ready = []

    for concept in concepts:
        if waiting_for[concept.id] == 0:
            ready.append((position[concept.id], concept.id))

    # PART 3: one round per concept: take the ready one the PDFs teach first, unlock what waited for it.
    learning_path = []
    rounds = []

    while ready:
        ready.sort()
        ready_ids = []

        for ready_place, ready_id in ready:
            ready_ids.append(ready_id)

        current_place, current = ready.pop(0)
        learning_path.append(by_id[current])
        unlocked = []
        still_waiting = []

        for following in successors[current]:
            waiting_for[following] -= 1

            if waiting_for[following] == 0:
                ready.append((position[following], following))
                unlocked.append(following)
            else:
                still_waiting.append((following, waiting_for[following]))

        rounds.append((ready_ids, unlocked, still_waiting))

    # PART 4: a concept never taken sits in a loop: an alarm for a bug.
    if len(learning_path) < len(concepts):
        raise LoopError("The topic's prerequisite links form a loop.")

    # PART 5: the level = the longest chain of prerequisites before each concept.
    depth = {}

    for concept in learning_path:
        depth[concept.id] = 0

    for concept in learning_path:
        for following in successors[concept.id]:
            if depth[concept.id] + 1 > depth[following]:
                depth[following] = depth[concept.id] + 1

    tracing.log_order(learning_path, depth, links, rounds)
    return learning_path, depth
# RESULT: (concepts in learning order, {id: level}). Topic 19 -> 106, 107, 108, 109, 110, 111, 112; depth 109: 1, 111: 2, 112: 1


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