"""Save a topic's prerequisite links, keeping every teacher decision and never closing a loop."""

from django.db import transaction
from django.utils import timezone

from ..models import ConceptPrerequisite
from . import criteria
from .concept_units import concepts_for_topic
from .link_decision import ACCEPTED, PENDING


# "Bring the saved links up to date, without undoing any teacher decision?"  ENTRY POINT OF STAGE 6
def refresh_prerequisites(node, concepts=None):
    """Re-derive this topic's links, keeping every teacher decision."""
    # PART 1: decide every pair again (stage 5) and index the decisions by pair.
    # Will become fresh {(prerequisite id, dependent id): decision}
    if concepts is None:
        concepts = concepts_for_topic(node)

    decisions = criteria.decide_pairs(concepts)

    fresh = {}

    for decision in decisions:
        pair = (decision["prerequisite"].id, decision["dependent"].id)
        fresh[pair] = decision

    new_rows = 0
    updated_rows = 0
    unchanged_rows = 0

    with transaction.atomic():
        # PART 2: the saved rows, and what the teacher already decided.
        existing = _stored_links(node)
        decided_pairs = set()
        approved = []

        for pair, row in existing.items():
            if row.status in ConceptPrerequisite.TEACHER_DECIDED:
                decided_pairs.add(pair)

            if row.status == ConceptPrerequisite.Status.APPROVED:
                approved.append(pair)

        # PART 3: an accepted link that would close a loop becomes pending.
        undecided = []

        for pair, decision in fresh.items():
            if pair not in decided_pairs:
                undecided.append(decision)

        hold_loop_links(undecided, approved)

        # PART 4: write each decision: create, keep the teacher's, leave, or update.
        for pair, decision in fresh.items():
            row = existing.get(pair)

            if row is None:
                row, created = ConceptPrerequisite.objects.get_or_create(
                    prerequisite_id=pair[0],
                    dependent_id=pair[1],
                    defaults={
                        "outline_node": node,
                        "status": decision["verdict"],
                        "source": ConceptPrerequisite.Source.DERIVED,
                        "evidence": decision["evidence"],
                    },
                )

                if created:
                    new_rows += 1
                    continue

            same_evidence = row.evidence == decision["evidence"]

            if row.status in ConceptPrerequisite.TEACHER_DECIDED:
                if same_evidence:
                    unchanged_rows += 1
                else:
                    row.evidence = decision["evidence"]
                    row.save(update_fields=["evidence", "updated_at"])
                    updated_rows += 1

                continue

            if (
                same_evidence
                and row.status == decision["verdict"]
                and row.source == ConceptPrerequisite.Source.DERIVED
            ):
                unchanged_rows += 1
                continue

            ConceptPrerequisite.objects.filter(pk=row.pk).exclude(
                status__in=ConceptPrerequisite.TEACHER_DECIDED,
            ).update(
                status=decision["verdict"],
                source=ConceptPrerequisite.Source.DERIVED,
                evidence=decision["evidence"],
                updated_at=timezone.now(),
            )
            updated_rows += 1

        # PART 5: delete derived rows that are no longer decided; teacher rows always stay.
        stale = []

        for pair, row in existing.items():
            if pair not in fresh and row.status not in ConceptPrerequisite.TEACHER_DECIDED:
                stale.append(row.pk)

        ConceptPrerequisite.objects.filter(pk__in=stale).exclude(
            status__in=ConceptPrerequisite.TEACHER_DECIDED,
        ).delete()

    # PART 6: the counts for the publish message.
    counts = {"accepted": 0, "pending": 0, "teacher_decided": len(decided_pairs)}

    for pair, decision in fresh.items():
        if pair not in decided_pairs:
            counts[decision["verdict"]] += 1

    print(
        f"[Learning path] topic {node.id}  links: {counts['accepted']} accepted, {counts['pending']} pending, "
        f"{counts['teacher_decided']} set by the teacher | saved: {new_rows} new, "
        f"{updated_rows} updated, {unchanged_rows} unchanged, {len(stale)} removed"
    )

    return counts
# RESULT: {"accepted", "pending", "teacher_decided"} counts; the link table matches the decisions, teacher decisions untouched. Topic 19 -> {"accepted": 4, "pending": 17, "teacher_decided": 0}


# "Which links are already saved for this topic?"
def _stored_links(node):
    """{(prerequisite id, dependent id): row} for the topic's stored links, locked."""
    links = {}
    rows = ConceptPrerequisite.objects.select_for_update().filter(outline_node=node)

    for row in rows:
        pair = (row.prerequisite_id, row.dependent_id)
        links[pair] = row

    return links
# RESULT: a dict {(prerequisite id, dependent id): ConceptPrerequisite row}. Topic 19 -> 21 rows, e.g. (108, 109)


# "In what order should the accepted links be checked for loops?"
def _loop_check_order(decision):
    """Sort key: links in topic order first, links against it last."""
    prerequisite_place = decision["prerequisite"].order
    dependent_place = decision["dependent"].order
    against_order = prerequisite_place > dependent_place

    return against_order, prerequisite_place, dependent_place
# RESULT: a tuple (goes against the topic order?, prerequisite's place, dependent's place). 108 -> 109 -> (False, 2, 3); 112 -> 106 -> (True, 6, 0)


# "Which accepted links would close a loop, and must wait for the teacher instead?"
def hold_loop_links(decisions, fixed_links=()):
    """Make each accepted link that would close a loop pending; links against the document order are held first."""
    # PART 1: start the link map with the links that must stay (the teacher's approved ones).
    # Will become successors {concept id: [the concept ids it links to]}
    successors = {}

    for before, after in fixed_links:
        if before not in successors:
            successors[before] = []

        successors[before].append(after)

    # PART 2: the accepted decisions, links in topic order first.
    accepted = []

    for decision in decisions:
        if decision["verdict"] == ACCEPTED:
            accepted.append(decision)

    accepted.sort(key=_loop_check_order)

    # PART 3: add each link unless the way back already exists; then it is held.
    held = []

    for decision in accepted:
        before = decision["prerequisite"].id
        after = decision["dependent"].id

        if find_path(successors, after, before) is not None:
            decision["verdict"] = PENDING
            decision["evidence"]["contradictions"].append("loop")
            held.append(decision)
        else:
            if before not in successors:
                successors[before] = []

            successors[before].append(after)

    return held
# RESULT: a list of the held decisions, each changed in place to pending with "loop" added. Topic 19 -> []; with a teacher's approved 112 -> 106 -> the accepted 106 -> 112 is held


# "Can the links lead from start to goal, and through which concepts?"
def find_path(successors, start, goal):
    """The concept ids from start to goal following the links, or None when goal cannot be reached."""
    # PART 1: search with a stack; each concept remembers the one it was reached from.
    came_from = {start: None}
    waiting = [start]

    while waiting:
        current = waiting.pop()

        # PART 2: goal found: walk back to the start, then turn the list around.
        if current == goal:
            path = []
            step = current

            while step is not None:
                path.append(step)
                step = came_from[step]

            path.reverse()
            return path

        for following in successors.get(current, []):
            if following not in came_from:
                came_from[following] = current
                waiting.append(following)

    return None
# RESULT: a list of ids from start to goal, or None. Links 900 -> 901, 901 -> 902: find_path(successors, 900, 902) -> [900, 901, 902]