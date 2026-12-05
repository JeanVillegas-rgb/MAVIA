"""What the learning path prints at each handoff, so a run can be followed in the terminal."""

from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from django.conf import settings

from config.console import name

from .clues import MIN_SHARED_TERMS, named_by
from .concept_text import EXTRA_STOP_WORDS, NLTK_STOP_WORDS, stem_text
from .link_decision import ACCEPTED, DISAGREE, NONE_SHARED, PENDING
from .term_owners import SIGNIFICANCE_LEVEL

HELD_BACK = {
    "reverse_name": "the earlier one names the later one more than the reverse",
    "pdfs_disagree": "the PDFs disagree on which comes first",
    "backward_only": "only the earlier one refers to the later one",
    "weak_terms": "the only evidence is single shared words",
}

DIRECTION_FROM = {
    "pdf_order": "the order the PDFs teach them in",
    "merged_order": "the topic's document order",
    "figure": "the figure, which refers to the other concept and so comes after it",
}


_details = ContextVar("learning_path_details", default=None)


# "Where do this topic's detailed lines go while it runs?"  ENTRY POINT FOR VIEWS AND PUBLISH
@contextmanager
def details_file(node, append=False):
    """Write the run's detailed lines to traces/lp-topic<id>.txt; the terminal gets one line per step."""
    folder = Path(settings.PIPELINE_TRACE_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"lp-topic{node.id}.txt"

    with open(path, "a" if append else "w", encoding="utf-8") as file:
        token = _details.set({"topic": node.id, "path": path, "file": file})

        try:
            yield path
        finally:
            _details.reset(token)
# RESULT: the file's path while the block runs. Topic 19 -> backend/traces/lp-topic19.txt, rewritten on every page open


# "How does one trace line look in the terminal?"
def _say(*lines):
    """Each line with the learning path's tag in front: into the details file when one is open, else printed."""
    current = _details.get()

    for line in lines:
        if current is None:
            print(f"[Learning path] {line}")
        else:
            current["file"].write(f"[Learning path] {line}\n")
# RESULT: one line per argument. _say("STEP 4 of 4: ...") -> [Learning path] STEP 4 of 4: ...


# "What does the terminal show for this step, while the details go to the file?"
def _headline(step, text):
    """One terminal line for a step, also kept in the details file; nothing when no details file is open."""
    current = _details.get()

    if current is None:
        return

    line = f"[Learning path] topic {current['topic']}  {step}/4 {text}"

    if step == 1:
        line += f"  (details: {current['path']})"

    print(line)
    current["file"].write(f"{line}\n")
# RESULT: one printed line. Topic 19, step 2 -> [Learning path] topic 19  2/4 owned words: 27


# "Which headings does this concept's own text sit under?"
def _own_headings(text):
    """Its members' headings in lowercase, empty ones left out."""
    own_headings = set()

    for member in text.concept.members:
        heading = member.section_title

        if heading:
            own_headings.add(heading.casefold())

    return own_headings
# RESULT: a set of lowercase headings. Topic 19, 108 -> {"1. stamen (male part)"}; LO 292's empty heading is left out


# "What is this topic made of, and which words belong to which concept?"  STEPS 1, 2 AND THE HEADER OF 3
def log_concepts(texts, owners):
    """Steps 1 and 2: the topic's concepts, then the words each one owns."""
    # PART 1: the title of the whole run and of step 1, and the words left out of every text.
    _say(
        "",
        "THE LEARNING PATH decides which concepts must be learned before which, then puts them in that order.",
        "",
        f"STEP 1 of 4: the concepts ({len(texts)}), in the order the PDFs teach them",
        f"  stop words, left out of every text: NLTK's English list ({len(NLTK_STOP_WORDS)}) + {len(EXTRA_STOP_WORDS)}"
        f" added in settings: {', '.join(EXTRA_STOP_WORDS)}",
    )

    # PART 2: step 1, one block per concept: what stages 1 and 2 know about it.
    for position, text in enumerate(texts, start=1):
        listed_name = ", ".join(text.name)

        if not listed_name:
            listed_name = "-"

        part_titles = []

        for title, part_stems in text.part_names:
            part_titles.append(title)

        listed_parts = ", ".join(part_titles)

        if not listed_parts:
            listed_parts = "-"

        listed_headings = ", ".join(sorted(_own_headings(text)))

        if not listed_headings:
            listed_headings = "-"

        pdfs = []

        for pdf in sorted(text.materials):
            pdfs.append(str(pdf))

        _say(
            f"  {position}. {name(text.concept.title)}",
            f"       name, as word stems:       {listed_name}",
            f"       also named by its parts:   {listed_parts}",
            f"       its own heading:           {listed_headings}",
            f"       sentences:                 {len(text.sentences)}",
            f"       taught in PDFs:            {', '.join(pdfs)}",
        )

    # PART 3: step 2, the owned words of each concept, spelled as in the text.
    # Will become owned {concept id: [stems it owns]}
    owned = {}

    for stem, owner in owners.items():
        if owner not in owned:
            owned[owner] = []

        owned[owner].append(stem)

    _say(
        "",
        "STEP 2 of 4: owned words. A word belongs to a concept when two or more concepts use it, but this one uses it",
        f"  significantly more than the rest of the topic (G-test, p < {SIGNIFICANCE_LEVEL}). Owned words show which",
        "  concept a passage is talking about, even when it never says the concept's name.",
    )

    for text in texts:
        words = []

        if text.id in owned:
            for stem in owned[text.id]:
                words.append(text.original_spelling[stem])

        words.sort()
        listed_words = ", ".join(words)

        if not listed_words:
            listed_words = "-"

        _say(f"  {name(text.concept.title)}: {listed_words}")

    # PART 4: the header of step 3: how many pairs, and the order the clues are read in.
    pairs = len(texts) * (len(texts) - 1) // 2
    _say(
        "",
        f"STEP 3 of 4: every pair of concepts ({pairs}). For each pair the clues are read in this order:",
        "  1. same section  both sit under one heading that names neither: taught side by side, no link, stop here",
        "  2. names         how often each one's sentences name the other",
        f"  3. owned words   how often each one's passages use {MIN_SHARED_TERMS}+ of the other's owned words",
        "  4. single words  the same with just 1 owned word (weak, used only when nothing else refers)",
        "  5. heading       one is printed under a heading that names the other: that heading decides the link",
        "  6. PDF order     which one the PDFs teach first; the later one should refer back to the earlier one",
    )

    # PART 5: the terminal's lines for steps 1 and 2, when the details go to a file.
    _headline(1, f"concepts: {len(texts)}, in the order the PDFs teach them")
    _headline(2, f"owned words: {len(owners)}")
# RESULT: nothing returned; prints steps 1-2 and the header of step 3. Topic 19: 7 concepts, "Reproduction in Flowering Plants": new, plants, 21 pairs


# "Which heading do these two share that names neither?"
def _shared_section(first, second):
    """A heading both sit under that names neither."""
    shared = sorted(_own_headings(first) & _own_headings(second))

    for section in shared:
        stems = set(stem_text(section))

        if not named_by(first, stems) and not named_by(second, stems):
            return f'"{section}"'

    return "one heading"
# RESULT: the heading in quotes. Topic 2, 97 Solids and 99 Liquids -> "\"matter\""; "one heading" only if their heading texts differ but stem alike ("Matter", "Matter:")


# "What share of a text is this, as a count?"
def _of(share, total):
    """A share turned back into "n of total"."""
    return f"{round(share * total)} of {total}"
# RESULT: text. _of(1.0, 2) -> "2 of 2"; _of(0.3, 10) -> "3 of 10"


# "Which passages of the checked text use the target's owned words, and which words?"
def _words_used(checked_text, target, owners, min_terms):
    """Each passage using min_terms+ of the target's owned words, with those words as written."""
    found = []
    number = 0

    for passage in checked_text.passages:
        if not passage:
            continue

        number += 1
        words = set()

        for term in passage:
            if owners.get(term) == target.id:
                words.add(checked_text.original_spelling[term])

        if len(words) >= min_terms:
            found.append(f"passage {number} ({', '.join(sorted(words))})")

    return found
# RESULT: a list of text. Topic 138, "Analog Computer" checked for "Mainframe computer"'s words, min 1 -> ["passage 4 (series)"]; min 2 -> []


# "How many passages use the target's owned words, and which words?"  ONE LINE OF CLUES 3 AND 4
def _use_line(checked_text, target, share, passage_count, owners, min_terms):
    """One direction of clue 3 or 4: the count, then the passages and their words."""
    line = (
        f"                     {name(checked_text.concept.title)} uses {min_terms}+ of {name(target.concept.title)}'s owned words"
        f" in {_of(share, passage_count)} passages"
    )
    found = _words_used(checked_text, target, owners, min_terms)

    if found:
        line += ": " + "; ".join(found)

    return line
# RESULT: text. Topic 138 -> "\"Analog Computer\" uses 1+ of \"Mainframe computer\"'s owned words in 1 of 4 passages: passage 4 (series)"


# "Which of the checked text's headings names the target?"
def _names_section(checked_text, target):
    """A heading the checked text sits under that names the target."""
    for section in sorted(_own_headings(checked_text)):
        if named_by(target, set(stem_text(section))):
            return f'"{section}"'
# RESULT: the heading in quotes. Topic 10: "Decantation" under "why mixtures can be separated", which names "Why Mixtures Can Be Separated"


# "Does one sit under a heading that names the other?"
def _heading_line(earlier, later, facts):
    """Clue 5 in words, with the heading quoted."""
    earlier_name = name(earlier.concept.title)
    later_name = name(later.concept.title)

    if facts.heading > 0:
        return f"{later_name} sits under {_names_section(later, earlier)}, which names {earlier_name} (+1)"

    if facts.heading < 0:
        return f"{earlier_name} sits under {_names_section(earlier, later)}, which names {later_name} (-1)"

    return "neither sits under a heading that names the other (+0)"
# RESULT: one line. Topic 19, 108 and 109 -> "neither sits under a heading that names the other (+0)"


# "What do the PDFs say about which comes first?"
def _order_line(earlier, later, facts):
    """Clue 6 in words: how many PDFs teach both, and what they agree on."""
    earlier_name = name(earlier.concept.title)
    both = len(earlier.materials & later.materials)

    if facts.pdf_order == NONE_SHARED:
        return f"no PDF teaches both; {earlier_name} comes first only in the topic's document order"

    if facts.pdf_order == DISAGREE:
        return f"the {both} PDFs that teach both disagree on which comes first"

    if both == 1:
        return f"the one PDF that teaches both puts {earlier_name} first"

    if both == 2:
        return f"both PDFs teach the two, and both put {earlier_name} first"

    return f"all {both} PDFs that teach the two put {earlier_name} first"
# RESULT: one line. Topic 19, 108 and 109 -> "both PDFs teach the two, and both put \"Stamen (Male Part)\" first"


# "What was decided for this pair, and why?"
def _verdict_lines(earlier, later, facts, decision):
    """The verdict, its direction and what held it back."""
    earlier_name = name(earlier.concept.title)
    later_name = name(later.concept.title)

    # PART 1: no link.
    if decision.verdict != ACCEPTED and decision.verdict != PENDING:
        return [
            "    => NO LINK",
            "       why: neither text refers to the other (no names, no owned words, not even single words),",
            "            no heading links them, and no two PDFs agree on an order",
        ]

    # PART 2: which one is learned first.
    if decision.direction > 0:
        before = earlier_name
        after = later_name
    else:
        before = later_name
        after = earlier_name

    # PART 3: accepted: the heading decided, or the later one refers back and nothing contradicts it.
    if decision.verdict == ACCEPTED:
        if decision.direction_from == "heading":
            why = "decided by the heading"
        else:
            why = f"{later_name} refers back to {earlier_name} and nothing contradicts it, so {DIRECTION_FROM[decision.direction_from]} stands"

        return [f"    => ACCEPTED: learn {before} before {after}", f"       why: {why}"]

    # PART 4: pending: only the PDFs agree, or where the direction came from and what held it back.
    lines = [f"    => PENDING (the teacher decides): learn {before} before {after}"]

    if decision.direction_from == "pdf_agreement":
        lines.append("       why: the texts do not refer to each other, but two or more PDFs agree on this order [pdf_agreement]")
        return lines

    lines.append(f"       direction from: {DIRECTION_FROM[decision.direction_from]}")

    for code in decision.contradictions:
        lines.append(f"       held back: {HELD_BACK[code]} [{code}]")

    return lines
# RESULT: a list of lines. Topic 19, 108 and 109 -> ["    => ACCEPTED: learn \"Stamen (Male Part)\" before \"Pistil (Female Part)\"", "       why: ... stands"]


# "What did each clue say about this pair, and what was decided?"  ONE PAIR OF STEP 3
def log_pair(earlier, later, facts, decision, owners):
    """One pair: each clue on its own line, in the order they are read, then the verdict and why."""
    earlier_name = name(earlier.concept.title)
    later_name = name(later.concept.title)

    # PART 1: the pair's title line, saying what put the earlier one first.
    if facts.pdf_order == NONE_SHARED or facts.pdf_order == DISAGREE:
        placed = "the document order"
    else:
        placed = "the PDFs"

    lines = ["", f"  {earlier_name} and {later_name}   ({earlier_name} comes first in {placed})"]

    # PART 2: taught side by side: clue 1 decides, the other clues are not read.
    if facts.parallel:
        lines.append(f"    1. same section  YES: both sit under {_shared_section(earlier, later)}, which names neither")
        lines.append("    => NO LINK")
        lines.append("       why: they are taught side by side, so neither is learned first; the other clues are not read")
        _say(*lines)
        return

    # PART 3: the passages that have any stems, the "of" count for clues 3 and 4.
    later_passages = 0

    for passage in later.passages:
        if passage:
            later_passages += 1

    earlier_passages = 0

    for passage in earlier.passages:
        if passage:
            earlier_passages += 1

    # PART 4: clues 1 to 6, one line each, then the verdict.
    lines.append("    1. same section  no")
    lines.append(
        f"    2. names         {later_name} names {earlier_name} in {_of(facts.later_names_earlier, len(later.sentences))} sentences;"
        f"  {earlier_name} names {later_name} in {_of(facts.earlier_names_later, len(earlier.sentences))}"
    )
    lines.append(
        f"    3. owned words   {MIN_SHARED_TERMS}+ different owned words of the other concept in one passage (a passage = one learning object)"
    )
    lines.append(_use_line(later, earlier, facts.later_uses_earlier_terms, later_passages, owners, MIN_SHARED_TERMS))
    lines.append(_use_line(earlier, later, facts.earlier_uses_later_terms, earlier_passages, owners, MIN_SHARED_TERMS))
    lines.append("    4. single words  1+ owned word of the other concept in one passage")
    lines.append(_use_line(later, earlier, facts.later_uses_earlier_word, later_passages, owners, 1))
    lines.append(_use_line(earlier, later, facts.earlier_uses_later_word, earlier_passages, owners, 1))
    lines.append(f"    5. heading       {_heading_line(earlier, later, facts)}")
    lines.append(f"    6. PDF order     {_order_line(earlier, later, facts)}")
    lines.extend(_verdict_lines(earlier, later, facts, decision))
    _say(*lines)
# RESULT: nothing returned; prints one block. Topic 19, 108 and 109 -> clue 3 "2 of 2 passages", => ACCEPTED: learn "Stamen (Male Part)" before "Pistil (Female Part)"


# "How many links came out, and what changed in the link table?"  END OF STEP 3
def log_links(node, counts, saved):
    """The link counts and the rows written: the terminal's line for step 3, or the old single line without a details file."""
    text = (
        f"links: {counts['accepted']} accepted, {counts['pending']} pending, "
        f"{counts['teacher_decided']} set by the teacher | saved: {saved['new']} new, "
        f"{saved['updated']} updated, {saved['unchanged']} unchanged, {saved['removed']} removed"
    )

    if _details.get() is None:
        print(f"[Learning path] topic {node.id}  {text}")
    else:
        _headline(3, text)
# RESULT: one line. Topic 19 -> [Learning path] topic 19  3/4 links: 4 accepted, 17 pending, 0 set by the teacher | saved: 0 new, 0 updated, 21 unchanged, 0 removed


# "What happened in this round of Kahn's sort?"
def _round_lines(number, ready, unlocked, waiting, titles, position):
    """One round of Kahn's sort: what was ready, what was taken, what it freed."""
    # PART 1: the concept taken, and the others that were ready too.
    taken = ready[0]
    others = ready[1:]
    first_line = f"  round {number}: take {name(titles[taken], 40)}"

    if others:
        other_names = []

        for other in others:
            other_names.append(name(titles[other], 34))

        first_line += f"   (also ready: {', '.join(other_names)})"

    lines = [first_line]

    # PART 2: what taking it unlocked, then what still waits, both in path order. Items are (place, id).
    after = []

    if unlocked:
        unlocked_places = []

        for dependent in unlocked:
            unlocked_places.append((position[dependent], dependent))

        unlocked_places.sort()
        unlocked_names = []

        for place, dependent in unlocked_places:
            unlocked_names.append(name(titles[dependent], 34))

        after.append("unlocks " + ", ".join(unlocked_names))

    waiting_places = []

    for dependent, left in waiting:
        waiting_places.append((position[dependent], dependent, left))

    waiting_places.sort()

    for place, dependent, left in waiting_places:
        after.append(f"{name(titles[dependent], 34)} still needs {left} more")

    if after:
        lines.append("           " + "; ".join(after))

    return lines
# RESULT: one or two lines. Topic 19 round 3 -> take "Stamen (Male Part)" ... / unlocks "Pistil (Female Part)"; "How Flowering Plants Reproduce" still needs 1 more


# "How did Kahn's sort reach this order, and what does each concept need first?"  STEP 4
def log_order(ordered, depth, links, rounds):
    """Step 4: Kahn's sort round by round, then the order with what each concept needs first and its level."""
    # PART 1: each concept's title and place in the path, and the concepts each one needs.
    # Will become titles {id: title}, position {id: place in the path}, needs {id: [prerequisite ids]}
    titles = {}
    position = {}

    for index, concept in enumerate(ordered):
        titles[concept.id] = concept.title
        position[concept.id] = index

    needs = {}

    for before, after in links:
        if after not in needs:
            needs[after] = []

        needs[after].append(before)

    # PART 2: the header and the rounds.
    _say(
        "",
        f"STEP 4 of 4: the order, from the {len(links)} links that shape it (accepted, or approved by a teacher)",
        "  when several are ready, the one the PDFs teach first goes first. Level = how many prerequisites deep it is.",
    )

    _say("  positions (each concept's place in the PDFs' order; the smaller one goes first when several are ready):")
    pdf_places = []

    for concept in ordered:
        pdf_places.append((concept.order, concept.id, concept.title))

    pdf_places.sort()

    for place, concept_id, title in pdf_places:
        _say(f"    {place}: {name(title, 40)}  (id {concept_id})")
    
    for number, (ready, unlocked, waiting) in enumerate(rounds, start=1):
        _say(*_round_lines(number, ready, unlocked, waiting, titles, position))


    # PART 3: the order, with each concept's level and what it needs first, in path order.
    _say("", "  the order:")

    for index, concept in enumerate(ordered, start=1):
        needed_places = []

        if concept.id in needs:
            for before in needs[concept.id]:
                needed_places.append((position[before], before))

        needed_places.sort()
        needed_names = []

        for place, before in needed_places:
            needed_names.append(name(titles[before], 34))

        listed_needs = ", ".join(needed_names)

        if not listed_needs:
            listed_needs = "nothing"

        _say(f"  {index}. {name(concept.title, 40):<44} level {depth[concept.id]}   needs: {listed_needs}")

    # PART 4: the terminal's line for step 4: how many places differ from the PDFs' order.
    moved = 0

    for index, concept in enumerate(ordered):
        if concept.order != index:
            moved += 1

    _headline(4, f"order: {len(ordered)} concepts, {len(links)} links shape it, {moved} moved from the PDFs' order")
# RESULT: nothing returned; prints step 4. Topic 19: 7 rounds, then 111 "How Flowering Plants Reproduce" level 2, needs "Stamen (Male Part)", "Pistil (Female Part)"
