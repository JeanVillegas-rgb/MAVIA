"""Read a topic's published learning path: the contract for the adaptive engine."""

from django.conf import settings

from course.models import bundle_segments, standard_bundle_for
from course.services import _generated_versions
from course.version_assignment import served_version_bundles
from question_generation.models import GeneratedQuestion

from ..models import LearningPathStep
from lessons.services.audio_generator import question_audio_url
from lessons.services.concept_bundles import bundles_for_group
from lessons.services.concept_titles import display_titles

from .concept_units import concepts_for_topic
from .path_order import path_links


# "How is one version packed for the apps: its text, its audio and its pieces?"
def _slot(segments):
    """One version: text, audio_url, parts and segments."""
    # PART 1: the whole text: each piece's text, a blank line between pieces, empty pieces skipped.
    texts = []

    for segment in segments:
        if segment["text"]:
            texts.append(segment["text"])

    # PART 2: one audio for the whole version only when it has one piece; with more, each piece keeps its own.
    if len(segments) == 1:
        audio_url = segments[0]["audio_url"]
    else:
        audio_url = ""

    return {
        "text": "\n\n".join(texts),
        "audio_url": audio_url,
        "parts": segments,
        "segments": segments,
    }
# RESULT: {"text", "audio_url", "parts", "segments"}. Topic 19, 111 Standard -> 4 pieces joined, audio_url "", 4 clips in parts


# "Which versions can a student switch between for this PDF text: standard, simplified, elaborated?"
def _versions(parts, group=None):
    """Standard, simplified and elaborated for one PDF text of a concept."""
    # PART 1: the Standard version is the PDF text itself; the other two start empty.
    versions = {
        "standard": _slot(bundle_segments(parts)),
        "simplified": None,
        "elaborated": None,
    }

    # PART 2: the versions the LLM wrote for this PDF text (only SIMPLIFIED and ELABORATED exist).
    generated_versions = _generated_versions(parts)

    for role, generated in generated_versions.items():
        versions[role.lower()] = _slot(generated["segments"])

    # PART 3: only for the main PDF text: another PDF accepted as its simplified or elaborated version wins.
    if group is not None:
        served = served_version_bundles(group)

        for role, objects in served.items():
            if role == "STANDARD":
                continue

            versions[role.lower()] = _slot(bundle_segments(objects))

    return versions
# RESULT: {"standard", "simplified", "elaborated"}, each a slot or None. Topic 2, 93 -> simplified by the LLM, elaborated = PDF 20 (240, 241, 242)


QUESTIONS_PER_ORDER = {"LOT": settings.LEARNING_PATH_QUESTIONS_LOT, "HOT": settings.LEARNING_PATH_QUESTIONS_HOT}


# "Which questions does a student get for this PDF text?"
def _questions(parts, include_answers):
    """Up to QUESTIONS_PER_ORDER questions per thinking order, earliest first, LOT before HOT."""
    # PART 1: the final questions on the PDF text's objects, oldest first, until each order's limit is reached.
    by_order = {"LOT": [], "HOT": []}
    part_by_id = {}

    for part in parts:
        part_by_id[part.id] = part

    final_questions = GeneratedQuestion.objects.filter(node__in=parts, status="final").order_by("id")

    for question in final_questions:
        question.node = part_by_id[question.node_id]
        order = question.thinking_order

        if len(by_order[order]) < QUESTIONS_PER_ORDER[order]:
            by_order[order].append(question)

    # PART 2: one entry per question, LOT first; the answer and explanation only for teachers and admins.
    questions = []

    for order in ("LOT", "HOT"):
        for question in by_order[order]:
            entry = {
                "id": question.id,
                "text": question.question_text,
                "format": question.question_format,
                "choices": question.choices,
                "bloom_level": question.bloom_level,
                "thinking_order": question.thinking_order,
                "category": question.category,
                "audio_url": question_audio_url(question),
            }

            if include_answers:
                entry["correct_answer"] = question.correct_answer
                entry["explanation"] = question.explanation

            questions.append(entry)

    return questions
# RESULT: a list of question dicts, LOT then HOT. Topic 19, 108 -> 1133, 1134 (LOT), 1213 (HOT); alternate 292 -> []


# "What did the teacher publish for this topic?"  ENTRY POINT FOR THE STUDENT APP, LESSON AND MOBILE PACKAGES
def get_published_path(node, *, include_answers=True):
    """The topic's saved learning path, or None if it was never published."""
    # PART 1: the saved steps in learning order; none means the topic was never published.
    steps = list(
        LearningPathStep.objects.filter(outline_node=node)
        .select_related("concept")
        .order_by("position")
    )

    if not steps:
        return None

    # PART 2: the links between the saved concepts, as "needs" and "leads to" lists in learning order.
    # Will become concept_ids {ids}, links [(prerequisite id, dependent id)], needs / leads {id: [ids]}
    concept_ids = set()

    for step in steps:
        concept_ids.add(step.concept_id)

    links = path_links(node, concept_ids)
    needs = {}
    leads = {}

    for step in steps:
        needs[step.concept_id] = []
        leads[step.concept_id] = []

        for other in steps:
            if (other.concept_id, step.concept_id) in links:
                needs[step.concept_id].append(other.concept_id)

            if (step.concept_id, other.concept_id) in links:
                leads[step.concept_id].append(other.concept_id)

    # PART 3: each concept as it is now (stage 1), by id.
    concepts = {}

    for concept in concepts_for_topic(node):
        concepts[concept.id] = concept

    # PART 4: one entry per step: sources, the Standard PDF text, the other PDFs' texts, versions, questions.
    payload_steps = []
    title_entries = []

    for step in steps:
        concept = concepts.get(step.concept_id)

        if concept is None:
            continue

        representative = concept.representative
        sources = {}

        for member in concept.members:
            if member.material_id not in sources:
                sources[member.material_id] = member.material.title

        source_list = []

        for material_id, title in sources.items():
            source_list.append({"material_id": material_id, "title": title})

        parts = standard_bundle_for(representative)
        bundles = bundles_for_group(step.concept)
        seen = set()

        for part in parts:
            seen.add(part.id)

        alternates = []

        for member in concept.members:
            if member.id in seen or member.represented_by_id is not None:
                continue

            alternate_parts = bundles[member.material_id]
            overlaps = False

            for part in alternate_parts:
                if part.id in seen:
                    overlaps = True
                    break

            if overlaps:
                continue

            for part in alternate_parts:
                seen.add(part.id)

            first = alternate_parts[0]
            alternates.append({
                "learning_object_id": first.id,
                "material_id": first.material_id,
                "material_title": first.material.title,
                "title": first.title,
                "versions": _versions(alternate_parts),
                "questions": _questions(alternate_parts, include_answers),
            })

        title_entries.append((step.concept, concept.members, step.position))
        payload_steps.append({
            "position": step.position,
            "depth": step.depth,
            "concept_id": step.concept_id,
            "title": parts[0].title,
            "section_title": representative.section_title,
            "learning_object_id": representative.id,
            "sources": source_list,
            "versions": _versions(parts, representative.group),
            "questions": _questions(parts, include_answers),
            "alternates": alternates,
            "prerequisites": needs[step.concept_id],
            "leads_to": leads[step.concept_id],
        })

    # PART 5: the names shown (Jean's display_titles), then the package.
    titles = display_titles(title_entries)

    for entry in payload_steps:
        entry["title"] = titles[entry["concept_id"]]

    return {
        "topic": {"id": node.id, "title": node.title},
        "published": node.published,
        "published_at": steps[0].published_at.isoformat(),
        "includes_answers": include_answers,
        "steps": payload_steps,
    }
# RESULT: the package dict, or None. Topic 19 -> 7 steps; 108: object 277, alternate 292 (PDF 22), questions 1133, 1134, 1213, leads_to [109, 111]