"""One plain sentence explaining a prerequisite link, for the review screen."""

from .criteria import RULE


_CONTRADICTION_SENTENCES = {
    "pdfs_disagree": "The files put them in different orders.",
    "loop": "Accepting it would make a loop with the links already in the path, so it waits for you.",
}


# "Does the dependent name the prerequisite itself, or only some of its parts?"
def _naming(names, prerequisite, dependent):
    """"B names A", or which of A's parts B names."""
    # PART 1: no parts named: the dependent names the prerequisite itself.
    if "parts" not in names:
        return f"{dependent} names {prerequisite}."

    # PART 2: up to two part titles in full, then how many more; "part" or "parts" by count.
    parts = names["parts"]

    if len(parts) <= 2:
        listed = " and ".join(parts)
    else:
        listed = f"{parts[0]}, {parts[1]} and {len(parts) - 2} more"

    if len(parts) == 1:
        part_word = "part"
    else:
        part_word = "parts"

    return f"{dependent} names {listed}, {part_word} of {prerequisite}."
# RESULT: one sentence. Topic 19, 108 -> 107: "Parts of a Flower ... names Stamen (Male Part)."; topic 2, 101 -> 94: "Comparing the Three States names Gases, part of Gas."


# "Which clues and which order made this link, and what speaks against it?"
def _reference_order_reason(evidence, prerequisite, dependent):
    """The reason sentence for a link the criteria found."""
    # PART 1: the parts of the evidence the sentences read.
    votes = evidence["votes"]
    names = evidence["records"]["name"]
    terms = evidence["records"]["terms"]
    contradictions = evidence["contradictions"]
    sentences = []

    # PART 2: why the link exists: a heading, the name, the owned words.
    if votes["heading"] == 1:
        sentences.append(f"{dependent} sits under a heading naming {prerequisite}.")

    if names["use"] > 0:
        sentences.append(_naming(names, prerequisite, dependent))

    if terms["use"] > 0:
        owned = ", ".join(terms["owned"][:3])
        sentences.append(f"{dependent} uses terms {prerequisite} explains ({owned}).")

    # PART 3: where the direction came from (a heading already said it in PART 2).
    source = evidence["direction_from"]

    if source == "pdf_order":
        sentences.append(f"{prerequisite} comes first in the lesson.")
    elif source == "merged_order":
        sentences.append(f"{prerequisite} comes first in the topic's document order.")
    elif source == "figure":
        sentences.append(f"The figure's description refers to {prerequisite}.")
    elif source == "pdf_agreement":
        order = evidence["records"]["order"]
        sentences.append(
            f"{order['agree']} of {order['pdfs']} files teach {prerequisite} first; the text says nothing either way."
        )

    # PART 4: what speaks against it; a heading decides on its own, so its links get no "But".
    if names["use_back"] > names["use"] and votes["heading"] != 1:
        sentences.append(f"But {prerequisite}'s text names {dependent} more than the reverse.")

    refers = names["use"] > 0 or terms["use"] > 0
    refers_back = names["use_back"] > 0 or terms["use_back"] > 0

    if refers_back and not refers and votes["heading"] != 1:
        sentences.append(f"But only {prerequisite}'s text refers to {dependent}.")

    if "weak_terms" in contradictions:
        words = terms["owned"] + terms["owned_back"]

        if len(words) > 1:
            wording = "single shared words link them"
        else:
            wording = "one shared word links them"

        listed = ", ".join(words[:3])
        sentences.append(f"Only {wording} ({listed}); please confirm.")

    for key in _CONTRADICTION_SENTENCES:
        if key in contradictions:
            sentences.append(_CONTRADICTION_SENTENCES[key])

    return " ".join(sentences)
# RESULT: the sentences joined by spaces. Topic 19, 108 -> 109: "Pistil (Female Part) uses terms Stamen (Male Part) explains (made, pollen). Stamen (Male Part) comes first in the lesson."


# "What sentence explains this link under its concept on the review screen?"
def link_reason(evidence, prerequisite_title, dependent_title):
    """The sentence shown under a link on the review screen."""
    # PART 1: a link the criteria found carries their rule in its evidence: explain it from the clues.
    if evidence.get("rule") == RULE:
        return _reference_order_reason(evidence, prerequisite_title, dependent_title)

    # PART 2: otherwise a teacher added it, so nothing was measured.
    return "Added by you."
# RESULT: one sentence. Topic 19, 108 -> 111: "How Flowering Plants Reproduce uses terms Stamen (Male Part) explains (anther, grain, pollen). ..."; a teacher's link: "Added by you."
