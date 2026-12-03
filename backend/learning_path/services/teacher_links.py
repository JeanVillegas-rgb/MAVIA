"""A teacher adding, approving, rejecting, moving or undoing links on the review screen."""

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from lessons.models import LearningObjectGroup

from ..models import ConceptPrerequisite, LearningPathStep
from .link_saving import find_path


class LinkError(ValueError):
    """A teacher change that cannot be applied, with a message fit to show them."""


# "Is this concept part of this topic?"
def _group(node, concept_id):
    """The topic's concept with this id, or a LinkError."""
    group = LearningObjectGroup.objects.filter(pk=concept_id, outline_node=node).first()

    if group is None:
        raise LinkError("That concept is not part of this topic.")

    return group
# RESULT: the LearningObjectGroup, or LinkError. Topic 19: 106 -> group 106; a concept of another topic -> "That concept is not part of this topic."


# "Would this link close a loop? If so, stop with a message naming it."
def _refuse_loop(node, prerequisite_id, dependent_id):
    """Raise a LinkError naming the loop the new link would make."""
    # PART 1: no way back from the dependent: no loop, nothing to refuse.
    chain = _loop_through(node, prerequisite_id, dependent_id)

    if chain is None:
        return

    # PART 2: each concept in the loop by its first learning object's title, or its label if it has none.
    names = {}
    groups = LearningObjectGroup.objects.filter(pk__in=chain)

    for group in groups:
        first_title = group.learning_objects.order_by("material_id", "order").values_list("title", flat=True).first()

        if first_title:
            names[group.id] = first_title
        else:
            names[group.id] = group.label

    # PART 3: the loop as the teacher reads it: the new link's prerequisite, then the way back to it.
    route = [names[prerequisite_id]]

    for concept_id in chain:
        route.append(names[concept_id])

    loop = " → ".join(route)
    raise LinkError(f"That would make a loop: {loop}. Remove one of those links first.")
# RESULT: returns nothing, or raises LinkError. Topic 19, adding 112 -> 106 -> "That would make a loop: Everyday Examples → Reproduction in Flowering Plants → Everyday Examples. ..."


# "If the prerequisite came first, could the links already lead from the dependent back to it?"
def _loop_through(node, prerequisite_id, dependent_id):
    """Concept ids forming a loop if prerequisite -> dependent were added, else None."""
    # PART 1: the link map of the links that shape the path {concept id: [the concept ids it links to]}.
    successors = {}
    rows = ConceptPrerequisite.objects.filter(outline_node=node, status__in=ConceptPrerequisite.SHAPES_PATH)

    for row in rows:
        if row.prerequisite_id not in successors:
            successors[row.prerequisite_id] = []

        successors[row.prerequisite_id].append(row.dependent_id)

    # PART 2: a way from the dependent back to the prerequisite is the loop the new link would close.
    return find_path(successors, dependent_id, prerequisite_id)
# RESULT: the ids from the dependent back to the prerequisite, or None. Topic 19, adding 112 -> 106 -> [106, 112]


# "How was each of these pairs before the change, so Undo can put it back?"
def _snapshot(node, pairs):
    """The state of each pair before a change: what Undo puts back."""
    records = []

    for prerequisite_id, dependent_id in pairs:
        # PART 1: the pair's row as it is now, if there is one.
        row = ConceptPrerequisite.objects.filter(
            outline_node=node, prerequisite_id=prerequisite_id, dependent_id=dependent_id,
        ).first()

        # PART 2: no row: Undo will delete the one the change creates. A row: its status, source and decision time,
        # the time as text because the record travels to the browser and back.
        if row is None:
            prior = None
        else:
            if row.decided_at is None:
                decided_at = None
            else:
                decided_at = row.decided_at.isoformat()

            prior = {"status": row.status, "source": row.source, "decided_at": decided_at}

        records.append({"prerequisite_id": prerequisite_id, "dependent_id": dependent_id, "prior": prior})

    return records
# RESULT: a list of {"prerequisite_id", "dependent_id", "prior"}. Topic 19, approve 106 -> 107 -> [{106, 107, prior {"status": "pending", "source": "derived", "decided_at": None}}]


# "Add the teacher's link: this concept needs that one first?"  ENTRY POINT: ADD A PREREQUISITE
def add_link(node, prerequisite_id, dependent_id):
    """Add a teacher's link; returns the undo record."""
    # PART 1: both concepts must be in this topic, and different.
    prerequisite = _group(node, prerequisite_id)
    dependent = _group(node, dependent_id)

    if prerequisite.id == dependent.id:
        raise LinkError("A concept cannot be its own prerequisite.")

    # PART 2: the new link must not close a loop.
    _refuse_loop(node, prerequisite.id, dependent.id)

    # PART 3: remember the pair as it is (for Undo), then save it as approved by the teacher: a new row, or the
    # pair's existing row (a suggestion, a rejected or an accepted link) changed in place.
    undo = _snapshot(node, [(prerequisite.id, dependent.id)])
    ConceptPrerequisite.objects.update_or_create(
        prerequisite=prerequisite,
        dependent=dependent,
        defaults={
            "outline_node": node,
            "status": ConceptPrerequisite.Status.APPROVED,
            "source": ConceptPrerequisite.Source.TEACHER,
            "decided_at": timezone.now(),
        },
    )

    return undo
# RESULT: the undo record. Topic 19, add 112 -> 106 (after rejecting 106 -> 112) -> [{112, 106, prior None}]


# "Approve or reject this link, and remember how it was so Undo can put it back?"  ENTRY POINT: APPROVE / REJECT
def decide_link(node, link_id, status):
    """Approve or reject a link; returns the undo record."""
    # PART 1: what cannot be applied: a status other than approve or reject (the screen sends only these),
    # or a link that is gone or not in this topic.
    if status not in ConceptPrerequisite.TEACHER_DECIDED:
        raise LinkError("Choose approve or reject.")

    row = ConceptPrerequisite.objects.filter(pk=link_id, outline_node=node).first()

    if row is None:
        raise LinkError("That link no longer exists. Refresh the page.")

    # PART 2: approving puts the link into the path, so it must not close a loop; rejecting only takes one out.
    if status == ConceptPrerequisite.Status.APPROVED:
        _refuse_loop(node, row.prerequisite_id, row.dependent_id)

    # PART 3: remember the row as it is (for Undo), then save the teacher's decision.
    undo = _snapshot(node, [(row.prerequisite_id, row.dependent_id)])
    row.status = status
    row.source = ConceptPrerequisite.Source.TEACHER
    row.decided_at = timezone.now()
    row.save(update_fields=["status", "source", "decided_at", "updated_at"])

    return undo
# RESULT: the undo record, a list with one {"prerequisite_id", "dependent_id", "prior"}. Topic 19, approve 106 -> 107 -> prior {"status": "pending", "source": "derived", ...}


# "Make this concept the dependent's only prerequisite, replacing the ones it has now?"  ENTRY POINT: REPLACE CURRENT PREREQUISITE
@transaction.atomic
def move_link(node, prerequisite_id, dependent_id):
    """Make prerequisite the dependent's only prerequisite; returns the undo record."""
    # PART 1: both concepts must be in this topic, and different (the screen never sends anything else).
    prerequisite = _group(node, prerequisite_id)
    dependent = _group(node, dependent_id)

    if prerequisite.id == dependent.id:
        raise LinkError("A concept cannot be its own prerequisite.")

    # PART 2: the dependent's other prerequisites in force: these are replaced.
    replaced = list(
        ConceptPrerequisite.objects.filter(
            outline_node=node, dependent=dependent, status__in=ConceptPrerequisite.SHAPES_PATH,
        ).exclude(prerequisite=prerequisite)
    )

    # PART 3: the new link must not close a loop (the replaced links lead into the dependent, so they never count).
    _refuse_loop(node, prerequisite.id, dependent.id)

    # PART 4: remember every pair that changes (for Undo): the replaced ones, then the new one.
    pairs = []

    for row in replaced:
        pairs.append((row.prerequisite_id, row.dependent_id))

    pairs.append((prerequisite.id, dependent.id))
    undo = _snapshot(node, pairs)

    # PART 5: reject the replaced links and approve the new one, all at the same time.
    now = timezone.now()

    for row in replaced:
        row.status = ConceptPrerequisite.Status.REJECTED
        row.source = ConceptPrerequisite.Source.TEACHER
        row.decided_at = now
        row.save(update_fields=["status", "source", "decided_at", "updated_at"])

    ConceptPrerequisite.objects.update_or_create(
        prerequisite=prerequisite,
        dependent=dependent,
        defaults={
            "outline_node": node,
            "status": ConceptPrerequisite.Status.APPROVED,
            "source": ConceptPrerequisite.Source.TEACHER,
            "decided_at": now,
        },
    )

    return undo
# RESULT: the undo record, replaced pairs first. Topic 19, move 106 -> 109 -> [{108, 109, prior accepted}, {106, 109, prior pending}]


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


# "Put the pairs back the way the undo record says, unless that now makes a loop?"  ENTRY POINT: UNDO
@transaction.atomic
def restore_links(node, records):
    """Put each pair back as an undo record says; refused if the result loops."""
    # PART 1: an undo record is a non-empty list (the screen never sends anything else).
    if not isinstance(records, list) or not records:
        raise LinkError("Nothing to undo.")

    for record in records:
        # PART 2: each entry names two concepts of this topic and how their pair was
        # (the screen only sends back what the server gave it).
        try:
            prerequisite_id = int(record["prerequisite_id"])
            dependent_id = int(record["dependent_id"])
            prior = record["prior"]
        except (KeyError, TypeError, ValueError):
            raise LinkError(_INVALID_UNDO)

        prerequisite = _group(node, prerequisite_id)
        dependent = _group(node, dependent_id)

        # PART 3: no row before the change: delete the row the change made.
        if prior is None:
            ConceptPrerequisite.objects.filter(prerequisite=prerequisite, dependent=dependent).delete()
            continue

        # PART 4: a row before the change: put its status, source and decision time back.
        if not isinstance(prior, dict):
            raise LinkError(_INVALID_UNDO)

        if prior.get("status") not in ConceptPrerequisite.Status.values:
            raise LinkError(_INVALID_UNDO)

        if prior.get("source") not in ConceptPrerequisite.Source.values:
            raise LinkError(_INVALID_UNDO)

        if prior.get("decided_at"):
            decided_at = parse_datetime(prior["decided_at"])
        else:
            decided_at = None

        ConceptPrerequisite.objects.update_or_create(
            prerequisite=prerequisite,
            dependent=dependent,
            defaults={
                "outline_node": node,
                "status": prior["status"],
                "source": prior["source"],
                "decided_at": decided_at,
            },
        )

    # PART 5: the whole topic must still be loop-free, or every change above is rolled back.
    if _has_loop(node):
        raise LinkError("Undoing that would make a loop. Refresh the page to see the current path.")
# RESULT: nothing, or LinkError (then no row has changed). Topic 19, undo the move -> 108 -> 109 accepted again, 106 -> 109 pending again


# "Do the links in force go round in a circle anywhere in this topic?"
def _has_loop(node):
    """True when the topic's path-shaping links contain a cycle."""
    # PART 1: the link map, and for each linked concept how many links in force point at it.
    successors = {}
    waiting_for = {}
    rows = ConceptPrerequisite.objects.filter(outline_node=node, status__in=ConceptPrerequisite.SHAPES_PATH)

    for row in rows:
        if row.prerequisite_id not in successors:
            successors[row.prerequisite_id] = []

        successors[row.prerequisite_id].append(row.dependent_id)

        if row.prerequisite_id not in waiting_for:
            waiting_for[row.prerequisite_id] = 0

        if row.dependent_id not in waiting_for:
            waiting_for[row.dependent_id] = 0

        waiting_for[row.dependent_id] += 1

    # PART 2: Kahn's count: take the concepts that wait for nothing, one by one, freeing what waited for them.
    ready = []

    for concept_id in waiting_for:
        if waiting_for[concept_id] == 0:
            ready.append(concept_id)

    taken = 0

    while ready:
        current = ready.pop()
        taken += 1

        for following in successors.get(current, []):
            waiting_for[following] -= 1

            if waiting_for[following] == 0:
                ready.append(following)

    # PART 3: a concept never taken waits, directly or not, for one inside a loop.
    return taken < len(waiting_for)
# RESULT: True or False. Topic 19 as derived -> False; with 106 -> 112 accepted and 112 -> 106 approved -> True
